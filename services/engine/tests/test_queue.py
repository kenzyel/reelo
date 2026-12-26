from __future__ import annotations

import threading
import time
from pathlib import Path

from fastapi.testclient import TestClient

from reelo_engine.db import get_db, init_db
from reelo_engine.main import create_app
from reelo_engine.queue import JobQueue


def test_init_db_creates_wal_mode_and_all_tables(tmp_path: Path) -> None:
    db_path = tmp_path / "reelo.db"
    init_db(db_path)

    conn = get_db(db_path)
    try:
        journal_mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert str(journal_mode).lower() == "wal"

        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        table_names = {row["name"] for row in rows}
        expected_tables = {
            "projects",
            "settings",
            "jobs",
            "transcripts",
            "clips",
            "affiliate_items",
            "affiliate_blueprints",
        }
        assert expected_tables.issubset(table_names)
    finally:
        conn.close()


def test_gpu_jobs_run_strictly_sequentially_and_cleanup_on_error(tmp_path: Path) -> None:
    db_path = tmp_path / "reelo.db"
    init_db(db_path)
    events: list[str] = []
    active_gpu = 0
    max_concurrent = 0
    lock = threading.Lock()

    def cleanup() -> None:
        events.append("cleanup")

    def slow_gpu_job(payload: dict) -> dict:
        nonlocal active_gpu, max_concurrent
        with lock:
            active_gpu += 1
            max_concurrent = max(max_concurrent, active_gpu)
        time.sleep(0.05)
        try:
            if payload.get("fail"):
                raise RuntimeError("boom")
            return {"ok": True}
        finally:
            with lock:
                active_gpu -= 1

    q = JobQueue(db_path=db_path, cleanup_gpu=cleanup)
    q.register_handler("gpu_test", slow_gpu_job)
    q.start()
    try:
        j1_id = q.enqueue("gpu_test", {"fail": True}, requires_gpu=True)
        j2_id = q.enqueue("gpu_test", {"fail": False}, requires_gpu=True)
        q.wait_until_idle(timeout=5.0)

        j1 = q.get_job(j1_id)
        j2 = q.get_job(j2_id)
        assert max_concurrent == 1
        assert j1["status"] == "failed"
        assert "boom" in (j1["error"] or "")
        assert j2["status"] == "completed"
        assert j2["result"] == {"ok": True}
        assert events.count("cleanup") == 2

        listed = q.list_jobs()
        listed_ids = {job["id"] for job in listed}
        assert {j1_id, j2_id}.issubset(listed_ids)
    finally:
        q.stop()


def test_fastapi_ping_projects_and_jobs(tmp_path: Path) -> None:
    db_path = tmp_path / "api.db"
    app = create_app(db_path=db_path)

    with TestClient(app) as client:
        ping = client.get("/api/health/ping")
        assert ping.status_code == 200
        assert ping.json()["status"] == "ok"

        create_res = client.post(
            "/api/projects",
            json={"name": "Demo Clipper Project", "type": "clipper"},
        )
        assert create_res.status_code == 201
        created = create_res.json()
        assert created["name"] == "Demo Clipper Project"
        assert created["type"] == "clipper"
        assert "id" in created

        list_res = client.get("/api/projects")
        assert list_res.status_code == 200
        projects = list_res.json()
        assert any(p["id"] == created["id"] for p in projects)

        jobs_res = client.get("/api/jobs")
        assert jobs_res.status_code == 200
        assert isinstance(jobs_res.json(), list)

        missing_job = client.get("/api/jobs/nonexistent-job-id")
        assert missing_job.status_code == 404
