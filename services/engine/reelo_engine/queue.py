from __future__ import annotations

import gc
import json
import logging
import queue
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from reelo_engine.db import get_db

logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def default_cleanup_gpu() -> None:
    """Release Python and CUDA memory after a GPU job completes or fails."""
    gc.collect()
    try:
        import torch  # type: ignore[import-not-found]

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


class JobQueue:
    """Persistent SQLite-backed job queue enforcing max_gpu_concurrency = 1."""

    max_gpu_concurrency: int = 1

    def __init__(
        self,
        db_path: Path,
        cleanup_gpu: Callable[[], None] | None = None,
    ) -> None:
        self.db_path = Path(db_path)
        self._cleanup_gpu = cleanup_gpu or default_cleanup_gpu
        self._handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {}
        self._gpu_queue: queue.Queue[str | None] = queue.Queue()
        self._cpu_queue: queue.Queue[str | None] = queue.Queue()
        self._gpu_thread: threading.Thread | None = None
        self._cpu_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._state_lock = threading.Lock()
        self._idle_cond = threading.Condition(self._state_lock)
        self._in_flight = 0
        self._started = False
        self._cancelled_jobs: set[str] = set()
        self._local = threading.local()

    def register_handler(
        self,
        job_type: str,
        fn: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> None:
        self._handlers[job_type] = fn

    def start(self) -> None:
        with self._state_lock:
            if self._started:
                return
            self._stop_event.clear()
            # Clean up any stale running/queued jobs left behind by a previous closed session.
            conn = get_db(self.db_path)
            try:
                conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'cancelled',
                        error = COALESCE(error, 'Dihentikan karena aplikasi ditutup/restart.'),
                        updated_at = ?
                    WHERE status IN ('running', 'queued')
                    """,
                    (_utc_now(),),
                )
                conn.commit()
            finally:
                conn.close()
            self._gpu_thread = threading.Thread(
                target=self._worker_loop,
                args=(self._gpu_queue, True),
                name="reelo-gpu-worker",
                daemon=True,
            )
            self._cpu_thread = threading.Thread(
                target=self._worker_loop,
                args=(self._cpu_queue, False),
                name="reelo-cpu-worker",
                daemon=True,
            )
            self._gpu_thread.start()
            self._cpu_thread.start()
            self._started = True

    def stop(self) -> None:
        with self._state_lock:
            if not self._started:
                return
            self._stop_event.set()
            self._gpu_queue.put(None)
            self._cpu_queue.put(None)
            gpu_thread = self._gpu_thread
            cpu_thread = self._cpu_thread
            self._started = False

        if gpu_thread is not None:
            gpu_thread.join(timeout=5.0)
        if cpu_thread is not None:
            cpu_thread.join(timeout=5.0)

    def enqueue(
        self,
        job_type: str,
        payload: dict[str, Any],
        requires_gpu: bool = True,
    ) -> str:
        job_id = str(uuid.uuid4())
        now = _utc_now()
        conn = get_db(self.db_path)
        try:
            conn.execute(
                """
                INSERT INTO jobs (
                    id, job_type, status, requires_gpu, payload_json,
                    result_json, error, progress, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, NULL, NULL, 0.0, ?, ?)
                """,
                (
                    job_id,
                    job_type,
                    "queued",
                    1 if requires_gpu else 0,
                    json.dumps(payload),
                    now,
                    now,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        with self._idle_cond:
            self._in_flight += 1

        if requires_gpu:
            self._gpu_queue.put(job_id)
        else:
            self._cpu_queue.put(job_id)
        return job_id

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        conn = get_db(self.db_path)
        try:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            return self._row_to_dict(row)
        finally:
            conn.close()

    def list_jobs(self) -> list[dict[str, Any]]:
        conn = get_db(self.db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC"
            ).fetchall()
            return [self._row_to_dict(row) for row in rows]
        finally:
            conn.close()

    def current_job_id(self) -> str | None:
        """Return the job_id currently executing on this worker thread, if any."""
        return getattr(self._local, "job_id", None)

    def is_cancelled(self, job_id: str) -> bool:
        """Return True if the job has been marked cancelled."""
        with self._state_lock:
            if job_id in self._cancelled_jobs:
                return True
        job = self.get_job(job_id)
        return job is not None and job.get("status") == "cancelled"

    def update_progress(
        self,
        job_id: str,
        progress: float,
        message: str | None = None,
    ) -> None:
        """Update job progress clamped to [0.0, 1.0] and optional stage message."""
        clamped = round(max(0.0, min(1.0, float(progress))), 4)
        now = _utc_now()
        conn = get_db(self.db_path)
        try:
            row = conn.execute(
                "SELECT status, result_json FROM jobs WHERE id = ?",
                (job_id,),
            ).fetchone()
            if row is None:
                return
            if row["status"] in ("completed", "failed", "cancelled"):
                return

            if message is not None:
                existing: dict[str, Any] = {}
                if row["result_json"]:
                    try:
                        parsed = json.loads(row["result_json"])
                        if isinstance(parsed, dict):
                            existing = parsed
                    except json.JSONDecodeError:
                        existing = {}
                existing["message"] = str(message)
                conn.execute(
                    """
                    UPDATE jobs
                    SET progress = ?, result_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (clamped, json.dumps(existing), now, job_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE jobs
                    SET progress = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (clamped, now, job_id),
                )
            conn.commit()
        finally:
            conn.close()

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        """Mark a queued or running job as cancelled and return the updated job dict."""
        job = self.get_job(job_id)
        if job is None:
            raise KeyError(f"Job not found: {job_id}")

        if job["status"] in ("queued", "running"):
            with self._state_lock:
                self._cancelled_jobs.add(job_id)
            now = _utc_now()
            conn = get_db(self.db_path)
            try:
                conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'cancelled', updated_at = ?
                    WHERE id = ? AND status IN ('queued', 'running')
                    """,
                    (now, job_id),
                )
                conn.commit()
            finally:
                conn.close()

        updated = self.get_job(job_id)
        if updated is None:
            raise KeyError(f"Job not found: {job_id}")
        return updated

    def wait_until_idle(self, timeout: float = 10.0) -> None:
        deadline = time.monotonic() + timeout
        with self._idle_cond:
            while self._in_flight > 0:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(
                        f"JobQueue still has {self._in_flight} in-flight job(s) after {timeout}s"
                    )
                self._idle_cond.wait(timeout=remaining)

    def _worker_loop(
        self,
        work_queue: queue.Queue[str | None],
        is_gpu_worker: bool,
    ) -> None:
        while True:
            job_id = work_queue.get()
            if job_id is None:
                work_queue.task_done()
                return
            try:
                self._execute_job(job_id, is_gpu_worker=is_gpu_worker)
            finally:
                work_queue.task_done()

    def _execute_job(self, job_id: str, is_gpu_worker: bool) -> None:
        self._local.job_id = job_id
        try:
            job = self.get_job(job_id)
            if job is None:
                return
            if job["status"] == "cancelled" or self.is_cancelled(job_id):
                return

            self._update_job(job_id, status="running", progress=0.0)
            handler = self._handlers.get(job["job_type"])
            if handler is None:
                raise KeyError(f"No handler registered for job type: {job['job_type']}")

            result = handler(job["payload"])
            if self.is_cancelled(job_id):
                return
            self._update_job(
                job_id,
                status="completed",
                result=result if result is not None else {},
                progress=1.0,
            )
        except Exception as exc:
            if not self.is_cancelled(job_id):
                self._update_job(
                    job_id,
                    status="failed",
                    error=f"{type(exc).__name__}: {exc}",
                )
        finally:
            self._local.job_id = None
            with self._state_lock:
                self._cancelled_jobs.discard(job_id)
            if is_gpu_worker:
                try:
                    self._cleanup_gpu()
                except Exception:
                    logger.exception("GPU cleanup failed after job %s", job_id)
            with self._idle_cond:
                self._in_flight = max(0, self._in_flight - 1)
                self._idle_cond.notify_all()

    def _update_job(
        self,
        job_id: str,
        *,
        status: str,
        result: dict[str, Any] | None = None,
        error: str | None = None,
        progress: float | None = None,
    ) -> None:
        now = _utc_now()
        conn = get_db(self.db_path)
        try:
            fields = ["status = ?", "updated_at = ?"]
            params: list[Any] = [status, now]
            if result is not None:
                fields.append("result_json = ?")
                params.append(json.dumps(result))
            if error is not None:
                fields.append("error = ?")
                params.append(error)
            if progress is not None:
                fields.append("progress = ?")
                params.append(progress)
            params.append(job_id)
            conn.execute(
                f"UPDATE jobs SET {', '.join(fields)} WHERE id = ?",
                tuple(params),
            )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _row_to_dict(row: Any) -> dict[str, Any]:
        return {
            "id": row["id"],
            "job_type": row["job_type"],
            "status": row["status"],
            "requires_gpu": bool(row["requires_gpu"]),
            "payload": json.loads(row["payload_json"]) if row["payload_json"] else {},
            "result": json.loads(row["result_json"]) if row["result_json"] else None,
            "error": row["error"],
            "progress": float(row["progress"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
