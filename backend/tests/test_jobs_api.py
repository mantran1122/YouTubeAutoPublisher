import pytest
from httpx import AsyncClient, ASGITransport
from datetime import datetime, timezone, timedelta
from sqlalchemy import delete
from app.main import app
from app.db.session import init_db, async_session_maker
from app.models.channel import Channel
from app.models.video import Video
from app.models.job import Job
from app.models.job_event import JobEvent
from app.core.timezone import now_utc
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
async def sample_data():
    async with async_session_maker() as db:
        ch = Channel(
            youtube_channel_id=f"UC_API_TEST_{now_utc().timestamp()}",
            display_name="Kênh Lập Trình & Công Nghệ",
            credential_ref=str(settings.mcp_workspace_path),
            status="CONNECTED"
        )
        db.add(ch)
        await db.commit()
        await db.refresh(ch)

        vid = Video(
            source_type="LOCAL",
            source_uri="staging/api_test.mp4",
            fingerprint=f"api_fingerprint_{now_utc().timestamp()}",
            file_size=2048,
            title="Video Hướng Dẫn Tự Động Hóa",
            description="Mô tả API test",
            target_channel_id=ch.id,
            state="READY"
        )
        db.add(vid)
        await db.commit()
        await db.refresh(vid)

        job = Job(
            video_id=vid.id,
            channel_id=ch.id,
            kind="UPLOAD",
            status="PENDING",
            priority=5,
            scheduled_upload_at_utc=now_utc() + timedelta(hours=2),
            idempotency_key=f"idemp_api_test_{now_utc().timestamp()}"
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)

        return {"channel": ch, "video": vid, "job": job}

@pytest.mark.asyncio
async def test_jobs_api_crud_and_actions(sample_data):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # 1. List jobs
        res = await ac.get("/api/jobs")
        assert res.status_code == 200
        jobs = res.json()
        assert len(jobs) >= 1
        found_job = next(j for j in jobs if j["id"] == sample_data["job"].id)
        assert found_job["video_title"] == "Video Hướng Dẫn Tự Động Hóa"
        assert found_job["channel_name"] == "Kênh Lập Trình & Công Nghệ"

        # 2. Get single job
        res = await ac.get(f"/api/jobs/{sample_data['job'].id}")
        assert res.status_code == 200
        assert res.json()["id"] == sample_data["job"].id

        # 3. Action: Run Now
        res = await ac.post(f"/api/jobs/{sample_data['job'].id}/run-now")
        assert res.status_code == 200
        assert "thực thi ngay" in res.json()["message"]

        # Check job status is now PENDING and scheduled_upload_at_utc is now
        res = await ac.get(f"/api/jobs/{sample_data['job'].id}")
        assert res.json()["status"] == "PENDING"

        # 4. Action: Reconcile
        res = await ac.post(f"/api/jobs/{sample_data['job'].id}/reconcile")
        assert res.status_code == 200
        assert "NEEDS_RECONCILIATION" in res.json()["message"]

        res = await ac.get(f"/api/jobs/{sample_data['job'].id}")
        assert res.json()["status"] == "NEEDS_RECONCILIATION"

        # 5. Action: Retry
        res = await ac.post(f"/api/jobs/{sample_data['job'].id}/retry")
        assert res.status_code == 200

        res = await ac.get(f"/api/jobs/{sample_data['job'].id}")
        assert res.json()["status"] == "PENDING"

        # 6. Action: Cancel
        res = await ac.post(f"/api/jobs/{sample_data['job'].id}/cancel")
        assert res.status_code == 200

        res = await ac.get(f"/api/jobs/{sample_data['job'].id}")
        assert res.json()["status"] == "CANCELLED"

        # 7. Get Events
        res = await ac.get(f"/api/jobs/{sample_data['job'].id}/events")
        assert res.status_code == 200
        events = res.json()
        assert len(events) >= 3

@pytest.mark.asyncio
async def test_upload_now_endpoint(sample_data):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        vid_id = sample_data["video"].id
        ch_id = sample_data["channel"].id
        res = await ac.post(
            f"/api/videos/{vid_id}/upload-now",
            json={"channel_id": ch_id, "priority": 1}
        )
        assert res.status_code == 200
        data = res.json()
        assert "job_id" in data
