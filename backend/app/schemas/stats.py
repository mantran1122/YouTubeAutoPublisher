from pydantic import BaseModel
from typing import List, Dict, Any

class KPICounters(BaseModel):
    total_videos: int = 0
    draft_videos: int = 0
    queued_jobs: int = 0
    uploading_jobs: int = 0
    published_videos: int = 0
    failed_jobs: int = 0
    connected_channels: int = 0

class ChartPoint(BaseModel):
    date: str
    uploads: int
    views_estimated: int = 0

class StatsResponse(BaseModel):
    kpi: KPICounters
    upload_trend: List[ChartPoint]
    storage_used_bytes: int
    mcp_binary_available: bool
