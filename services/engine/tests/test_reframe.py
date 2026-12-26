from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from reelo_engine.db import get_db, init_db
from reelo_engine.main import create_app
from reelo_engine.reframe import (
    ReframeKeyframe,
    ReframePlan,
    analyze_video_reframe,
    compute_reframe_from_faces,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def test_reframe_zero_faces_falls_back_to_center() -> None:
    frame_faces = [
        (0.0, []),
        (0.5, []),
        (1.0, []),
        (1.5, []),
    ]

    plan = compute_reframe_from_faces(
        frame_faces,
        source_width=1920,
        source_height=1080,
    )

    assert isinstance(plan, ReframePlan)
    assert plan.source_width == 1920
    assert plan.source_height == 1080
    assert plan.dominant_mode == "center"
    assert plan.crop_x_ratio == pytest.approx(0.5)
    assert plan.secondary_crop_x_ratio is None
    assert len(plan.keyframes) == 4
    for kf in plan.keyframes:
        assert isinstance(kf, ReframeKeyframe)
        assert kf.mode == "center"
        assert kf.crop_x_ratio == pytest.approx(0.5)
        assert kf.secondary_crop_x_ratio is None

    empty_plan = compute_reframe_from_faces([], source_width=1920, source_height=1080)
    assert empty_plan.dominant_mode == "center"
    assert empty_plan.crop_x_ratio == pytest.approx(0.5)
    assert empty_plan.secondary_crop_x_ratio is None
    assert empty_plan.keyframes == []


def test_reframe_single_face_tracks_with_ema_smoothing() -> None:
    # 1920x1080 frame:
    # - t=0.0: face near far-left edge (center at 5% = 96px -> clamped to 0.15)
    # - t=0.5: face jumps to right (center at 80% = 1536px -> 0.80)
    # - t=1.0: face stays at 80% -> EMA should continue moving closer to 0.80
    # - t=1.5: face near far-right edge (center at 96% -> clamped to 0.85)
    frame_faces = [
        (0.0, [(46.0, 200.0, 100.0, 100.0)]),
        (0.5, [(1486.0, 200.0, 100.0, 100.0)]),
        (1.0, [(1486.0, 200.0, 100.0, 100.0)]),
        (1.5, [(1793.2, 200.0, 100.0, 100.0)]),
    ]

    plan = compute_reframe_from_faces(
        frame_faces,
        source_width=1920,
        source_height=1080,
    )

    assert plan.dominant_mode == "single"
    assert plan.secondary_crop_x_ratio is None
    assert len(plan.keyframes) == 4
    assert all(kf.mode == "single" for kf in plan.keyframes)
    assert all(kf.secondary_crop_x_ratio is None for kf in plan.keyframes)

    # First frame clamped to [0.15, 0.85]
    assert plan.keyframes[0].crop_x_ratio == pytest.approx(0.15)
    # EMA smoothing prevents instantaneous jump to 0.80 on t=0.5
    assert 0.15 < plan.keyframes[1].crop_x_ratio < 0.80
    # Converges closer to 0.80 on t=1.0
    assert plan.keyframes[1].crop_x_ratio < plan.keyframes[2].crop_x_ratio < 0.80
    # Always clamped within [0.15, 0.85]
    for kf in plan.keyframes:
        assert 0.15 <= kf.crop_x_ratio <= 0.85


def test_reframe_two_separated_faces_selects_split_screen() -> None:
    # Two speakers in 1920x1080:
    # Left speaker center at 480px (0.25), right speaker center at 1440px (0.75)
    # Distance = 0.50 >= 0.25 -> split_screen
    # Third frame has two detections too close (< 25% width) -> single
    frame_faces = [
        (0.0, [(430.0, 200.0, 100.0, 100.0), (1390.0, 200.0, 100.0, 100.0)]),
        (0.5, [(1390.0, 200.0, 100.0, 100.0), (430.0, 200.0, 100.0, 100.0)]),
        (1.0, [(400.0, 200.0, 120.0, 120.0), (520.0, 200.0, 80.0, 80.0)]),
    ]

    plan = compute_reframe_from_faces(
        frame_faces,
        source_width=1920,
        source_height=1080,
    )

    assert plan.dominant_mode == "split_screen"
    assert plan.crop_x_ratio == pytest.approx(0.25, abs=0.01)
    assert plan.secondary_crop_x_ratio == pytest.approx(0.75, abs=0.01)

    for idx in (0, 1):
        kf = plan.keyframes[idx]
        assert kf.mode == "split_screen"
        assert kf.crop_x_ratio == pytest.approx(0.25, abs=0.01)
        assert kf.secondary_crop_x_ratio == pytest.approx(0.75, abs=0.01)

    # Close faces (<25% separation) fall back to single tracking largest face
    assert plan.keyframes[2].mode == "single"
    assert plan.keyframes[2].secondary_crop_x_ratio is None


def test_analyze_video_reframe_handles_blank_video(tmp_path: Path) -> None:
    video_path = tmp_path / "blank_chart.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(video_path), fourcc, 10.0, (320, 180))
    assert writer.isOpened()
    try:
        frame = np.zeros((180, 320, 3), dtype=np.uint8)
        for _ in range(10):
            writer.write(frame)
    finally:
        writer.release()

    plan = analyze_video_reframe(video_path, sample_fps=2.0)
    assert plan.source_width == 320
    assert plan.source_height == 180
    assert plan.dominant_mode == "center"
    assert plan.crop_x_ratio == pytest.approx(0.5)
    assert len(plan.keyframes) >= 1
    assert all(kf.mode == "center" for kf in plan.keyframes)


def test_reframe_endpoints_enqueue_and_persist_plan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "reelo.db"
    init_db(db_path)

    media_path = tmp_path / "podcast.mp4"
    media_path.write_bytes(b"fake-video")

    project_id = str(uuid.uuid4())
    empty_project_id = str(uuid.uuid4())
    now = _utc_now()

    conn = get_db(db_path)
    try:
        conn.execute(
            """
            INSERT INTO projects (
                id, name, type, source_url, source_path,
                status, metadata_json, created_at, updated_at
            )
            VALUES (?, ?, 'clipper', NULL, ?, 'ingested', '{}', ?, ?)
            """,
            (project_id, "Podcast Project", str(media_path), now, now),
        )
        conn.execute(
            """
            INSERT INTO projects (
                id, name, type, source_url, source_path,
                status, metadata_json, created_at, updated_at
            )
            VALUES (?, ?, 'clipper', NULL, NULL, 'created', '{}', ?, ?)
            """,
            (empty_project_id, "No Media Project", now, now),
        )
        conn.commit()
    finally:
        conn.close()

    expected_plan = ReframePlan(
        source_width=1920,
        source_height=1080,
        dominant_mode="split_screen",
        crop_x_ratio=0.25,
        secondary_crop_x_ratio=0.75,
        keyframes=[
            ReframeKeyframe(
                time_sec=0.0,
                mode="split_screen",
                crop_x_ratio=0.25,
                secondary_crop_x_ratio=0.75,
            )
        ],
    )

    def fake_analyze(path: Path, sample_fps: float = 2.0) -> ReframePlan:
        assert Path(path) == media_path
        assert sample_fps == pytest.approx(2.0)
        return expected_plan

    monkeypatch.setattr("reelo_engine.main.analyze_video_reframe", fake_analyze)

    app = create_app(db_path=db_path)
    with TestClient(app) as client:
        # Before analysis, GET returns 404
        missing_res = client.get(f"/api/clipper/projects/{project_id}/reframe")
        assert missing_res.status_code == 404

        # Project without source_path returns 400
        no_media_res = client.post(f"/api/clipper/projects/{empty_project_id}/reframe")
        assert no_media_res.status_code == 400

        # Non-existent project returns 404
        unknown_res = client.post("/api/clipper/projects/does-not-exist/reframe")
        assert unknown_res.status_code == 404

        # Enqueue reframe job
        post_res = client.post(f"/api/clipper/projects/{project_id}/reframe")
        assert post_res.status_code == 200
        job_id = post_res.json()["job_id"]
        assert isinstance(job_id, str) and len(job_id) > 0

        deadline = time.monotonic() + 5.0
        job_data = None
        while time.monotonic() < deadline:
            poll = client.get(f"/api/jobs/{job_id}")
            assert poll.status_code == 200
            job_data = poll.json()
            if job_data["status"] in ("completed", "failed"):
                break
            time.sleep(0.05)

        assert job_data is not None
        assert job_data["status"] == "completed"
        assert job_data["job_type"] == "clipper_reframe"
        assert job_data["requires_gpu"] is True

        # Persisted plan is returned by GET
        get_res = client.get(f"/api/clipper/projects/{project_id}/reframe")
        assert get_res.status_code == 200
        body = get_res.json()
        assert body["source_width"] == 1920
        assert body["source_height"] == 1080
        assert body["dominant_mode"] == "split_screen"
        assert body["crop_x_ratio"] == pytest.approx(0.25)
        assert body["secondary_crop_x_ratio"] == pytest.approx(0.75)
        assert len(body["keyframes"]) == 1
        assert body["keyframes"][0]["mode"] == "split_screen"
