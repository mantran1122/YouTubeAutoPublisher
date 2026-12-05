import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime, timezone, timedelta
from pathlib import Path
from sqlalchemy import select, delete

from app.db.session import async_session_maker, init_db
from app.models.channel import Channel
from app.models.video import Video
from app.models.job import Job
from app.models.job_event import JobEvent
from app.workers.queue_worker import QueueWorker
from app.core.timezone import now_utc, to_utc
from app.core.config import settings

@pytest.fixture(autouse=True)
async def prepare_db():
    await init_db()
    async with async_session_maker() as db:
        await db.execute(delete(JobEvent))
        await db.execute(delete(Job))
        await db.execute(delete(Video))
        await db.execute(delete(Channel))
        await db.commit()
    yield

@pytest.fixture
async def sample_channel():
    async with async_session_maker() as db:
        ch = Channel(
            youtube_channel_id=f"UC_TEST_{now_utc().timestamp()}",
            display_name="Kênh Khoa Học & Đời Sống",
            credential_ref=str(settings.mcp_workspace_path),
            status="CONNECTED"
        )
        db.add(ch)
        await db.commit()
        await db.refresh(ch)
        return ch

@pytest.fixture
async def sample_video(sample_channel):
    # Create dummy staging file
    settings.staging_path.mkdir(parents=True, exist_ok=True)
    dummy_file = settings.staging_path / "test_video.mp4"
    dummy_file.write_text("dummy video content")

    async with async_session_maker() as db:
        vid = Video(
            source_type="LOCAL",
            source_uri="staging/test_video.mp4",
            fingerprint=f"test_fingerprint_{now_utc().timestamp()}",
            file_size=1024,
            title="Video Khám Phá Vũ Trụ",
            description="Mô tả video chi tiết",
            tags_json='["khoa hoc", "vu tru"]',
            target_channel_id=sample_channel.id,
            state="READY"
        )
        db.add(vid)
        await db.commit()
        await db.refresh(vid)
        return vid

@pytest.mark.asyncio
async def test_lease_acquisition_and_execution(sample_video, sample_channel):
    current = now_utc()
    async with async_session_maker() as db:
        job = Job(
            video_id=sample_video.id,
            channel_id=sample_channel.id,
            kind="UPLOAD",
            status="PENDING",
            priority=1,
            scheduled_upload_at_utc=current - timedelta(minutes=1),
            idempotency_key=f"idemp_test_1_{now_utc().timestamp()}"
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)
        job_id = job.id

    mock_client = MagicMock()
    mock_client.upload_video = AsyncMock(return_value={"id": "yt_direct_123", "title": "Video Khám Phá Vũ Trụ"})
    mock_client.update_video = AsyncMock(return_value={"status": "ok"})

    worker = QueueWorker(worker_id="test-worker-1", lease_duration_sec=30, client=mock_client)

    # 1. Fetch & lease
    leased_id = await worker.fetch_and_lease_job()
    assert leased_id == job_id

    async with async_session_maker() as db:
        j = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
        assert j.status == "RUNNING"
        assert j.lease_owner == "test-worker-1"
        assert j.lease_until is not None
        assert j.attempts == 1

    # 2. Process job
    await worker.process_job(job_id)

    async with async_session_maker() as db:
        j = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
        v = (await db.execute(select(Video).where(Video.id == sample_video.id))).scalars().first()
        assert j.status == "COMPLETED"
        assert j.lease_owner is None
        assert v.youtube_video_id == "yt_direct_123"

@pytest.mark.asyncio
async def test_reclaim_orphans_to_reconciliation(sample_video, sample_channel):
    expired_time = now_utc() - timedelta(minutes=5)
    async with async_session_maker() as db:
        job = Job(
            video_id=sample_video.id,
            channel_id=sample_channel.id,
            kind="UPLOAD",
            status="RUNNING",
            priority=1,
            scheduled_upload_at_utc=expired_time - timedelta(minutes=10),
            lease_owner="crashed-worker-old",
            lease_until=expired_time,
            idempotency_key=f"idemp_test_orphan_{now_utc().timestamp()}"
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)
        job_id = job.id

    worker = QueueWorker(worker_id="reclaim-worker")
    reclaimed = await worker.reclaim_orphans()
    assert reclaimed >= 1

    async with async_session_maker() as db:
        j = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
        assert j.status == "NEEDS_RECONCILIATION"
        assert j.lease_owner is None
        assert j.lease_until is None

