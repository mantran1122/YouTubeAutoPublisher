import asyncio
import json
import logging
from typing import AsyncGenerator, Set, Dict, Any

logger = logging.getLogger("event_broadcaster")

class EventBroadcaster:
    def __init__(self):
        self._subscribers: Set[asyncio.Queue] = set()
        self._lock = asyncio.Lock()

    async def subscribe(self) -> AsyncGenerator[str, None]:
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        async with self._lock:
            self._subscribers.add(queue)
            logger.debug(f"New SSE subscriber connected. Total subscribers: {len(self._subscribers)}")

        try:
            # Send initial ping/connection message
            yield "data: {}\n\n".format(json.dumps({"type": "CONNECTED", "message": "SSE connection established"}))

            while True:
                try:
                    # Wait for next event or send ping every 15s to keep connection alive
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {msg}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        except (asyncio.CancelledError, GeneratorExit):
            pass
        finally:
            async with self._lock:
                self._subscribers.discard(queue)
                logger.debug(f"SSE subscriber disconnected. Remaining: {len(self._subscribers)}")

    async def broadcast(self, event_type: str, payload: Dict[str, Any]):
        message = json.dumps({
            "type": event_type,
            "payload": payload
        }, default=str)

        async with self._lock:
            for queue in list(self._subscribers):
                try:
                    queue.put_nowait(message)
                except asyncio.QueueFull:
                    # Drop if client is too slow
                    try:
                        _ = queue.get_nowait()
                        queue.put_nowait(message)
                    except Exception:
                        pass

broadcaster = EventBroadcaster()
