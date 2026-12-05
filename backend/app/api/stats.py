from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.db.session import get_db
from app.models.video import Video
from app.models.job import Job
from app.models.channel import Channel
from app.schemas.stats import StatsResponse, KPICounters, ChartPoint
from app.services.youtube.mcp_client import mcp_client
from app.core.config import settings
from app.core.timezone import now_local, to_local, to_utc
from datetime import timedelta
import os

router = APIRouter(prefix="/stats", tags=["stats"])

@router.get("", response_model=StatsResponse)
async def get_dashboard_stats(db: AsyncSession = Depends(get_db)):
    # Calculate KPIs
    total_videos = (await db.execute(select(func.count(Video.id)))).scalar_one() or 0
    draft_videos = (await db.execute(select(func.count(Video.id)).where(Video.state == "DRAFT"))).scalar_one() or 0
    published_videos = (
        await db.execute(
            select(func.count(Video.id)).where(
                Video.youtube_video_id.isnot(None)
            )
        )
    ).scalar_one() or 0

    queued_jobs = (
        await db.execute(
            select(func.count(Job.id)).where(
                Job.status.in_(["PENDING", "LEASED", "RETRY_WAIT", "NEEDS_RECONCILIATION"])
            )
        )
    ).scalar_one() or 0
    uploading_jobs = (
        await db.execute(
            select(func.count(Job.id)).where(Job.status.in_(["RUNNING", "RECONCILING"]))
        )
    ).scalar_one() or 0
    failed_jobs = (
        await db.execute(
            select(func.count(Job.id)).where(Job.status.in_(["FAILED", "REAUTH_REQUIRED"]))
        )
    ).scalar_one() or 0

    connected_channels = (await db.execute(select(func.count(Channel.id)).where(Channel.status == "CONNECTED"))).scalar_one() or 0

    # Trend chart points for past 7 days in local timezone (Asia/Ho_Chi_Minh)
    local_today = now_local().replace(hour=0, minute=0, second=0, microsecond=0)
    window_start_local = local_today - timedelta(days=6)
    window_start_utc = to_utc(window_start_local)

    completed_jobs_res = await db.execute(
        select(Job.updated_at).where(
            Job.status == "COMPLETED",
            Job.updated_at >= window_start_utc
        )
    )
    daily_counts: dict[str, int] = {}
    for (updated_at,) in completed_jobs_res.all():
        if updated_at is not None:
            day_key = to_local(updated_at).strftime("%Y-%m-%d")
            daily_counts[day_key] = daily_counts.get(day_key, 0) + 1

    trend: list[ChartPoint] = []
    for i in range(6, -1, -1):
        day_dt = local_today - timedelta(days=i)
        day_key = day_dt.strftime("%Y-%m-%d")
        trend.append(ChartPoint(
            date=day_dt.strftime("%d/%m"),
            uploads=daily_counts.get(day_key, 0),
            views_estimated=0
        ))

    # Calculate actual storage used in staging (videos + thumbnails + transcripts)
    total_size = 0
    for media_dir in (settings.staging_path, settings.thumbnails_path, settings.transcripts_path):
        if media_dir.exists():
            for dirpath, _, filenames in os.walk(media_dir):
                for f in filenames:
                    if f == ".gitkeep":
                        continue
                    fp = os.path.join(dirpath, f)
                    try:
                        total_size += os.path.getsize(fp)
                    except OSError:
                        pass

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
