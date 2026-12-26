from __future__ import annotations

import math
import threading
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from reelo_engine.assets import download_stock_broll
from reelo_engine.db import init_db
from reelo_engine.main import create_app
from reelo_engine.queue import JobQueue
from reelo_engine.storage import cleanup_storage, get_storage_summary
from reelo_engine.stt import assign_local_speakers
from reelo_engine.studio import build_render_props
from reelo_engine.video_gen import generate_scene_video


@pytest.fixture()
def isolated_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    appdata_dir = tmp_path / "appdata"
    appdata_dir.mkdir(parents=True, exist_ok=True)
    db_path = appdata_dir / "reelo.db"
    monkeypatch.setenv("REELO_APPDATA_DIR", str(appdata_dir))
    monkeypatch.setenv("REELO_DB_PATH", str(db_path))
    app = create_app(db_path=db_path)
    return app, appdata_dir, db_path


def test_brief_presets_and_brand_profiles_crud(isolated_app) -> None:
    app, _appdata_dir, _db_path = isolated_app
    with TestClient(app) as client:
        # Brief presets CRUD
        resp = client.get("/api/brief-presets")
        assert resp.status_code == 200
        assert resp.json()["presets"] == []

        create_resp = client.post(
            "/api/brief-presets",
            json={
                "name": "Crypto News Short",
                "brief_text": "Cari momen penjelasan BTC breakout 2026",
                "clip_count": 3,
                "min_sec": 25,
                "max_sec": 55,
                "hook_style": "Kontroversi/Debat",
                "allow_hook_reorder": False,
                "banned_words": ["judi", "scam"],
                "watermark_path": "C:/brand/logo.png",
            },
        )
        assert create_resp.status_code == 201
        preset = create_resp.json()
        assert preset["name"] == "Crypto News Short"
        assert preset["clip_count"] == 3
        assert preset["allow_hook_reorder"] is False
        assert preset["banned_words"] == ["judi", "scam"]

        list_resp = client.get("/api/brief-presets")
        assert list_resp.status_code == 200
        assert len(list_resp.json()["presets"]) == 1

        del_resp = client.delete(f"/api/brief-presets/{preset['id']}")
        assert del_resp.status_code == 200
        assert del_resp.json() == {"deleted": True, "id": preset["id"]}

        assert client.delete(f"/api/brief-presets/{preset['id']}").status_code == 404

        # Brand profiles CRUD
        resp = client.get("/api/brand-profiles")
        assert resp.status_code == 200
        assert resp.json()["profiles"] == []

        bp_resp = client.post(
            "/api/brand-profiles",
            json={
                "name": "Reelo Official",
                "watermark_path": "C:/brand/wm.png",
                "subtitle_preset": "ali_abdaal",
                "default_hashtags": "#reelo #viral",
                "default_cta": "Cek keranjang kuning!",
                "bgm_path": "C:/brand/lofi.wav",
            },
        )
        assert bp_resp.status_code == 201
        profile = bp_resp.json()
        assert profile["name"] == "Reelo Official"
        assert profile["subtitle_preset"] == "ali_abdaal"
        assert profile["bgm_path"] == "C:/brand/lofi.wav"

        bp_list = client.get("/api/brand-profiles")
        assert bp_list.status_code == 200
        assert len(bp_list.json()["profiles"]) == 1

        bp_del = client.delete(f"/api/brand-profiles/{profile['id']}")
        assert bp_del.status_code == 200
        assert bp_del.json() == {"deleted": True, "id": profile["id"]}
        assert client.delete(f"/api/brand-profiles/{profile['id']}").status_code == 404


