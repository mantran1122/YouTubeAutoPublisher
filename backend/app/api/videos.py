from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query, Body
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.session import get_db
from app.models.video import Video
from app.models.channel import Channel
from app.models.job import Job
from app.models.job_event import JobEvent
from app.schemas.video import VideoResponse, VideoUpdate
from app.schemas.job import ScheduleUploadRequest, JobResponse
from app.core.config import settings
from app.core.timezone import now_utc, to_utc
from app.services.event_broadcaster import broadcaster
from app.services.media.ffmpeg_service import probe_video, is_ffprobe_available
from app.services.ai.asr_service import transcribe_video
from app.services.ai.metadata_service import generate_metadata_options
from app.services.drive.drive_service import download_drive_file
import hashlib
import json
import re
import uuid
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Optional, List
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

router = APIRouter(prefix="/videos", tags=["videos"])

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}


def _sanitize_filename(raw_name: Optional[str]) -> str:
    """Strips directory components and unsafe characters to prevent path traversal."""
    base_name = Path(raw_name or "video.mp4").name
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(base_name).stem).strip("._") or "video"
    ext = Path(base_name).suffix.lower()
    return f"{stem}{ext}"


def _ensure_within_staging(path: Path) -> Path:
    staging_root = settings.staging_path.resolve()
    resolved = path.resolve()
    if not resolved.is_relative_to(staging_root):
        raise HTTPException(status_code=400, detail="Đường dẫn tệp không hợp lệ")
    return resolved

def _to_video_response(v: Video) -> VideoResponse:
    try:
        tags = json.loads(v.tags_json) if v.tags_json else []
    except Exception:
        tags = []

    return VideoResponse(
        id=v.id,
        source_type=v.source_type,
        source_uri=v.source_uri,
        fingerprint=v.fingerprint,
        file_size=v.file_size,
        duration_sec=v.duration_sec,
        width=v.width,
        height=v.height,
        codec=v.codec,
        container=v.container,
        title=v.title,
        description=v.description,
        tags=tags,
        category_id=v.category_id,
        language=v.language,
        audience_made_for_kids=v.audience_made_for_kids,
        synthetic_content_flag=v.synthetic_content_flag,
        privacy=v.privacy,
        video_format=(getattr(v, "video_format", None) or "VIDEO"),
        thumbnail_path=v.thumbnail_path,
        transcript_path=v.transcript_path,
        subtitle_path=v.subtitle_path,
        subtitle_language=v.subtitle_language,
        target_channel_id=v.target_channel_id,
        youtube_video_id=v.youtube_video_id,
        youtube_upload_status=v.youtube_upload_status,
        state=v.state,
        created_at=v.created_at,
        updated_at=v.updated_at
    )

