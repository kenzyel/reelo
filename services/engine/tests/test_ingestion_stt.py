from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from reelo_engine.db import get_db
from reelo_engine.ingestion import (
    ingest_local_file,
    ingest_url,
    validate_media_extension,
)
from reelo_engine.main import create_app
from reelo_engine.stt import (
    TranscriptResult,
    WordTimestamp,
    normalize_word_timestamps,
    transcribe_audio,
)


def test_rejects_unsupported_extension(tmp_path: Path) -> None:
    bad_file = tmp_path / "notes.txt"
    bad_file.write_text("not media", encoding="utf-8")

    with pytest.raises(ValueError, match="Unsupported media format"):
        validate_media_extension(bad_file)

    with pytest.raises(ValueError, match="Unsupported media format"):
        ingest_local_file(bad_file, tmp_path / "out")

    # Supported extensions pass cleanly
    for ext in (".mp4", ".mov", ".mkv", ".webm", ".mp3", ".wav", ".m4a"):
        validate_media_extension(tmp_path / f"sample{ext}")


def test_ingest_url_rejects_active_live_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakeYoutubeDL:
        def __init__(self, opts: dict[str, Any]) -> None:
            self.opts = opts

        def __enter__(self) -> "FakeYoutubeDL":
            return self

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

        def extract_info(self, url: str, download: bool = False) -> dict[str, Any]:
            return {
                "id": "live123",
                "title": "Active Live Stream",
                "is_live": True,
                "duration": None,
            }

    import yt_dlp

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYoutubeDL)

    with pytest.raises(
        ValueError,
        match="Active live broadcasts are not supported; please wait until the VOD replay is available.",
    ):
        ingest_url("https://www.youtube.com/watch?v=live123", tmp_path)


def test_normalize_word_timestamps_produces_monotonic_words() -> None:
    raw_words = [
        {"word": "  Halo ", "start": 0.5, "end": 0.9},
        {"word": "", "start": 0.9, "end": 1.0},
        {"word": "   ", "start": 1.0, "end": 1.1},
        # Overlapping / out-of-order timestamps should be normalized monotonically
        {"word": "semua", "start": 0.8, "end": 0.7, "speaker": "SPEAKER_00"},
        {"word": "selamat", "start": 1.2, "end": 1.6, "speaker": "SPEAKER_00"},
        {"word": "datang!", "start": 1.5, "end": 2.1, "speaker": "SPEAKER_01"},
    ]

    result = normalize_word_timestamps(raw_words, language="id", duration=2.5)
    assert isinstance(result, TranscriptResult)
    assert result.language == "id"
    assert result.duration == 2.5
    assert [w.word for w in result.words] == ["Halo", "semua", "selamat", "datang!"]
    assert result.full_text == "Halo semua selamat datang!"
    assert result.words[1].speaker == "SPEAKER_00"
    assert result.words[3].speaker == "SPEAKER_01"

    prev_start = -1.0
    prev_end = -1.0
    for w in result.words:
        assert w.start >= 0.0
        assert w.end >= w.start
        assert w.start >= prev_start
        assert w.end >= prev_end
        prev_start = w.start
        prev_end = w.end


def test_transcribe_audio_requires_key_for_byok_mode(tmp_path: Path) -> None:
    media = tmp_path / "sample.mp4"
    media.write_bytes(b"fake-mp4-data")

    with pytest.raises(ValueError, match="API key"):
        transcribe_audio(media, mode="groq", api_key=None)

    with pytest.raises(ValueError, match="API key"):
        transcribe_audio(media, mode="deepgram", api_key="")

    with pytest.raises(ValueError, match="Unsupported STT mode"):
        transcribe_audio(media, mode="invalid_mode")


