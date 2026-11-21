import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional, List
from app.core.config import settings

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

    @property
    def is_binary_available(self) -> bool:
        return self.binary_path.exists() and self.binary_path.is_file()

    @property
    def is_client_secret_available(self) -> bool:
        return self.client_secret_path.exists() and self.client_secret_path.is_file()

    async def start(self) -> bool:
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

            cmd = [
                str(self.binary_path),
                "-client_secret_file", str(self.client_secret_path),
                "-working_dir", str(self.working_dir)
            ]

            logger.info(f"Starting MCP server subprocess: {' '.join(cmd)}")
            try:
                self._process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                self._reader_task = asyncio.create_task(self._read_stdout())
                
                # Perform MCP Handshake
                await self._initialize()
                return True
            except Exception as e:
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
        if not self._process or self._process.returncode is not None:
            started = await self.start()
            if not started:
                raise RuntimeError("Failed to auto-start MCP server")

        resp = await self._send_request("tools/call", {
            "name": name,
            "arguments": arguments
        }, timeout=timeout)
        return resp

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
