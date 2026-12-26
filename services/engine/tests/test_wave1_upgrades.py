from __future__ import annotations

import json
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from reelo_engine.ai_client import AIClient
from reelo_engine.clipper import (
    ALLOWED_ANIMATION_TEMPLATES,
    AnimationCue,
    BriefRequest,
    ClipCandidate,
    ClipCandidateList,
    _build_user_prompt,
    find_brief_clips,
)
from reelo_engine.db import get_db, init_db
from reelo_engine.main import create_app
from reelo_engine.reframe import analyze_video_reframe
from reelo_engine.sound_design import (
    TEMPLATE_TO_SFX,
    build_audio_mix_command,
    build_sfx_events_from_overlays,
    probe_has_audio_stream,
)
from reelo_engine.stt import TranscriptResult, WordTimestamp
from reelo_engine.studio import (
    SUPPORTED_OVERLAY_TEMPLATES,
    build_render_props,
    stitch_video_clips,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# 1. Silent Video Audio Support + 32-Template SFX Mapping
# ---------------------------------------------------------------------------


def test_silent_video_audio_mix_has_no_0a_and_preserves_voiceover(tmp_path: Path) -> None:
    video_path = tmp_path / "silent_kling_clip.mp4"
    output_path = tmp_path / "mixed.mp4"
    vo_path = tmp_path / "voiceover.mp3"
    bgm_path = tmp_path / "bgm.wav"

    # Silent clip + voiceover: must synthesize anullsrc, never reference [0:a],
    # use duration=longest, and omit -shortest so VO is never truncated.
    cmd_vo = build_audio_mix_command(
        video_path=video_path,
        output_path=output_path,
        speech_ranges=[],
        sfx_events=[],
        bleep_ranges=[],
        bgm_path=None,
        voiceover_path=vo_path,
        has_video_audio=False,
    )
    assert cmd_vo[0] == "ffmpeg"
    fc_vo = cmd_vo[cmd_vo.index("-filter_complex") + 1]
    assert "[0:a]" not in fc_vo
    assert "anullsrc=channel_layout=stereo:sample_rate=44100" in fc_vo
    assert "amix=inputs=2:duration=longest" in fc_vo
    assert "-shortest" not in cmd_vo

    # Silent clip + BGM only (no VO): no [0:a], duration=first, -shortest present
    cmd_bgm = build_audio_mix_command(
        video_path=video_path,
        output_path=output_path,
        speech_ranges=[],
        sfx_events=[],
        bleep_ranges=[],
        bgm_path=bgm_path,
        voiceover_path=None,
        has_video_audio=False,
    )
    fc_bgm = cmd_bgm[cmd_bgm.index("-filter_complex") + 1]
    assert "[0:a]" not in fc_bgm
    assert "anullsrc=channel_layout=stereo:sample_rate=44100" in fc_bgm
    assert "amix=inputs=2:duration=first" in fc_bgm
    assert "-shortest" in cmd_bgm


def test_probe_has_audio_stream(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    sample = tmp_path / "clip.mp4"

    class FakeProc:
        def __init__(self, rc: int, stdout: str) -> None:
            self.returncode = rc
            self.stdout = stdout
            self.stderr = ""

    monkeypatch.setattr(
        "reelo_engine.sound_design.subprocess.run",
        lambda *args, **kwargs: FakeProc(0, "1\n"),
    )
    assert probe_has_audio_stream(sample) is True

    monkeypatch.setattr(
        "reelo_engine.sound_design.subprocess.run",
        lambda *args, **kwargs: FakeProc(0, ""),
    )
    assert probe_has_audio_stream(sample) is False


def test_all_32_templates_mapped_to_semantic_sfx() -> None:
    assert len(SUPPORTED_OVERLAY_TEMPLATES) == 32
    assert set(TEMPLATE_TO_SFX.keys()) == SUPPORTED_OVERLAY_TEMPLATES
    assert set(TEMPLATE_TO_SFX.values()) <= {"riser", "cash_register", "pop", "whoosh"}

    starter_assets = [
        {"category": "sfx", "file_path": r"C:\assets\sfx\riser.wav"},
        {"category": "sfx", "file_path": r"C:\assets\sfx\cash_register.wav"},
        {"category": "sfx", "file_path": r"C:\assets\sfx\pop.wav"},
        {"category": "sfx", "file_path": r"C:\assets\sfx\whoosh.wav"},
    ]
    overlays = [
        {"template": tmpl, "startSec": float(idx)}
        for idx, tmpl in enumerate(sorted(SUPPORTED_OVERLAY_TEMPLATES))
    ]
    events = build_sfx_events_from_overlays(overlays, starter_assets, clip_start=0.0)
    assert len(events) == 32
    for ov, ev in zip(overlays, events):
        expected_stem = TEMPLATE_TO_SFX[ov["template"]]
        assert Path(ev["path"]).stem.lower() == expected_stem


# ---------------------------------------------------------------------------
# 2. Multi-Clip Affiliate Stitching
# ---------------------------------------------------------------------------


def test_stitch_video_clips_single_and_multi(tmp_path: Path) -> None:
    c1 = tmp_path / "scene1.mp4"
    c2 = tmp_path / "scene2.mp4"
    c1.write_bytes(b"fake1")
    c2.write_bytes(b"fake2")
    out = tmp_path / "stitched.mp4"

    # Single clip returns immediately without invoking runner
    called: list[list[str]] = []

    def fake_runner(cmd: list[str]) -> tuple[int, str, str]:
        called.append(cmd)
        out.write_bytes(b"stitched-bytes")
        return (0, "ok", "")

    assert stitch_video_clips([c1], out, runner=fake_runner) == c1
    assert called == []

    # Two clips build a 1080x1920 30fps concat filter_complex command
    result = stitch_video_clips([c1, c2], out, runner=fake_runner)
    assert result == out
    assert len(called) == 1
    cmd = called[0]
    assert cmd[0] == "ffmpeg"
    assert str(c1) in cmd
    assert str(c2) in cmd
    fc = cmd[cmd.index("-filter_complex") + 1]
    assert "scale=1080:1920:force_original_aspect_ratio=decrease" in fc
    assert "pad=1080:1920:(ow-iw)/2:(oh-ih)/2" in fc
    assert "fps=30" in fc
    assert "concat=n=2:v=1:a=0[vout]" in fc


def test_affiliate_send_to_studio_stitches_multiple_clips(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "reelo.db"
    init_db(db_path)
    monkeypatch.setenv("REELO_APPDATA_DIR", str(tmp_path / "appdata"))

    stitch_calls: list[list[Path]] = []

    def fake_stitch(video_paths: list[Path], output_path: Path, runner=None) -> Path:
        stitch_calls.append(list(video_paths))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"stitched-mp4")
        return output_path

    monkeypatch.setattr("reelo_engine.main.stitch_video_clips", fake_stitch)
    monkeypatch.setattr(
        "reelo_engine.main.probe_media_metadata",
        lambda _p: {"duration": 12.0, "width": 1080, "height": 1920, "fps": 30.0},
    )

    app = create_app(db_path=db_path)
    with TestClient(app) as client:
        proj = client.post(
            "/api/projects",
            json={"name": "Multi Scene Affiliate", "type": "affiliate"},
        ).json()
        project_id = proj["id"]

        res = client.post(
            f"/api/affiliate/projects/{project_id}/send-to-studio",
            files=[
                ("files", ("scene1.mp4", b"video-1", "video/mp4")),
                ("files", ("scene2.mp4", b"video-2", "video/mp4")),
            ],
            data={"title": "Promo Serum", "script_text": "Halo semua"},
        )
        assert res.status_code == 200
        clip_id = res.json()["clip_id"]
        assert len(stitch_calls) == 1
        assert len(stitch_calls[0]) == 2

        clip_state = client.get(f"/api/studio/clips/{clip_id}").json()
        assert "stitched_" in clip_state["media_path"]


# ---------------------------------------------------------------------------
# 3. Dynamic Reframe Keyframes + Fast Seeking
# ---------------------------------------------------------------------------


def test_build_render_props_forwards_reframe_keyframes(tmp_path: Path) -> None:
    media = tmp_path / "vod.mp4"
    media.write_bytes(b"mp4")
    clip = {"id": "clip-kf", "start_sec": 0.0, "end_sec": 6.0}
    words = [{"word": "Halo", "start": 0.5, "end": 1.2}]
    reframe_plan = {
        "source_width": 1920,
        "source_height": 1080,
        "dominant_mode": "single",
        "crop_x_ratio": 0.4,
        "secondary_crop_x_ratio": None,
        "keyframes": [
            {
                "time_sec": 0.0,
                "mode": "single",
                "crop_x_ratio": 0.35,
                "secondary_crop_x_ratio": None,
            },
            {
                "time_sec": 2.0,
                "mode": "split_screen",
                "crop_x_ratio": 0.25,
                "secondary_crop_x_ratio": 0.75,
            },
        ],
    }

    props = build_render_props(clip, media, words, reframe_plan=reframe_plan)
    assert props["reframeKeyframes"] == [
        {
            "timeSec": 0.0,
            "mode": "single",
            "cropXRatio": 0.35,
            "secondaryCropXRatio": None,
        },
        {
            "timeSec": 2.0,
            "mode": "split_screen",
            "cropXRatio": 0.25,
            "secondaryCropXRatio": 0.75,
        },
    ]


def test_analyze_video_reframe_uses_fast_seeking(tmp_path: Path) -> None:
    video_path = tmp_path / "seek_test.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(video_path), fourcc, 10.0, (320, 180))
    assert writer.isOpened()
    try:
        frame = np.zeros((180, 320, 3), dtype=np.uint8)
        for _ in range(30):
            writer.write(frame)
    finally:
        writer.release()

    plan = analyze_video_reframe(video_path, sample_fps=2.0)
    assert plan.source_width == 320
    assert plan.source_height == 180
    # 30 frames at 10fps sampled at 2fps (interval 5) -> 6 keyframes at 0.0..2.5s
    assert len(plan.keyframes) == 6
    assert plan.keyframes[0].time_sec == pytest.approx(0.0)
    assert plan.keyframes[-1].time_sec == pytest.approx(2.5)


# ---------------------------------------------------------------------------
# 4. Clipper AI 32 Templates + Long VOD Chunking + Ollama num_ctx
# ---------------------------------------------------------------------------


def test_ollama_payload_includes_num_ctx_8192(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[dict[str, Any]] = []

    class FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"message": {"content": '{"clips": []}'}}

    def fake_post(url: str, **kwargs: Any) -> FakeResp:
        captured.append(kwargs.get("json") or {})
        return FakeResp()

    monkeypatch.setattr(httpx, "post", fake_post)
    client = AIClient(mode="local")
    client.complete_json("sys", "usr", ClipCandidateList)
    assert len(captured) == 1
    assert captured[0]["options"] == {"num_ctx": 8192}


def test_clipper_supports_all_32_templates_and_long_vod_chunking() -> None:
    assert set(ALLOWED_ANIMATION_TEMPLATES) == SUPPORTED_OVERLAY_TEMPLATES
    assert len(ALLOWED_ANIMATION_TEMPLATES) == 32

    # Every one of the 32 templates validates cleanly as an AnimationCue
    for tmpl in ALLOWED_ANIMATION_TEMPLATES:
        cue = AnimationCue(template=tmpl, at_sec=5.0, title=f"Cue {tmpl}")
        assert cue.template == tmpl

    # Build a 25-minute (1500s) transcript (> 900s threshold)
    words = [
        WordTimestamp(word=f"kata{i}", start=float(i * 10), end=float(i * 10 + 1.0))
        for i in range(150)
    ]
    long_transcript = TranscriptResult(
        language="id",
        duration=1500.0,
        words=words,
        full_text=" ".join(w.word for w in words),
    )
    req = BriefRequest(
        brief_text="Cari momen edukasi paling menarik",
        clip_count=3,
        min_sec=30,
        max_sec=60,
    )

    prompt = _build_user_prompt(long_transcript, req)
    for tmpl in ALLOWED_ANIMATION_TEMPLATES:
        assert tmpl in prompt

    calls_seen: list[str] = []

    class FakeChunkAI:
        def complete_json(
            self,
            system_prompt: str,
            user_prompt: str,
            schema: type[ClipCandidateList],
            images=None,
        ) -> ClipCandidateList:
            chunk_idx = len(calls_seen)
            calls_seen.append(user_prompt)
            if chunk_idx == 0:
                return ClipCandidateList(
                    clips=[
                        ClipCandidate(
                            title="Overlap Best",
                            start_sec=695.0,
                            end_sec=740.0,
                            brief_match_score=95,
                            viral_score=90,
                            reasoning="Top clip near chunk boundary.",
                            animation_cues=[
                                AnimationCue(
                                    template="MythVsFactCard",
                                    at_sec=700.0,
                                    title="Mitos vs Fakta",
                                )
                            ],
                        ),
                        ClipCandidate(
                            title="Early Insight",
                            start_sec=100.0,
                            end_sec=145.0,
                            brief_match_score=80,
                            viral_score=82,
                            reasoning="Solid early insight.",
                        ),
                    ]
                )
            if chunk_idx == 1:
                return ClipCandidateList(
                    clips=[
                        # Overlaps heavily with "Overlap Best" (IoU > 0.5) -> must be deduplicated
                        ClipCandidate(
                            title="Overlap Duplicate",
                            start_sec=696.0,
                            end_sec=741.0,
                            brief_match_score=82,
                            viral_score=80,
                            reasoning="Duplicate from overlap window.",
                        ),
                        ClipCandidate(
                            title="Mid Insight",
                            start_sec=1000.0,
                            end_sec=1045.0,
                            brief_match_score=91,
                            viral_score=88,
                            reasoning="Strong middle insight.",
                        ),
                    ]
                )
            return ClipCandidateList(
                clips=[
                    ClipCandidate(
                        title="Late Insight",
                        start_sec=1400.0,
                        end_sec=1450.0,
                        brief_match_score=70,
                        viral_score=75,
                        reasoning="Late insight.",
                    )
                ]
            )

    clips = find_brief_clips(long_transcript, req, FakeChunkAI())  # type: ignore[arg-type]
    # 1500s split into 720s windows with 30s overlap (step 690s) -> 3 chunks
    assert len(calls_seen) == 3
    assert len(clips) == 3
    titles = [c.title for c in clips]
    assert "Overlap Duplicate" not in titles
    assert titles == ["Overlap Best", "Mid Insight", "Early Insight"]
    assert clips[0].animation_cues[0].template == "MythVsFactCard"


# ---------------------------------------------------------------------------
# 5. Media Streaming, System Reveal, Studio Clips, Delete, & Batch Export
# ---------------------------------------------------------------------------


def test_media_stream_200_206_and_403_traversal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    appdata = tmp_path / "appdata"
    media_dir = appdata / "media" / "p1"
    media_dir.mkdir(parents=True, exist_ok=True)
    sample_file = media_dir / "sample.mp4"
    payload_bytes = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    sample_file.write_bytes(payload_bytes)

    outside_file = tmp_path / "secret.txt"
    outside_file.write_text("top-secret", encoding="utf-8")

    monkeypatch.setenv("REELO_APPDATA_DIR", str(appdata))
    db_path = tmp_path / "reelo.db"
    init_db(db_path)

    app = create_app(db_path=db_path)
    with TestClient(app) as client:
        # 200 full stream
        r200 = client.get("/api/media/stream", params={"path": str(sample_file)})
        assert r200.status_code == 200
        assert r200.content == payload_bytes
        assert r200.headers.get("accept-ranges") == "bytes"

        # 206 partial content Range request
        r206 = client.get(
            "/api/media/stream",
            params={"path": str(sample_file)},
            headers={"Range": "bytes=10-19"},
        )
        assert r206.status_code == 206
        assert r206.content == payload_bytes[10:20]
        assert r206.headers.get("content-range") == f"bytes 10-19/{len(payload_bytes)}"

        # 403 direct outside path
        r403_outside = client.get("/api/media/stream", params={"path": str(outside_file)})
        assert r403_outside.status_code == 403

        # 403 path traversal via ..
        traversal = str(media_dir / ".." / ".." / ".." / "secret.txt")
        r403_trav = client.get("/api/media/stream", params={"path": traversal})
        assert r403_trav.status_code == 403

        # 404 missing file inside AppData
        r404 = client.get(
            "/api/media/stream",
            params={"path": str(media_dir / "does_not_exist.mp4")},
        )
        assert r404.status_code == 404


def test_system_reveal_studio_clips_and_delete_endpoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    appdata = tmp_path / "appdata"
    render_file = appdata / "renders" / "p1" / "clip1.mp4"
    render_file.parent.mkdir(parents=True, exist_ok=True)
    render_file.write_bytes(b"mp4-data")

    asset_file = appdata / "assets" / "sfx" / "custom_ping.wav"
    asset_file.parent.mkdir(parents=True, exist_ok=True)
    asset_file.write_bytes(b"RIFFfakewav")

    monkeypatch.setenv("REELO_APPDATA_DIR", str(appdata))
    db_path = tmp_path / "reelo.db"
    init_db(db_path)

    popen_calls: list[list[str]] = []

    class FakePopen:
        def __init__(self, cmd: list[str], *args: Any, **kwargs: Any) -> None:
            popen_calls.append(list(cmd))

    monkeypatch.setattr(subprocess, "Popen", FakePopen)

    app = create_app(db_path=db_path)
    with TestClient(app) as client:
        # POST /api/system/reveal -> 403 outside AppData
        bad_reveal = client.post(
            "/api/system/reveal",
            json={"path": str(tmp_path / "outside.txt")},
        )
        assert bad_reveal.status_code == 403
        assert popen_calls == []

        # POST /api/system/reveal -> 200 inside AppData
        ok_reveal = client.post(
            "/api/system/reveal",
            json={"path": str(render_file)},
        )
        assert ok_reveal.status_code == 200
        assert ok_reveal.json()["ok"] is True
        assert len(popen_calls) == 1

        # Create 2 projects and seed clips + custom asset
        p1 = client.post("/api/projects", json={"name": "Podcast Alpha", "type": "clipper"}).json()
        p2 = client.post("/api/projects", json={"name": "Affiliate Beta", "type": "affiliate"}).json()

        c1_id = str(uuid.uuid4())
        c2_id = str(uuid.uuid4())
        asset_id = str(uuid.uuid4())
        now = _utc_now()
        conn = get_db(db_path)
        try:
            conn.execute(
                """
                INSERT INTO clips (
                    id, project_id, title, start_sec, end_sec,
                    brief_match_score, viral_score, reasoning,
                    animation_cues_json, edit_state_json, output_path, status,
                    created_at, updated_at
                )
                VALUES (?, ?, 'Alpha Hook', 5.0, 40.0, 94, 89, 'Great', '[]', '{}', ?, 'rendered', ?, ?)
                """,
                (c1_id, p1["id"], str(render_file), now, now),
            )
            conn.execute(
                """
                INSERT INTO clips (
                    id, project_id, title, start_sec, end_sec,
                    brief_match_score, viral_score, reasoning,
                    animation_cues_json, edit_state_json, output_path, status,
                    created_at, updated_at
                )
                VALUES (?, ?, 'Beta Demo', 0.0, 15.0, 100, 90, 'Affiliate', '[]', '{}', NULL, 'draft', ?, ?)
                """,
                (c2_id, p2["id"], now, now),
            )
            conn.execute(
                """
                INSERT INTO asset_library (id, name, category, file_path, is_starter, tags_json, created_at)
                VALUES (?, 'Custom Ping', 'sfx', ?, 0, '[]', ?)
                """,
                (asset_id, str(asset_file), now),
            )
            conn.commit()
        finally:
            conn.close()

        # GET /api/studio/clips lists clips across all projects
        studio_clips_res = client.get("/api/studio/clips")
        assert studio_clips_res.status_code == 200
        studio_clips = studio_clips_res.json()["clips"]
        assert len(studio_clips) == 2
        by_id = {c["clip_id"]: c for c in studio_clips}
        assert by_id[c1_id]["project_title"] == "Podcast Alpha"
        assert by_id[c1_id]["brief_match_score"] == 94
        assert by_id[c1_id]["render_output_path"] == str(render_file)
        assert by_id[c2_id]["project_title"] == "Affiliate Beta"

        # DELETE /api/assets/{asset_id}
        del_asset = client.delete(f"/api/assets/{asset_id}")
        assert del_asset.status_code == 200
        assert del_asset.json() == {"deleted": True, "id": asset_id}
        assert not asset_file.exists()
        assert client.delete(f"/api/assets/{asset_id}").status_code == 404

        # DELETE /api/projects/{project_id} cascades clips
        del_proj = client.delete(f"/api/projects/{p1['id']}")
        assert del_proj.status_code == 200
        assert del_proj.json() == {"deleted": True, "id": p1["id"]}
        assert client.delete(f"/api/projects/{p1['id']}").status_code == 404

        remaining_clips = client.get("/api/studio/clips").json()["clips"]
        assert [c["clip_id"] for c in remaining_clips] == [c2_id]


def test_batch_export_passes_ai_client_and_preserves_per_clip_watermark_and_vo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    appdata = tmp_path / "appdata"
    monkeypatch.setenv("REELO_APPDATA_DIR", str(appdata))
    db_path = tmp_path / "reelo.db"
    init_db(db_path)

    media_path = tmp_path / "clip_src.mp4"
    media_path.write_bytes(b"video")
    saved_wm = tmp_path / "saved_watermark.png"
    saved_wm.write_bytes(b"\x89PNG")
    saved_vo = tmp_path / "saved_vo.mp3"
    saved_vo.write_bytes(b"ID3vo")

    project_id = str(uuid.uuid4())
    clip_id = str(uuid.uuid4())
    now = _utc_now()
    edit_state = {
        "subtitle_preset": "hormozi",
        "overlays": [],
        "watermark_path": str(saved_wm),
        "voiceover_path": str(saved_vo),
        "words": [{"word": "Halo", "start": 0.0, "end": 1.0, "deleted": False}],
    }

    conn = get_db(db_path)
    try:
        conn.execute(
            """
            INSERT INTO projects (
                id, name, type, source_url, source_path,
                status, metadata_json, created_at, updated_at
            )
            VALUES (?, 'Batch AI Test', 'clipper', NULL, ?, 'analyzed', '{}', ?, ?)
            """,
            (project_id, str(media_path), now, now),
        )
        conn.execute(
            """
            INSERT INTO clips (
                id, project_id, title, start_sec, end_sec,
                brief_match_score, viral_score, reasoning,
                animation_cues_json, edit_state_json, status,
                created_at, updated_at
            )
            VALUES (?, ?, 'Clip VO', 0.0, 2.0, 92, 88, 'Good', '[]', ?, 'draft', ?, ?)
            """,
            (clip_id, project_id, json.dumps(edit_state), now, now),
        )
        conn.commit()
    finally:
        conn.close()

    captured_props: list[dict[str, Any]] = []
    captured_vo: list[Path | None] = []
    captured_ai: list[Any] = []

    def fake_render(props_path: Path, output_path: Path, use_nvenc: bool, runner=None) -> dict:
        captured_props.append(json.loads(props_path.read_text(encoding="utf-8")))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"rendered")
        return {"output_path": str(output_path), "codec": "libx264", "fallback_used": False}

    def fake_post(rendered_path: Path, *args: Any, voiceover_path=None, **kwargs: Any) -> Path:
        captured_vo.append(voiceover_path)
        return rendered_path

    def fake_meta(clip, brief_text, transcript_text, ai=None):
        captured_ai.append(ai)
        return {
            "tiktok": {"title": "T", "caption": "C", "hashtags": ["#fyp"]},
            "reels": {"title": "R", "caption": "C", "hashtags": ["#reels"]},
            "shorts": {"title": "S", "caption": "C", "hashtags": ["#shorts"]},
        }

    monkeypatch.setattr("reelo_engine.main.render_clip_with_fallback", fake_render)
    monkeypatch.setattr("reelo_engine.main.post_process_rendered_audio", fake_post)
    monkeypatch.setattr("reelo_engine.main.generate_auto_post_metadata", fake_meta)
    monkeypatch.setattr(
        "reelo_engine.main.check_environment",
        lambda: {"nvenc": False, "ollama_running": True},
    )

    app = create_app(db_path=db_path)
    with TestClient(app) as client:
        res = client.post(
            f"/api/clipper/projects/{project_id}/batch-export",
            json={
                "clip_ids": [clip_id],
                "brief_text": "Promo produk",
                "watermark_path": None,
                "enable_auto_sfx": False,
                "enable_bgm_ducking": False,
                "enable_auto_bleep": False,
            },
        )
        assert res.status_code == 200
        job_id = res.json()["job_id"]

        deadline = time.monotonic() + 5.0
        job_data = None
        while time.monotonic() < deadline:
            job_data = client.get(f"/api/jobs/{job_id}").json()
            if job_data["status"] in ("completed", "failed"):
                break
            time.sleep(0.05)

        assert job_data is not None and job_data["status"] == "completed", job_data

    assert len(captured_props) == 1
    assert captured_props[0]["watermarkSrc"] == str(saved_wm)
    assert captured_vo == [saved_vo]
    assert len(captured_ai) == 1
    assert isinstance(captured_ai[0], AIClient)
    assert captured_ai[0].mode == "local"