@router.get("", response_model=List[VideoResponse])
async def list_videos(
    state: Optional[str] = Query(None),
    channel_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    query = select(Video)
    if state:
        query = query.where(Video.state == state)
    if channel_id:
        query = query.where(Video.target_channel_id == channel_id)
    if search:
        query = query.where(Video.title.ilike(f"%{search}%"))
        
    query = query.order_by(Video.created_at.desc())
    res = await db.execute(query)
    videos = res.scalars().all()
    return [_to_video_response(v) for v in videos]

@router.post("/import-local", response_model=VideoResponse)
async def import_local_video(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    channel_id: Optional[int] = Form(None),
    video_format: str = Form("VIDEO"),
    db: AsyncSession = Depends(get_db)
):
    normalized_format = video_format.strip().upper() if video_format else "VIDEO"
    if normalized_format not in ("VIDEO", "SHORT"):
        raise HTTPException(status_code=400, detail="Định dạng đăng không hợp lệ. Chỉ chấp nhận VIDEO hoặc SHORT.")
    # Sanitize filename against path traversal and validate extension
    safe_filename = _sanitize_filename(file.filename)
    ext = Path(safe_filename).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Định dạng video không được hỗ trợ: {ext or '(không có)'}. Chỉ chấp nhận mp4, mov, mkv, webm.")

    settings.staging_path.mkdir(parents=True, exist_ok=True)

    # Save file to a unique temporary path inside staging and compute SHA256
    hasher = hashlib.sha256()
    temp_target = _ensure_within_staging(settings.staging_path / f"tmp_{uuid.uuid4().hex}_{safe_filename}")
    file_size = 0
    try:
        with open(temp_target, "wb") as buffer:
            while chunk := await file.read(1024 * 1024):  # 1MB chunk
                hasher.update(chunk)
                buffer.write(chunk)
                file_size += len(chunk)

        if file_size == 0:
            raise HTTPException(status_code=400, detail="Tệp video rỗng (0 bytes).")

        fingerprint = hasher.hexdigest()
        final_filename = f"{fingerprint[:16]}_{safe_filename}"
        final_path = _ensure_within_staging(settings.staging_path / final_filename)

        # Check if duplicate fingerprint already exists
        dup_res = await db.execute(select(Video).where(Video.fingerprint == fingerprint))
        existing_video = dup_res.scalars().first()
        if existing_video:
            temp_target.unlink(missing_ok=True)
            return _to_video_response(existing_video)

        if final_path.exists():
            temp_target.unlink(missing_ok=True)
        else:
            temp_target.rename(final_path)
    except HTTPException:
        temp_target.unlink(missing_ok=True)
        raise
    except Exception:
        temp_target.unlink(missing_ok=True)
        raise

    video_title = title.strip() if title and title.strip() else Path(safe_filename).stem
    if len(video_title) > 100:
        video_title = video_title[:100]

    probe = await probe_video(final_path)

    video = Video(
        source_type="LOCAL",
        source_uri=f"staging/{final_filename}",
        fingerprint=fingerprint,
        file_size=file_size,
        duration_sec=probe.duration_sec if probe else None,
        width=probe.width if probe else None,
        height=probe.height if probe else None,
        codec=probe.codec if probe else None,
        container=(probe.container if probe and probe.container else ext.replace(".", "")),
        title=video_title,
        description="",
        tags_json="[]",
        category_id="28",
        language="vi",
        audience_made_for_kids=False,
        privacy="private",
        video_format=normalized_format,
        target_channel_id=channel_id,
        state="DRAFT"
    )
    db.add(video)
    await db.commit()
    await db.refresh(video)

    return _to_video_response(video)

@router.get("/{video_id}", response_model=VideoResponse)
async def get_video(video_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Video).where(Video.id == video_id))
    video = res.scalars().first()
    if not video:
        raise HTTPException(status_code=404, detail="Không tìm thấy video")
    return _to_video_response(video)

@router.patch("/{video_id}", response_model=VideoResponse)
async def update_video(video_id: int, payload: VideoUpdate, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Video).where(Video.id == video_id))
    video = res.scalars().first()
    if not video:
        raise HTTPException(status_code=404, detail="Không tìm thấy video")

    if payload.title is not None:
        video.title = payload.title
    if payload.description is not None:
        video.description = payload.description
    if payload.tags is not None:
        video.tags_json = json.dumps(payload.tags)
    if payload.category_id is not None:
        video.category_id = payload.category_id
    if payload.language is not None:
        video.language = payload.language
    if payload.audience_made_for_kids is not None:
        video.audience_made_for_kids = payload.audience_made_for_kids
    if payload.synthetic_content_flag is not None:
        video.synthetic_content_flag = payload.synthetic_content_flag
    if payload.privacy is not None:
        video.privacy = payload.privacy
    if payload.video_format is not None:
        video.video_format = payload.video_format
    if payload.target_channel_id is not None:
        video.target_channel_id = payload.target_channel_id

    await db.commit()
    await db.refresh(video)
    return _to_video_response(video)

