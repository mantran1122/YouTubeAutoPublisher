from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from app.core.timezone import now_utc, now_local, to_utc, to_local, format_rfc3339, LOCAL_TZ

def test_timezone_helpers():
    utc = now_utc()
    assert utc.tzinfo is not None
    assert utc.tzinfo == timezone.utc

    vn = now_local()
    assert vn.tzinfo is not None
    assert vn.tzinfo == LOCAL_TZ

    # Test conversion of naive datetime assumed as VN time
    # 2026-11-21 14:00:00 VN = 2026-11-21 07:00:00 UTC (VN is UTC+7)
    dt_naive = datetime(2026, 11, 21, 14, 0, 0)
    converted_utc = to_utc(dt_naive)
    assert converted_utc.hour == 7
    assert converted_utc.tzinfo == timezone.utc

    # Test conversion back to local
    converted_local = to_local(converted_utc)
    assert converted_local.hour == 14

    # Test RFC3339 formatting
    rfc = format_rfc3339(converted_utc)
    assert rfc == "2026-11-21T07:00:00Z"
