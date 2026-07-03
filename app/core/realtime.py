import asyncio
from collections import defaultdict

from fastapi import WebSocket


class ConnectionManager:
    """Tracks live WebSocket clients per session join-code and fans out updates.

    In-memory and single-process — perfect for a demo. In production you'd back
    the fan-out with Redis pub/sub so it works across multiple workers.
    """

    def __init__(self) -> None:
        self._rooms: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, code: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._rooms[code].add(websocket)

    async def disconnect(self, code: str, websocket: WebSocket) -> None:
        async with self._lock:
            self._rooms[code].discard(websocket)
            if not self._rooms[code]:
                self._rooms.pop(code, None)

    async def broadcast(self, code: str, message: dict) -> None:
        """Send `message` to every client watching `code`; drop dead sockets."""
        async with self._lock:
            targets = list(self._rooms.get(code, set()))
        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect(code, ws)

    def client_count(self, code: str) -> int:
        return len(self._rooms.get(code, set()))


manager = ConnectionManager()