def test_job_queue_progress_and_cancellation(tmp_path: Path, isolated_app) -> None:
    # 1. Direct JobQueue unit test: update_progress clamping + skipping cancelled queued job
    q_db = tmp_path / "queue.db"
    init_db(q_db)
    jq = JobQueue(db_path=q_db, cleanup_gpu=lambda: None)

    gate = threading.Event()
    started = threading.Event()
    executed: list[str] = []

    def blocking_handler(payload: dict[str, Any]) -> dict[str, Any]:
        jid = jq.current_job_id()
        assert jid is not None
        jq.update_progress(jid, 0.45, "Halfway there")
        started.set()
        gate.wait(timeout=5.0)
        jq.update_progress(jid, 1.5, "Clamped upper bound")
        executed.append(payload["name"])
        return {"ok": True}

    jq.register_handler("work", blocking_handler)
    jq.start()
    try:
        job1 = jq.enqueue("work", {"name": "first"}, requires_gpu=True)
        assert started.wait(timeout=5.0)

        mid_job = jq.get_job(job1)
        assert mid_job is not None
        assert mid_job["progress"] == pytest.approx(0.45)
        assert mid_job["result"] == {"message": "Halfway there"}

        # Negative progress clamps to 0.0
        jq.update_progress(job1, -0.5)
        assert jq.get_job(job1)["progress"] == pytest.approx(0.0)

        # Enqueue second GPU job while first is blocking, then cancel second before dequeue
        job2 = jq.enqueue("work", {"name": "second"}, requires_gpu=True)
        cancelled = jq.cancel_job(job2)
        assert cancelled["status"] == "cancelled"

        gate.set()
        jq.wait_until_idle(timeout=5.0)

        assert executed == ["first"]
        assert jq.get_job(job1)["status"] == "completed"
        assert jq.get_job(job2)["status"] == "cancelled"
    finally:
        jq.stop()

    # 2. HTTP endpoint POST /api/jobs/{id}/cancel
    app, _appdata_dir, _db_path = isolated_app
    with TestClient(app) as client:
        assert client.post("/api/jobs/nonexistent/cancel").status_code == 404

        hold = threading.Event()
        running_evt = threading.Event()

        def slow_job(_payload: dict[str, Any]) -> dict[str, Any]:
            running_evt.set()
            hold.wait(timeout=5.0)
            return {}

        app.state.job_queue.register_handler("slow_test", slow_job)
        j1 = app.state.job_queue.enqueue("slow_test", {}, requires_gpu=False)
        assert running_evt.wait(timeout=5.0)
        j2 = app.state.job_queue.enqueue("slow_test", {}, requires_gpu=False)

        cancel_resp = client.post(f"/api/jobs/{j2}/cancel")
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == "cancelled"

        hold.set()
        app.state.job_queue.wait_until_idle(timeout=5.0)


def test_storage_summary_and_safe_cleanup(isolated_app) -> None:
    app, appdata_dir, db_path = isolated_app

    # Populate AppData files including protected files
    init_db(db_path)
    (appdata_dir / "vault.key").write_bytes(b"secret-key-bytes")
    (appdata_dir / "media").mkdir(parents=True, exist_ok=True)
    (appdata_dir / "media" / "raw.mp4").write_bytes(b"x" * 2048)
    (appdata_dir / "temp").mkdir(parents=True, exist_ok=True)
    (appdata_dir / "temp" / "chunk.tmp").write_bytes(b"y" * 1024)
    (appdata_dir / "exports").mkdir(parents=True, exist_ok=True)
    (appdata_dir / "exports" / "old.mp4").write_bytes(b"z" * 4096)
    # Even if a protected filename somehow existed inside temp, it must never be deleted
    (appdata_dir / "temp" / "vault.key").write_bytes(b"do-not-delete")

    summary = get_storage_summary(appdata_dir)
    assert summary["breakdown"]["media"]["bytes"] == 2048
    assert summary["breakdown"]["exports"]["bytes"] == 4096
    assert summary["total_bytes"] >= 2048 + 1024 + 4096
    assert "MB" in summary["total_human"] or "GB" in summary["total_human"]

    cleaned = cleanup_storage(appdata_dir, ["media_raw", "temp", "exports_old"])
    assert cleaned["freed_bytes"] == 2048 + 1024 + 4096
    assert cleaned["deleted_files"] == 3

    # Critical files must NEVER be deleted
    assert (appdata_dir / "reelo.db").exists()
    assert (appdata_dir / "vault.key").exists()
    assert (appdata_dir / "temp" / "vault.key").exists()

    with TestClient(app) as client:
        s_resp = client.get("/api/system/storage")
        assert s_resp.status_code == 200
        assert "breakdown" in s_resp.json()

        bad_resp = client.post("/api/system/cleanup", json={"targets": ["reelo_db"]})
        assert bad_resp.status_code == 400

        ok_resp = client.post("/api/system/cleanup", json={"targets": ["temp"]})
        assert ok_resp.status_code == 200
        assert ok_resp.json()["deleted_files"] == 0


