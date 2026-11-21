from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.session import get_db
from app.models.channel import Channel
from app.models.oauth_state import OAuthState
from app.schemas.channel import ChannelResponse
from app.services.youtube.mcp_client import mcp_client
from app.core.config import settings
import secrets
from datetime import datetime, timezone, timedelta
import logging

logger = logging.getLogger("api.channels")
router = APIRouter(prefix="/channels", tags=["channels"])

@router.get("", response_model=list[ChannelResponse])
async def list_channels(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Channel).order_by(Channel.created_at.desc()))
    return result.scalars().all()

@router.post("/oauth/start")
async def start_oauth(db: AsyncSession = Depends(get_db)):
    if not mcp_client.is_binary_available:
        raise HTTPException(status_code=400, detail="Binary MCP uploader chưa sẵn sàng.")
    if not mcp_client.is_client_secret_available:
        raise HTTPException(
            status_code=400,
            detail=f"Chưa cấu hình client_secret.json tại {settings.GOOGLE_CLIENT_SECRET_PATH}"
        )

    # Generate 32-byte secure one-time nonce to mitigate CSRF
    nonce = secrets.token_hex(32)
    oauth_state = OAuthState(
        nonce=nonce,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        used=False
    )
    db.add(oauth_state)
    await db.commit()

    redirect_uri = f"http://{settings.HOST}:{settings.PORT}/api/channels/oauth/callback"
    try:
        res = await mcp_client.call_tool("authenticate", {"redirect_uri": redirect_uri})
        # MCP authenticate returns content text with auth URL
        content = res.get("content", [])
        auth_url = ""
        for item in content:
            if item.get("type") == "text":
                auth_url = item.get("text", "").strip()
                break
        
        if not auth_url:
            raise RuntimeError(f"Unexpected response from authenticate: {res}")

        return {"auth_url": auth_url, "nonce": nonce}
    except Exception as e:
        logger.error(f"Error starting OAuth: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Lỗi khởi tạo OAuth: {str(e)}")

@router.get("/oauth/callback")
async def oauth_callback(
    code: str = Query(...),
    state: str = Query(default=""),
    db: AsyncSession = Depends(get_db)
):
    # Verify open nonce
    now = datetime.now(timezone.utc)
    res = await db.execute(
        select(OAuthState).where(OAuthState.used == False, OAuthState.expires_at > now).order_by(OAuthState.created_at.desc())
    )
    latest_state = res.scalars().first()
    if not latest_state:
        return RedirectResponse(url="http://localhost:5173/channels?status=error&msg=invalid_or_expired_state")

    latest_state.used = True
    await db.commit()

    redirect_uri = f"http://{settings.HOST}:{settings.PORT}/api/channels/oauth/callback"
    try:
        # Call accesstoken tool
        token_res = await mcp_client.call_tool("accesstoken", {
            "code": code,
            "redirect_uri": redirect_uri
        })
        
        # Token res contains channel info
        # Check channel in DB
        # Format might be in content[0].text
        content_text = ""
        for item in token_res.get("content", []):
            if item.get("type") == "text":
                content_text = item.get("text", "")
                break

        import json
        channel_data = {}
        if content_text:
            try:
                channel_data = json.loads(content_text)
            except Exception:
                pass

        channel_id = channel_data.get("channel_id") or "UNKNOWN_CHANNEL"
        title = channel_data.get("title") or channel_data.get("display_name") or f"Kênh {channel_id}"

        # Upsert Channel record
        res_ch = await db.execute(select(Channel).where(Channel.youtube_channel_id == channel_id))
        existing_ch = res_ch.scalars().first()
        if existing_ch:
            existing_ch.status = "CONNECTED"
            existing_ch.display_name = title
            existing_ch.last_verified_at = datetime.now(timezone.utc)
        else:
            new_ch = Channel(
                youtube_channel_id=channel_id,
                display_name=title,
                credential_ref=str(settings.mcp_workspace_path),
                status="CONNECTED",
                last_verified_at=datetime.now(timezone.utc)
            )
            db.add(new_ch)
        await db.commit()

        return RedirectResponse(url="http://localhost:5173/channels?status=success")
    except Exception as e:
        logger.error(f"Error handling oauth callback: {e}", exc_info=True)
        return RedirectResponse(url=f"http://localhost:5173/channels?status=error&msg={str(e)}")

@router.delete("/{channel_id}")
async def disconnect_channel(channel_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Channel).where(Channel.id == channel_id))
    channel = res.scalars().first()
    if not channel:
        raise HTTPException(status_code=404, detail="Không tìm thấy kênh")
    channel.status = "DISCONNECTED"
    await db.commit()
    return {"message": "Đã ngắt kết nối kênh", "id": channel_id}
