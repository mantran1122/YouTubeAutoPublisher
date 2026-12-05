from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.db.session import get_db
from app.models.job import Job
from app.models.job_event import JobEvent
from app.models.video import Video
from app.models.channel import Channel
from app.schemas.job import JobResponse, JobEventResponse
from app.services.event_broadcaster import broadcaster
from app.core.timezone import now_utc
from typing import Optional, List
from datetime import datetime, timezone

router = APIRouter(prefix="/jobs", tags=["jobs"])

def _build_job_response(j: Job) -> JobResponse:
    return JobResponse(
        id=j.id,
        video_id=j.video_id,
        channel_id=j.channel_id,
        video_title=j.video.title if j.video else None,
        channel_name=j.channel.display_name if j.channel else None,
        youtube_video_id=j.video.youtube_video_id if j.video else None,
        kind=j.kind,
        status=j.status,
        priority=j.priority,
        scheduled_upload_at_utc=j.scheduled_upload_at_utc,
        publish_at_utc=j.publish_at_utc,
        attempts=j.attempts,
        max_attempts=j.max_attempts,
        next_run_at_utc=j.next_run_at_utc,
        mcp_job_key=j.mcp_job_key,
        lease_owner=j.lease_owner,
        lease_until=j.lease_until,
        idempotency_key=j.idempotency_key,
        last_error_code=j.last_error_code,
        last_error_detail=j.last_error_detail,
        created_at=j.created_at,
        updated_at=j.updated_at,
        events=[
            JobEventResponse(
                id=e.id,
                level=e.level,
                event_type=e.event_type,
                message_redacted=e.message_redacted,
                created_at=e.created_at
            ) for e in (j.events or [])
        ]
    )

@router.get("/stream")
async def stream_job_events():
    """
    Server-Sent Events (SSE) endpoint transmitting live updates of job statuses and logs.
    """
    return StreamingResponse(
        broadcaster.subscribe(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )

@router.get("", response_model=List[JobResponse])
async def list_jobs(
    status: Optional[str] = Query(None),
    channel_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    query = (
        select(Job)
        .options(
            selectinload(Job.events),
            selectinload(Job.video),
            selectinload(Job.channel)
        )
    )
    if status:
        query = query.where(Job.status == status)
    if channel_id:
        query = query.where(Job.channel_id == channel_id)
        
    query = query.order_by(Job.created_at.desc())
    res = await db.execute(query)
    jobs = res.scalars().all()
    return [_build_job_response(j) for j in jobs]

@router.get("/{job_id}", response_model=JobResponse)
async def get_job(job_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Job)
        .options(
            selectinload(Job.events),
            selectinload(Job.video),
            selectinload(Job.channel)
        )
        .where(Job.id == job_id)
    )
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Không tìm thấy job")
    return _build_job_response(job)

@router.get("/{job_id}/events", response_model=List[JobEventResponse])
async def get_job_events(job_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(JobEvent)
        .where(JobEvent.job_id == job_id)
        .order_by(JobEvent.created_at.asc())
    )
    events = res.scalars().all()
    return events

@router.post("/{job_id}/run-now")
async def run_job_now(job_id: int, db: AsyncSession = Depends(get_db)):
    """Triggers an existing scheduled or queued job to be picked up immediately."""
    res = await db.execute(select(Job).where(Job.id == job_id))
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Không tìm thấy job")

    if job.status in ("RUNNING", "RECONCILING"):
        raise HTTPException(status_code=400, detail="Tác vụ đang trong quá trình thực thi")

    job.status = "PENDING"
    job.scheduled_upload_at_utc = now_utc()
    job.next_run_at_utc = now_utc()
    job.lease_owner = None
    job.lease_until = None
    job.last_error_code = None
    job.last_error_detail = None
    job.updated_at = now_utc()

    event = JobEvent(
        job_id=job.id,
        level="info",
        event_type="RUN_NOW_REQUESTED",
        message_redacted="Người dùng kích hoạt thực hiện tác vụ ngay lập tức"
    )
    db.add(event)
    await db.commit()

    await broadcaster.broadcast("JOB_STATUS_CHANGE", {
        "job_id": job.id,
        "status": "PENDING",
        "action": "RUN_NOW"
    })
    return {"message": "Đã chuyển tác vụ sang thực thi ngay", "job_id": job.id}

@router.post("/{job_id}/reconcile")
async def reconcile_job_endpoint(job_id: int, db: AsyncSession = Depends(get_db)):
    """Manually flags a job for reconciliation with YouTube channel."""
    res = await db.execute(select(Job).where(Job.id == job_id))
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Không tìm thấy job")

    if job.status in ("RUNNING", "RECONCILING"):
        raise HTTPException(status_code=400, detail="Tác vụ đang chạy, không thể đối chiếu lúc này")

    job.status = "NEEDS_RECONCILIATION"
    job.lease_owner = None
    job.lease_until = None
    job.updated_at = now_utc()

    event = JobEvent(
        job_id=job.id,
        level="info",
        event_type="MANUAL_RECONCILE_REQUESTED",
        message_redacted="Người dùng yêu cầu đối chiếu kiểm tra video với YouTube"
    )
    db.add(event)
    await db.commit()

    await broadcaster.broadcast("JOB_STATUS_CHANGE", {
        "job_id": job.id,
        "status": "NEEDS_RECONCILIATION"
    })
    return {"message": "Đã đưa tác vụ vào hàng đợi đối chiếu (NEEDS_RECONCILIATION)", "job_id": job.id}

@router.post("/{job_id}/retry")
async def retry_job(job_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Job).where(Job.id == job_id))
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Không tìm thấy job")

    if job.status in ("RUNNING", "RECONCILING"):
        raise HTTPException(status_code=400, detail="Tác vụ đang trong quá trình thực thi")

    job.status = "PENDING"
    job.next_run_at_utc = now_utc()
    job.scheduled_upload_at_utc = now_utc()
    job.lease_owner = None
    job.lease_until = None
    job.last_error_code = None
    job.last_error_detail = None
    job.updated_at = now_utc()
    
    event = JobEvent(
        job_id=job.id,
        level="info",
        event_type="RETRY_REQUESTED",
        message_redacted="Người dùng yêu cầu thử lại tác vụ upload"
    )
    db.add(event)
    await db.commit()

    await broadcaster.broadcast("JOB_STATUS_CHANGE", {
        "job_id": job.id,
        "status": "PENDING",
        "action": "RETRY"
    })
    return {"message": "Đã đặt lại trạng thái chờ thực thi cho job", "job_id": job.id}

@router.post("/{job_id}/cancel")
async def cancel_job(job_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Job).where(Job.id == job_id))
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Không tìm thấy job")

    if job.status in ("RUNNING", "RECONCILING"):
        raise HTTPException(status_code=400, detail="Không thể hủy tác vụ đang trong quá trình upload")

    job.status = "CANCELLED"
    job.lease_owner = None
    job.lease_until = None
    job.updated_at = now_utc()

    event = JobEvent(
        job_id=job.id,
        level="info",
        event_type="CANCELLED",
        message_redacted="Người dùng đã hủy tác vụ"
    )
    db.add(event)
    await db.commit()

    await broadcaster.broadcast("JOB_STATUS_CHANGE", {
        "job_id": job.id,
        "status": "CANCELLED"
    })
    return {"message": "Đã hủy tác vụ thành công", "job_id": job.id}
