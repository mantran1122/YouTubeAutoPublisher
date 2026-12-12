import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

logger = logging.getLogger("youtube_direct_client")

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/youtube.readonly",
]


def _configure_local_oauth_env(redirect_uri: str) -> None:
    """Allow http://127.0.0.1 loopback redirect URIs for local Desktop OAuth."""
    if redirect_uri.startswith(("http://127.0.0.1", "http://localhost")):
        os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")
    os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")


class YouTubeDirectClient:
    """Direct Python YouTube Data API v3 adapter (replaces Go MCP binary when blocked)."""

    def __init__(self, client_secret_path: Path, working_dir: Path):
        self.client_secret_path = Path(client_secret_path)
        self.working_dir = Path(working_dir)
        self._code_verifier: Optional[str] = None

    def _verifier_path(self) -> Path:
        return self.working_dir / "oauth_code_verifier.txt"

    def _token_path(self, channel_id: str) -> Path:
        safe_id = "".join(c for c in channel_id if c.isalnum() or c in ("-", "_"))
        if not safe_id:
            raise ValueError("Invalid channel_id")
        return self.working_dir / f"token_{safe_id}.json"

    def delete_token(self, channel_id: str) -> bool:
        """Xoá token OAuth đã lưu của một kênh (dùng khi ngắt kết nối).

        Đây là chức năng được Privacy Policy cam kết: ngắt kết nối phải xoá
        credential trên máy, không chỉ đổi trạng thái trong DB.
        """
        token_file = self._token_path(channel_id)
        if token_file.exists():
            token_file.unlink()
            logger.info(f"Đã xoá token OAuth lưu trên máy của kênh {channel_id}")
            return True
        return False

    def _load_credentials(self, channel_id: str) -> Credentials:
        token_file = self._token_path(channel_id)
        if not token_file.exists():
            raise RuntimeError(f"OAuth token missing for channel {channel_id} — reauth required")

        creds = Credentials.from_authorized_user_file(str(token_file), YOUTUBE_SCOPES)
        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                token_file.write_text(creds.to_json(), encoding="utf-8")
            except Exception as e:
                raise RuntimeError(f"OAuth token refresh failed (reauth required): {e}") from e

        if not creds.valid:
            raise RuntimeError(f"OAuth token invalid for channel {channel_id} — reauth required")
        return creds

    def _build_youtube(self, channel_id: str):
        creds = self._load_credentials(channel_id)
        return build("youtube", "v3", credentials=creds, cache_discovery=False)

    async def authenticate(self, redirect_uri: str) -> Dict[str, Any]:
        """Generate Google OAuth authorization URL."""
        def _run() -> str:
            _configure_local_oauth_env(redirect_uri)
            self.working_dir.mkdir(parents=True, exist_ok=True)
            flow = Flow.from_client_secrets_file(
                str(self.client_secret_path),
                scopes=YOUTUBE_SCOPES,
                redirect_uri=redirect_uri,
            )
            auth_url, _ = flow.authorization_url(
                access_type="offline",
                include_granted_scopes="true",
                prompt="consent",
            )
            if flow.code_verifier:
                self._code_verifier = flow.code_verifier
                self._verifier_path().write_text(flow.code_verifier, encoding="utf-8")
            return auth_url

        auth_url = await asyncio.to_thread(_run)
        return {"content": [{"type": "text", "text": auth_url}], "isError": False}

    async def accesstoken(self, code: str, redirect_uri: str) -> Dict[str, Any]:
        """Exchange authorization code for tokens, fetch channel info, and persist token."""
        def _run() -> Dict[str, Any]:
            _configure_local_oauth_env(redirect_uri)
            self.working_dir.mkdir(parents=True, exist_ok=True)
            flow = Flow.from_client_secrets_file(
                str(self.client_secret_path),
                scopes=YOUTUBE_SCOPES,
                redirect_uri=redirect_uri,
            )
            verifier = self._code_verifier
            verifier_file = self._verifier_path()
            if not verifier and verifier_file.exists():
                verifier = verifier_file.read_text(encoding="utf-8").strip() or None
            if verifier:
                flow.fetch_token(code=code, code_verifier=verifier)
                self._code_verifier = None
                verifier_file.unlink(missing_ok=True)
            else:
                flow.fetch_token(code=code)
            creds = flow.credentials

            youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
            resp = youtube.channels().list(part="snippet", mine=True).execute()
            items = resp.get("items", [])
            if not items:
                raise RuntimeError("Không tìm thấy kênh YouTube nào thuộc tài khoản Google này.")

            ch = items[0]
            channel_id = ch["id"]
            snippet = ch.get("snippet", {})
            name = snippet.get("title", f"Kênh {channel_id}")
            custom_url = snippet.get("customUrl", "")

            token_file = self._token_path(channel_id)
            token_file.write_text(creds.to_json(), encoding="utf-8")

            return {
                "id": channel_id,
                "name": name,
                "customer_url": custom_url,
            }

        channel_info = await asyncio.to_thread(_run)
        return {
            "content": [{"type": "text", "text": json.dumps(channel_info, ensure_ascii=False)}],
            "isError": False,
        }

    async def upload_video(
        self,
        file_path: str,
        channel_id: str,
        title: str,
        description: str,
        tags: str,
        category_id: str = "28",
        video_language: str = "vi",
        status: str = "private",
        publish_at: Optional[str] = None,
        made_for_kids: bool = False,
        contains_synthetic_media: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Resumable upload directly via YouTube Data API v3."""
        def _run() -> Dict[str, Any]:
            youtube = self._build_youtube(channel_id)
            tag_list = [t.strip() for t in str(tags).split(",") if t.strip()] if tags else []

            effective_status = "private" if publish_at else (status or "private")
            status_body: Dict[str, Any] = {
                "privacyStatus": effective_status,
                "selfDeclaredMadeForKids": bool(made_for_kids),
            }
            if publish_at:
                status_body["publishAt"] = publish_at
            if contains_synthetic_media is not None:
                status_body["containsSyntheticMedia"] = bool(contains_synthetic_media)

            body: Dict[str, Any] = {
                "snippet": {
                    "title": str(title)[:100],
                    "description": str(description)[:5000],
                    "categoryId": str(category_id or "28"),
                    "defaultLanguage": str(video_language or "vi"),
                },
                "status": status_body,
            }
            if tag_list:
                body["snippet"]["tags"] = tag_list

            media = MediaFileUpload(
                str(file_path),
                chunksize=8 * 1024 * 1024,
                resumable=True,
            )
            request = youtube.videos().insert(
                part="snippet,status",
                body=body,
                media_body=media,
            )
            response = None
            while response is None:
                _, response = request.next_chunk()

            return {
                "id": response["id"],
                "title": response.get("snippet", {}).get("title", title),
            }

        return await asyncio.to_thread(_run)

    async def list_videos(
        self,
        channel_id: str,
        query: Optional[str] = None,
        max_results: int = 50,
        privacy_status: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List recent uploaded videos on channel for reconciliation."""
        def _run() -> List[Dict[str, Any]]:
            youtube = self._build_youtube(channel_id)
            ch_resp = youtube.channels().list(part="contentDetails", id=channel_id).execute()
            ch_items = ch_resp.get("items", [])
            if not ch_items:
                return []

            uploads_playlist = (
                ch_items[0]
                .get("contentDetails", {})
                .get("relatedPlaylists", {})
                .get("uploads")
            )
            if not uploads_playlist:
                return []

            pl_resp = youtube.playlistItems().list(
                part="snippet,status",
                playlistId=uploads_playlist,
                maxResults=min(max_results, 50),
            ).execute()

            results: List[Dict[str, Any]] = []
            q_lower = query.lower() if query else None
            for item in pl_resp.get("items", []):
                snippet = item.get("snippet", {})
                item_status = item.get("status", {})
                vid_id = snippet.get("resourceId", {}).get("videoId")
                title = snippet.get("title", "")
                vid_privacy = item_status.get("privacyStatus")

                if q_lower and q_lower not in title.lower():
                    continue
                if privacy_status and vid_privacy and vid_privacy != privacy_status:
                    continue
                if vid_id:
                    results.append({
                        "id": vid_id,
                        "title": title,
                        "privacyStatus": vid_privacy,
                    })
            return results

        return await asyncio.to_thread(_run)

    async def update_video(
        self,
        channel_id: str,
        video_id: str,
        playlist_id: Optional[str] = None,
        subtitle_path: Optional[str] = None,
        subtitle_language: Optional[str] = None,
        thumbnail_path: Optional[str] = None,
        publish_at: Optional[str] = None,
        privacy_status: Optional[str] = None,
        contains_synthetic_media: Optional[bool] = None,
        made_for_kids: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Update video status, thumbnail, playlist, or captions via YouTube Data API v3."""
        if thumbnail_path:
            p = Path(thumbnail_path)
            if p.exists() and p.stat().st_size > 2 * 1024 * 1024:
                raise ValueError(f"Thumbnail vượt quá giới hạn 2MB: {p.stat().st_size} bytes")

        def _run() -> Dict[str, Any]:
            youtube = self._build_youtube(channel_id)
            updated: Dict[str, Any] = {"id": video_id}

            if any(v is not None for v in (publish_at, privacy_status, contains_synthetic_media, made_for_kids)):
                status_body: Dict[str, Any] = {}
                if publish_at:
                    status_body["publishAt"] = publish_at
                    status_body["privacyStatus"] = "private"
                elif privacy_status:
                    status_body["privacyStatus"] = privacy_status
                if contains_synthetic_media is not None:
                    status_body["containsSyntheticMedia"] = bool(contains_synthetic_media)
                if made_for_kids is not None:
                    status_body["selfDeclaredMadeForKids"] = bool(made_for_kids)

                youtube.videos().update(
                    part="status",
                    body={"id": video_id, "status": status_body},
                ).execute()
                updated["status_updated"] = True

            if thumbnail_path:
                youtube.thumbnails().set(
                    videoId=video_id,
                    media_body=MediaFileUpload(str(thumbnail_path)),
                ).execute()
                updated["thumbnail_updated"] = True

            if playlist_id:
                youtube.playlistItems().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "playlistId": playlist_id,
                            "resourceId": {
                                "kind": "youtube#video",
                                "videoId": video_id,
                            },
                        }
                    },
                ).execute()
                updated["playlist_added"] = playlist_id

            if subtitle_path:
                youtube.captions().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "videoId": video_id,
                            "language": subtitle_language or "vi",
                            "name": f"Subtitles ({subtitle_language or 'vi'})",
                        }
                    },
                    media_body=MediaFileUpload(str(subtitle_path), mimetype="application/octet-stream"),
                ).execute()
                updated["subtitle_uploaded"] = True

            return updated

        return await asyncio.to_thread(_run)
