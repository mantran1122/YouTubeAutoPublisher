import hashlib
import re
import uuid
from pathlib import Path
from typing import Tuple

import httpx
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

from app.core.config import settings

DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}


def extract_drive_file_id(url_or_id: str) -> str:
    """Extract and validate a Google Drive file ID from URL or raw ID."""
    raw = (url_or_id or "").strip()
    if not raw:
        raise ValueError("Vui lòng nhập link hoặc File ID Google Drive.")

    patterns = [
        r"/file/d/([A-Za-z0-9_-]{10,})",
        r"[?&]id=([A-Za-z0-9_-]{10,})",
        r"^([A-Za-z0-9_-]{10,})$",
    ]
    for pat in patterns:
        m = re.search(pat, raw)
        if m:
            return m.group(1)
    raise ValueError("Không nhận diện được Google Drive File ID hợp lệ.")


def _sanitize_name(raw_name: str) -> str:
    base = Path(raw_name or "drive_video.mp4").name
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(base).stem).strip("._") or "drive_video"
    ext = Path(base).suffix.lower() or ".mp4"
    if ext not in ALLOWED_EXTENSIONS:
        ext = ".mp4"
    return f"{stem}{ext}"


async def download_drive_file(url_or_id: str) -> Tuple[Path, str, int, str]:
    """
    Stream-download a video from Google Drive into storage/staging with size limit.
    Uses separate drive_token.json (drive.readonly) when available, otherwise public link stream.
    Returns: (final_path, fingerprint_sha256, file_size, clean_filename)
    """
    file_id = extract_drive_file_id(url_or_id)
    max_bytes = settings.MAX_DRIVE_DOWNLOAD_MB * 1024 * 1024
    settings.staging_path.mkdir(parents=True, exist_ok=True)
    tmp_path = settings.staging_path / f"tmp_drive_{uuid.uuid4().hex}.mp4"

    drive_token_path = settings.mcp_workspace_path / "drive_token.json"
    hasher = hashlib.sha256()
    total_bytes = 0
    original_name = f"drive_{file_id[:8]}.mp4"

    try:
        if drive_token_path.exists():
            creds = Credentials.from_authorized_user_file(str(drive_token_path), DRIVE_SCOPES)
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
                drive_token_path.write_text(creds.to_json(), encoding="utf-8")

            service = build("drive", "v3", credentials=creds, cache_discovery=False)
            meta = service.files().get(fileId=file_id, fields="name,size").execute()
            original_name = _sanitize_name(meta.get("name", original_name))
            declared_size = int(meta["size"]) if meta.get("size") else 0
            if declared_size > max_bytes:
                raise ValueError(f"Tệp Drive ({declared_size // (1024 * 1024)} MB) vượt quá giới hạn {settings.MAX_DRIVE_DOWNLOAD_MB} MB.")

            request = service.files().get_media(fileId=file_id)
            with open(tmp_path, "wb") as fh:
                downloader = MediaIoBaseDownload(fh, request, chunksize=1024 * 1024)
                done = False
                while not done:
                    status, done = downloader.next_chunk()
                    if tmp_path.stat().st_size > max_bytes:
                        raise ValueError(f"Tải tệp vượt quá giới hạn {settings.MAX_DRIVE_DOWNLOAD_MB} MB.")

            with open(tmp_path, "rb") as fh:
                while buf := fh.read(1024 * 1024):
                    hasher.update(buf)
                    total_bytes += len(buf)
        else:
            download_url = f"https://drive.google.com/uc?export=download&id={file_id}"
            async with httpx.AsyncClient(follow_redirects=True, timeout=120.0) as client:
                async with client.stream("GET", download_url) as resp:
                    if resp.status_code != 200:
                        raise RuntimeError(f"Không thể tải file Drive (HTTP {resp.status_code}). Hãy kiểm tra quyền chia sẻ hoặc kết nối drive_token.json.")
                    content_type = resp.headers.get("content-type", "")
                    if "text/html" in content_type.lower():
                        raise RuntimeError("Link Drive yêu cầu xác thực hoặc chưa bật chia sẻ công khai (nhận về trang HTML).")

                    cd = resp.headers.get("content-disposition", "")
                    m_name = re.search(r'filename="?([^";]+)"?', cd)
                    if m_name:
                        original_name = _sanitize_name(m_name.group(1))

                    with open(tmp_path, "wb") as fh:
                        async for chunk in resp.aiter_bytes(1024 * 1024):
                            total_bytes += len(chunk)
                            if total_bytes > max_bytes:
                                raise ValueError(f"Tệp Drive vượt quá giới hạn {settings.MAX_DRIVE_DOWNLOAD_MB} MB.")
                            hasher.update(chunk)
                            fh.write(chunk)

        if total_bytes == 0:
            raise ValueError("Tệp tải từ Google Drive rỗng (0 bytes).")

        fingerprint = hasher.hexdigest()
        final_name = f"{fingerprint[:16]}_{original_name}"
        final_path = settings.staging_path / final_name
        if not final_path.exists():
            tmp_path.rename(final_path)
        else:
            tmp_path.unlink(missing_ok=True)
        return final_path, fingerprint, total_bytes, original_name
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