@pytest.mark.asyncio
async def test_early_return_and_polling(sample_video, sample_channel):
    current = now_utc()
    async with async_session_maker() as db:
        job = Job(
            video_id=sample_video.id,
            channel_id=sample_channel.id,
            kind="UPLOAD",
            status="PENDING",
            priority=1,
            scheduled_upload_at_utc=current - timedelta(minutes=1),
            idempotency_key=f"idemp_early_return_test_{now_utc().timestamp()}"
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)
        job_id = job.id

    mock_client = MagicMock()
    mock_client.upload_video = AsyncMock(return_value={"status": "running", "job_key": "mcp_poll_key_123"})
    mock_client.check_job_status = AsyncMock(side_effect=[
        (None, "job is still running", True),
        ({"id": "yt_poll_success_999"}, "success", False)
    ])
    mock_client.update_video = AsyncMock(return_value={"status": "ok"})

    worker = QueueWorker(worker_id="poll-worker", client=mock_client, poll_interval_sec=0.01)
    
    video_path = settings.staging_path / "test_video.mp4"
    await worker.execute_upload(job_id, sample_video, sample_channel, video_path)

    async with async_session_maker() as db:
        j = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
        v = (await db.execute(select(Video).where(Video.id == sample_video.id))).scalars().first()
        assert j.status == "COMPLETED"
        assert v.youtube_video_id == "yt_poll_success_999"

@pytest.mark.asyncio
async def test_reconciliation_found_on_youtube(sample_video, sample_channel):
    current = now_utc()
    async with async_session_maker() as db:
        job = Job(
            video_id=sample_video.id,
            channel_id=sample_channel.id,
            kind="UPLOAD",
            status="NEEDS_RECONCILIATION",
            priority=1,
            scheduled_upload_at_utc=current - timedelta(minutes=1),
            idempotency_key=f"idemp_recon_found_test_{now_utc().timestamp()}"
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)
        job_id = job.id

    mock_client = MagicMock()
    mock_client.list_videos = AsyncMock(return_value=[
        {"id": "yt_recon_matched_777", "title": "Video Khám Phá Vũ Trụ"}
    ])
    mock_client.update_video = AsyncMock(return_value={"status": "ok"})

    worker = QueueWorker(worker_id="recon-worker", client=mock_client)
    await worker.reconcile_job(job_id, sample_video, sample_channel)

    async with async_session_maker() as db:
        j = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
        v = (await db.execute(select(Video).where(Video.id == sample_video.id))).scalars().first()
        assert j.status == "COMPLETED"
        assert v.youtube_video_id == "yt_recon_matched_777"

@pytest.mark.asyncio
async def test_reconciliation_not_found_schedules_retry(sample_video, sample_channel):
    current = now_utc()
    async with async_session_maker() as db:
        job = Job(
            video_id=sample_video.id,
            channel_id=sample_channel.id,
            kind="UPLOAD",
            status="NEEDS_RECONCILIATION",
            priority=1,
            attempts=1,
            scheduled_upload_at_utc=current - timedelta(minutes=1),
            idempotency_key=f"idemp_recon_not_found_test_{now_utc().timestamp()}"
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)
        job_id = job.id

    mock_client = MagicMock()
    mock_client.list_videos = AsyncMock(return_value=[])

    worker = QueueWorker(worker_id="recon-worker", client=mock_client)
    await worker.reconcile_job(job_id, sample_video, sample_channel)

    async with async_session_maker() as db:
        j = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
        assert j.status == "RETRY_WAIT"
        assert j.next_run_at_utc is not None
        assert j.next_run_at_utc.replace(tzinfo=timezone.utc) > current

@pytest.mark.asyncio
async def test_quota_error_stops_retry(sample_video, sample_channel):
    current = now_utc()
    async with async_session_maker() as db:
        job = Job(
            video_id=sample_video.id,
            channel_id=sample_channel.id,
            kind="UPLOAD",
            status="RUNNING",
            priority=1,
            attempts=1,
            scheduled_upload_at_utc=current,
            idempotency_key=f"idemp_quota_test_{now_utc().timestamp()}"
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)
        job_id = job.id

    worker = QueueWorker(worker_id="quota-worker")
    await worker.handle_job_error(job_id, sample_channel.id, RuntimeError("The request cannot be completed because you have exceeded your quota."))

    async with async_session_maker() as db:
        j = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
        assert j.status == "FAILED"
        assert j.last_error_code == "QUOTA_EXCEEDED"

@pytest.mark.asyncio
async def test_auth_error_marks_reauth_required(sample_video, sample_channel):
    current = now_utc()
    async with async_session_maker() as db:
        job = Job(
            video_id=sample_video.id,
            channel_id=sample_channel.id,
            kind="UPLOAD",
            status="RUNNING",
            priority=1,
            attempts=1,
            scheduled_upload_at_utc=current,
            idempotency_key=f"idemp_auth_test_{now_utc().timestamp()}"
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)
        job_id = job.id

    worker = QueueWorker(worker_id="auth-worker")
    await worker.handle_job_error(job_id, sample_channel.id, RuntimeError("invalid_grant: Token has been expired or revoked."))

    async with async_session_maker() as db:
        j = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
        ch = (await db.execute(select(Channel).where(Channel.id == sample_channel.id))).scalars().first()
        assert j.status == "REAUTH_REQUIRED"
        assert j.last_error_code == "REAUTH_REQUIRED"
        assert ch.status == "REAUTH_REQUIRED"

