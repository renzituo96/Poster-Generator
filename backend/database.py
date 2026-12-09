"""SQLite persistence layer enforcing unidirectional 4-state machine and zombie cleanup."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from typing import Any

from backend.config import DB_PATH, ZOMBIE_TIMEOUT_SEC
from backend.schemas import TaskResponse, TaskStage, TaskStatus

ALLOWED_TRANSITIONS: dict[TaskStatus, set[TaskStatus]] = {
    "queued": {"running", "failed"},
    "running": {"succeeded", "failed"},
    "succeeded": set(),
    "failed": set(),
}


class TaskDatabase:
    """Thread-safe SQLite store for generation tasks."""

    def __init__(self, db_path: str | None = None) -> None:
        self._path = str(db_path or DB_PATH)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self._path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    task_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    params_json TEXT NOT NULL,
                    image_urls_json TEXT NOT NULL DEFAULT '[]',
                    seeds_json TEXT NOT NULL DEFAULT '[]',
                    error TEXT,
                    created_at REAL NOT NULL,
                    started_at REAL,
                    finished_at REAL,
                    duration_ms REAL
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(created_at DESC)"
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def create_task(
        self,
        task_id: str,
        task_type: str,
        params: dict[str, Any],
        *,
        status: TaskStatus = "queued",
        stage: TaskStage = "queued",
        progress: int = 0,
        image_urls: list[str] | None = None,
        seeds: list[int] | None = None,
        duration_ms: float | None = None,
        created_at: float | None = None,
        started_at: float | None = None,
        finished_at: float | None = None,
    ) -> TaskResponse:
        now = created_at if created_at is not None else time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO tasks (
                    task_id, task_type, status, stage, progress,
                    params_json, image_urls_json, seeds_json, error,
                    created_at, started_at, finished_at, duration_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    task_type,
                    status,
                    stage,
                    progress,
                    json.dumps(params, ensure_ascii=False),
                    json.dumps(image_urls or [], ensure_ascii=False),
                    json.dumps(seeds or []),
                    None,
                    now,
                    started_at,
                    finished_at,
                    duration_ms,
                ),
            )
            self._conn.commit()
        row = self.get_task(task_id)
        assert row is not None
        return row

    def transition_task(
        self,
        task_id: str,
        new_status: TaskStatus,
        *,
        stage: TaskStage | None = None,
        progress: int | None = None,
        image_urls: list[str] | None = None,
        seeds: list[int] | None = None,
        error: str | None = None,
        started_at: float | None = None,
        finished_at: float | None = None,
        duration_ms: float | None = None,
    ) -> TaskResponse:
        """Advance task status strictly following the unidirectional state machine."""
        with self._lock:
            cur = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            if cur is None:
                raise KeyError(f"Task not found: {task_id}")
            current_status: TaskStatus = cur["status"]
            if new_status != current_status and new_status not in ALLOWED_TRANSITIONS[current_status]:
                raise ValueError(f"Illegal state transition: {current_status} -> {new_status}")

            next_stage = stage or cur["stage"]
            next_progress = progress if progress is not None else cur["progress"]
            next_urls = (
                json.dumps(image_urls, ensure_ascii=False)
                if image_urls is not None
                else cur["image_urls_json"]
            )
            next_seeds = json.dumps(seeds) if seeds is not None else cur["seeds_json"]
            next_error = error if error is not None else cur["error"]
            next_started = started_at if started_at is not None else cur["started_at"]
            next_finished = finished_at if finished_at is not None else cur["finished_at"]
            next_duration = duration_ms if duration_ms is not None else cur["duration_ms"]

            self._conn.execute(
                """
                UPDATE tasks
                SET status = ?, stage = ?, progress = ?,
                    image_urls_json = ?, seeds_json = ?, error = ?,
                    started_at = ?, finished_at = ?, duration_ms = ?
                WHERE task_id = ?
                """,
                (
                    new_status,
                    next_stage,
                    next_progress,
                    next_urls,
                    next_seeds,
                    next_error,
                    next_started,
                    next_finished,
                    next_duration,
                    task_id,
                ),
            )
            self._conn.commit()

        updated = self.get_task(task_id)
        assert updated is not None
        return updated

    def update_progress(self, task_id: str, progress: int, stage: TaskStage) -> None:
        """Update live sampling/decoding progress while keeping status='running'."""
        with self._lock:
            self._conn.execute(
                "UPDATE tasks SET progress = ?, stage = ? WHERE task_id = ? AND status = 'running'",
                (max(0, min(100, int(progress))), stage, task_id),
            )
            self._conn.commit()

    def cleanup_zombie_tasks(self, timeout_sec: int = ZOMBIE_TIMEOUT_SEC) -> int:
        """Mark stale 'running' tasks older than `timeout_sec` as 'failed' on startup."""
        cutoff = time.time() - timeout_sec
        now = time.time()
        with self._lock:
            cursor = self._conn.execute(
                """
                UPDATE tasks
                SET status = 'failed',
                    stage = 'failed',
                    error = 'Zombie task timeout: process restarted or exceeded max runtime',
                    finished_at = ?
                WHERE status = 'running' AND (started_at IS NULL OR started_at < ?)
                """,
                (now, cutoff),
            )
            self._conn.commit()
            return cursor.rowcount

    def get_task(self, task_id: str) -> TaskResponse | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return self._row_to_model(row) if row else None

    def list_tasks(
        self,
        *,
        status: str | None = None,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[TaskResponse], int]:
        clauses: list[str] = []
        args: list[Any] = []
        if status and status in ("queued", "running", "succeeded", "failed"):
            clauses.append("status = ?")
            args.append(status)
        if query:
            clauses.append("(task_id LIKE ? OR params_json LIKE ?)")
            like_val = f"%{query}%"
            args.extend([like_val, like_val])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            total = self._conn.execute(f"SELECT COUNT(*) FROM tasks {where}", args).fetchone()[0]
            rows = self._conn.execute(
                f"SELECT * FROM tasks {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
                [*args, limit, offset],
            ).fetchall()
        return [self._row_to_model(r) for r in rows], int(total)

    @staticmethod
    def _row_to_model(row: sqlite3.Row) -> TaskResponse:
        return TaskResponse(
            task_id=row["task_id"],
            task_type=row["task_type"],
            status=row["status"],
            stage=row["stage"],
            progress=row["progress"],
            queue_position=0,
            params=json.loads(row["params_json"]),
            image_urls=json.loads(row["image_urls_json"]),
            seeds=json.loads(row["seeds_json"]),
            error=row["error"],
            created_at=row["created_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            duration_ms=row["duration_ms"],
        )
