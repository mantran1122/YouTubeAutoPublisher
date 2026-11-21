from pydantic import BaseModel, ConfigDict
from datetime import datetime
from typing import Optional

class ChannelBase(BaseModel):
    youtube_channel_id: str
    display_name: str
    custom_url: Optional[str] = None
    status: str = "CONNECTED"

class ChannelCreate(ChannelBase):
    credential_ref: str

class ChannelResponse(ChannelBase):
    id: int
    last_verified_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