@router.post("/{video_id}/schedule")
async def schedule_video_upload(video_id: int, payload: ScheduleUploadRequest, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Video).where(Video.id == video_id))
    video = res.scalars().first()
    if not video:
        raise HTTPException(status_code=404, detail="Không tìm thấy video")

    if video.youtube_video_id:
        raise HTTPException(status_code=400, detail=f"Video này đã được đăng lên YouTube (ID: {video.youtube_video_id}).")

    ch_res = await db.execute(select(Channel).where(Channel.id == payload.channel_id))
    channel = ch_res.scalars().first()
    if not channel or channel.status != "CONNECTED":
        raise HTTPException(status_code=400, detail="Kênh không tồn tại hoặc chưa kết nối thành công")

    try:
        target_tz = ZoneInfo(payload.timezone or "Asia/Ho_Chi_Minh")
    except ZoneInfoNotFoundError:
        raise HTTPException(status_code=400, detail=f"Múi giờ không hợp lệ: {payload.timezone}")

    upload_utc = to_utc(payload.scheduled_upload_at, default_tz=target_tz)
    publish_utc = to_utc(payload.publish_at, default_tz=target_tz) if payload.publish_at else None

    if publish_utc is not None:
        if publish_utc <= now_utc() + timedelta(minutes=15):
            raise HTTPException(status_code=400, detail="Thời gian công bố (publish_at) phải lớn hơn hiện tại ít nhất 15 phút.")
        if publish_utc < upload_utc:
            raise HTTPException(status_code=400, detail="Thời gian công bố (publish_at) phải sau thời gian bắt đầu upload.")

    idempotency_raw = f"{video.id}_{channel.id}_{upload_utc.isoformat()}"
    idempotency_key = hashlib.sha256(idempotency_raw.encode()).hexdigest()

    # Check if duplicate job already exists
    existing_job_res = await db.execute(select(Job).where(Job.idempotency_key == idempotency_key))
    existing_job = existing_job_res.scalars().first()
    if existing_job:
        return {"message": "Tác vụ đã tồn tại trong hàng đợi", "job_id": existing_job.id}

    job = Job(
        video_id=video.id,
        channel_id=channel.id,
        kind="UPLOAD",
        status="PENDING",
        priority=payload.priority,
        scheduled_upload_at_utc=upload_utc,
        publish_at_utc=publish_utc,
        idempotency_key=idempotency_key
    )
    db.add(job)
    video.target_channel_id = channel.id
    video.state = "QUEUED"
    await db.flush()

    event = JobEvent(
        job_id=job.id,
        level="info",
        event_type="JOB_CREATED",
        message_redacted=f"Đã lên lịch upload video vào lúc {upload_utc.isoformat()} (UTC, múi giờ chọn: {payload.timezone})"
    )
    db.add(event)
    await db.commit()
    await db.refresh(job)

    await broadcaster.broadcast("JOB_STATUS_CHANGE", {
        "job_id": job.id,
        "status": "PENDING",
        "action": "SCHEDULED"
    })

    return {"message": "Đã xếp hàng đợi upload", "job_id": job.id}

@router.post("/{video_id}/upload-now")
async def upload_video_now(
    video_id: int,
    channel_id: Optional[int] = Body(None, embed=True),
    priority: int = Body(1, embed=True),
    db: AsyncSession = Depends(get_db)
):
    """Schedules a video for immediate upload."""
    res = await db.execute(select(Video).where(Video.id == video_id))
    video = res.scalars().first()
    if not video:
        raise HTTPException(status_code=404, detail="Không tìm thấy video")

    if video.youtube_video_id:
        raise HTTPException(status_code=400, detail=f"Video này đã được đăng lên YouTube (ID: {video.youtube_video_id}).")

    target_ch_id = channel_id or video.target_channel_id
    if not target_ch_id:
        raise HTTPException(status_code=400, detail="Vui lòng chọn kênh YouTube để tải lên")

    ch_res = await db.execute(select(Channel).where(Channel.id == target_ch_id))
    channel = ch_res.scalars().first()
    if not channel or channel.status != "CONNECTED":
        raise HTTPException(status_code=400, detail="Kênh không tồn tại hoặc chưa kết nối thành công")

    current_utc = now_utc()
    idempotency_raw = f"{video.id}_{channel.id}_{current_utc.strftime('%Y%m%d%H%M%S')}"
    idempotency_key = hashlib.sha256(idempotency_raw.encode()).hexdigest()

    job = Job(
        video_id=video.id,
        channel_id=channel.id,
        kind="UPLOAD",
        status="PENDING",
        priority=priority,
        scheduled_upload_at_utc=current_utc,
        publish_at_utc=None,
        next_run_at_utc=current_utc,
        idempotency_key=idempotency_key
    )
    db.add(job)
    video.target_channel_id = channel.id
    video.state = "QUEUED"
    await db.flush()

    event = JobEvent(
        job_id=job.id,
        level="info",
        event_type="JOB_CREATED_NOW",
        message_redacted="Người dùng kích hoạt đăng video ngay lập tức"
    )
    db.add(event)
    await db.commit()
    await db.refresh(job)

    await broadcaster.broadcast("JOB_STATUS_CHANGE", {
        "job_id": job.id,
        "status": "PENDING",
        "action": "UPLOAD_NOW"
    })

    return {"message": "Đã bắt đầu tác vụ đăng video ngay lập tức", "job_id": job.id}


