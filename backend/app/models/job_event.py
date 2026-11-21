from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.db.session import Base

class JobEvent(Base):
    __tablename__ = "job_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=False, index=True)
    level = Column(String(20), nullable=False, default="info")  # info, warn, error
    event_type = Column(String(50), nullable=False)  # TOOL_CALL, EARLY_RETURN, POLL, RETRY, RECONCILE, SUCCESS, ERROR
    message_redacted = Column(String(1000), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    job = relationship("Job", back_populates="events")
