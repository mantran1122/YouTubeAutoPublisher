from pydantic import BaseModel, ConfigDict
from datetime import datetime
from typing import Optional, List

class JobEventResponse(BaseModel):
    id: int
    level: str
    event_type: str
    message_redacted: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class JobResponse(BaseModel):
    id: int
    video_id: int
    channel_id: int
    video_title: Optional[str] = None
    channel_name: Optional[str] = None
    youtube_video_id: Optional[str] = None
    kind: str
    status: str
    priority: int
    scheduled_upload_at_utc: datetime
    publish_at_utc: Optional[datetime] = None
    attempts: int
    max_attempts: int
    next_run_at_utc: Optional[datetime] = None
    mcp_job_key: Optional[str] = None
    lease_owner: Optional[str] = None
    lease_until: Optional[datetime] = None
    idempotency_key: Optional[str] = None
    last_error_code: Optional[str] = None
    last_error_detail: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    events: List[JobEventResponse] = []

    model_config = ConfigDict(from_attributes=True)

class ScheduleUploadRequest(BaseModel):
    channel_id: int
    scheduled_upload_at: datetime
    publish_at: Optional[datetime] = None
    priority: int = 10
    timezone: str = "Asia/Ho_Chi_Minh"