@pytest.mark.asyncio
async def test_lease_and_process_needs_reconciliation(sample_video, sample_channel):
    current = now_utc()
    async with async_session_maker() as db:
        job = Job(
            video_id=sample_video.id,
            channel_id=sample_channel.id,
            kind="UPLOAD",
            status="NEEDS_RECONCILIATION",
            priority=1,
            scheduled_upload_at_utc=current - timedelta(minutes=1),
            idempotency_key=f"idemp_lease_reconcile_{now_utc().timestamp()}"
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)
        job_id = job.id

    mock_client = MagicMock()
    mock_client.upload_video = AsyncMock()
    mock_client.list_videos = AsyncMock(return_value=[
        {"id": "yt_reconciled_after_lease_123", "title": "Video Khám Phá Vũ Trụ"}
    ])
    mock_client.update_video = AsyncMock(return_value={"status": "ok"})

    worker = QueueWorker(worker_id="reconcile-lease-worker", lease_duration_sec=30, client=mock_client)

    leased_id = await worker.fetch_and_lease_job()
    assert leased_id == job_id

    async with async_session_maker() as db:
        j = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
        assert j.status == "RECONCILING"

    await worker.process_job(job_id)

    mock_client.upload_video.assert_not_called()
    mock_client.list_videos.assert_called_once()

    async with async_session_maker() as db:
        j = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
        v = (await db.execute(select(Video).where(Video.id == sample_video.id))).scalars().first()
        assert j.status == "COMPLETED"
        assert v.youtube_video_id == "yt_reconciled_after_lease_123"

@pytest.mark.asyncio
async def test_channel_mismatch_fails_safely(sample_video, sample_channel):
    async with async_session_maker() as db:
        other_ch = Channel(
            youtube_channel_id=f"UC_OTHER_{now_utc().timestamp()}",
            display_name="Kênh Khác",
            credential_ref=str(settings.mcp_workspace_path),
            status="CONNECTED"
        )
        db.add(other_ch)
        await db.commit()
        await db.refresh(other_ch)

        job = Job(
            video_id=sample_video.id,
            channel_id=other_ch.id,
            kind="UPLOAD",
            status="PENDING",
            priority=1,
            scheduled_upload_at_utc=now_utc() - timedelta(minutes=1),
            idempotency_key=f"idemp_mismatch_{now_utc().timestamp()}"
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)
        job_id = job.id

    mock_client = MagicMock()
    mock_client.upload_video = AsyncMock()

    worker = QueueWorker(worker_id="mismatch-worker", client=mock_client)
    leased_id = await worker.fetch_and_lease_job()
    assert leased_id == job_id
    await worker.process_job(job_id)

    mock_client.upload_video.assert_not_called()
    async with async_session_maker() as db:
        j = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
        assert j.status == "FAILED"
        assert j.last_error_code == "CHANNEL_MISMATCH"

@pytest.mark.asyncio
async def test_mcp_check_job_status_registry_lost_reconciles(sample_video, sample_channel):
    from app.services.youtube.mcp_client import YouTubeMcpClient
    client = YouTubeMcpClient()
    client.call_tool = AsyncMock(side_effect=[
        {"content": [{"type": "text", "text": '{"status":"running","job_key":"job_abc"}'}], "isError": False},
        {"content": [{"type": "text", "text": "job is not present in registry"}], "isError": True},
        {"content": [{"type": "text", "text": '{"videos":[{"id":"yt_from_registry_loss","title":"Video Khám Phá Vũ Trụ"}]}'}], "isError": False},
        {"content": [{"type": "text", "text": '{"status":"ok"}'}], "isError": False},
    ])

    async with async_session_maker() as db:
        job = Job(
            video_id=sample_video.id,
            channel_id=sample_channel.id,
            kind="UPLOAD",
            status="RUNNING",
            priority=1,
            scheduled_upload_at_utc=now_utc(),
            idempotency_key=f"idemp_reg_loss_{now_utc().timestamp()}"
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)
        job_id = job.id

    worker = QueueWorker(worker_id="reg-loss-worker", client=client, poll_interval_sec=0.01)
    video_path = settings.staging_path / "test_video.mp4"
    await worker.execute_upload(job_id, sample_video, sample_channel, video_path)

    async with async_session_maker() as db:
        j = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
        v = (await db.execute(select(Video).where(Video.id == sample_video.id))).scalars().first()
        assert j.status == "COMPLETED"
        assert v.youtube_video_id == "yt_from_registry_loss"
