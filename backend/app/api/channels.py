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
import json
import secrets
from datetime import datetime, timezone, timedelta
from typing import Optional
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse, quote
import logging

logger = logging.getLogger("api.channels")
router = APIRouter(prefix="/channels", tags=["channels"])

def _replace_url_query_param(url: str, key: str, value: str) -> str:
    parsed = urlparse(url)
    query = parse_qs(parsed.query, keep_blank_values=True)
    query[key] = [value]
    new_query = urlencode(query, doseq=True)
    return urlunparse(parsed._replace(query=new_query))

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

        # Replace upstream hardcoded "state-token" with per-request cryptographic nonce
        secured_auth_url = _replace_url_query_param(auth_url, "state", nonce)
        return {"auth_url": secured_auth_url}
    except Exception as e:
        logger.error(f"Error starting OAuth: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Lỗi khởi tạo OAuth: {str(e)}")

@router.get("/oauth/callback")
async def oauth_callback(
    code: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    frontend_channels_url = f"{settings.FRONTEND_URL.rstrip('/')}/channels"

    if error:
        return RedirectResponse(url=f"{frontend_channels_url}?status=error&msg={quote(error)}")

    if not code or not state:
        return RedirectResponse(url=f"{frontend_channels_url}?status=error&msg=missing_code_or_state")

    # Verify exact matching one-time nonce to enforce CSRF & replay protection
    now = datetime.now(timezone.utc)
    res = await db.execute(
        select(OAuthState).where(
            OAuthState.nonce == state,
            OAuthState.used == False,
            OAuthState.expires_at > now
        )
    )
    matched_state = res.scalars().first()
    if not matched_state:
        return RedirectResponse(url=f"{frontend_channels_url}?status=error&msg=invalid_or_expired_state")

    matched_state.used = True
    await db.commit()

    redirect_uri = f"http://{settings.HOST}:{settings.PORT}/api/channels/oauth/callback"
    try:
        # Call accesstoken tool
        token_res = await mcp_client.call_tool("accesstoken", {
            "code": code,
            "redirect_uri": redirect_uri
        })

        parsed_data, raw_text, is_error = mcp_client.parse_tool_result(token_res)
        if is_error:
            raise RuntimeError(raw_text or "Lỗi trao đổi OAuth token")

        channel_data = parsed_data if isinstance(parsed_data, dict) else {}
        if not channel_data and raw_text:
            try:
                channel_data = json.loads(raw_text)
            except Exception:
                channel_data = {}

        # Upstream Go core.Channel JSON fields: id, name, customer_url
        channel_id = channel_data.get("id") or channel_data.get("channel_id")
        if not channel_id:
            raise RuntimeError("Không lấy được YouTube channel ID từ phản hồi OAuth")

        title = (
            channel_data.get("name")
            or channel_data.get("title")
            or channel_data.get("display_name")
            or f"Kênh {channel_id}"
        )
        custom_url = channel_data.get("customer_url") or channel_data.get("custom_url")

        # Upsert Channel record
        res_ch = await db.execute(select(Channel).where(Channel.youtube_channel_id == channel_id))
        existing_ch = res_ch.scalars().first()
        if existing_ch:
            existing_ch.status = "CONNECTED"
            existing_ch.display_name = title
            existing_ch.custom_url = custom_url
            existing_ch.last_verified_at = now
        else:
            new_ch = Channel(
                youtube_channel_id=channel_id,
                display_name=title,
                custom_url=custom_url,
                credential_ref=str(settings.mcp_workspace_path),
                status="CONNECTED",
                last_verified_at=now
            )
            db.add(new_ch)
        await db.commit()

        return RedirectResponse(url=f"{frontend_channels_url}?status=success")
    except Exception as e:
        logger.error(f"Error handling oauth callback: {e}")
        return RedirectResponse(url=f"{frontend_channels_url}?status=error&msg={quote(str(e)[:200])}")

@router.delete("/{channel_id}")
async def disconnect_channel(channel_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Channel).where(Channel.id == channel_id))
    channel = res.scalars().first()
    if not channel:
        raise HTTPException(status_code=404, detail="Không tìm thấy kênh")

    # Ngắt kết nối phải xoá credential trên máy, không chỉ đổi trạng thái DB.
    token_deleted = await mcp_client.delete_channel_token(channel.youtube_channel_id)

    channel.status = "DISCONNECTED"
    channel.credential_ref = ""
    await db.commit()
    logger.info(f"Ngắt kết nối kênh #{channel_id} ({channel.display_name}), xoá token: {token_deleted}")
    return {
        "message": "Đã ngắt kết nối kênh và xoá token OAuth lưu trên máy",
        "id": channel_id,
        "token_deleted": token_deleted,
    }
