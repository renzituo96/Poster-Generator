"""Thread-safe WebSocket manager pushing task progress updates to subscribed clients."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

from fastapi import WebSocket


class WsManager:
    """Manages per-task WebSocket subscribers and broadcasts JSON state snapshots."""

    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, task_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[task_id].add(websocket)

    async def disconnect(self, task_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            subs = self._connections.get(task_id)
            if subs:
                subs.discard(websocket)
                if not subs:
                    self._connections.pop(task_id, None)

    async def broadcast(self, task_id: str, payload: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._connections.get(task_id, ()))
        if not targets:
            return
        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                subs = self._connections.get(task_id)
                if subs:
                    for ws in dead:
                        subs.discard(ws)
                    if not subs:
                        self._connections.pop(task_id, None)

    def broadcast_from_thread(self, task_id: str, payload: dict[str, Any]) -> None:
        """Schedule WebSocket broadcast safely from the worker inference thread."""
        if self._loop is None or self._loop.is_closed():
            return
        asyncio.run_coroutine_threadsafe(self.broadcast(task_id, payload), self._loop)
