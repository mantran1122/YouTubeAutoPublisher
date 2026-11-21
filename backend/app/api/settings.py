from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.session import get_db
from app.models.setting import Setting
from app.core.config import settings
from pydantic import BaseModel
from typing import Dict, Any

router = APIRouter(prefix="/settings", tags=["settings"])

class SettingsPayload(BaseModel):
    timezone: str = "Asia/Ho_Chi_Minh"
    log_level: str = "INFO"
    google_client_secret_path: str = "secrets/client_secret.json"

@router.get("")
async def get_system_settings(db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Setting))
    db_settings = {s.key: s.value_plain for s in res.scalars().all()}
    
    return {
        "timezone": db_settings.get("timezone", settings.TIMEZONE),
        "log_level": db_settings.get("log_level", settings.LOG_LEVEL),
        "google_client_secret_path": db_settings.get("google_client_secret_path", settings.GOOGLE_CLIENT_SECRET_PATH),
        "mcp_binary_path": settings.MCP_BINARY_PATH,
        "staging_path": str(settings.staging_path),
        "client_secret_exists": (settings.base_dir / settings.GOOGLE_CLIENT_SECRET_PATH).exists()
    }

@router.patch("")
async def update_system_settings(payload: SettingsPayload, db: AsyncSession = Depends(get_db)):
    keys = {
        "timezone": payload.timezone,
        "log_level": payload.log_level,
        "google_client_secret_path": payload.google_client_secret_path
    }
    for k, v in keys.items():
        res = await db.execute(select(Setting).where(Setting.key == k))
        item = res.scalars().first()
        if item:
            item.value_plain = v
        else:
            db.add(Setting(key=k, value_plain=v, is_secret=False))
            
    await db.commit()
    return {"message": "Cấu hình đã được lưu thành công"}