def test_assign_local_speakers_offline_diarization() -> None:
    sr = 16000
    duration_sec = 8.0
    t = np.arange(int(sr * duration_sec), dtype=np.float32) / sr
    audio = np.zeros_like(t)

    # Speaker A: low pitch (180 Hz), lower amplitude (0.2) at 0.0-1.0s and 4.0-5.0s
    # Speaker B: high pitch (900 Hz), higher amplitude (0.7) at 2.0-3.0s and 6.0-7.0s
    # Pauses between segments are 1.0s (> 0.6s)
    audio[0 * sr : 1 * sr] = 0.2 * np.sin(2.0 * math.pi * 180.0 * t[0 * sr : 1 * sr])
    audio[2 * sr : 3 * sr] = 0.7 * np.sin(2.0 * math.pi * 900.0 * t[2 * sr : 3 * sr])
    audio[4 * sr : 5 * sr] = 0.2 * np.sin(2.0 * math.pi * 180.0 * t[4 * sr : 5 * sr])
    audio[6 * sr : 7 * sr] = 0.7 * np.sin(2.0 * math.pi * 900.0 * t[6 * sr : 7 * sr])

    words = [
        {"word": "Halo", "start": 0.1, "end": 0.5},
        {"word": "semua", "start": 0.55, "end": 0.9},
        {"word": "Hai", "start": 2.1, "end": 2.5},
        {"word": "juga", "start": 2.55, "end": 2.9},
        {"word": "Gimana", "start": 4.1, "end": 4.8},
        {"word": "Baik", "start": 6.1, "end": 6.8},
    ]

    diarized = assign_local_speakers(words, audio, sample_rate=sr)
    speakers = [w["speaker"] for w in diarized]
    assert speakers == [
        "SPEAKER_0",
        "SPEAKER_0",
        "SPEAKER_1",
        "SPEAKER_1",
        "SPEAKER_0",
        "SPEAKER_1",
    ]

    # Single consistent speaker should all be SPEAKER_0
    single_audio = 0.35 * np.sin(2.0 * math.pi * 300.0 * t)
    single_diarized = assign_local_speakers(words, single_audio, sample_rate=sr)
    assert all(w["speaker"] == "SPEAKER_0" for w in single_diarized)


