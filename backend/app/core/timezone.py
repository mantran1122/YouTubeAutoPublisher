from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from typing import Optional

LOCAL_TIMEZONE_STR = "Asia/Ho_Chi_Minh"
LOCAL_TZ = ZoneInfo(LOCAL_TIMEZONE_STR)

def now_utc() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)

def now_local() -> datetime:
    """Return current timezone-aware Asia/Ho_Chi_Minh datetime."""
    return datetime.now(LOCAL_TZ)

def to_utc(dt: datetime, default_tz: ZoneInfo = LOCAL_TZ) -> datetime:
    """
    Ensure datetime is timezone-aware UTC.
    If naive, assume default_tz (Asia/Ho_Chi_Minh).
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=default_tz)
    return dt.astimezone(timezone.utc)

def to_local(dt: datetime, target_tz: ZoneInfo = LOCAL_TZ) -> datetime:
    """Convert any datetime to local target timezone (default Asia/Ho_Chi_Minh)."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(target_tz)

def format_rfc3339(dt: Optional[datetime]) -> Optional[str]:
    """Format datetime as RFC3339 string (e.g. 2026-11-22T10:00:00Z)."""
    if dt is None:
        return None
    utc_dt = to_utc(dt)
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
