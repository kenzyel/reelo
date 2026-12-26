from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from reelo_engine.batch_export import (
    generate_auto_post_metadata,
    write_metadata_sidecars,
)
from reelo_engine.compliance import DEFAULT_SHADOWBAN_WORDS, check_clip_compliance
from reelo_engine.db import get_db, init_db
from reelo_engine.main import create_app
from reelo_engine.sound_design import (
    build_audio_mix_command,
    build_sfx_events_from_overlays,
    map_source_range_to_output_ranges,
    map_source_sec_to_output_sec,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def test_compliance_checker_flags_missing_watermark_duration_and_banned_words(
    tmp_path: Path,
) -> None:
    assert "anjing" in DEFAULT_SHADOWBAN_WORDS
    assert "judi" in DEFAULT_SHADOWBAN_WORDS
    assert "fuck" in DEFAULT_SHADOWBAN_WORDS

    clip = {
        "id": "clip-1",
        "title": "Tips Cuan Cepat",
        "start_sec": 0.0,
        "end_sec": 12.0,
    }
    words = [
        {"word": "Halo", "start": 0.5, "end": 1.0, "deleted": False},
        {"word": "anjing!", "start": 2.0, "end": 2.6, "deleted": False},
        {"word": "promo", "start": 3.0, "end": 3.5, "deleted": False},
        {"word": "slot", "start": 4.0, "end": 4.5, "deleted": False},
        {"word": "gacor", "start": 5.0, "end": 5.5, "deleted": False},
        {"word": "bangsat", "start": 6.0, "end": 6.5, "deleted": True},
    ]

    result = check_clip_compliance(
        clip=clip,
        brief_text="Wajib ada watermark logo brand, durasi 30-60 detik, dilarang menyebut gacor",
        words=words,
        watermark_path=None,
        min_sec=30.0,
        max_sec=60.0,
        banned_words=["gacor"],
    )

    assert result["passed"] is False
    checks_by_id = {c["id"]: c for c in result["checks"]}
    assert set(checks_by_id.keys()) == {"watermark", "duration", "banned_words"}
    assert checks_by_id["watermark"]["passed"] is False
    assert checks_by_id["duration"]["passed"] is False
    assert checks_by_id["banned_words"]["passed"] is False

    # Deleted banned word ("bangsat") must NOT be flagged for bleeping
    bleep_words = [b["word"].lower().strip("!") for b in result["bleep_ranges"]]
    assert "anjing" in bleep_words
    assert "slot" in bleep_words
    assert "gacor" in bleep_words
    assert "bangsat" not in bleep_words
    assert result["bleep_ranges"][0]["start_sec"] == pytest.approx(2.0)
    assert result["bleep_ranges"][0]["end_sec"] == pytest.approx(2.6)

    # Now provide valid watermark, compliant duration, and clean words -> passes
    watermark_file = tmp_path / "brand_logo.png"
    watermark_file.write_bytes(b"\x89PNG\r\n\x1a\n")
    clean_clip = {
        "id": "clip-2",
        "title": "Tips Aman",
        "start_sec": 0.0,
        "end_sec": 45.0,
    }
    clean_words = [
        {"word": "Halo", "start": 0.5, "end": 1.0, "deleted": False},
        {"word": "teman", "start": 1.1, "end": 1.6, "deleted": False},
    ]
    clean_result = check_clip_compliance(
        clip=clean_clip,
        brief_text="Wajib ada watermark logo brand, durasi 30-60 detik",
        words=clean_words,
        watermark_path=str(watermark_file),
        min_sec=30.0,
        max_sec=60.0,
    )
    assert clean_result["passed"] is True
    assert all(c["passed"] is True for c in clean_result["checks"])
    assert clean_result["bleep_ranges"] == []


def test_build_audio_mix_command_handles_no_bgm_bleeps_sfx_and_windows_paths_with_spaces(
    tmp_path: Path,
) -> None:
    spaced_dir = tmp_path / "My Client Videos (2026)"
    spaced_dir.mkdir(parents=True, exist_ok=True)
    video_path = spaced_dir / "clip 01 final.mp4"
    output_path = spaced_dir / "clip 01 mixed.mp4"
    bgm_path = spaced_dir / "lofi chill bgm.wav"
    sfx_whoosh = spaced_dir / "whoosh transition.wav"
    sfx_pop = spaced_dir / "pop accent.wav"

    # 1. No BGM, no SFX, no bleeps -> returns empty list []
    noop_cmd = build_audio_mix_command(
        video_path=video_path,
        output_path=output_path,
        speech_ranges=[(0.5, 4.0)],
        sfx_events=[],
        bleep_ranges=[],
        bgm_path=None,
    )
    assert noop_cmd == []

    # 2. Only bleeps (no BGM, no SFX)
    bleep_only_cmd = build_audio_mix_command(
        video_path=video_path,
        output_path=output_path,
        speech_ranges=[(0.5, 4.0)],
        sfx_events=[],
        bleep_ranges=[(1.2, 1.8)],
        bgm_path=None,
    )
    assert bleep_only_cmd[0] == "ffmpeg"
    assert str(video_path) in bleep_only_cmd
    fc_bleep = bleep_only_cmd[bleep_only_cmd.index("-filter_complex") + 1]
    assert "between(t,1.200,1.800)" in fc_bleep
    assert "sine=frequency=1000" in fc_bleep
    assert str(spaced_dir) not in fc_bleep

    # 3. Full mix: BGM ducking + SFX adelay + 1000Hz bleep + Windows paths with spaces/colons
    full_cmd = build_audio_mix_command(
        video_path=video_path,
        output_path=output_path,
        speech_ranges=[(0.5, 3.0), (5.0, 8.5)],
        sfx_events=[
            {"path": str(sfx_whoosh), "at_sec": 1.25, "volume": 0.8},
            {"path": str(sfx_pop), "at_sec": 4.5, "volume": 0.7},
        ],
        bleep_ranges=[(2.0, 2.4)],
        bgm_path=bgm_path,
        bgm_volume=0.22,
        duck_volume=0.06,
        smooth_ducking=False,
    )

    assert full_cmd[0] == "ffmpeg"
    # Every input file must be passed via separate -i arguments
    input_paths: list[str] = []
    for idx, token in enumerate(full_cmd):
        if token == "-i" and idx + 1 < len(full_cmd):
            input_paths.append(full_cmd[idx + 1])

    assert str(video_path) in input_paths
    assert str(bgm_path) in input_paths
    assert str(sfx_whoosh) in input_paths
    assert str(sfx_pop) in input_paths

    fc_idx = full_cmd.index("-filter_complex")
    filter_complex = full_cmd[fc_idx + 1]

    # Never embed raw file paths inside -filter_complex
    assert str(spaced_dir) not in filter_complex
    assert "whoosh transition.wav" not in filter_complex
    assert "lofi chill bgm.wav" not in filter_complex

    # Ducking, bleeping, and SFX delay filters must be present
    assert "enable='between(t,0.500,3.000)+between(t,5.000,8.500)'" in filter_complex
    assert "between(t,2.000,2.400)" in filter_complex
    assert "sine=frequency=1000" in filter_complex
    assert "adelay=1250" in filter_complex
    assert "adelay=4500" in filter_complex
    assert "amix=inputs=5" in filter_complex
    assert full_cmd[-1] == str(output_path)


    # 4. Voiceover track mixed cleanly as separate -i input (never embedded in filter_complex)
    vo_path = spaced_dir / "affiliate voiceover id.mp3"
    vo_only_cmd = build_audio_mix_command(
        video_path=video_path,
        output_path=output_path,
        speech_ranges=[],
        sfx_events=[],
        bleep_ranges=[],
        bgm_path=None,
        voiceover_path=vo_path,
    )
    assert vo_only_cmd[0] == "ffmpeg"
    vo_inputs = [
        vo_only_cmd[idx + 1]
        for idx, tok in enumerate(vo_only_cmd)
        if tok == "-i" and idx + 1 < len(vo_only_cmd)
    ]
    assert str(video_path) in vo_inputs
    assert str(vo_path) in vo_inputs
    fc_vo = vo_only_cmd[vo_only_cmd.index("-filter_complex") + 1]
    assert str(spaced_dir) not in fc_vo
    assert "[vo_a]" in fc_vo
    assert "amix=inputs=2" in fc_vo


def test_map_source_timestamps_across_jump_cut_and_prepended_teaser() -> None:
    # Concatenated output timeline:
    # 0. Teaser [25.0, 28.0]  -> output [0.0, 3.0]
    # 1. Body 1 [10.0, 12.0]  -> output [3.0, 5.0]
    #    (deleted-word gap: 12.0 .. 15.0)
    # 2. Body 2 [15.0, 28.0]  -> output [5.0, 18.0]
    segments = [
        {"startSec": 25.0, "endSec": 28.0},
        {"startSec": 10.0, "endSec": 12.0},
        {"startSec": 15.0, "endSec": 28.0},
    ]

    # Banned word inside teaser AND main body [26.0, 26.5] -> bleeped at BOTH output ranges
    assert map_source_range_to_output_ranges(26.0, 26.5, segments) == [
        (1.0, 1.5),
        (16.0, 16.5),
    ]

    # Banned word after jump cut [16.0, 16.4] -> output [6.0, 6.4]
    assert map_source_range_to_output_ranges(16.0, 16.4, segments) == [(6.0, 6.4)]

    # Interval strictly inside deleted gap [12.5, 14.0] -> empty
    assert map_source_range_to_output_ranges(12.5, 14.0, segments) == []

    # Point mapping: prefers main body segment when duplicated in teaser
    assert map_source_sec_to_output_sec(26.0, segments) == pytest.approx(16.0)
    # Point mapping across jump cut
    assert map_source_sec_to_output_sec(10.5, segments) == pytest.approx(3.5)
    assert map_source_sec_to_output_sec(16.5, segments) == pytest.approx(6.5)
    # Point in deleted gap -> None
    assert map_source_sec_to_output_sec(13.0, segments) is None

    # SFX events use concatenated output timeline, preferring main body & dropping deleted gap
    starter_assets = [
        {"category": "sfx", "file_path": r"C:\assets\sfx\whoosh.wav"},
        {"category": "sfx", "file_path": r"C:\assets\sfx\cash_register.wav"},
    ]
    overlays = [
        {"template": "StatCounter", "startSec": 26.0},
        {"template": "HeadlineCallout", "startSec": 16.5},
        {"template": "HeadlineCallout", "startSec": 13.0},  # deleted gap
    ]
    sfx_events = build_sfx_events_from_overlays(
        overlays,
        starter_assets,
        clip_start=10.0,
        segments=segments,
    )
    assert len(sfx_events) == 2
    assert sfx_events[0]["at_sec"] == pytest.approx(16.0)
    assert sfx_events[1]["at_sec"] == pytest.approx(6.5)


def test_generate_auto_post_metadata_and_write_sidecars(tmp_path: Path) -> None:
    clip = {
        "id": "clip-99",
        "title": "Cara Hemat 50% Biaya Listrik Rumah",
        "start_sec": 0.0,
        "end_sec": 42.0,
    }
    brief_text = "Konten edukasi hemat listrik untuk keluarga muda Indonesia"
    transcript_text = "Ini tiga trik sederhana biar tagihan listrik bulanan turun drastis."

    # Deterministic fallback when ai=None
    metadata = generate_auto_post_metadata(
        clip=clip,
        brief_text=brief_text,
        transcript_text=transcript_text,
        ai=None,
    )
    for platform in ("tiktok", "reels", "shorts"):
        assert platform in metadata
        entry = metadata[platform]
        assert isinstance(entry["title"], str) and len(entry["title"]) > 0
        assert isinstance(entry["caption"], str) and len(entry["caption"]) > 0
        assert isinstance(entry["hashtags"], list) and len(entry["hashtags"]) >= 3
        assert all(tag.startswith("#") for tag in entry["hashtags"])

    # Also verify graceful fallback when AI raises an error
    class FailingAI:
        def complete_json(self, *args, **kwargs):
            raise RuntimeError("Ollama offline")

    fallback_meta = generate_auto_post_metadata(
        clip=clip,
        brief_text=brief_text,
        transcript_text=transcript_text,
        ai=FailingAI(),  # type: ignore[arg-type]
    )
    assert set(fallback_meta.keys()) == {"tiktok", "reels", "shorts"}

    # Write sidecars next to MP4
    mp4_path = tmp_path / "exports" / "clip_99.mp4"
    mp4_path.parent.mkdir(parents=True, exist_ok=True)
    mp4_path.write_bytes(b"fake-mp4")

    json_path, txt_path = write_metadata_sidecars(mp4_path, metadata)
    assert json_path == mp4_path.parent / "clip_99_metadata.json"
    assert txt_path == mp4_path.parent / "clip_99_metadata.txt"
    assert json_path.exists()
    assert txt_path.exists()

    parsed_json = json.loads(json_path.read_text(encoding="utf-8"))
    assert parsed_json == metadata

    txt_content = txt_path.read_text(encoding="utf-8")
    assert "TIKTOK" in txt_content.upper()
    assert "REELS" in txt_content.upper()
    assert "SHORTS" in txt_content.upper()
    assert metadata["tiktok"]["title"] in txt_content


def test_compliance_and_batch_export_endpoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "reelo.db"
    init_db(db_path)
    monkeypatch.setenv("REELO_APPDATA_DIR", str(tmp_path / "appdata"))

    media_path = tmp_path / "podcast source.mp4"
    media_path.write_bytes(b"fake-video")
    watermark_path = tmp_path / "logo.png"
    watermark_path.write_bytes(b"\x89PNG\r\n\x1a\n")

    project_id = str(uuid.uuid4())
    clip_1_id = str(uuid.uuid4())
    clip_2_id = str(uuid.uuid4())
    transcript_id = str(uuid.uuid4())
    now = _utc_now()

    transcript_words = [
        {"word": "Strategi", "start": 0.0, "end": 0.5},
        {"word": "anjing", "start": 0.6, "end": 1.1},
        {"word": "cuan", "start": 1.2, "end": 1.8},
        {"word": "Kedua", "start": 10.0, "end": 10.5},
        {"word": "mantap", "start": 10.6, "end": 11.2},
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
            (project_id, "Batch Project", str(media_path), now, now),
        )
        conn.execute(
            """
            INSERT INTO transcripts (
                id, project_id, language, duration, full_text, words_json, created_at
            )
            VALUES (?, ?, 'id', 20.0, 'Strategi anjing cuan Kedua mantap', ?, ?)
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
            VALUES (?, ?, 'Clip Satu', 0.0, 2.0, 95, 90, 'Hook kuat', ?, '{}', 'draft', ?, ?)
            """,
            (
                clip_1_id,
                project_id,
                json.dumps(
                    [
                        {
                            "template": "StatCounter",
                            "at_sec": 0.5,
                            "duration_sec": 1.0,
                            "title": "Growth",
                            "value": "+50%",
                        }
                    ]
                ),
                now,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO clips (
                id, project_id, title, start_sec, end_sec,
                brief_match_score, viral_score, reasoning,
                animation_cues_json, edit_state_json, status,
                created_at, updated_at
            )
            VALUES (?, ?, 'Clip Dua', 10.0, 12.0, 88, 85, 'Insight tajam', '[]', '{}', 'draft', ?, ?)
            """,
            (clip_2_id, project_id, now, now),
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
                        "dominant_mode": "split_screen",
                        "crop_x_ratio": 0.28,
                        "secondary_crop_x_ratio": 0.72,
                        "keyframes": [],
                    }
                ),
                now,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    rendered_props_seen: list[dict] = []

    def fake_render(
        props_path: Path,
        output_path: Path,
        use_nvenc: bool,
        runner=None,
    ) -> dict:
        rendered_props_seen.append(json.loads(props_path.read_text(encoding="utf-8")))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"rendered-mp4")
        return {
            "output_path": str(output_path),
            "codec": "libx264",
            "fallback_used": False,
        }

    mixed_commands_seen: list[list[str]] = []

    def fake_audio_mix(
        rendered_path: Path,
        speech_ranges,
        sfx_events,
        bleep_ranges,
        bgm_path=None,
        voiceover_path=None,
        runner=None,
    ) -> Path:
        cmd = build_audio_mix_command(
            video_path=rendered_path,
            output_path=rendered_path.with_name(f"{rendered_path.stem}_mixed.mp4"),
            speech_ranges=speech_ranges,
            sfx_events=sfx_events,
            bleep_ranges=bleep_ranges,
            bgm_path=bgm_path,
            voiceover_path=voiceover_path,
        )
        if cmd:
            mixed_commands_seen.append(cmd)
        return rendered_path

    monkeypatch.setattr("reelo_engine.main.render_clip_with_fallback", fake_render)
    monkeypatch.setattr("reelo_engine.main.post_process_rendered_audio", fake_audio_mix)
    monkeypatch.setattr("reelo_engine.main.check_environment", lambda: {"nvenc": False})

    app = create_app(db_path=db_path)
    with TestClient(app) as client:
        # 1. Compliance endpoint flags missing watermark, short duration, and banned word
        comp_res = client.post(
            f"/api/studio/clips/{clip_1_id}/compliance",
            json={
                "brief_text": "Wajib pakai watermark logo brand",
                "watermark_path": None,
                "min_sec": 15.0,
                "max_sec": 60.0,
                "banned_words": None,
            },
        )
        assert comp_res.status_code == 200
        comp_data = comp_res.json()
        assert comp_data["passed"] is False
        assert len(comp_data["bleep_ranges"]) == 1
        assert comp_data["bleep_ranges"][0]["word"] == "anjing"

        # 2. Batch export endpoint creates batch_exports row and enqueues sequential GPU job
        batch_res = client.post(
            f"/api/clipper/projects/{project_id}/batch-export",
            json={
                "clip_ids": [clip_1_id, clip_2_id],
                "brief_text": "Edukasi bisnis pemula",
                "watermark_path": str(watermark_path),
                "enable_auto_sfx": True,
                "enable_bgm_ducking": True,
                "enable_auto_bleep": True,
            },
        )
        assert batch_res.status_code == 200
        batch_payload = batch_res.json()
        batch_id = batch_payload["batch_id"]
        job_id = batch_payload["job_id"]
        assert isinstance(batch_id, str) and len(batch_id) > 0
        assert isinstance(job_id, str) and len(job_id) > 0

        # Wait for job completion
        deadline = time.monotonic() + 10.0
        job_data = None
        while time.monotonic() < deadline:
            jr = client.get(f"/api/jobs/{job_id}")
            assert jr.status_code == 200
            job_data = jr.json()
            if job_data["status"] in ("completed", "failed"):
                break
            time.sleep(0.05)

        assert job_data is not None
        assert job_data["status"] == "completed", job_data
        assert job_data["job_type"] == "batch_export"
        assert job_data["requires_gpu"] is True

        # 3. Poll GET /api/batch-exports/{batch_id}
        status_res = client.get(f"/api/batch-exports/{batch_id}")
        assert status_res.status_code == 200
        batch_state = status_res.json()
        assert batch_state["status"] == "completed"
        assert batch_state["total_clips"] == 2
        assert batch_state["completed_clips"] == 2
        assert len(batch_state["results"]) == 2

        for item in batch_state["results"]:
            assert item["clip_id"] in (clip_1_id, clip_2_id)
            assert Path(item["mp4_path"]).exists()
            assert Path(item["metadata_json_path"]).exists()
            assert Path(item["metadata_txt_path"]).exists()
            assert set(item["metadata"].keys()) == {"tiktok", "reels", "shorts"}

        # Watermark src, reframe props, & audio mix commands were applied
        assert len(rendered_props_seen) == 2
        assert all(p.get("watermarkSrc") == str(watermark_path) for p in rendered_props_seen)
        assert all(p.get("reframeMode") == "split_screen" for p in rendered_props_seen)
        assert all(p.get("reframeCropX") == pytest.approx(0.28) for p in rendered_props_seen)
        assert all(
            p.get("reframeSecondaryCropX") == pytest.approx(0.72)
            for p in rendered_props_seen
        )
        assert len(mixed_commands_seen) == 2

        # Empty clip_ids -> 400; nonexistent clip_id -> 404
        empty_batch = client.post(
            f"/api/clipper/projects/{project_id}/batch-export",
            json={"clip_ids": []},
        )
        assert empty_batch.status_code == 400
        missing_clip_batch = client.post(
            f"/api/clipper/projects/{project_id}/batch-export",
            json={"clip_ids": [clip_1_id, "does-not-exist"]},
        )
        assert missing_clip_batch.status_code == 404

        # Unknown batch_id returns 404
        assert client.get("/api/batch-exports/nonexistent-batch").status_code == 404