def test_clipper_upload_and_transcript_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REELO_APPDATA_DIR", str(tmp_path / "appdata"))
    db_path = tmp_path / "reelo.db"

    fake_meta = {
        "duration": 12.5,
        "width": 1920,
        "height": 1080,
        "fps": 30.0,
    }
    fake_transcript = TranscriptResult(
        language="id",
        duration=12.5,
        words=[
            WordTimestamp(word="Halo", start=0.1, end=0.4),
            WordTimestamp(word="Reelo", start=0.5, end=0.9),
        ],
        full_text="Halo Reelo",
    )

    monkeypatch.setattr("reelo_engine.ingestion.probe_media_metadata", lambda p: dict(fake_meta))
    monkeypatch.setattr("reelo_engine.main.probe_media_metadata", lambda p: dict(fake_meta))
    monkeypatch.setattr(
        "reelo_engine.main.transcribe_audio",
        lambda media_path, mode, api_key=None, model_size="medium": fake_transcript,
    )

    app = create_app(db_path=db_path)

    with TestClient(app) as client:
        # Create project first
        proj_res = client.post(
            "/api/projects",
            json={"name": "Podcast Episode 1", "type": "clipper"},
        )
        assert proj_res.status_code == 201
        project_id = proj_res.json()["id"]

        # No transcript yet -> 404
        missing_tr = client.get(f"/api/clipper/projects/{project_id}/transcript")
        assert missing_tr.status_code == 404

        # Upload local video file
        upload_res = client.post(
            "/api/clipper/ingest/upload",
            data={"project_id": project_id},
            files={"file": ("clip_source.mp4", b"fake-video-bytes", "video/mp4")},
        )
        assert upload_res.status_code == 200
        upload_body = upload_res.json()
        assert upload_body["duration"] == 12.5
        assert upload_body["width"] == 1920
        assert upload_body["height"] == 1080
        assert upload_body["fps"] == 30.0
        assert Path(upload_body["media_path"]).exists()

        # Verify project DB row updated
        conn = get_db(db_path)
        try:
            proj_row = conn.execute(
                "SELECT source_path, status, metadata_json FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            assert proj_row is not None
            assert proj_row["source_path"] == upload_body["media_path"]
            assert proj_row["status"] == "ingested"
            stored_meta = json.loads(proj_row["metadata_json"])
            assert stored_meta["duration"] == 12.5
        finally:
            conn.close()

        # Trigger transcription job
        tr_job_res = client.post(f"/api/clipper/projects/{project_id}/transcribe")
        assert tr_job_res.status_code == 200
        job_id = tr_job_res.json()["job_id"]
        assert isinstance(job_id, str) and len(job_id) > 0

        # Wait for job queue to finish
        app.state.job_queue.wait_until_idle(timeout=5.0)
        job_res = client.get(f"/api/jobs/{job_id}")
        assert job_res.status_code == 200
        assert job_res.json()["status"] == "completed"

        # Fetch persisted transcript
        get_tr = client.get(f"/api/clipper/projects/{project_id}/transcript")
        assert get_tr.status_code == 200
        tr_body = get_tr.json()
        assert tr_body["language"] == "id"
        assert tr_body["duration"] == 12.5
        assert tr_body["full_text"] == "Halo Reelo"
        assert len(tr_body["words"]) == 2
        assert tr_body["words"][0]["word"] == "Halo"

        # Verify DB persistence in transcripts table
        conn = get_db(db_path)
        try:
            tr_row = conn.execute(
                "SELECT language, duration, full_text, words_json FROM transcripts WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            assert tr_row is not None
            assert tr_row["language"] == "id"
            assert tr_row["full_text"] == "Halo Reelo"
            assert len(json.loads(tr_row["words_json"])) == 2
        finally:
            conn.close()


def test_decode_audio_ffmpeg_returns_float32_array(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import numpy as np
    import subprocess
    from reelo_engine.stt import decode_audio_ffmpeg

    pcm = np.array([0.0, 0.25, -0.5, 0.75], dtype=np.float32).tobytes()

    def fake_run(cmd: list[str], capture_output: bool = True, check: bool = False) -> Any:
        assert cmd[0] == "ffmpeg"
        assert "pcm_f32le" in cmd
        return subprocess.CompletedProcess(cmd, 0, stdout=pcm, stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    audio = decode_audio_ffmpeg(tmp_path / "clip.mp4")
    assert audio.dtype == np.float32
    assert audio.shape == (4,)
    assert pytest.approx(float(audio[1]), rel=1e-6) == 0.25


def test_transcribe_local_falls_back_to_cpu_on_cuda_runtime_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import numpy as np
    from reelo_engine import stt as stt_mod

    media = tmp_path / "clip.mp4"
    media.write_bytes(b"fake")
    calls: list[tuple[str, str]] = []

    monkeypatch.setattr(stt_mod, "decode_audio_ffmpeg", lambda p, sample_rate=16000: np.zeros(1600, dtype=np.float32))
    monkeypatch.setattr(stt_mod, "_cuda_available", lambda: True)

    def fake_run(audio: Any, model_size: str, device: str, compute_type: str) -> TranscriptResult:
        calls.append((device, compute_type))
        if device == "cuda":
            raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
        return TranscriptResult(
            language="id",
            duration=1.0,
            words=[WordTimestamp(word="halo", start=0.0, end=0.5)],
            full_text="halo",
        )

    monkeypatch.setattr(stt_mod, "_run_whisper_model", fake_run)
    result = stt_mod.transcribe_audio(media, mode="local")
    assert calls == [("cuda", "int8_float16"), ("cpu", "int8")]
    assert result.full_text == "halo"


def test_ingest_url_uses_cookies_file_when_provided(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cookies_file = tmp_path / "youtube_cookies.txt"
    cookies_file.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    seen_opts: list[dict[str, Any]] = []

    class FakeYoutubeDL:
        def __init__(self, opts: dict[str, Any]) -> None:
            self.opts = opts
            seen_opts.append(opts)

        def __enter__(self) -> "FakeYoutubeDL":
            return self

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

        def extract_info(self, url: str, download: bool = False) -> dict[str, Any]:
            if not download:
                return {"id": "vid1", "title": "Test", "is_live": False, "duration": 10.0, "width": 1280, "height": 720}
            out = tmp_path / "out" / "vid1.mp4"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"mp4")
            return {"id": "vid1", "title": "Test", "duration": 10.0, "width": 1280, "height": 720, "requested_downloads": [{"filepath": str(out)}]}

    import yt_dlp

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYoutubeDL)
    result = ingest_url("https://youtu.be/vid1", tmp_path / "out", cookies_path=cookies_file)
    assert result["title"] == "Test"
    assert len(seen_opts) == 2
    assert all(o.get("cookiefile") == str(cookies_file) for o in seen_opts)


def test_clipper_cookies_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REELO_APPDATA_DIR", str(tmp_path / "appdata"))
    app = create_app(db_path=tmp_path / "reelo.db")
    with TestClient(app) as client:
        r0 = client.get("/api/clipper/cookies")
        assert r0.status_code == 200
        assert r0.json()["configured"] is False

        r_bad = client.post(
            "/api/clipper/cookies",
            files={"file": ("cookies.json", b"{}", "application/json")},
        )
        assert r_bad.status_code == 400

        r_ok = client.post(
            "/api/clipper/cookies",
            files={"file": ("cookies.txt", b"# Netscape HTTP Cookie File\n", "text/plain")},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["configured"] is True

        r_del = client.delete("/api/clipper/cookies")
        assert r_del.status_code == 200
        assert r_del.json()["configured"] is False


def test_ingest_url_uses_cookies_from_browser_when_provided(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen_opts: list[dict[str, Any]] = []

    class FakeYoutubeDL:
        def __init__(self, opts: dict[str, Any]) -> None:
            self.opts = opts
            seen_opts.append(opts)

        def __enter__(self) -> "FakeYoutubeDL":
            return self

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

        def extract_info(self, url: str, download: bool = False) -> dict[str, Any]:
            if not download:
                return {"id": "vid2", "title": "Browser Cookie Test", "is_live": False, "duration": 12.0, "width": 1280, "height": 720}
            out = tmp_path / "out" / "vid2.mp4"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"mp4")
            return {"id": "vid2", "title": "Browser Cookie Test", "duration": 12.0, "width": 1280, "height": 720, "requested_downloads": [{"filepath": str(out)}]}

    import yt_dlp

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYoutubeDL)
    result = ingest_url("https://youtu.be/vid2", tmp_path / "out", cookies_from_browser="firefox")
    assert result["title"] == "Browser Cookie Test"
    assert len(seen_opts) == 2
    assert all(o.get("cookiesfrombrowser") == ("firefox",) for o in seen_opts)
