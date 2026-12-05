import pytest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from urllib.parse import urlparse, parse_qs
from httpx import AsyncClient, ASGITransport
from sqlalchemy import delete, select

from app.main import app
from app.db.session import init_db, async_session_maker
from app.models.channel import Channel
from app.models.video import Video
from app.models.job import Job
from app.models.job_event import JobEvent
from app.models.oauth_state import OAuthState
from app.core.config import settings
from app.core.timezone import now_utc


@pytest.fixture(autouse=True)
async def clean_db():
    await init_db()
    async with async_session_maker() as db:
        await db.execute(delete(JobEvent))
        await db.execute(delete(Job))
        await db.execute(delete(Video))
        await db.execute(delete(Channel))
        await db.execute(delete(OAuthState))
        await db.commit()
    yield


@pytest.mark.asyncio
async def test_import_local_path_traversal_and_validation():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # 1. Invalid extension rejected
        res_bad_ext = await ac.post(
            "/api/videos/import-local",
            files={"file": ("payload.exe", b"not a video", "application/octet-stream")}
        )
        assert res_bad_ext.status_code == 400

        # 2. Empty file rejected
        res_empty = await ac.post(
            "/api/videos/import-local",
            files={"file": ("empty.mp4", b"", "video/mp4")}
        )
        assert res_empty.status_code == 400

        # 3. Path traversal filename sanitized cleanly inside staging
        res_ok = await ac.post(
            "/api/videos/import-local",
            files={"file": ("../../outside/evil name.mp4", b"fake-mp4-bytes-12345", "video/mp4")}
        )
        assert res_ok.status_code == 200
        data = res_ok.json()
        assert data["source_uri"].startswith("staging/")
        assert ".." not in data["source_uri"]
        saved_path = (settings.storage_path / data["source_uri"]).resolve()
        assert saved_path.is_relative_to(settings.staging_path.resolve())
        assert saved_path.exists()
        saved_path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_oauth_state_csrf_and_channel_parsing():
    transport = ASGITransport(app=app)
    with patch("app.api.channels.mcp_client") as mock_mcp:
        mock_mcp.is_binary_available = True
        mock_mcp.is_client_secret_available = True
        mock_mcp.call_tool = AsyncMock(side_effect=[
            {
                "content": [{
                    "type": "text",
                    "text": "https://accounts.google.com/o/oauth2/auth?client_id=abc&state=state-token&response_type=code"
                }],
                "isError": False
            },
            {
                "content": [{
                    "type": "text",
                    "text": '{"id":"UC_REAL_999","name":"Kênh Công Nghệ Việt","customer_url":"@congngheviet","token":{"access_token":"***","refresh_token":"***"}}'
                }],
                "isError": False
            }
        ])
        from app.services.youtube.mcp_client import YouTubeMcpClient
        mock_mcp.parse_tool_result = YouTubeMcpClient.parse_tool_result

        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # 1. Start OAuth
            start_res = await ac.post("/api/channels/oauth/start")
            assert start_res.status_code == 200
            start_data = start_res.json()
            assert "nonce" not in start_data
            auth_url = start_data["auth_url"]
            qs = parse_qs(urlparse(auth_url).query)
            state_nonce = qs["state"][0]
            assert state_nonce != "state-token"
            assert len(state_nonce) == 64

            # 2. Wrong state rejected without calling accesstoken
            bad_cb = await ac.get("/api/channels/oauth/callback?code=auth_code_1&state=state-token", follow_redirects=False)
            assert bad_cb.status_code in (302, 307)
            assert "invalid_or_expired_state" in bad_cb.headers["location"]
            assert mock_mcp.call_tool.call_count == 1

            # 3. Valid state succeeds and parses id/name/customer_url
            good_cb = await ac.get(f"/api/channels/oauth/callback?code=auth_code_1&state={state_nonce}", follow_redirects=False)
            assert good_cb.status_code in (302, 307)
            assert "status=success" in good_cb.headers["location"]

            # 4. Replay with same state rejected
            replay_cb = await ac.get(f"/api/channels/oauth/callback?code=auth_code_2&state={state_nonce}", follow_redirects=False)
            assert replay_cb.status_code in (302, 307)
            assert "invalid_or_expired_state" in replay_cb.headers["location"]

    async with async_session_maker() as db:
        ch = (await db.execute(select(Channel).where(Channel.youtube_channel_id == "UC_REAL_999"))).scalars().first()
        assert ch is not None
        assert ch.display_name == "Kênh Công Nghệ Việt"
        assert ch.custom_url == "@congngheviet"
        assert ch.status == "CONNECTED"


@pytest.mark.asyncio
async def test_stats_reflects_real_completed_uploads():
    async with async_session_maker() as db:
        ch = Channel(
            youtube_channel_id="UC_STATS_1",
            display_name="Kênh Thống Kê",
            credential_ref=str(settings.mcp_workspace_path),
            status="CONNECTED"
        )
        db.add(ch)
        await db.flush()

        vid = Video(
            source_type="LOCAL",
            source_uri="staging/stats_test.mp4",
            fingerprint="fp_stats_1",
            file_size=500,
            title="Video Thống Kê",
            target_channel_id=ch.id,
            youtube_video_id="yt_stats_1",
            state="PUBLISHED"
        )
        db.add(vid)
        await db.flush()

        job = Job(
            video_id=vid.id,
            channel_id=ch.id,
            kind="UPLOAD",
            status="COMPLETED",
            scheduled_upload_at_utc=now_utc(),
            idempotency_key="idemp_stats_1"
        )
        db.add(job)
        await db.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.get("/api/stats")
        assert res.status_code == 200
        data = res.json()
        assert data["kpi"]["published_videos"] == 1
        assert len(data["upload_trend"]) == 7
        assert data["upload_trend"][-1]["uploads"] >= 1
