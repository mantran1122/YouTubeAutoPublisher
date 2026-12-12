import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional, List, Tuple
from app.core.config import settings
from app.services.youtube.direct_client import YouTubeDirectClient

logger = logging.getLogger("mcp_client")

EXPECTED_TOOLS = {
    "accesstoken",
    "authenticate",
    "channels",
    "check_job_status",
    "list_videos",
    "refreshtoken",
    "update_video",
    "upload_video"
}

class YouTubeMcpClient:
    def __init__(self, binary_path: Optional[str] = None, client_secret_path: Optional[str] = None, working_dir: Optional[str] = None):
        self.binary_path = Path(binary_path or settings.MCP_BINARY_PATH)
        if not self.binary_path.is_absolute():
            self.binary_path = settings.base_dir / self.binary_path
            
        self.client_secret_path = Path(client_secret_path or settings.GOOGLE_CLIENT_SECRET_PATH)
        if not self.client_secret_path.is_absolute():
            self.client_secret_path = settings.base_dir / self.client_secret_path
            
        self.working_dir = Path(working_dir or settings.mcp_workspace_path)
        if not self.working_dir.is_absolute():
            self.working_dir = settings.base_dir / self.working_dir

        self._process: Optional[asyncio.subprocess.Process] = None
        self._lock = asyncio.Lock()
        self._request_id = 0
        self._pending_requests: Dict[int, asyncio.Future] = {}
        self._reader_task: Optional[asyncio.Task] = None
        self._discovered_tools: List[str] = []
        self._last_error: Optional[str] = None
        self._direct_client = YouTubeDirectClient(self.client_secret_path, self.working_dir)

    @property
    def is_direct_mode(self) -> bool:
        return getattr(settings, "YOUTUBE_API_MODE", "direct").lower() == "direct"

    @property
    def is_binary_available(self) -> bool:
        if self.is_direct_mode:
            return True
        return self.binary_path.exists() and self.binary_path.is_file()

    @property
    def is_client_secret_available(self) -> bool:
        return self.client_secret_path.exists() and self.client_secret_path.is_file()

    async def delete_channel_token(self, channel_id: str) -> bool:
        """Xoá credential OAuth của kênh khỏi máy (chỉ ở chế độ direct)."""
        if not self.is_direct_mode:
            return False
        try:
            return self._direct_client.delete_token(channel_id)
        except Exception as e:
            logger.error(f"Không xoá được token của kênh {channel_id}: {e}")
            return False

    async def start(self) -> bool:
        if self.is_direct_mode:
            if not self.is_client_secret_available:
                logger.info(f"Google client_secret.json chưa được cấu hình tại {self.client_secret_path}.")
                return False
            self.working_dir.mkdir(parents=True, exist_ok=True)
            logger.info("YouTube Direct Python API mode enabled.")
            return True

        async with self._lock:
            if self._process and self._process.returncode is None:
                return True

            if not self.is_binary_available:
                logger.warning(f"MCP Binary not found at {self.binary_path}")
                return False

            if not self.is_client_secret_available:
                logger.info(f"Google client_secret.json chưa được cấu hình tại {self.client_secret_path}. MCP uploader sẽ khởi chạy sau khi người dùng cung cấp file.")
                return False

            self.working_dir.mkdir(parents=True, exist_ok=True)
            self.client_secret_path.parent.mkdir(parents=True, exist_ok=True)
            settings.logs_path.mkdir(parents=True, exist_ok=True)

            cmd = [
                str(self.binary_path),
                "-client_secret_file", str(self.client_secret_path),
                "-working_dir", str(self.working_dir)
            ]
            env = os.environ.copy()
            env["YOUTUBE_UPLOADER_MCP_LOG_DIR"] = str(settings.logs_path)

            logger.info(f"Starting MCP server subprocess: {' '.join(cmd)}")
            try:
                self._process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=env
                )
                self._reader_task = asyncio.create_task(self._read_stdout())
                
                # Perform MCP Handshake
                await self._initialize()
                return True
            except Exception as e:
                self._last_error = str(e)
                logger.error(f"Failed to start MCP server: {e}", exc_info=True)
                await self.stop()
                return False

    async def _initialize(self):
        # 1. initialize request
        init_response = await self._send_request("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {
                "name": "DangVideoTuDong",
                "version": "1.0.0"
            }
        })
        logger.info(f"MCP Initialized: {init_response}")

        # 2. notification initialized
        await self._send_notification("notifications/initialized", {})

        # 3. tools/list
        tools_response = await self._send_request("tools/list", {})
        tools = tools_response.get("tools", [])
        tool_names = [t.get("name") for t in tools]
        self._discovered_tools = sorted(tool_names)
        logger.info(f"Discovered {len(self._discovered_tools)} MCP tools: {self._discovered_tools}")

        missing = EXPECTED_TOOLS - set(tool_names)
        if missing:
            logger.warning(f"Missing expected MCP tools: {missing}")

    async def _read_stdout(self):
        assert self._process and self._process.stdout
        while True:
            try:
                line = await self._process.stdout.readline()
                if not line:
                    break
                decoded = line.decode("utf-8").strip()
                if not decoded:
                    continue
                try:
                    msg = json.loads(decoded)
                    req_id = msg.get("id")
                    if req_id is not None and req_id in self._pending_requests:
                        future = self._pending_requests.pop(req_id)
                        if not future.done():
                            if "error" in msg:
                                future.set_exception(RuntimeError(msg["error"]))
                            else:
                                future.set_result(msg.get("result", {}))
                    else:
                        logger.debug(f"Received notification or unhandled MCP message: {decoded[:200]}")
                except json.JSONDecodeError:
                    logger.warning(f"Non-JSON output from MCP: {decoded}")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error reading MCP stdout: {e}", exc_info=True)
                break

    async def _send_request(self, method: str, params: Dict[str, Any], timeout: float = 30.0) -> Dict[str, Any]:
        if not self._process or self._process.returncode is not None:
            raise RuntimeError("MCP server process is not running")

        self._request_id += 1
        req_id = self._request_id
        payload = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
            "params": params
        }

        loop = asyncio.get_running_loop()
        future = loop.create_future()
        self._pending_requests[req_id] = future

        msg = json.dumps(payload) + "\n"
        assert self._process.stdin
        self._process.stdin.write(msg.encode("utf-8"))
        await self._process.stdin.drain()

        return await asyncio.wait_for(future, timeout=timeout)

    async def _send_notification(self, method: str, params: Dict[str, Any]):
        if not self._process or self._process.returncode is not None:
            return
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params
        }
        msg = json.dumps(payload) + "\n"
        assert self._process.stdin
        self._process.stdin.write(msg.encode("utf-8"))
        await self._process.stdin.drain()

    async def call_tool(self, name: str, arguments: Dict[str, Any], timeout: float = 60.0) -> Dict[str, Any]:
        if self.is_direct_mode:
            if not self.is_client_secret_available:
                raise RuntimeError(f"Chưa cấu hình client_secret.json tại {self.client_secret_path}")
            if name == "authenticate":
                return await self._direct_client.authenticate(arguments["redirect_uri"])
            if name == "accesstoken":
                return await self._direct_client.accesstoken(arguments["code"], arguments["redirect_uri"])
            if name == "upload_video":
                res = await self._direct_client.upload_video(
                    file_path=arguments["file_path"],
                    channel_id=arguments["channel_id"],
                    title=arguments["title"],
                    description=arguments["description"],
                    tags=arguments.get("tags", ""),
                    category_id=arguments.get("category_id", "28"),
                    video_language=arguments.get("video_language", "vi"),
                    status=arguments.get("status", "private"),
                    publish_at=arguments.get("publish_at"),
                    made_for_kids=arguments.get("made_for_kids", False),
                    contains_synthetic_media=arguments.get("contains_synthetic_media"),
                )
                return {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}], "isError": False}
            if name == "list_videos":
                res = await self._direct_client.list_videos(
                    channel_id=arguments["channel_id"],
                    query=arguments.get("query"),
                    max_results=arguments.get("max", 50),
                    privacy_status=arguments.get("privacy_status"),
                )
                return {"content": [{"type": "text", "text": json.dumps({"videos": res}, ensure_ascii=False)}], "isError": False}
            if name == "update_video":
                res = await self._direct_client.update_video(
                    channel_id=arguments["channel_id"],
                    video_id=arguments["video_id"],
                    playlist_id=arguments.get("playlist_id"),
                    subtitle_path=arguments.get("subtitle_path"),
                    subtitle_language=arguments.get("subtitle_language"),
                    thumbnail_path=arguments.get("thumbnail_path"),
                    publish_at=arguments.get("publish_at"),
                    privacy_status=arguments.get("privacy_status"),
                    contains_synthetic_media=arguments.get("contains_synthetic_media"),
                    made_for_kids=arguments.get("made_for_kids"),
                )
                return {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}], "isError": False}
            raise RuntimeError(f"Unsupported direct tool call: {name}")

        if not self._process or self._process.returncode is not None:
            started = await self.start()
            if not started:
                detail = f": {self._last_error}" if self._last_error else ""
                raise RuntimeError(f"Failed to auto-start MCP server{detail}")

        resp = await self._send_request("tools/call", {
            "name": name,
            "arguments": arguments
        }, timeout=timeout)
        return resp

    @staticmethod
    def parse_tool_result(result: Dict[str, Any]) -> Tuple[Any, str, bool]:
        """
        Parses MCP tools/call standard result.
        Returns: (parsed_json_or_None, raw_text, is_error)
        """
        is_error = bool(result.get("isError", False))
        content = result.get("content", [])
        text_parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text_parts.append(item.get("text", ""))
        
        raw_text = "\n".join(text_parts).strip()
        parsed_data = None
        if raw_text:
            try:
                parsed_data = json.loads(raw_text)
            except Exception:
                parsed_data = None

        return parsed_data, raw_text, is_error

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
        timeout: float = 60.0
    ) -> Dict[str, Any]:
        """
        Invokes upload_video on MCP server.
        Upstream has early-return at 30s.
        Returns parsed result dict with either:
          - {"id": "...", "title": ...}
          - {"status": "running", "job_key": "..."}
        """
        arguments: Dict[str, Any] = {
            "file_path": str(file_path),
            "channel_id": str(channel_id),
            "title": str(title)[:100],
            "description": str(description)[:5000],
            "tags": str(tags),
            "category_id": str(category_id),
            "video_language": str(video_language),
            "status": str(status),
            "made_for_kids": bool(made_for_kids)
        }
        if publish_at:
            arguments["publish_at"] = publish_at
        if contains_synthetic_media is not None:
            arguments["contains_synthetic_media"] = bool(contains_synthetic_media)

        resp = await self.call_tool("upload_video", arguments, timeout=timeout)
        parsed_data, raw_text, is_error = self.parse_tool_result(resp)
        if is_error:
            raise RuntimeError(f"MCP upload_video failed: {raw_text}")
        if isinstance(parsed_data, dict):
            return parsed_data
        return {"raw_output": raw_text}

    async def check_job_status(self, job_key: str, timeout: float = 30.0) -> Tuple[Optional[Dict[str, Any]], str, bool]:
        """
        Checks status of an async upload job.
        Returns (parsed_data_dict_if_done, raw_text, is_running)
        """
        resp = await self.call_tool("check_job_status", {"job_key": job_key}, timeout=timeout)
        parsed_data, raw_text, is_error = self.parse_tool_result(resp)
        lower_text = raw_text.lower()

        # Upstream check_job_status returns isError=true with "job is not present in registry"
        # when MCP restarted and lost the in-memory job map. Handle before raising on is_error.
        if "not present in registry" in lower_text:
            return None, raw_text, False

        if is_error:
            raise RuntimeError(f"check_job_status error: {raw_text}")

        # Upstream check_job_status returns plain text "job is still running..." when running
        if "still running" in lower_text or lower_text == "running":
            return None, raw_text, True

        if isinstance(parsed_data, dict):
            return parsed_data, raw_text, False

        return None, raw_text, False

    async def list_videos(
        self,
        channel_id: str,
        query: Optional[str] = None,
        max_results: int = 50,
        privacy_status: Optional[str] = None,
        timeout: float = 30.0
    ) -> List[Dict[str, Any]]:
        """
        Calls list_videos on MCP server. Used for reconciliation.
        """
        arguments: Dict[str, Any] = {
            "channel_id": channel_id,
            "max": min(max_results, 200)
        }
        if query:
            arguments["query"] = query
        if privacy_status:
            arguments["privacy_status"] = privacy_status

        resp = await self.call_tool("list_videos", arguments, timeout=timeout)
        parsed_data, raw_text, is_error = self.parse_tool_result(resp)
        if is_error:
            raise RuntimeError(f"list_videos error: {raw_text}")

        if isinstance(parsed_data, list):
            return parsed_data
        elif isinstance(parsed_data, dict):
            return parsed_data.get("videos", [])
        return []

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
        timeout: float = 45.0
    ) -> Dict[str, Any]:
        """
        Calls update_video on MCP server.
        Enforces <= 2MB thumbnail size limit before dispatch.
        """
        arguments: Dict[str, Any] = {
            "channel_id": channel_id,
            "video_id": video_id
        }
        if playlist_id:
            arguments["playlist_id"] = playlist_id
        if subtitle_path:
            arguments["subtitle_path"] = str(subtitle_path)
            if subtitle_language:
                arguments["subtitle_language"] = subtitle_language
        if thumbnail_path:
            p = Path(thumbnail_path)
            if p.exists() and p.stat().st_size > 2 * 1024 * 1024:
                raise ValueError(f"Thumbnail vượt quá giới hạn 2MB: {p.stat().st_size} bytes")
            arguments["thumbnail_path"] = str(thumbnail_path)
        if publish_at:
            arguments["publish_at"] = publish_at
        if privacy_status:
            arguments["privacy_status"] = privacy_status
        if contains_synthetic_media is not None:
            arguments["contains_synthetic_media"] = bool(contains_synthetic_media)
        if made_for_kids is not None:
            arguments["made_for_kids"] = bool(made_for_kids)

        resp = await self.call_tool("update_video", arguments, timeout=timeout)
        parsed_data, raw_text, is_error = self.parse_tool_result(resp)
        if is_error:
            raise RuntimeError(f"update_video failed: {raw_text}")
        if isinstance(parsed_data, dict):
            return parsed_data
        return {"raw_output": raw_text}

    async def stop(self):
        if self._reader_task:
            self._reader_task.cancel()
            self._reader_task = None

        if self._process:
            try:
                self._process.terminate()
                await asyncio.wait_for(self._process.wait(), timeout=3.0)
            except Exception:
                if self._process.returncode is None:
                    self._process.kill()
            self._process = None

mcp_client = YouTubeMcpClient()