def test_stock_broll_download_and_studio_render_props(
    isolated_app,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, appdata_dir, db_path = isolated_app
    fake_mp4 = b"\x00\x00\x00\x18ftypmp42fakebroll"

    def fake_get(url: str, **_kwargs: Any) -> httpx.Response:
        req = httpx.Request("GET", url)
        return httpx.Response(200, content=fake_mp4, request=req)

    monkeypatch.setattr("reelo_engine.assets.httpx.get", fake_get)

    asset = download_stock_broll(
        download_url="https://cdn.pexels.com/video/sample.mp4",
        title="City Drone Night",
        assets_dir=appdata_dir / "assets",
        db_path=db_path,
    )
    assert asset["category"] == "broll"
    assert asset["name"] == "City Drone Night"
    saved_file = Path(asset["file_path"])
    assert saved_file.is_file()
    assert saved_file.read_bytes() == fake_mp4
    assert saved_file.parent == appdata_dir / "assets" / "broll"

    # Also verify HTTP endpoint
    with TestClient(app) as client:
        dl_resp = client.post(
            "/api/assets/stock-broll/download",
            json={
                "download_url": "https://cdn.pixabay.com/video/ocean.mp4",
                "title": "Ocean Waves",
            },
        )
        assert dl_resp.status_code == 200
        assert dl_resp.json()["category"] == "broll"

    # Verify build_render_props forwards lottieOverlays, brollCutaways, and custom bgm_path
    custom_bgm = str(appdata_dir / "assets" / "bgm" / "custom_lofi.wav")
    props = build_render_props(
        clip={
            "id": "clip-1",
            "start_sec": 0.0,
            "end_sec": 10.0,
            "edit_state": {
                "subtitle_preset": "hormozi",
                "lottie_overlays": [
                    {
                        "id": "lot-1",
                        "src": "/assets/lottie/sparkle.json",
                        "startSec": 1.5,
                        "durationSec": 2.0,
                        "position": "top-right",
                    }
                ],
                "broll_cutaways": [
                    {
                        "id": "br-1",
                        "src": str(saved_file),
                        "startSec": 3.0,
                        "durationSec": 2.5,
                    }
                ],
            },
        },
        media_path=appdata_dir / "media" / "source.mp4",
        words=[{"word": "Hello", "start": 0.5, "end": 1.5}],
        sound_design_options={
            "enable_bgm_ducking": True,
            "bgm_path": custom_bgm,
        },
    )
    assert props["lottieOverlays"] == [
        {
            "id": "lot-1",
            "src": "/assets/lottie/sparkle.json",
            "startSec": 1.5,
            "durationSec": 2.0,
            "position": "top-right",
        }
    ]
    assert props["brollCutaways"] == [
        {
            "id": "br-1",
            "src": str(saved_file),
            "startSec": 3.0,
            "durationSec": 2.5,
        }
    ]
    assert props["soundDesignOptions"]["bgm_path"] == custom_bgm


def test_video_gen_fal_veo_sanitized_errors_and_endpoint(
    isolated_app,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, appdata_dir, _db_path = isolated_app
    secret_fal = "fal-super-secret-token-999"
    secret_veo = "AIza-super-secret-veo-888"
    fake_video = b"\x00\x00\x00\x18ftypisomgeneratedvideo"

    # 1. Mock Fal.ai queue submit -> status poll -> result -> download
    def fal_post(url: str, **kwargs: Any) -> httpx.Response:
        assert kwargs["headers"]["Authorization"] == f"Key {secret_fal}"
        req = httpx.Request("POST", url)
        return httpx.Response(
            200,
            json={
                "request_id": "req-123",
                "status_url": "https://queue.fal.run/status/req-123",
                "response_url": "https://queue.fal.run/result/req-123",
            },
            request=req,
        )

    def fal_get(url: str, **_kwargs: Any) -> httpx.Response:
        req = httpx.Request("GET", url)
        if "/status/" in url:
            return httpx.Response(200, json={"status": "COMPLETED"}, request=req)
        if "/result/" in url:
            return httpx.Response(
                200,
                json={"video": {"url": "https://fal.media/output.mp4"}},
                request=req,
            )
        return httpx.Response(200, content=fake_video, request=req)

    monkeypatch.setattr("reelo_engine.video_gen.httpx.post", fal_post)
    monkeypatch.setattr("reelo_engine.video_gen.httpx.get", fal_get)

    fal_out = appdata_dir / "generated_videos" / "p1" / "scene_1.mp4"
    res_fal = generate_scene_video(
        prompt_en="Cinematic skincare bottle pour on marble",
        negative_prompt="blurry, watermark",
        output_path=fal_out,
        provider="fal",
        api_key=secret_fal,
        duration_sec=5,
        poll_interval=0.0,
    )
    assert res_fal == {
        "video_path": str(fal_out),
        "provider": "fal",
        "duration_sec": 5,
    }
    assert fal_out.read_bytes() == fake_video

    # 2. Mock Veo predictLongRunning -> poll -> download
    def veo_post(url: str, **kwargs: Any) -> httpx.Response:
        assert kwargs["headers"]["x-goog-api-key"] == secret_veo
        req = httpx.Request("POST", url)
        return httpx.Response(
            200,
            json={"name": "models/veo-2.0-generate-001/operations/op-456", "done": False},
            request=req,
        )

    def veo_get(url: str, **_kwargs: Any) -> httpx.Response:
        req = httpx.Request("GET", url)
        if "operations/op-456" in url:
            return httpx.Response(
                200,
                json={
                    "done": True,
                    "response": {
                        "generateVideoResponse": {
                            "generatedSamples": [
                                {"video": {"uri": "https://storage.googleapis.com/veo/out.mp4"}}
                            ]
                        }
                    },
                },
                request=req,
            )
        return httpx.Response(200, content=fake_video, request=req)

    monkeypatch.setattr("reelo_engine.video_gen.httpx.post", veo_post)
    monkeypatch.setattr("reelo_engine.video_gen.httpx.get", veo_get)

    veo_out = appdata_dir / "generated_videos" / "p1" / "scene_2.mp4"
    res_veo = generate_scene_video(
        prompt_en="Product close-up rotating in warm light",
        negative_prompt="text",
        output_path=veo_out,
        provider="veo",
        api_key=secret_veo,
        duration_sec=6,
        poll_interval=0.0,
    )
    assert res_veo == {
        "video_path": str(veo_out),
        "provider": "veo",
        "duration_sec": 6,
    }
    assert veo_out.read_bytes() == fake_video

    # 3. Verify 401 error NEVER leaks the API key
    def unauthorized_post(url: str, **_kwargs: Any) -> httpx.Response:
        req = httpx.Request("POST", url)
        return httpx.Response(
            401,
            text=f"Unauthorized for key {secret_fal}",
            request=req,
        )

    monkeypatch.setattr("reelo_engine.video_gen.httpx.post", unauthorized_post)
    with pytest.raises(RuntimeError) as exc_info:
        generate_scene_video(
            prompt_en="Test prompt",
            negative_prompt="",
            output_path=appdata_dir / "generated_videos" / "p1" / "fail.mp4",
            provider="fal",
            api_key=secret_fal,
            poll_interval=0.0,
        )
    assert secret_fal not in str(exc_info.value)
    assert "401" in str(exc_info.value)

    # 4. Endpoint POST /api/affiliate/projects/{project_id}/generate-scene-video
    monkeypatch.setattr("reelo_engine.video_gen.httpx.post", fal_post)
    monkeypatch.setattr("reelo_engine.video_gen.httpx.get", fal_get)

    with TestClient(app) as client:
        proj = client.post(
            "/api/projects",
            json={"name": "Affiliate Demo", "type": "affiliate"},
        ).json()
        pid = proj["id"]

        # Missing BYOK key -> 400
        missing_resp = client.post(
            f"/api/affiliate/projects/{pid}/generate-scene-video",
            json={
                "scene_number": 1,
                "prompt_en": "Product shot",
                "negative_prompt": "blur",
                "provider": "fal",
            },
        )
        assert missing_resp.status_code == 400

        # Configure Fal key and trigger job
        app.state.vault.set_key("fal", secret_fal)
        ok_resp = client.post(
            f"/api/affiliate/projects/{pid}/generate-scene-video",
            json={
                "scene_number": 1,
                "prompt_en": "Product shot on clean desk",
                "negative_prompt": "blur",
                "provider": "fal",
            },
        )
        assert ok_resp.status_code == 200
        job_id = ok_resp.json()["job_id"]

        app.state.job_queue.wait_until_idle(timeout=10.0)
        job = client.get(f"/api/jobs/{job_id}").json()
        assert job["status"] == "completed"
        expected_mp4 = appdata_dir / "generated_videos" / pid / "scene_1.mp4"
        assert expected_mp4.is_file()
        assert job["result"]["video_path"] == str(expected_mp4)
