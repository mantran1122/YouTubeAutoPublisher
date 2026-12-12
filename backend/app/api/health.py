from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.db.session import get_db
from app.core.config import settings
from app.services.youtube.mcp_client import mcp_client
import shutil
import time

router = APIRouter(prefix="/health", tags=["health"])
START_TIME = time.time()

@router.get("")
async def health_check(db: AsyncSession = Depends(get_db)):
    db_ok = False
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    disk_usage = shutil.disk_usage(str(settings.storage_path))
    free_gb = round(disk_usage.free / (1024 ** 3), 2)

    return {
        "status": "healthy" if db_ok else "degraded",
        "service": "DangVideoTuDong",
        "version": "1.0.0",
        "uptime_seconds": int(time.time() - START_TIME),
        "database_connected": db_ok,
        "mcp_binary_installed": mcp_client.is_binary_available,
        "client_secret_configured": mcp_client.is_client_secret_available,
        "ffmpeg_available": shutil.which("ffmpeg") is not None,
        "ffprobe_available": shutil.which("ffprobe") is not None,
        "asr_configured": bool(settings.ASR_API_KEY and settings.ASR_PROVIDER != "none"),
        "llm_configured": bool(settings.LLM_API_KEY and settings.LLM_PROVIDER != "none"),
        "timezone": settings.TIMEZONE,
        "storage": {
            "free_disk_gb": free_gb,
            "staging_dir_exists": settings.staging_path.exists(),
            "thumbnails_dir_exists": settings.thumbnails_path.exists()
        }
    }
