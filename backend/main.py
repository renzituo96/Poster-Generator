"""FastAPI application entrypoint for the campus poster generation service."""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.cache import PosterCache
from backend.config import OUTPUTS_DIR, QUEUE_MAX_SIZE, ensure_directories
from backend.database import TaskDatabase
from backend.gpu_monitor import GpuMonitor
from backend.logging_config import get_recent_logs, log_event, setup_logging
from backend.metrics import TelemetryStore
from backend.queue_worker import QueueManager
from backend.schemas import (
    Img2ImgRequest,
    LoraInfo,
    TaskListResponse,
    TaskResponse,
    TaskSubmitResponse,
    Txt2ImgRequest,
)
from backend.sd_engine import SdEngine
from backend.ws_manager import WsManager


class AppState:
    """Container holding singleton backend components."""

    def __init__(self) -> None:
        ensure_directories()
        self.logger = setup_logging()
        self.db = TaskDatabase()
        self.cache = PosterCache()
        self.gpu = GpuMonitor()
        self.telemetry = TelemetryStore()
        self.ws = WsManager()
        self.engine = SdEngine()
        self.queue_mgr = QueueManager(
            db=self.db,
            engine=self.engine,
            cache=self.cache,
            ws=self.ws,
            telemetry=self.telemetry,
            logger=self.logger,
            max_size=QUEUE_MAX_SIZE,
        )
        self._sampler_task: asyncio.Task[None] | None = None

    async def sampler_loop(self) -> None:
        while True:
            snap = self.gpu.snapshot()
            self.telemetry.sample_system(snap, self.queue_mgr.queue_length())
            await asyncio.sleep(2.0)


state = AppState()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    zombies = state.db.cleanup_zombie_tasks()
    if zombies:
        log_event(state.logger, logging.WARNING, "zombie_tasks_cleaned", count=zombies)

    await asyncio.to_thread(state.engine.load)
    loop = asyncio.get_running_loop()
    state.queue_mgr.start(loop)
    state.telemetry.sample_system(state.gpu.snapshot(), 0)
    state._sampler_task = loop.create_task(state.sampler_loop(), name="gpu-sampler")
    log_event(
        state.logger,
        logging.INFO,
        "service_started",
        device=state.engine.device,
        cache_backend=state.cache.backend_name,
    )
    try:
        yield
    finally:
        if state._sampler_task and not state._sampler_task.done():
            state._sampler_task.cancel()
        await state.queue_mgr.stop()
        state.gpu.shutdown()
        state.db.close()


app = FastAPI(
    title="校园活动海报自动生成系统",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def metrics_and_error_middleware(request: Request, call_next: Any) -> Response:
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except HTTPException:
        raise
    except Exception as exc:
        duration_s = time.perf_counter() - start
        state.telemetry.record_http(request.method, request.url.path, 500, duration_s)
        log_event(state.logger, logging.ERROR, "unhandled_exception", path=request.url.path, error=str(exc))
        return JSONResponse(
            status_code=500,
            content={"code": "INTERNAL_ERROR", "message": str(exc)},
        )
    duration_s = time.perf_counter() - start
    if not request.url.path.startswith("/outputs"):
        state.telemetry.record_http(request.method, request.url.path, response.status_code, duration_s)
    return response


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "model_loaded": state.engine.is_loaded,
        "device": state.engine.device,
        "cache_backend": state.cache.backend_name,
        "queue_len": state.queue_mgr.queue_length(),
        "queue_max": QUEUE_MAX_SIZE,
        "gpu": state.gpu.snapshot(),
    }


@app.get("/api/loras", response_model=list[LoraInfo])
async def list_loras() -> list[LoraInfo]:
    return state.engine.list_loras()


@app.post("/api/txt2img", status_code=202, response_model=TaskSubmitResponse)
async def submit_txt2img(req: Txt2ImgRequest) -> TaskSubmitResponse:
    task_id, status, pos, cached = await state.queue_mgr.submit("txt2img", req.model_dump())
    return TaskSubmitResponse(
        task_id=task_id,
        status=status,  # type: ignore[arg-type]
        queue_position=pos,
        cached=cached,
        message="Cache hit" if cached else "Task queued for generation",
    )


@app.post("/api/img2img", status_code=202, response_model=TaskSubmitResponse)
async def submit_img2img(req: Img2ImgRequest) -> TaskSubmitResponse:
    task_id, status, pos, cached = await state.queue_mgr.submit("img2img", req.model_dump())
    return TaskSubmitResponse(
        task_id=task_id,
        status=status,  # type: ignore[arg-type]
        queue_position=pos,
        cached=cached,
        message="Cache hit" if cached else "Img2img task queued",
    )


@app.get("/api/tasks/{task_id}", response_model=TaskResponse)
async def get_task(task_id: str) -> TaskResponse:
    task = state.db.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail={"code": "TASK_NOT_FOUND", "message": f"Task {task_id} not found"})
    if task.status == "queued":
        task.queue_position = state.queue_mgr.queue_position(task_id)
    return task


@app.get("/api/tasks", response_model=TaskListResponse)
async def list_tasks(
    status: str | None = Query(None),
    q: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> TaskListResponse:
    items, total = state.db.list_tasks(status=status, query=q, limit=limit, offset=offset)
    for item in items:
        if item.status == "queued":
            item.queue_position = state.queue_mgr.queue_position(item.task_id)
    return TaskListResponse(items=items, total=total)


@app.websocket("/ws/tasks/{task_id}")
async def ws_task_progress(websocket: WebSocket, task_id: str) -> None:
    await state.ws.connect(task_id, websocket)
    try:
        current = state.db.get_task(task_id)
        if current is None:
            await websocket.send_json({"error": "TASK_NOT_FOUND", "task_id": task_id})
            await websocket.close(code=4404)
            return

        payload = current.model_dump()
        if current.status == "queued":
            payload["queue_position"] = state.queue_mgr.queue_position(task_id)
        await websocket.send_json(payload)

        if current.status in ("succeeded", "failed"):
            await websocket.close(code=1000)
            return

        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await state.ws.disconnect(task_id, websocket)


@app.get("/metrics")
async def prometheus_metrics() -> Response:
    data, content_type = state.telemetry.prometheus_payload()
    return Response(content=data, media_type=content_type)


@app.get("/api/monitor/summary")
async def monitor_summary() -> dict[str, Any]:
    return state.telemetry.summary(QUEUE_MAX_SIZE, get_recent_logs(limit=8))


app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")
