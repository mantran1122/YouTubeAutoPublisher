from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.orm import relationship
from app.db.session import Base

class Channel(Base):
    __tablename__ = "channels"

    id = Column(Integer, primary_key=True, autoincrement=True)
    youtube_channel_id = Column(String(100), unique=True, nullable=False, index=True)
    display_name = Column(String(255), nullable=False)
    custom_url = Column(String(255), nullable=True)
    credential_ref = Column(String(500), nullable=False)
    status = Column(String(50), nullable=False, default="CONNECTED")  # CONNECTED, REAUTH_REQUIRED, DISCONNECTED
    last_verified_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    videos = relationship("Video", back_populates="channel")
    jobs = relationship("Job", back_populates="channel")
