from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Index
from sqlalchemy.orm import relationship
from app.db.session import Base

class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False, index=True)
    channel_id = Column(Integer, ForeignKey("channels.id"), nullable=False, index=True)
    kind = Column(String(50), nullable=False, default="UPLOAD")  # UPLOAD, PUBLISH_UPDATE, RECONCILE
    status = Column(String(50), nullable=False, default="PENDING")  # PENDING, RUNNING, COMPLETED, FAILED, CANCELLED, NEEDS_RECONCILIATION
    priority = Column(Integer, nullable=False, default=10)
    scheduled_upload_at_utc = Column(DateTime(timezone=True), nullable=False)
    publish_at_utc = Column(DateTime(timezone=True), nullable=True)
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=5)
    next_run_at_utc = Column(DateTime(timezone=True), nullable=True)
    idempotency_key = Column(String(128), unique=True, nullable=False, index=True)
    mcp_job_key = Column(String(128), nullable=True)
    lease_owner = Column(String(100), nullable=True)
    lease_until = Column(DateTime(timezone=True), nullable=True, index=True)
    last_error_code = Column(String(100), nullable=True)
    last_error_detail = Column(String(2000), nullable=True)
    
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    video = relationship("Video", back_populates="jobs")
    channel = relationship("Channel", back_populates="jobs")
    events = relationship("JobEvent", back_populates="job", cascade="all, delete-orphan")

Index("idx_jobs_status_next_run", Job.status, Job.next_run_at_utc)
