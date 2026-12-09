"""Prometheus instrumentation and rolling in-memory telemetry for Grafana-aligned UI."""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Any

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

HTTP_REQUESTS_TOTAL = Counter(
    "poster_http_requests_total",
    "Total HTTP requests handled by poster backend",
    ["method", "path", "status"],
)

HTTP_REQUEST_DURATION = Histogram(
    "poster_http_request_duration_seconds",
    "HTTP request latency seconds",
    ["method", "path"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
)

TASK_DURATION_SECONDS = Histogram(
    "poster_task_duration_seconds",
    "Poster generation inference latency seconds",
    ["task_type", "status"],
    buckets=(1.0, 3.0, 5.0, 8.0, 10.0, 15.0, 25.0, 40.0, 60.0, 90.0),
)

POSTER_QUEUE_LENGTH = Gauge(
    "poster_queue_length",
    "Current number of tasks waiting in asyncio.Queue",
)

POSTER_GPU_TEMP_C = Gauge(
    "poster_gpu_temp_celsius",
    "Current GPU temperature in Celsius",
)

POSTER_GPU_MEM_USED_MB = Gauge(
    "poster_gpu_memory_used_mb",
    "Current GPU memory used in MiB",
)

POSTER_GPU_UTIL_PCT = Gauge(
    "poster_gpu_utilization_percent",
    "Current GPU compute utilization percent",
)


class TelemetryStore:
    """Maintains rolling time-series snapshots and 5 alert rules alongside Prometheus metrics."""

    def __init__(self, max_points: int = 30) -> None:
        self._lock = threading.Lock()
        self._max_points = max_points
        self._req_events: deque[tuple[float, bool]] = deque(maxlen=2000)
        self._task_events: deque[tuple[float, float, bool]] = deque(maxlen=500)
        self._series: deque[dict[str, Any]] = deque(maxlen=max_points)
        self._last_gpu: dict[str, Any] = {
            "name": "NVIDIA GPU",
            "gpu_util": 0,
            "mem_used_mb": 0,
            "mem_total_mb": 8151,
            "mem_percent": 0.0,
            "temp_c": 0,
            "available": False,
        }
        self._queue_len = 0

    def record_http(self, method: str, path: str, status_code: int, duration_s: float) -> None:
        norm_path = path
        if norm_path.startswith("/api/tasks/") and len(norm_path) > len("/api/tasks/"):
            norm_path = "/api/tasks/{id}"
        HTTP_REQUESTS_TOTAL.labels(method=method, path=norm_path, status=str(status_code)).inc()
        HTTP_REQUEST_DURATION.labels(method=method, path=norm_path).observe(duration_s)
        with self._lock:
            self._req_events.append((time.time(), status_code >= 500))

    def record_task(self, task_type: str, status: str, duration_s: float) -> None:
        TASK_DURATION_SECONDS.labels(task_type=task_type, status=status).observe(duration_s)
        with self._lock:
            self._task_events.append((time.time(), duration_s, status == "failed"))

    def sample_system(self, gpu_snap: dict[str, Any], queue_len: int) -> None:
        POSTER_QUEUE_LENGTH.set(queue_len)
        POSTER_GPU_TEMP_C.set(gpu_snap.get("temp_c", 0))
        POSTER_GPU_MEM_USED_MB.set(gpu_snap.get("mem_used_mb", 0))
        POSTER_GPU_UTIL_PCT.set(gpu_snap.get("gpu_util", 0))

        now = time.time()
        with self._lock:
            self._last_gpu = gpu_snap
            self._queue_len = queue_len

            cutoff_1m = now - 60.0
            reqs_1m = [e for e in self._req_events if e[0] >= cutoff_1m]
            err_1m = sum(1 for e in reqs_1m if e[1])

            durs = sorted(t[1] for t in self._task_events)
            p50 = self._percentile(durs, 50)
            p95 = self._percentile(durs, 95)

            self._series.append(
                {
                    "ts": time.strftime("%H:%M:%S", time.localtime(now)),
                    "req_per_min": len(reqs_1m),
                    "err_per_min": err_1m,
                    "p50_s": round(p50, 2),
                    "p95_s": round(p95, 2),
                    "queue_len": queue_len,
                    "gpu_util": gpu_snap.get("gpu_util", 0),
                    "mem_pct": gpu_snap.get("mem_percent", 0.0),
                    "temp_c": gpu_snap.get("temp_c", 0),
                }
            )

    @staticmethod
    def _percentile(sorted_vals: list[float], pct: float) -> float:
        if not sorted_vals:
            return 0.0
        idx = int(math.ceil((pct / 100.0) * len(sorted_vals))) - 1
        idx = max(0, min(len(sorted_vals) - 1, idx))
        return float(sorted_vals[idx])

    def summary(self, queue_max: int, recent_logs: list[str]) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            reqs_1m = [e for e in self._req_events if e[0] >= now - 60.0]
            reqs_10m = [e for e in self._req_events if e[0] >= now - 600.0]
            tasks_10m = [t for t in self._task_events if t[0] >= now - 600.0]
            all_durs = sorted(t[1] for t in self._task_events)
            p50_s = round(self._percentile(all_durs, 50), 2)
            p95_s = round(self._percentile(all_durs, 95), 2)
            failed_10m = sum(1 for t in tasks_10m if t[2])
            fail_rate_pct = round((failed_10m / len(tasks_10m)) * 100.0, 1) if tasks_10m else 0.0
            gpu = dict(self._last_gpu)
            qlen = self._queue_len
            series = list(self._series)

        alerts = [
            {
                "name": "队列 > 10",
                "window": "持续 2 min",
                "firing": qlen > 10,
                "status": "告警" if qlen > 10 else "正常",
            },
            {
                "name": "p95 > 60s",
                "window": "持续 5 min",
                "firing": p95_s > 60.0,
                "status": "告警" if p95_s > 60.0 else "正常",
            },
            {
                "name": "显存 > 90%",
                "window": "持续 1 min",
                "firing": gpu.get("mem_percent", 0.0) > 90.0,
                "status": "告警" if gpu.get("mem_percent", 0.0) > 90.0 else "正常",
            },
            {
                "name": "温度 > 80℃",
                "window": "持续 30 s",
                "firing": gpu.get("temp_c", 0) > 80,
                "status": "告警" if gpu.get("temp_c", 0) > 80 else "正常",
            },
            {
                "name": "失败率 > 5%",
                "window": "持续 10 min",
                "firing": fail_rate_pct > 5.0 and len(tasks_10m) >= 5,
                "status": "告警" if (fail_rate_pct > 5.0 and len(tasks_10m) >= 5) else "正常",
            },
        ]

        return {
            "queue_len": qlen,
            "queue_max": queue_max,
            "req_per_min": len(reqs_1m),
            "req_10m": len(reqs_10m),
            "p50_s": p50_s,
            "p95_s": p95_s,
            "fail_rate_pct": fail_rate_pct,
            "gpu": gpu,
            "alerts": alerts,
            "series": series,
            "recent_logs": recent_logs,
        }

    @staticmethod
    def prometheus_payload() -> tuple[bytes, str]:
        return generate_latest(), CONTENT_TYPE_LATEST
