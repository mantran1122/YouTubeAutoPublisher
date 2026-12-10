from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime
from typing import Optional, List, Literal

class VideoBase(BaseModel):
    title: str = Field(..., max_length=100)
    description: str = Field("", max_length=5000)
    tags: List[str] = Field(default_factory=list)
    category_id: str = "28"
    language: str = "vi"
    audience_made_for_kids: bool = False
    synthetic_content_flag: Optional[bool] = None
    privacy: str = "private"
    video_format: Literal["VIDEO", "SHORT"] = "VIDEO"

class VideoCreate(VideoBase):
    source_type: str = "LOCAL"
    source_uri: str
    fingerprint: str
    file_size: int
    duration_sec: Optional[float] = None
    width: Optional[int] = None
    height: Optional[int] = None
    codec: Optional[str] = None
    container: Optional[str] = None
    target_channel_id: Optional[int] = None

class VideoUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = Field(None, max_length=5000)
    tags: Optional[List[str]] = None
    category_id: Optional[str] = None
    language: Optional[str] = None
    audience_made_for_kids: Optional[bool] = None
    synthetic_content_flag: Optional[bool] = None
    privacy: Optional[str] = None
    video_format: Optional[Literal["VIDEO", "SHORT"]] = None
    target_channel_id: Optional[int] = None

class VideoResponse(BaseModel):
    id: int
    source_type: str
    source_uri: str
    fingerprint: str
    file_size: int
    duration_sec: Optional[float] = None
    width: Optional[int] = None
    height: Optional[int] = None
    codec: Optional[str] = None
    container: Optional[str] = None
    title: str
    description: str
    tags: List[str] = Field(default_factory=list)
    category_id: str
    language: str
    audience_made_for_kids: bool
    synthetic_content_flag: Optional[bool] = None
    privacy: str
    video_format: Literal["VIDEO", "SHORT"] = "VIDEO"
    thumbnail_path: Optional[str] = None
    transcript_path: Optional[str] = None
    subtitle_path: Optional[str] = None
    subtitle_language: Optional[str] = None
    target_channel_id: Optional[int] = None
    youtube_video_id: Optional[str] = None
    youtube_upload_status: Optional[str] = None
    state: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
