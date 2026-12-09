"""Bounded asyncio.Queue (maxsize=8) and single GPU worker coroutine."""

from __future__ import annotations

import asyncio
import logging
import random
import time
import uuid
from typing import Any

from fastapi import HTTPException

from backend.cache import PosterCache
from backend.config import CANDIDATES_DIR, QUEUE_MAX_SIZE
from backend.database import TaskDatabase
from backend.logging_config import log_event
from backend.metrics import TelemetryStore
from backend.sd_engine import SdEngine
from backend.ws_manager import WsManager


class QueueManager:
    """Serializes GPU inference via a single worker consuming a bounded queue."""

    def __init__(
        self,
        db: TaskDatabase,
        engine: SdEngine,
        cache: PosterCache,
        ws: WsManager,
        telemetry: TelemetryStore,
        logger: logging.Logger,
        max_size: int = QUEUE_MAX_SIZE,
    ) -> None:
        self.db = db
        self.engine = engine
        self.cache = cache
        self.ws = ws
        self.telemetry = telemetry
        self.logger = logger
        self.max_size = max_size
        self.queue: asyncio.Queue[tuple[str, str, dict[str, Any], str]] = asyncio.Queue(maxsize=max_size)
        self._pending_ids: list[str] = []
        self._worker_task: asyncio.Task[None] | None = None
        self._running_task_id: str | None = None

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self.ws.set_loop(loop)
        if self._worker_task is None or self._worker_task.done():
            self._worker_task = loop.create_task(self._worker_loop(), name="gpu-worker")

    async def stop(self) -> None:
        if self._worker_task and not self._worker_task.done():
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass

    def queue_length(self) -> int:
        return self.queue.qsize()

    def queue_position(self, task_id: str) -> int:
        try:
            return self._pending_ids.index(task_id) + 1
        except ValueError:
            return 0

    async def submit(self, task_type: str, raw_params: dict[str, Any]) -> tuple[str, str, int, bool]:
        """Validate, check cache, persist task, and enqueue without running inference here."""
        params = dict(raw_params)
        explicit_seed = params.get("seed") is not None
        if not explicit_seed:
            params["seed"] = random.randint(1000, 99999999)

        cache_key = self.cache.build_key(task_type, params)
        if explicit_seed:
            cached = self.cache.get(cache_key)
            if cached is not None:
                task_id = self._new_task_id()
                now = time.time()
                self.db.create_task(
                    task_id,
                    task_type,
                    params,
                    status="succeeded",
                    stage="succeeded",
                    progress=100,
                    image_urls=cached["image_urls"],
                    seeds=cached["seeds"],
                    duration_ms=1.0,
                    created_at=now,
                    started_at=now,
                    finished_at=now,
                )
                log_event(self.logger, logging.INFO, "cache_hit", task_id=task_id, duration_ms=1.0)
                return task_id, "succeeded", 0, True

        if self.queue.full():
            log_event(self.logger, logging.WARNING, "queue_full_rejected", queue_len=self.queue.qsize())
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "QUEUE_FULL",
                    "message": f"Task queue is full ({self.max_size}/{self.max_size}). Please retry shortly.",
                },
            )

        task_id = self._new_task_id()
        self.db.create_task(task_id, task_type, params, status="queued", stage="queued", progress=0)
        self._pending_ids.append(task_id)
        pos = len(self._pending_ids)
        try:
            self.queue.put_nowait((task_id, task_type, params, cache_key))
        except asyncio.QueueFull as exc:
            if task_id in self._pending_ids:
                self._pending_ids.remove(task_id)
            self.db.transition_task(task_id, "failed", stage="failed", error="Queue capacity exceeded")
            raise HTTPException(
                status_code=409,
                detail={"code": "QUEUE_FULL", "message": "Task queue is full. Please retry shortly."},
            ) from exc

        log_event(
            self.logger,
            logging.INFO,
            "task_enqueued",
            task_id=task_id,
            task_type=task_type,
            queue_pos=pos,
        )
        return task_id, "queued", pos, False

    async def _worker_loop(self) -> None:
        """Sole GPU consumer processing one inference task at a time."""
        log_event(self.logger, logging.INFO, "gpu_worker_started")
        while True:
            task_id, task_type, params, cache_key = await self.queue.get()
            if task_id in self._pending_ids:
                self._pending_ids.remove(task_id)
            self._running_task_id = task_id

            started_at = time.time()
            try:
                running_task = self.db.transition_task(
                    task_id,
                    "running",
                    stage="sampling",
                    progress=5,
                    started_at=started_at,
                )
                await self.ws.broadcast(task_id, running_task.model_dump())
                log_event(self.logger, logging.INFO, "task_running", task_id=task_id, task_type=task_type)

                # Notify waiting queued tasks of updated queue positions.
                for idx, pending_id in enumerate(list(self._pending_ids)):
                    pending = self.db.get_task(pending_id)
                    if pending:
                        data = pending.model_dump()
                        data["queue_position"] = idx + 1
                        await self.ws.broadcast(pending_id, data)

                def on_progress(pct: int, stage: str, step_done: int, total_steps: int) -> None:
                    self.db.update_progress(task_id, pct, stage)  # type: ignore[arg-type]
                    snapshot = self.db.get_task(task_id)
                    if snapshot:
                        payload = snapshot.model_dump()
                        payload["step_done"] = step_done
                        payload["total_steps"] = total_steps
                        self.ws.broadcast_from_thread(task_id, payload)

                image_urls, seeds = await asyncio.to_thread(
                    self.engine.generate,
                    task_id=task_id,
                    task_type=task_type,
                    params=params,
                    out_dir=CANDIDATES_DIR,
                    progress_cb=on_progress,
                )

                finished_at = time.time()
                duration_ms = (finished_at - started_at) * 1000.0
                done_task = self.db.transition_task(
                    task_id,
                    "succeeded",
                    stage="succeeded",
                    progress=100,
                    image_urls=image_urls,
                    seeds=seeds,
                    finished_at=finished_at,
                    duration_ms=round(duration_ms, 2),
                )
                self.cache.set(cache_key, {"image_urls": image_urls, "seeds": seeds})
                self.telemetry.record_task(task_type, "succeeded", duration_ms / 1000.0)
                await self.ws.broadcast(task_id, done_task.model_dump())
                log_event(
                    self.logger,
                    logging.INFO,
                    "task_succeeded",
                    task_id=task_id,
                    duration_ms=duration_ms,
                    num_images=len(image_urls),
                )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                finished_at = time.time()
                duration_ms = (finished_at - started_at) * 1000.0
                err_msg = f"{type(exc).__name__}: {exc}"
                try:
                    failed_task = self.db.transition_task(
                        task_id,
                        "failed",
                        stage="failed",
                        error=err_msg,
                        finished_at=finished_at,
                        duration_ms=round(duration_ms, 2),
                    )
                    await self.ws.broadcast(task_id, failed_task.model_dump())
                except Exception:
                    pass
                self.telemetry.record_task(task_type, "failed", duration_ms / 1000.0)
                log_event(
                    self.logger,
                    logging.ERROR,
                    "task_failed",
                    task_id=task_id,
                    duration_ms=duration_ms,
                    error=err_msg,
                )
            finally:
                self._running_task_id = None
                self.queue.task_done()

    @staticmethod
    def _new_task_id() -> str:
        stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime())
        suffix = uuid.uuid4().hex[:4]
        return f"t_{stamp}_{suffix}"
