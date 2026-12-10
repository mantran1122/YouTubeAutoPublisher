from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, BigInteger, Float, Boolean, DateTime, ForeignKey, Index
from sqlalchemy.orm import relationship
from app.db.session import Base

class Video(Base):
    __tablename__ = "videos"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_type = Column(String(20), nullable=False, default="LOCAL")  # LOCAL, DRIVE
    source_uri = Column(String(1000), nullable=False)
    fingerprint = Column(String(64), nullable=False, index=True)
    file_size = Column(BigInteger, nullable=False)
    duration_sec = Column(Float, nullable=True)
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    codec = Column(String(50), nullable=True)
    container = Column(String(50), nullable=True)
    
    title = Column(String(100), nullable=False)
    description = Column(String(5000), nullable=False, default="")
    tags_json = Column(String(2000), nullable=False, default="[]")  # JSON array string
    category_id = Column(String(20), nullable=False, default="28")  # Science & Tech
    language = Column(String(10), nullable=False, default="vi")
    audience_made_for_kids = Column(Boolean, nullable=False, default=False)
    synthetic_content_flag = Column(Boolean, nullable=True)
    privacy = Column(String(20), nullable=False, default="private")  # private, unlisted, public
    video_format = Column(String(20), nullable=False, default="VIDEO")  # VIDEO, SHORT
    
    thumbnail_path = Column(String(500), nullable=True)
    transcript_path = Column(String(500), nullable=True)
    subtitle_path = Column(String(500), nullable=True)
    subtitle_language = Column(String(10), nullable=True)
    
    target_channel_id = Column(Integer, ForeignKey("channels.id"), nullable=True, index=True)
    youtube_video_id = Column(String(100), nullable=True, index=True)
    youtube_upload_status = Column(String(50), nullable=True)
    state = Column(String(50), nullable=False, default="DRAFT", index=True)
    
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    channel = relationship("Channel", back_populates="videos")
    jobs = relationship("Job", back_populates="video", cascade="all, delete-orphan")
