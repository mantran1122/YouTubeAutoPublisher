from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.db.session import get_db
from app.models.video import Video
from app.models.job import Job
from app.models.channel import Channel
from app.schemas.stats import StatsResponse, KPICounters, ChartPoint
from app.services.youtube.mcp_client import mcp_client
from datetime import datetime, timezone, timedelta
import os

router = APIRouter(prefix="/stats", tags=["stats"])

@router.get("", response_model=StatsResponse)
async def get_dashboard_stats(db: AsyncSession = Depends(get_db)):
    # Calculate KPIs
    total_videos = (await db.execute(select(func.count(Video.id)))).scalar_one() or 0
    draft_videos = (await db.execute(select(func.count(Video.id)).where(Video.state == "DRAFT"))).scalar_one() or 0
    published_videos = (await db.execute(select(func.count(Video.id)).where(Video.state.in_(["PUBLISHED", "UPLOADED_PRIVATE"])))).scalar_one() or 0
    
    queued_jobs = (await db.execute(select(func.count(Job.id)).where(Job.status == "PENDING"))).scalar_one() or 0
    uploading_jobs = (await db.execute(select(func.count(Job.id)).where(Job.status == "RUNNING"))).scalar_one() or 0
    failed_jobs = (await db.execute(select(func.count(Job.id)).where(Job.status == "FAILED"))).scalar_one() or 0
    
    connected_channels = (await db.execute(select(func.count(Channel.id)).where(Channel.status == "CONNECTED"))).scalar_one() or 0

    # Trend chart points for past 7 days
    now = datetime.now(timezone.utc)
    trend: list[ChartPoint] = []
    for i in range(6, -1, -1):
        day = (now - timedelta(days=i)).strftime("%d/%m")
        trend.append(ChartPoint(
            date=day,
            uploads=0,
            views_estimated=0
        ))

    # Calculate actual storage used in staging
    from app.core.config import settings
    total_size = 0
    if settings.storage_path.exists():
        for dirpath, _, filenames in os.walk(settings.storage_path):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                total_size += os.path.getsize(fp)

    return StatsResponse(
        kpi=KPICounters(
            total_videos=total_videos,
            draft_videos=draft_videos,
            queued_jobs=queued_jobs,
            uploading_jobs=uploading_jobs,
            published_videos=published_videos,
            failed_jobs=failed_jobs,
            connected_channels=connected_channels
        ),
        upload_trend=trend,
        storage_used_bytes=total_size,
        mcp_binary_available=mcp_client.is_binary_available
    )