@router.post("/import-drive", response_model=VideoResponse)
async def import_drive_video(
    drive_url: str = Body(..., embed=True),
    title: Optional[str] = Body(None, embed=True),
    channel_id: Optional[int] = Body(None, embed=True),
    video_format: str = Body("VIDEO", embed=True),
    db: AsyncSession = Depends(get_db),
):
    normalized_format = (video_format or "VIDEO").strip().upper()
    if normalized_format not in ("VIDEO", "SHORT"):
        raise HTTPException(status_code=400, detail="Định dạng đăng không hợp lệ. Chỉ chấp nhận VIDEO hoặc SHORT.")

    try:
        final_path, fingerprint, file_size, clean_name = await download_drive_file(drive_url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))

    dup_res = await db.execute(select(Video).where(Video.fingerprint == fingerprint))
    existing = dup_res.scalars().first()
    if existing:
        return _to_video_response(existing)

    probe = await probe_video(final_path)
    video_title = (title or "").strip() or Path(clean_name).stem
    video = Video(
        source_type="DRIVE",
        source_uri=f"staging/{final_path.name}",
        fingerprint=fingerprint,
        file_size=file_size,
        duration_sec=probe.duration_sec if probe else None,
        width=probe.width if probe else None,
        height=probe.height if probe else None,
        codec=probe.codec if probe else None,
        container=(probe.container if probe and probe.container else Path(clean_name).suffix.replace(".", "")),
        title=video_title[:100],
        description="",
        tags_json="[]",
        category_id="28",
        language="vi",
        audience_made_for_kids=False,
        privacy="private",
        video_format=normalized_format,
        target_channel_id=channel_id,
        state="DRAFT",
    )
    db.add(video)
    await db.commit()
    await db.refresh(video)
    return _to_video_response(video)


@router.post("/{video_id}/probe", response_model=VideoResponse)
async def probe_existing_video(video_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Video).where(Video.id == video_id))
    video = res.scalars().first()
    if not video:
        raise HTTPException(status_code=404, detail="Không tìm thấy video")
    if not is_ffprobe_available():
        raise HTTPException(status_code=400, detail="Chưa cài đặt ffprobe trên máy.")

    file_path = settings.storage_path / video.source_uri
    probe = await probe_video(file_path)
    if probe:
        video.duration_sec = probe.duration_sec
        video.width = probe.width
        video.height = probe.height
        video.codec = probe.codec
        if probe.container:
            video.container = probe.container
        await db.commit()
        await db.refresh(video)
    return _to_video_response(video)


@router.post("/{video_id}/transcribe")
async def transcribe_existing_video(
    video_id: int,
    language: Optional[str] = Body(None, embed=True),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Video).where(Video.id == video_id))
    video = res.scalars().first()
    if not video:
        raise HTTPException(status_code=404, detail="Không tìm thấy video")

    file_path = settings.storage_path / video.source_uri
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy file video trên đĩa.")

    lang = (language or video.language or "vi").strip()
    try:
        result = await transcribe_video(
            video_path=file_path,
            fingerprint=video.fingerprint,
            language=lang,
            duration_sec=video.duration_sec,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi ASR: {e}")

    if not result.get("manual_fallback"):
        video.transcript_path = result.get("transcript_path")
        video.subtitle_path = result.get("subtitle_path")
        video.subtitle_language = lang
        await db.commit()

    return result


@router.post("/{video_id}/generate-metadata")
async def generate_video_metadata(video_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Video).where(Video.id == video_id))
    video = res.scalars().first()
    if not video:
        raise HTTPException(status_code=404, detail="Không tìm thấy video")

    transcript_text = ""
    if video.transcript_path:
        t_path = settings.storage_path / video.transcript_path
        if t_path.exists():
            try:
                transcript_text = json.loads(t_path.read_text(encoding="utf-8")).get("text", "")
            except Exception:
                transcript_text = ""

    try:
        return await generate_metadata_options(
            title=video.title,
            fingerprint=video.fingerprint,
            transcript_text=transcript_text,
            video_format=getattr(video, "video_format", "VIDEO") or "VIDEO",
            language=video.language or "vi",
            duration_sec=video.duration_sec,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi sinh AI metadata: {e}")
