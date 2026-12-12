"""Kiểm tra cam kết của Privacy Policy: ngắt kết nối phải xoá token lưu trên máy."""

import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy import delete, select

from app.main import app
from app.db.session import init_db, async_session_maker
from app.models.channel import Channel
from app.core.config import settings


@pytest.fixture(autouse=True)
async def clean_channels():
    await init_db()
    async with async_session_maker() as db:
        await db.execute(delete(Channel))
        await db.commit()
    yield


@pytest.mark.asyncio
async def test_disconnect_deletes_local_token():
    channel_yt_id = "UC_TEST_DISCONNECT"
    token_file = settings.mcp_workspace_path / f"token_{channel_yt_id}.json"
    settings.mcp_workspace_path.mkdir(parents=True, exist_ok=True)
    token_file.write_text('{"refresh_token": "dummy-token"}', encoding="utf-8")

    async with async_session_maker() as db:
        channel = Channel(
            youtube_channel_id=channel_yt_id,
            display_name="Kênh Test",
            credential_ref=str(settings.mcp_workspace_path),
            status="CONNECTED",
        )
        db.add(channel)
        await db.commit()
        await db.refresh(channel)
        channel_id = channel.id

    assert token_file.exists()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.delete(f"/api/channels/{channel_id}")

    assert res.status_code == 200
    assert res.json()["token_deleted"] is True
    assert not token_file.exists(), "Token phải bị xoá khỏi đĩa khi ngắt kết nối"

    async with async_session_maker() as db:
        refreshed = (
            await db.execute(select(Channel).where(Channel.id == channel_id))
        ).scalars().first()
        assert refreshed.status == "DISCONNECTED"
        assert refreshed.credential_ref == ""
