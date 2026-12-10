import atexit
import os
import shutil
import tempfile
from pathlib import Path

# Isolate pytest from the real storage/database.sqlite3 and staging directory.
# Must run before any app.* module imports settings or creates the SQLAlchemy engine.
_TEST_STORAGE_DIR = tempfile.mkdtemp(prefix="ytap_pytest_")
os.environ["STORAGE_DIR"] = _TEST_STORAGE_DIR

# Provide a dummy test_video.mp4 inside the isolated staging path for worker tests
_TEST_STAGING = Path(_TEST_STORAGE_DIR) / "staging"
_TEST_STAGING.mkdir(parents=True, exist_ok=True)
(_TEST_STAGING / "test_video.mp4").write_bytes(b"dummy test video")


def _cleanup_test_storage() -> None:
    shutil.rmtree(_TEST_STORAGE_DIR, ignore_errors=True)


atexit.register(_cleanup_test_storage)
