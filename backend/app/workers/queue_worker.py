import asyncio
import json
import logging
import random
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List

from sqlalchemy import select, update, or_, and_
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.timezone import now_utc, format_rfc3339
from app.db.session import async_session_maker
from app.models.channel import Channel
from app.models.job import Job
from app.models.job_event import JobEvent
from app.models.video import Video
from app.services.event_broadcaster import broadcaster
from app.services.youtube.mcp_client import mcp_client, YouTubeMcpClient

logger = logging.getLogger("queue_worker")

QUOTA_ERROR_KEYWORDS = ["quota", "quotaexceeded", "dailylimitexceeded", "quota exceeded", "limit exceeded", "exceeded your quota"]
AUTH_ERROR_KEYWORDS = ["invalid_grant", "unauthorized", "token has been expired or revoked", "reauth_required", "invalid token"]

class QueueWorker:
    def __init__(
        self,
        worker_id: Optional[str] = None,
        lease_duration_sec: int = 60,
        poll_interval_sec: float = 3.0,
        client: Optional[YouTubeMcpClient] = None
    ):
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self.lease_duration_sec = lease_duration_sec
        self.poll_interval_sec = poll_interval_sec
        self.client = client or mcp_client
        self._running = False
        self._task: Optional[asyncio.Task] = None

    async def start(self):
        """Start the background worker loop."""
        if self._running:
            return
        self._running = True
        logger.info(f"Khởi động QueueWorker [{self.worker_id}]...")
        # Auto-reclaim any orphans from previous crashes on startup
        try:
            await self.reclaim_orphans()
        except Exception as e:
            logger.error(f"Lỗi khi reclaim job mồ côi lúc khởi động: {e}", exc_info=True)
            
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self):
        """Stop the background worker loop gracefully."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info(f"Đã dừng QueueWorker [{self.worker_id}].")

    async def _run_loop(self):
        """Main processing loop."""
        reclaim_timer = 0
        while self._running:
            try:
                # Periodic orphan reclamation every 60s
                reclaim_timer += self.poll_interval_sec
                if reclaim_timer >= 60:
                    reclaim_timer = 0
                    await self.reclaim_orphans()

                job_id = await self.fetch_and_lease_job()
                if job_id:
                    await self.process_job(job_id)
                else:
                    await asyncio.sleep(self.poll_interval_sec)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Lỗi không mong muốn trong worker loop: {e}", exc_info=True)
                await asyncio.sleep(self.poll_interval_sec)

    async def log_event(self, job_id: int, level: str, event_type: str, message: str):
        """Records an event in job_events and broadcasts it via SSE."""
        logger.log(
            logging.INFO if level == "info" else (logging.WARNING if level == "warn" else logging.ERROR),
            f"[Job #{job_id}] [{event_type}] {message}"
        )
        try:
            async with async_session_maker() as db:
                event = JobEvent(
                    job_id=job_id,
                    level=level,
                    event_type=event_type,
                    message_redacted=message[:1000]
                )
                db.add(event)
                await db.commit()

            await broadcaster.broadcast("JOB_EVENT", {
                "job_id": job_id,
                "level": level,
                "event_type": event_type,
                "message": message,
                "timestamp": now_utc().isoformat()
            })
        except Exception as e:
            logger.error(f"Lỗi ghi log event cho job #{job_id}: {e}")

    async def extend_lease(self, job_id: int):
        """Extends lease for a currently running job."""
        async with async_session_maker() as db:
            new_lease = now_utc() + timedelta(seconds=self.lease_duration_sec)
            await db.execute(
                update(Job)
                .where(Job.id == job_id, Job.lease_owner == self.worker_id)
                .values(lease_until=new_lease, updated_at=now_utc())
            )
            await db.commit()

    async def reclaim_orphans(self) -> int:
        """
        Reclaims abandoned or interrupted jobs where lease_until has expired.
        If a job was in RUNNING state (potentially interrupted upload), transition to
        NEEDS_RECONCILIATION to avoid blind duplicate upload!
        """
        current_time = now_utc()
        reclaimed_count = 0
        async with async_session_maker() as db:
            query = select(Job).where(
                or_(
                    and_(Job.status.in_(["RUNNING", "LEASED", "RECONCILING"]), Job.lease_until < current_time),
                    and_(Job.lease_owner.isnot(None), Job.lease_until < current_time)
                )
            )
            res = await db.execute(query)
            orphan_jobs = res.scalars().all()

            for job in orphan_jobs:
                reclaimed_count += 1
                previous_status = job.status
                previous_owner = job.lease_owner

                if previous_status in ("RUNNING", "RECONCILING"):
                    # Potentially mid-flight upload or reconciliation when process died
                    job.status = "NEEDS_RECONCILIATION"
                    job.lease_owner = None
                    job.lease_until = None
                    job.updated_at = current_time
                    event_msg = f"Tác vụ bị gián đoạn giữa chừng (worker cũ: {previous_owner}). Chuyển sang đối chiếu an toàn (NEEDS_RECONCILIATION) để tránh đăng trùng."
                    event_type = "RECLAIM_ORPHAN_TO_RECONCILE"
                else:
                    # Job was just leased but didn't start running
                    job.status = "PENDING"
                    job.lease_owner = None
                    job.lease_until = None
                    job.updated_at = current_time
                    event_msg = f"Thu hồi lease quá hạn của worker {previous_owner}. Đặt lại trạng thái PENDING."
                    event_type = "RECLAIM_LEASE"

                event = JobEvent(
                    job_id=job.id,
                    level="warn",
                    event_type=event_type,
                    message_redacted=event_msg
                )
                db.add(event)

            if orphan_jobs:
                await db.commit()
                logger.info(f"Đã reclaim {len(orphan_jobs)} job mồ côi/quá hạn lease.")

        return reclaimed_count

    async def fetch_and_lease_job(self) -> Optional[int]:
        """
        Atomically queries the next eligible job and acquires a lease.
        Eligible jobs:
        - status in ('PENDING', 'RETRY_WAIT') and next_run_at_utc <= now and scheduled_upload_at_utc <= now
        - or status == 'NEEDS_RECONCILIATION'
        Where lease_until is None or lease_until < now.
        """
        current_time = now_utc()
        async with async_session_maker() as db:
            query = (
                select(Job)
                .where(
                    or_(
                        and_(
                            Job.status.in_(["PENDING", "RETRY_WAIT"]),
                            or_(Job.next_run_at_utc.is_(None), Job.next_run_at_utc <= current_time),
                            Job.scheduled_upload_at_utc <= current_time
                        ),
                        Job.status == "NEEDS_RECONCILIATION"
                    ),
                    or_(Job.lease_until.is_(None), Job.lease_until < current_time)
                )
                .order_by(Job.priority.asc(), Job.scheduled_upload_at_utc.asc(), Job.created_at.asc())
                .limit(1)
            )
            res = await db.execute(query)
            job = res.scalars().first()
            if not job:
                return None

            job_id = job.id
            previous_status = job.status
            next_status = "RECONCILING" if (previous_status == "NEEDS_RECONCILIATION" or job.kind == "RECONCILE") else "RUNNING"
            job.lease_owner = self.worker_id
            job.lease_until = current_time + timedelta(seconds=self.lease_duration_sec)
            job.status = next_status
            job.attempts += 1
            job.updated_at = current_time

            event = JobEvent(
                job_id=job_id,
                level="info",
                event_type="LEASE_ACQUIRED",
                message_redacted=f"Worker {self.worker_id} đã nhận quyền xử lý [{next_status}] (lần thử #{job.attempts})"
            )
            db.add(event)
            await db.commit()

        await broadcaster.broadcast("JOB_STATUS_CHANGE", {
            "job_id": job_id,
            "status": next_status,
            "worker_id": self.worker_id
        })
        return job_id

    async def process_job(self, job_id: int):
        """Processes a single leased job."""
        async with async_session_maker() as db:
            res = await db.execute(
                select(Job)
                .options(selectinload(Job.video), selectinload(Job.channel))
                .where(Job.id == job_id)
            )
            job = res.scalars().first()
            if not job:
                return

            video = job.video
            channel = job.channel

        if not video:
            await self._fail_job(job_id, "VIDEO_NOT_FOUND", "Không tìm thấy dữ liệu video liên kết với job.")
            return

        if not channel:
            await self._fail_job(job_id, "CHANNEL_NOT_FOUND", "Không tìm thấy thông tin kênh liên kết với job.")
            return

        # Pre-flight Check 1: Channel OAuth Status & Channel Match
        if channel.status != "CONNECTED":
            await self._set_job_reauth(job_id, channel.id, f"Kênh {channel.display_name} không ở trạng thái CONNECTED (hiện tại: {channel.status}).")
            return

        if video.target_channel_id is not None and video.target_channel_id != job.channel_id:
            await self._fail_job(
                job_id, "CHANNEL_MISMATCH",
                f"Kênh đích của job (#{job.channel_id}) không khớp với kênh của video (#{video.target_channel_id}). Hủy để tránh đăng nhầm kênh."
            )
            return

        # Pre-flight Check 2: Idempotency & existing upload check
        if video.youtube_video_id:
            await self.log_event(
                job_id, "info", "ALREADY_UPLOADED",
                f"Video đã có youtube_video_id ({video.youtube_video_id}). Bỏ qua upload và hoàn tất tác vụ."
            )
            await self._complete_job(job_id, video.id, video.youtube_video_id)
            return

        # If job was flagged for reconciliation, run reconciliation before checking local file
        if job.status in ("NEEDS_RECONCILIATION", "RECONCILING") or job.kind == "RECONCILE":
            await self.reconcile_job(job_id, video, channel)
            return

        # Pre-flight Check 3: Video File Existence
        video_path = self._resolve_video_path(video.source_uri)
        if not video_path.exists() or not video_path.is_file():
            await self._fail_job(
                job_id, "FILE_NOT_FOUND",
                f"Tệp video không tồn tại trên ổ đĩa: {video_path.name}"
            )
            return

        # Run main upload flow
        await self.execute_upload(job_id, video, channel, video_path)

    def _resolve_video_path(self, source_uri: str) -> Path:
        """Resolves full filesystem path for the video source URI."""
        p = Path(source_uri)
        if p.is_absolute():
            return p
        # Check relative to base dir or storage staging
        candidate1 = settings.base_dir / source_uri
        if candidate1.exists():
            return candidate1
        candidate2 = settings.staging_path / p.name
        if candidate2.exists():
            return candidate2
        return candidate1

    async def execute_upload(self, job_id: int, video: Video, channel: Channel, video_path: Path):
        """Executes upload_video tool and handles early-return or immediate completion."""
        is_short = (getattr(video, "video_format", "VIDEO") or "VIDEO").upper() == "SHORT"
        format_label = "Shorts" if is_short else "Video"
        await self.log_event(
            job_id, "info", "UPLOAD_STARTING",
            f"Bắt đầu tải lên [{format_label}]: '{video.title}' ({video_path.name}) lên kênh '{channel.display_name}'"
        )

        try:
            # Prepare tags & description (auto-tag #Shorts when publishing as YouTube Shorts)
            try:
                tags_list = json.loads(video.tags_json) if video.tags_json else []
            except Exception:
                tags_list = []

            clean_tags = [str(t).strip() for t in tags_list if str(t).strip()]
            upload_description = video.description or ""
            if is_short:
                if "shorts" not in [t.lower() for t in clean_tags]:
                    clean_tags.append("Shorts")
                if "#shorts" not in video.title.lower() and "#shorts" not in upload_description.lower():
                    suffix = "\n\n#Shorts" if upload_description.strip() else "#Shorts"
                    upload_description = (upload_description[: 5000 - len(suffix)] + suffix) if len(upload_description) + len(suffix) > 5000 else (upload_description + suffix)
            tags_str = ",".join(clean_tags)

            # Check publish_at: only if in the future (> 15 minutes from now)
            publish_at_str = None
            async with async_session_maker() as db:
                job_record = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
                if job_record and job_record.publish_at_utc:
                    if job_record.publish_at_utc > now_utc() + timedelta(minutes=15):
                        publish_at_str = format_rfc3339(job_record.publish_at_utc)

            # Call MCP upload_video tool
            # Always upload in 'private' status initially for safety and schedule compliance
            await self.extend_lease(job_id)
            upload_result = await self.client.upload_video(
                file_path=str(video_path),
                channel_id=channel.youtube_channel_id,
                title=video.title,
                description=upload_description,
                tags=tags_str,
                category_id=video.category_id or "28",
                video_language=video.language or "vi",
                status="private",
                publish_at=publish_at_str,
                made_for_kids=video.audience_made_for_kids,
                contains_synthetic_media=video.synthetic_content_flag
            )

            # Check if early-return response: {"status": "running", "job_key": "..."}
            if upload_result.get("status") == "running" and upload_result.get("job_key"):
                job_key = upload_result["job_key"]
                await self._handle_early_return_polling(job_id, video, channel, job_key)
            elif upload_result.get("id"):
                video_id = upload_result["id"]
                await self.log_event(
                    job_id, "info", "UPLOAD_COMPLETED",
                    f"Đăng tải video thành công! Video ID: {video_id}"
                )
                await self.post_process_video(job_id, video, channel, video_id)
            else:
                raw_out = str(upload_result)
                await self.log_event(
                    job_id, "warn", "UNEXPECTED_RESPONSE",
                    f"Phản hồi không xác định từ MCP upload_video: {raw_out[:300]}"
                )
                # Treat as requiring reconciliation rather than failing
                await self._set_job_reconcile(job_id, "Phản hồi upload không chứa video_id rõ ràng.")
        except Exception as e:
            await self.handle_job_error(job_id, channel.id, e)

    async def _handle_early_return_polling(self, job_id: int, video: Video, channel: Channel, job_key: str):
        """Maintains polling loop for early-return MCP uploads."""
        await self.log_event(
            job_id, "info", "EARLY_RETURN",
            f"MCP trả về early-return 30s. Bắt đầu polling check_job_status (job_key: {job_key[:16]}...)"
        )

        async with async_session_maker() as db:
            await db.execute(
                update(Job)
                .where(Job.id == job_id)
                .values(mcp_job_key=job_key, updated_at=now_utc())
            )
            await db.commit()

        poll_start = now_utc()
        # Upstream hard timeout is 10 minutes (600s), we poll up to 660s
        max_poll_sec = 660
        poll_interval = self.poll_interval_sec

        while True:
            await asyncio.sleep(poll_interval)
            await self.extend_lease(job_id)

            elapsed = (now_utc() - poll_start).total_seconds()
            if elapsed > max_poll_sec:
                await self.log_event(
                    job_id, "warn", "POLL_TIMEOUT",
                    f"Polling vượt quá thời gian tối đa ({int(elapsed)}s). Chuyển sang đối chiếu (NEEDS_RECONCILIATION)."
                )
                await self._set_job_reconcile(job_id, "Polling check_job_status timeout quá 11 phút.")
                return

            try:
                done_data, raw_text, is_running = await self.client.check_job_status(job_key)
                if is_running:
                    continue

                if "not present in registry" in raw_text.lower():
                    await self.log_event(
                        job_id, "warn", "JOB_REGISTRY_LOST",
                        "MCP server đã khởi động lại hoặc mất job registry in-memory. Bắt đầu đối chiếu qua list_videos."
                    )
                    await self.reconcile_job(job_id, video, channel)
                    return

                if done_data and done_data.get("id"):
                    video_id = done_data["id"]
                    await self.log_event(
                        job_id, "info", "POLL_COMPLETED",
                        f"Quá trình tải lên nền hoàn tất! Video ID: {video_id}"
                    )
                    await self.post_process_video(job_id, video, channel, video_id)
                    return
                else:
                    # An error occurred in background upload goroutine
                    err_msg = raw_text or "Lỗi nền không xác định trong MCP"
                    raise RuntimeError(f"Background upload error: {err_msg}")

            except Exception as e:
                # If error is just a momentary network glitch, continue polling unless hard error
                err_str = str(e).lower()
                if any(k in err_str for k in QUOTA_ERROR_KEYWORDS + AUTH_ERROR_KEYWORDS):
                    raise
                logger.warning(f"Lỗi khi poll check_job_status: {e}")

    async def reconcile_job(self, job_id: int, video: Video, channel: Channel):
        """
        Reconciliation mechanism:
        Searches recent videos on YouTube channel using list_videos tool.
        If found: binds video ID and completes job.
        If not found: safely schedules job for retry without duplicate upload.
        """
        await self.log_event(
            job_id, "info", "RECONCILE_STARTED",
            f"Bắt đầu đối chiếu kênh '{channel.display_name}' cho video '{video.title}'"
        )
        await self.extend_lease(job_id)

        try:
            videos = await self.client.list_videos(
                channel_id=channel.youtube_channel_id,
                query=video.title,
                max_results=50
            )

            matched_video = None
            target_title_norm = video.title.strip().lower()

            for v in videos:
                v_title = (v.get("title") or v.get("snippet", {}).get("title") or "").strip().lower()
                v_id = v.get("id") or v.get("videoId")
                if v_id and v_title == target_title_norm:
                    matched_video = v
                    break

            if matched_video:
                matched_id = matched_video.get("id") or matched_video.get("videoId")
                await self.log_event(
                    job_id, "info", "RECONCILE_SUCCESS",
                    f"Đối chiếu thành công! Tìm thấy video đã tồn tại trên YouTube: ID={matched_id}"
                )
                await self.post_process_video(job_id, video, channel, matched_id)
            else:
                await self.log_event(
                    job_id, "warn", "RECONCILE_NOT_FOUND",
                    f"Không tìm thấy video '{video.title}' trên kênh sau đối chiếu. An toàn để thử tải lên lại."
                )
                # Reset to RETRY_WAIT with exponential backoff
                await self._schedule_retry(job_id, "Video không tồn tại sau đối chiếu. Xếp lịch tải lại an toàn.")

        except Exception as e:
            await self.log_event(
                job_id, "error", "RECONCILE_ERROR",
                f"Lỗi khi thực hiện đối chiếu list_videos: {str(e)[:300]}"
            )
            await self._set_job_reconcile(job_id, f"Lỗi đối chiếu: {str(e)}")

    async def post_process_video(self, job_id: int, video: Video, channel: Channel, video_id: str):
        """
        Post-upload step:
        - Updates thumbnail if present (<= 2MB)
        - Updates subtitles if present
        - Updates privacy if immediate publish requested
        """
        await self.extend_lease(job_id)

        # 1. Update Thumbnail
        if video.thumbnail_path:
            thumb_path = settings.base_dir / video.thumbnail_path if not Path(video.thumbnail_path).is_absolute() else Path(video.thumbnail_path)
            if thumb_path.exists() and thumb_path.is_file():
                if thumb_path.stat().st_size <= 2 * 1024 * 1024:
                    try:
                        await self.client.update_video(
                            channel_id=channel.youtube_channel_id,
                            video_id=video_id,
                            thumbnail_path=str(thumb_path)
                        )
                        await self.log_event(job_id, "info", "UPDATE_THUMBNAIL", "Cập nhật hình thu nhỏ (thumbnail) thành công.")
                    except Exception as e:
                        await self.log_event(job_id, "warn", "THUMBNAIL_FAILED", f"Không thể cập nhật thumbnail: {str(e)[:200]}")
                else:
                    await self.log_event(job_id, "warn", "THUMBNAIL_TOO_LARGE", f"Thumbnail vượt quá giới hạn 2MB ({thumb_path.stat().st_size} bytes).")

        # 2. Update Subtitles
        if video.subtitle_path:
            sub_path = settings.base_dir / video.subtitle_path if not Path(video.subtitle_path).is_absolute() else Path(video.subtitle_path)
            if sub_path.exists() and sub_path.is_file():
                try:
                    await self.client.update_video(
                        channel_id=channel.youtube_channel_id,
                        video_id=video_id,
                        subtitle_path=str(sub_path),
                        subtitle_language=video.subtitle_language or video.language or "vi"
                    )
                    await self.log_event(job_id, "info", "UPDATE_SUBTITLES", "Cập nhật phụ đề thành công.")
                except Exception as e:
                    await self.log_event(job_id, "warn", "SUBTITLE_FAILED", f"Không thể cập nhật phụ đề: {str(e)[:200]}")

        # 3. Handle Privacy Transition
        async with async_session_maker() as db:
            j_rec = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
            publish_at_utc = j_rec.publish_at_utc if j_rec else None

        target_state = "UPLOADED_PRIVATE"
        youtube_status = "private"

        if publish_at_utc:
            target_state = "SCHEDULED"
            youtube_status = "private"
        elif video.privacy in ["public", "unlisted"]:
            try:
                await self.client.update_video(
                    channel_id=channel.youtube_channel_id,
                    video_id=video_id,
                    privacy_status=video.privacy
                )
                target_state = "PUBLISHED" if video.privacy == "public" else "UNLISTED"
                youtube_status = video.privacy
                await self.log_event(job_id, "info", "PRIVACY_UPDATED", f"Đã chuyển trạng thái video thành '{video.privacy}'.")
            except Exception as e:
                await self.log_event(job_id, "warn", "PRIVACY_UPDATE_FAILED", f"Không thể đổi trạng thái sang {video.privacy}: {str(e)[:200]}")

        # Update Video record state
        async with async_session_maker() as db:
            await db.execute(
                update(Video)
                .where(Video.id == video.id)
                .values(
                    youtube_video_id=video_id,
                    youtube_upload_status=youtube_status,
                    state=target_state,
                    updated_at=now_utc()
                )
            )
            await db.commit()

        await self._complete_job(job_id, video.id, video_id)

    async def _complete_job(self, job_id: int, video_id: int, youtube_video_id: str):
        """Marks job as COMPLETED and releases lease."""
        async with async_session_maker() as db:
            await db.execute(
                update(Job)
                .where(Job.id == job_id)
                .values(
                    status="COMPLETED",
                    lease_owner=None,
                    lease_until=None,
                    last_error_code=None,
                    last_error_detail=None,
                    updated_at=now_utc()
                )
            )
            await db.commit()

        await self.log_event(
            job_id, "info", "JOB_COMPLETED",
            f"Hoàn thành toàn bộ quy trình xuất bản! YouTube ID: {youtube_video_id}"
        )
        await broadcaster.broadcast("JOB_STATUS_CHANGE", {
            "job_id": job_id,
            "status": "COMPLETED",
            "video_id": video_id,
            "youtube_video_id": youtube_video_id
        })

    async def _set_job_reconcile(self, job_id: int, detail: str):
        """Transitions job to NEEDS_RECONCILIATION and releases lease."""
        async with async_session_maker() as db:
            await db.execute(
                update(Job)
                .where(Job.id == job_id)
                .values(
                    status="NEEDS_RECONCILIATION",
                    lease_owner=None,
                    lease_until=None,
                    last_error_code="RECONCILIATION_REQUIRED",
                    last_error_detail=detail[:2000],
                    updated_at=now_utc()
                )
            )
            await db.commit()

        await self.log_event(
            job_id, "warn", "NEEDS_RECONCILIATION",
            f"Tác vụ cần đối chiếu: {detail}"
        )
        await broadcaster.broadcast("JOB_STATUS_CHANGE", {
            "job_id": job_id,
            "status": "NEEDS_RECONCILIATION"
        })

    async def _set_job_reauth(self, job_id: int, channel_id: int, reason: str):
        """Marks channel and job as REAUTH_REQUIRED, halting retries."""
        async with async_session_maker() as db:
            await db.execute(
                update(Channel)
                .where(Channel.id == channel_id)
                .values(status="REAUTH_REQUIRED", updated_at=now_utc())
            )
            await db.execute(
                update(Job)
                .where(Job.id == job_id)
                .values(
                    status="REAUTH_REQUIRED",
                    lease_owner=None,
                    lease_until=None,
                    last_error_code="REAUTH_REQUIRED",
                    last_error_detail=reason[:2000],
                    updated_at=now_utc()
                )
            )
            await db.commit()

        await self.log_event(
            job_id, "error", "REAUTH_REQUIRED",
            f"Kênh mất quyền xác thực OAuth: {reason}. Dừng retry cho đến khi xác thực lại."
        )
        await broadcaster.broadcast("JOB_STATUS_CHANGE", {
            "job_id": job_id,
            "status": "REAUTH_REQUIRED"
        })

    async def _fail_job(self, job_id: int, error_code: str, error_detail: str):
        """Marks job permanently FAILED."""
        async with async_session_maker() as db:
            await db.execute(
                update(Job)
                .where(Job.id == job_id)
                .values(
                    status="FAILED",
                    lease_owner=None,
                    lease_until=None,
                    last_error_code=error_code,
                    last_error_detail=error_detail[:2000],
                    updated_at=now_utc()
                )
            )
            await db.commit()

        await self.log_event(
            job_id, "error", "JOB_FAILED",
            f"Tác vụ thất bại vĩnh viễn [{error_code}]: {error_detail}"
        )
        await broadcaster.broadcast("JOB_STATUS_CHANGE", {
            "job_id": job_id,
            "status": "FAILED",
            "error_code": error_code
        })

    async def _schedule_retry(self, job_id: int, reason: str):
        """Calculates exponential backoff with jitter and sets RETRY_WAIT."""
        async with async_session_maker() as db:
            job = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
            if not job:
                return

            if job.attempts >= job.max_attempts:
                await self._fail_job(
                    job_id, "MAX_ATTEMPTS_EXCEEDED",
                    f"Đã thử lại {job.attempts}/{job.max_attempts} lần nhưng không thành công. Lý do: {reason}"
                )
                return

            # Exponential backoff: base 30s * 2^(attempts-1) + jitter, capped at 3600s
            backoff_base = 30.0 * (2 ** max(0, job.attempts - 1))
            jitter = random.uniform(1.0, 5.0)
            delay_sec = min(backoff_base + jitter, 3600.0)
            next_run = now_utc() + timedelta(seconds=delay_sec)

            job.status = "RETRY_WAIT"
            job.lease_owner = None
            job.lease_until = None
            job.next_run_at_utc = next_run
            job.last_error_code = "TEMPORARY_ERROR"
            job.last_error_detail = reason[:2000]
            job.updated_at = now_utc()

            event = JobEvent(
                job_id=job.id,
                level="warn",
                event_type="RETRY_SCHEDULED",
                message_redacted=f"Lỗi tạm thời. Xếp lịch thử lại lần #{job.attempts + 1} sau {int(delay_sec)}s: {reason[:300]}"
            )
            db.add(event)
            await db.commit()

        await broadcaster.broadcast("JOB_STATUS_CHANGE", {
            "job_id": job_id,
            "status": "RETRY_WAIT",
            "next_run_at": next_run.isoformat()
        })

    async def handle_job_error(self, job_id: int, channel_id: int, exc: Exception):
        """Classifies error into Quota, Auth, Permanent, or Temporary retryable error."""
        err_msg = str(exc)
        err_lower = err_msg.lower()

        # 1. Quota Error -> Do not retry immediately
        if any(k in err_lower for k in QUOTA_ERROR_KEYWORDS):
            await self._fail_job(
                job_id, "QUOTA_EXCEEDED",
                f"Đã chạm hạn mức YouTube Data API (Quota Exceeded). Dừng tác vụ để tránh lỗi hệ thống: {err_msg[:400]}"
            )
            return

        # 2. Auth / Token Revoked -> REAUTH_REQUIRED
        if any(k in err_lower for k in AUTH_ERROR_KEYWORDS):
            await self._set_job_reauth(
                job_id, channel_id,
                f"Lỗi xác thực OAuth từ YouTube API: {err_msg[:400]}"
            )
            return

        # 3. Potential interruption during upload -> NEEDS_RECONCILIATION
        if "network" in err_lower or "connection" in err_lower or "timeout" in err_lower:
            # We don't know if YouTube created the video snippet or not
            await self.log_event(
                job_id, "warn", "NETWORK_UNCERTAINTY",
                f"Sự cố mạng hoặc timeout trong quá trình gửi request: {err_msg[:200]}. Chuyển sang đối chiếu."
            )
            await self._set_job_reconcile(job_id, f"Mất kết nối mạng hoặc timeout: {err_msg[:300]}")
            return

        # 4. General temporary error -> Exponential backoff retry
        await self._schedule_retry(job_id, err_msg)

worker = QueueWorker()

if __name__ == "__main__":
    async def main():
        logging.basicConfig(level=logging.INFO)
        w = QueueWorker()
        await w.start()
        try:
            while True:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            await w.stop()

    asyncio.run(main())
