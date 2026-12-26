from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from reelo_engine.db import get_db, init_db
from reelo_engine.main import create_app
from reelo_engine.studio import (
    _default_render_cli_path,
    _default_runner,
    build_active_segments,
    build_render_props,
    render_clip_with_fallback,
    select_ffmpeg_codec,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def test_empty_deleted_words_raises_value_error() -> None:
    words = [
        {"word": "Halo", "start": 10.0, "end": 10.5, "deleted": True},
        {"word": "semua", "start": 10.6, "end": 11.2, "deleted": True},
    ]
    with pytest.raises(ValueError, match="Timeline has no active words"):
        build_active_segments(words, clip_start=10.0, clip_end=12.0)

    with pytest.raises(ValueError, match="Timeline has no active words"):
        build_active_segments([], clip_start=0.0, clip_end=10.0)


def test_build_active_segments_merges_contiguous_kept_words() -> None:
    words = [
        {"word": "Before", "start": 5.0, "end": 6.0, "deleted": False},
        {"word": "Ini", "start": 10.0, "end": 10.4, "deleted": False},
        {"word": "penting", "start": 10.45, "end": 11.0, "deleted": False},
        {"word": "ehh", "start": 11.1, "end": 11.5, "deleted": True},
        {"word": "banget", "start": 11.6, "end": 12.1, "deleted": False},
        {"word": "lho", "start": 12.15, "end": 12.6, "deleted": False},
        {"word": "After", "start": 15.0, "end": 15.8, "deleted": False},
    ]

    segments = build_active_segments(words, clip_start=10.0, clip_end=13.0)
    assert segments == [
        {"startSec": 10.0, "endSec": 11.0},
        {"startSec": 11.6, "endSec": 12.6},
    ]


def test_select_ffmpeg_codec_falls_back_to_libx264() -> None:
    assert select_ffmpeg_codec(True) == "h264_nvenc"
    assert select_ffmpeg_codec(False) == "libx264"


def test_default_runner_resolves_executable_and_passes_cwd(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict = {}

    class FakeCompleted:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def fake_which(name: str) -> str | None:
        if name in ("npx", "npx.cmd"):
            return r"C:\Program Files\nodejs\npx.cmd"
        return None

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return FakeCompleted()

    monkeypatch.setattr("reelo_engine.studio.shutil.which", fake_which)
    monkeypatch.setattr("reelo_engine.studio.subprocess.run", fake_run)

    rc, out, err = _default_runner(["npx", "tsx", "src/render-cli.ts"])
    assert rc == 0
    assert out == "ok"
    assert err == ""
    assert captured["cmd"][0] == r"C:\Program Files\nodejs\npx.cmd"
    assert "cwd" in captured["kwargs"]
    assert Path(captured["kwargs"]["cwd"]).name == "remotion"
    assert captured["kwargs"]["encoding"] == "utf-8"
    assert captured["kwargs"]["errors"] == "replace"


def test_default_render_cli_path_respects_remotion_dir_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    custom_remotion = tmp_path / "packaged-remotion"
    monkeypatch.setenv("REELO_REMOTION_DIR", str(custom_remotion))

    resolved = _default_render_cli_path()
    assert resolved == custom_remotion / "src" / "render-cli.ts"


def test_render_clip_with_fallback_retries_libx264_when_nvenc_fails(
    tmp_path: Path,
) -> None:
    props_path = tmp_path / "props.json"
    props_path.write_text("{}", encoding="utf-8")
    output_path = tmp_path / "out.mp4"

    called_codecs: list[str] = []

    def fake_runner(cmd: list[str]) -> tuple[int, str, str]:
        codec_idx = cmd.index("--codec") + 1
        codec = cmd[codec_idx]
        called_codecs.append(codec)
        if codec == "h264_nvenc":
            return (1, "", "Cannot load nvEncodeAPI64.dll")
        output_path.write_bytes(b"fake-mp4")
        return (0, "ok", "")

    result = render_clip_with_fallback(
        props_path=props_path,
        output_path=output_path,
        use_nvenc=True,
        runner=fake_runner,
    )
    assert called_codecs == ["h264_nvenc", "libx264"]
    assert result["codec"] == "libx264"
    assert result["fallback_used"] is True
    assert result["output_path"] == str(output_path)


def test_build_render_props_maps_start_end_to_startSec_endSec(tmp_path: Path) -> None:
    media = tmp_path / "video.mp4"
    media.write_bytes(b"mp4")
    clip = {
        "id": "clip-1",
        "start_sec": 10.0,
        "end_sec": 13.0,
        "animation_cues": [
            {
                "template": "StatCounter",
                "at_sec": 10.5,
                "duration_sec": 2.0,
                "title": "Revenue",
                "value": "+42%",
                "accent_color": "#22c55e",
            }
        ],
        "edit_state": {
            "subtitle_preset": "ali_abdaal",
        },
    }
    words = [
        {"word": "Omzet", "start": 10.0, "end": 10.5},
        {"word": "naik", "start": 10.6, "end": 11.2},
    ]

    props = build_render_props(clip, media, words)
    assert props["videoSrc"] == str(media)
    assert props["width"] == 1080
    assert props["height"] == 1920
    assert props["fps"] == 30
    assert props["subtitlePreset"] == "ali_abdaal"
    assert props["segments"] == [{"startSec": 10.0, "endSec": 11.2}]
    assert props["words"] == [
        {"word": "Omzet", "startSec": 10.0, "endSec": 10.5, "deleted": False},
        {"word": "naik", "startSec": 10.6, "endSec": 11.2, "deleted": False},
    ]
    assert len(props["overlays"]) == 1
    assert props["overlays"][0]["template"] == "StatCounter"
    assert props["overlays"][0]["startSec"] == 10.5
    assert props["overlays"][0]["durationSec"] == 2.0
    assert props["overlays"][0]["accentColor"] == "#22c55e"


def test_build_render_props_prepends_teaser_segment_when_present(tmp_path: Path) -> None:
    media = tmp_path / "video.mp4"
    media.write_bytes(b"mp4")
    words = [
        {"word": "Intro", "start": 10.0, "end": 11.0},
        {"word": "Climax", "start": 25.0, "end": 28.0},
    ]

    clip_with_teaser = {
        "id": "clip-teaser",
        "start_sec": 10.0,
        "end_sec": 30.0,
        "teaser_start_sec": 25.0,
        "teaser_end_sec": 28.0,
    }
    props_teaser = build_render_props(clip_with_teaser, media, words)
    assert props_teaser["segments"] == [
        {"startSec": 25.0, "endSec": 28.0},
        {"startSec": 10.0, "endSec": 28.0},
    ]

    clip_without_teaser = {
        "id": "clip-linear",
        "start_sec": 10.0,
        "end_sec": 30.0,
        "teaser_start_sec": None,
        "teaser_end_sec": None,
    }
    props_linear = build_render_props(clip_without_teaser, media, words)
    assert props_linear["segments"] == [{"startSec": 10.0, "endSec": 28.0}]


def test_studio_render_endpoint_returns_400_on_empty_timeline_and_persists_edits(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "reelo.db"
    init_db(db_path)

    media_path = tmp_path / "source.mp4"
    media_path.write_bytes(b"fake-video")

    project_id = str(uuid.uuid4())
    clip_id = str(uuid.uuid4())
    transcript_id = str(uuid.uuid4())
    now = _utc_now()

    transcript_words = [
        {"word": "Strategi", "start": 10.0, "end": 10.5},
        {"word": "cuan", "start": 10.6, "end": 11.1},
        {"word": "terbaru", "start": 11.2, "end": 11.8},
    ]
    cues = [
        {
            "template": "CandlestickChart",
            "at_sec": 10.5,
            "duration_sec": 2.5,
            "title": "Breakout",
            "value": "+18%",
            "accent_color": "#22c55e",
        }
    ]

    conn = get_db(db_path)
    try:
        conn.execute(
            """
            INSERT INTO projects (
                id, name, type, source_url, source_path,
                status, metadata_json, created_at, updated_at
            )
            VALUES (?, ?, 'clipper', NULL, ?, 'analyzed', '{}', ?, ?)
            """,
            (project_id, "Studio Test", str(media_path), now, now),
        )
        conn.execute(
            """
            INSERT INTO transcripts (
                id, project_id, language, duration, full_text, words_json, created_at
            )
            VALUES (?, ?, 'id', 20.0, 'Strategi cuan terbaru', ?, ?)
            """,
            (transcript_id, project_id, json.dumps(transcript_words), now),
        )
        conn.execute(
            """
            INSERT INTO clips (
                id, project_id, title, start_sec, end_sec,
                brief_match_score, viral_score, reasoning,
                animation_cues_json, edit_state_json, status,
                created_at, updated_at
            )
            VALUES (?, ?, 'Clip 1', 10.0, 12.0, 90, 88, 'Good hook', ?, '{}', 'draft', ?, ?)
            """,
            (clip_id, project_id, json.dumps(cues), now, now),
        )
        conn.commit()
    finally:
        conn.close()

    monkeypatch.setenv("REELO_APPDATA_DIR", str(tmp_path / "appdata"))

    def fake_render(
        props_path: Path,
        output_path: Path,
        use_nvenc: bool,
        runner=None,
    ) -> dict:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"rendered-mp4")
        return {
            "output_path": str(output_path),
            "codec": "libx264",
            "fallback_used": False,
        }

    monkeypatch.setattr("reelo_engine.main.render_clip_with_fallback", fake_render)
    monkeypatch.setattr(
        "reelo_engine.main.check_environment",
        lambda: {"nvenc": False},
    )

    app = create_app(db_path=db_path)
    with TestClient(app) as client:
        # 1. GET initial studio clip state
        get_resp = client.get(f"/api/studio/clips/{clip_id}")
        assert get_resp.status_code == 200
        initial = get_resp.json()
        assert initial["id"] == clip_id
        assert initial["media_path"] == str(media_path)
        assert initial["subtitle_preset"] == "hormozi"
        assert len(initial["words"]) == 3
        assert all(w["deleted"] is False for w in initial["words"])
        assert len(initial["overlays"]) == 1
        assert initial["overlays"][0]["template"] == "CandlestickChart"

        # 2. PUT all words deleted -> POST render must return 400
        all_deleted = [
            {"word": "Strategi", "start": 10.0, "end": 10.5, "deleted": True},
            {"word": "cuan", "start": 10.6, "end": 11.1, "deleted": True},
            {"word": "terbaru", "start": 11.2, "end": 11.8, "deleted": True},
        ]
        put_empty = client.put(
            f"/api/studio/clips/{clip_id}",
            json={
                "words": all_deleted,
                "subtitle_preset": "karaoke",
                "overlays": [],
            },
        )
        assert put_empty.status_code == 200

        render_empty = client.post(f"/api/studio/clips/{clip_id}/render")
        assert render_empty.status_code == 400
        assert "Timeline has no active words" in render_empty.json()["detail"]

        # 3. PUT edited words (typo fix + 1 deleted word) + custom overlay -> persists and renders
        edited_words = [
            {"word": "Strategi", "start": 10.0, "end": 10.5, "deleted": False},
            {"word": "cuan", "start": 10.6, "end": 11.1, "deleted": True},
            {"word": "TERBARU!", "start": 11.2, "end": 11.8, "deleted": False},
        ]
        edited_overlays = [
            {
                "id": "ov-1",
                "template": "HeadlineCallout",
                "startSec": 10.0,
                "durationSec": 2.0,
                "title": "Breaking Tip",
                "subtitle": "Wajib tahu",
                "accentColor": "#f59e0b",
            }
        ]
        put_resp = client.put(
            f"/api/studio/clips/{clip_id}",
            json={
                "words": edited_words,
                "subtitle_preset": "minimalis",
                "overlays": edited_overlays,
            },
        )
        assert put_resp.status_code == 200
        updated = put_resp.json()
        assert updated["subtitle_preset"] == "minimalis"
        assert updated["words"][2]["word"] == "TERBARU!"
        assert updated["words"][1]["deleted"] is True
        assert updated["overlays"][0]["template"] == "HeadlineCallout"

        # Verify persistence via GET
        get_again = client.get(f"/api/studio/clips/{clip_id}")
        assert get_again.status_code == 200
        assert get_again.json()["subtitle_preset"] == "minimalis"
        assert get_again.json()["words"][2]["word"] == "TERBARU!"

        # Enqueue render job and wait for completion
        render_resp = client.post(f"/api/studio/clips/{clip_id}/render")
        assert render_resp.status_code == 200
        job_id = render_resp.json()["job_id"]
        assert isinstance(job_id, str) and len(job_id) > 0

        deadline = time.time() + 5.0
        job_data = None
        while time.time() < deadline:
            jr = client.get(f"/api/jobs/{job_id}")
            assert jr.status_code == 200
            job_data = jr.json()
            if job_data["status"] in ("completed", "failed"):
                break
            time.sleep(0.05)

        assert job_data is not None
        assert job_data["status"] == "completed", job_data
        assert job_data["requires_gpu"] is True

        # Clip should now have render_output_path persisted
        final_clip = client.get(f"/api/studio/clips/{clip_id}").json()
        assert final_clip["render_output_path"] is not None
        assert Path(final_clip["render_output_path"]).exists()


def test_build_render_props_aligns_watermark_and_reframe_contract(tmp_path: Path) -> None:
    media = tmp_path / "video.mp4"
    media.write_bytes(b"mp4")
    watermark = tmp_path / "logo.png"
    watermark.write_bytes(b"\x89PNG")
    clip = {"id": "clip-reframe", "start_sec": 0.0, "end_sec": 5.0}
    words = [{"word": "Halo", "start": 0.5, "end": 1.2}]
    reframe_plan = {
        "source_width": 1920,
        "source_height": 1080,
        "dominant_mode": "split_screen",
        "crop_x_ratio": 0.3,
        "secondary_crop_x_ratio": 0.75,
        "keyframes": [],
    }

    props = build_render_props(
        clip,
        media,
        words,
        watermark_path=watermark,
        reframe_plan=reframe_plan,
    )
    assert props["watermarkSrc"] == str(watermark)
    assert "watermarkPath" not in props
    assert props["reframeMode"] == "split_screen"
    assert props["reframeCropX"] == pytest.approx(0.3)
    assert props["reframeSecondaryCropX"] == pytest.approx(0.75)
    assert "reframePlan" not in props

    # Affiliate empty-words clip allowed when allow_empty_words=True
    empty_props = build_render_props(
        clip,
        media,
        [],
        allow_empty_words=True,
    )
    assert empty_props["segments"] == [{"startSec": 0.0, "endSec": 5.0}]


def test_studio_render_wires_reframe_sound_design_and_affiliate_voiceover(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "reelo.db"
    init_db(db_path)
    monkeypatch.setenv("REELO_APPDATA_DIR", str(tmp_path / "appdata"))

    media_path = tmp_path / "aff_video.mp4"
    media_path.write_bytes(b"fake-video")
    watermark_path = tmp_path / "brand.png"
    watermark_path.write_bytes(b"\x89PNG\r\n\x1a\n")
    vo_path = tmp_path / "vo_id.mp3"
    vo_path.write_bytes(b"ID3fake-mp3")

    project_id = str(uuid.uuid4())
    clip_id = str(uuid.uuid4())
    now = _utc_now()

    edit_state = {
        "subtitle_preset": "hormozi",
        "overlays": [
            {
                "id": "ov-price",
                "template": "PointCard",
                "startSec": 1.0,
                "durationSec": 2.5,
                "title": "Promo",
                "value": "Rp99.000",
                "accentColor": "#22c55e",
            }
        ],
        "watermark_path": str(watermark_path),
        "voiceover_path": str(vo_path),
        "sound_design_options": {
            "enable_auto_sfx": True,
            "enable_bgm_ducking": True,
            "enable_auto_bleep": False,
        },
    }

    conn = get_db(db_path)
    try:
        conn.execute(
            """
            INSERT INTO projects (
                id, name, type, source_url, source_path,
                status, metadata_json, created_at, updated_at
            )
            VALUES (?, ?, 'affiliate', NULL, ?, 'studio_ready', '{}', ?, ?)
            """,
            (project_id, "Affiliate Render Test", str(media_path), now, now),
        )
        conn.execute(
            """
            INSERT INTO clips (
                id, project_id, title, start_sec, end_sec,
                brief_match_score, viral_score, reasoning,
                animation_cues_json, edit_state_json, status,
                created_at, updated_at
            )
            VALUES (?, ?, 'Affiliate Clip', 0.0, 8.0, 100, 90, 'Imported from Affiliate Studio', '[]', ?, 'draft', ?, ?)
            """,
            (clip_id, project_id, json.dumps(edit_state), now, now),
        )
        conn.execute(
            """
            INSERT INTO reframe_plans (project_id, plan_json, updated_at)
            VALUES (?, ?, ?)
            """,
            (
                project_id,
                json.dumps(
                    {
                        "source_width": 1920,
                        "source_height": 1080,
                        "dominant_mode": "single",
                        "crop_x_ratio": 0.42,
                        "secondary_crop_x_ratio": None,
                        "keyframes": [],
                    }
                ),
                now,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    captured_props: list[dict] = []
    captured_post_calls: list[dict] = []

    def fake_render(
        props_path: Path,
        output_path: Path,
        use_nvenc: bool,
        runner=None,
    ) -> dict:
        captured_props.append(json.loads(props_path.read_text(encoding="utf-8")))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"rendered-mp4")
        return {
            "output_path": str(output_path),
            "codec": "libx264",
            "fallback_used": False,
        }

    def fake_post_process(
        rendered_path: Path,
        speech_ranges,
        sfx_events,
        bleep_ranges,
        bgm_path=None,
        voiceover_path=None,
        runner=None,
    ) -> Path:
        captured_post_calls.append(
            {
                "rendered_path": rendered_path,
                "speech_ranges": speech_ranges,
                "sfx_events": sfx_events,
                "bleep_ranges": bleep_ranges,
                "bgm_path": bgm_path,
                "voiceover_path": voiceover_path,
            }
        )
        return rendered_path

    monkeypatch.setattr("reelo_engine.main.render_clip_with_fallback", fake_render)
    monkeypatch.setattr("reelo_engine.main.post_process_rendered_audio", fake_post_process)
    monkeypatch.setattr("reelo_engine.main.check_environment", lambda: {"nvenc": False})

    app = create_app(db_path=db_path)
    with TestClient(app) as client:
        # GET /api/studio/clips/{clip_id} exposes voiceover_path
        clip_res = client.get(f"/api/studio/clips/{clip_id}")
        assert clip_res.status_code == 200
        assert clip_res.json()["voiceover_path"] == str(vo_path)

        # POST /api/studio/clips/{clip_id}/render succeeds even with empty words on Affiliate clip
        render_res = client.post(f"/api/studio/clips/{clip_id}/render")
        assert render_res.status_code == 200
        job_id = render_res.json()["job_id"]

        deadline = time.time() + 5.0
        job_data = None
        while time.time() < deadline:
            jr = client.get(f"/api/jobs/{job_id}")
            assert jr.status_code == 200
            job_data = jr.json()
            if job_data["status"] in ("completed", "failed"):
                break
            time.sleep(0.05)

        assert job_data is not None
        assert job_data["status"] == "completed", job_data

    assert len(captured_props) == 1
    props = captured_props[0]
    assert props["watermarkSrc"] == str(watermark_path)
    assert props["reframeMode"] == "single"
    assert props["reframeCropX"] == pytest.approx(0.42)
    assert "reframeSecondaryCropX" not in props
    assert props["segments"] == [{"startSec": 0.0, "endSec": 8.0}]

    assert len(captured_post_calls) == 1
    post_call = captured_post_calls[0]
    assert post_call["voiceover_path"] == vo_path
    assert post_call["bgm_path"] is not None
    assert len(post_call["sfx_events"]) == 1
    assert post_call["sfx_events"][0]["at_sec"] == pytest.approx(1.0)
