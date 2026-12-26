from __future__ import annotations

import json
import wave
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from reelo_engine.assets import ensure_starter_pack
from reelo_engine.db import get_db, init_db
from reelo_engine.director import (
    FULLSCREEN_METAPHOR_MODES,
    KINETIC_BEAT_MODES,
    KINETIC_THEMES,
    KineticBeat,
    KineticStoryboard,
    KineticSubBeat,
    direct_kinetic_storyboard,
)
from reelo_engine.main import create_app
from reelo_engine.reframe import FaceBoxKeyframe, compute_reframe_from_faces
from reelo_engine.sound_design import (
    build_audio_mix_command,
    build_sfx_events_from_kinetic_beats,
)
from reelo_engine.studio import build_render_props


def _sample_indonesian_words(clip_start: float = 0.0, duration: float = 32.0) -> list[dict[str, Any]]:
    tokens = [
        "realita", "sekarang", "tuh", "semua", "orang", "pengen", "risal", "cepat",
        "gitu", "aja", "tanpa", "proses", "yang", "konsisten", "dan", "disiplin",
        "padahal", "waktu", "terus", "berjalan", "jadi", "kayak", "lomba", "maraton",
        "banyak", "yang", "ngerah", "di", "tengah", "kurva", "sebelum", "eksponensial",
        "sih", "naik", "tangga", "bertahap", "setiap", "hari", "menuju", "sukses",
    ]
    step = duration / len(tokens)
    return [
        {
            "word": tok,
            "start": round(clip_start + idx * step, 3),
            "end": round(clip_start + (idx + 1) * step, 3),
            "deleted": False,
        }
        for idx, tok in enumerate(tokens)
    ]


def test_direct_kinetic_storyboard_deterministic_fallback() -> None:
    words = _sample_indonesian_words(clip_start=0.0, duration=32.0)
    beats = direct_kinetic_storyboard(
        words=words,
        clip_start=0.0,
        clip_end=32.0,
        brief_text="Motivasi proses dan konsistensi",
        theme="green_smooth_bounce",
        ai=None,
    )

    assert len(beats) == 8
    required_keys = {
        "id",
        "startSec",
        "endSec",
        "mode",
        "topBadge",
        "heroWord",
        "subHeadline",
        "bottomPill",
        "accentVariant",
        "transitionIn",
        "sfxIn",
        "subBeats",
    }
    for beat in beats:
        assert required_keys.issubset(beat.keys())
        assert beat["mode"] in KINETIC_BEAT_MODES
        assert beat["endSec"] > beat["startSec"]
        assert 3.5 <= (beat["endSec"] - beat["startSec"]) <= 5.0
        assert len(beat["subBeats"]) >= 2
        for sb in beat["subBeats"]:
            assert {"atSec", "label", "icon", "sfx", "danger", "slamWord"}.issubset(sb.keys())
            assert beat["startSec"] <= sb["atSec"] <= beat["endSec"]

    # Phonetic correction & filler filtering check
    all_hero_and_pills = " ".join(
        f"{b['heroWord']} {b['bottomPill']}" for b in beats
    )
    assert "RESULT" in all_hero_and_pills
    assert "NYERAH" in all_hero_and_pills
    for filler in (" TUH ", " GITU ", " AJA ", " SIH "):
        assert filler not in f" {all_hero_and_pills} "

    # Fullscreen metaphor coverage should be ~50% (4 of 8)
    fullscreen_count = sum(1 for b in beats if b["mode"] in FULLSCREEN_METAPHOR_MODES)
    assert fullscreen_count == 4


def test_direct_kinetic_storyboard_ai_mode_and_error_fallback() -> None:
    words = _sample_indonesian_words(clip_start=10.0, duration=16.0)
    mock_ai = MagicMock()
    mock_ai.complete_json.return_value = KineticStoryboard(
        beats=[
            KineticBeat(
                id="beat-1",
                start_sec=10.0,
                end_sec=14.0,
                mode="semantic_pill",
                top_badge="realita sekarang",
                hero_word="result",
                sub_headline="semua pengen",
                bottom_pill="pengen hasil tanpa langkahnya",
                accent_variant="primary",
                transition_in="whip_zoom",
                sfx_in="whoosh",
                sub_beats=[
                    KineticSubBeat(
                        at_sec=11.5,
                        label="kepuasan",
                        icon="thumbs_up",
                        sfx="pop",
                        danger=False,
                        slam_word="",
                    )
                ],
            ),
            KineticBeat(
                id="beat-2",
                start_sec=14.0,
                end_sec=18.5,
                mode="fullscreen_curve_slam",
                top_badge="titik kritis",
                hero_word="nyerah",
                sub_headline="jangan berhenti",
                bottom_pill="kurva eksponensial butuh waktu",
                accent_variant="danger",
                transition_in="bounce_pop",
                sfx_in="impact",
                sub_beats=[
                    KineticSubBeat(
                        at_sec=16.2,
                        label="drop",
                        icon="alert",
                        sfx="impact",
                        danger=True,
                        slam_word="NYERAH",
                    )
                ],
            ),
        ]
    )

    ai_beats = direct_kinetic_storyboard(
        words=words,
        clip_start=10.0,
        clip_end=26.0,
        theme="obsidian_violet",
        ai=mock_ai,
    )
    assert mock_ai.complete_json.called
    assert len(ai_beats) == 2
    assert ai_beats[0]["heroWord"] == "RESULT"
    assert ai_beats[0]["subBeats"][0]["atSec"] == 11.5
    assert ai_beats[1]["mode"] == "fullscreen_curve_slam"
    assert ai_beats[1]["subBeats"][0]["danger"] is True
    assert ai_beats[1]["subBeats"][0]["slamWord"] == "NYERAH"

    # When AI raises, must fall back cleanly to deterministic builder
    failing_ai = MagicMock()
    failing_ai.complete_json.side_effect = RuntimeError("Ollama offline")
    fallback_beats = direct_kinetic_storyboard(
        words=words,
        clip_start=10.0,
        clip_end=26.0,
        theme="amber_cinema",
        ai=failing_ai,
    )
    assert len(fallback_beats) >= 3
    assert any(b["mode"] in FULLSCREEN_METAPHOR_MODES for b in fallback_beats)


def test_reframe_plan_populates_normalized_2d_face_boxes() -> None:
    frame_faces = [
        (0.0, [(640.0, 216.0, 384.0, 324.0)]),
        (0.5, [(700.0, 230.0, 384.0, 324.0)]),
        (1.0, []),  # no face detected
        (1.5, [(720.0, 240.0, 400.0, 340.0)]),
    ]
    plan = compute_reframe_from_faces(
        frame_faces=frame_faces,
        source_width=1920,
        source_height=1080,
    )

    assert len(plan.face_boxes) == 3
    for fb in plan.face_boxes:
        assert isinstance(fb, FaceBoxKeyframe)
        assert 0.0 <= fb.x <= 1.0
        assert 0.0 <= fb.y <= 1.0
        assert 0.0 < fb.w <= 1.0
        assert 0.0 < fb.h <= 1.0

    # First box matches exact normalized coordinates (no prior EMA)
    assert plan.face_boxes[0].time_sec == 0.0
    assert plan.face_boxes[0].x == pytest.approx(640.0 / 1920.0, abs=1e-4)
    assert plan.face_boxes[0].y == pytest.approx(216.0 / 1080.0, abs=1e-4)
    assert plan.face_boxes[0].w == pytest.approx(384.0 / 1920.0, abs=1e-4)
    assert plan.face_boxes[0].h == pytest.approx(324.0 / 1080.0, abs=1e-4)

    # Second box is EMA-smoothed between frame 0 and frame 1
    assert plan.face_boxes[0].x < plan.face_boxes[1].x < (700.0 / 1920.0)


def test_starter_pack_generates_impact_and_electronic_bgm(tmp_path: Path) -> None:
    assets_dir = tmp_path / "assets"
    db_path = tmp_path / "reelo.db"

    starter_assets = ensure_starter_pack(assets_dir=assets_dir, db_path=db_path)
    ids = {a["id"] for a in starter_assets}
    assert "starter-sfx-impact" in ids
    assert "starter-bgm-bgm_electronic" in ids

    for rel in (Path("sfx") / "impact.wav", Path("bgm") / "bgm_electronic.wav"):
        wav_path = assets_dir / rel
        assert wav_path.exists()
        with wave.open(str(wav_path), "rb") as wf:
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2
            assert wf.getframerate() == 44100
            assert wf.getnframes() > 0


def test_build_sfx_events_from_kinetic_beats_and_smooth_sidechain_ducking(
    tmp_path: Path,
) -> None:
    sfx_map = {
        "whoosh": tmp_path / "whoosh.wav",
        "pop": tmp_path / "pop.wav",
        "impact": tmp_path / "impact.wav",
        "riser": tmp_path / "riser.wav",
    }
    # Two concatenated segments (source 10..15 and 20..26 => output 0..5 and 5..11)
    segments = [
        {"startSec": 10.0, "endSec": 15.0},
        {"startSec": 20.0, "endSec": 26.0},
    ]
    beats = [
        {
            "id": "beat-1",
            "startSec": 10.5,
            "endSec": 14.5,
            "sfxIn": "whoosh",
            "subBeats": [
                {"atSec": 12.0, "label": "STEP 1", "sfx": "pop"},
                {"atSec": 16.0, "label": "DELETED GAP", "sfx": "pop"},
            ],
        },
        {
            "id": "beat-2",
            "startSec": 21.0,
            "endSec": 25.0,
            "sfxIn": "impact",
            "subBeats": [
                {"atSec": 23.5, "label": "SLAM", "sfx": "impact"},
            ],
        },
    ]

    events = build_sfx_events_from_kinetic_beats(beats, segments, sfx_map)
    assert len(events) == 4
    assert [(e["path"], e["at_sec"]) for e in events] == [
        (str(sfx_map["whoosh"]), 0.5),
        (str(sfx_map["pop"]), 2.0),
        (str(sfx_map["impact"]), 6.0),
        (str(sfx_map["impact"]), 8.5),
    ]

    # Smooth sidechain ducking (default smooth_ducking=True)
    smooth_cmd = build_audio_mix_command(
        video_path=tmp_path / "clip.mp4",
        output_path=tmp_path / "out.mp4",
        speech_ranges=[(0.5, 4.5)],
        sfx_events=events,
        bleep_ranges=[],
        bgm_path=tmp_path / "bgm_electronic.wav",
        smooth_ducking=True,
    )
    fc_smooth = smooth_cmd[smooth_cmd.index("-filter_complex") + 1]
    assert "sidechaincompress=threshold=0.03:ratio=6:attack=35:release=250" in fc_smooth
    assert "asplit=2[main_a_mix][main_a_sc]" in fc_smooth

    # Legacy volume ducking (smooth_ducking=False)
    legacy_cmd = build_audio_mix_command(
        video_path=tmp_path / "clip.mp4",
        output_path=tmp_path / "out.mp4",
        speech_ranges=[(0.5, 4.5)],
        sfx_events=[],
        bleep_ranges=[],
        bgm_path=tmp_path / "bgm_electronic.wav",
        smooth_ducking=False,
    )
    fc_legacy = legacy_cmd[legacy_cmd.index("-filter_complex") + 1]
    assert "sidechaincompress" not in fc_legacy
    assert "enable='between(t,0.500,4.500)'" in fc_legacy


def test_build_render_props_and_kinetic_direct_endpoint(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    appdata = tmp_path / "appdata"
    monkeypatch.setenv("REELO_APPDATA_DIR", str(appdata))
    db_path = appdata / "reelo.db"
    init_db(db_path)

    media_path = appdata / "media" / "source.mp4"
    media_path.parent.mkdir(parents=True, exist_ok=True)
    media_path.write_bytes(b"fake-mp4")

    words = _sample_indonesian_words(clip_start=0.0, duration=16.0)
    conn = get_db(db_path)
    try:
        conn.execute(
            """
            INSERT INTO projects (id, name, type, source_path, status, created_at, updated_at)
            VALUES ('proj-k1', 'Kinetic Project', 'clipper', ?, 'analyzed', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')
            """,
            (str(media_path),),
        )
        conn.execute(
            """
            INSERT INTO transcripts (id, project_id, language, duration, full_text, words_json, created_at)
            VALUES ('tr-k1', 'proj-k1', 'id', 16.0, 'test', ?, '2026-01-01T00:00:00Z')
            """,
            (json.dumps(words),),
        )
        conn.execute(
            """
            INSERT INTO clips (
                id, project_id, title, start_sec, end_sec,
                animation_cues_json, edit_state_json, status, created_at, updated_at
            )
            VALUES ('clip-k1', 'proj-k1', 'Kinetic Clip', 0.0, 16.0, '[]', '{}', 'draft', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')
            """
        )
        conn.commit()
    finally:
        conn.close()

    # Force deterministic fallback in endpoint test without hitting local Ollama
    monkeypatch.setattr(
        "reelo_engine.main.AIClient",
        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("offline")),
    )

    app = create_app(db_path=db_path)
    with TestClient(app) as client:
        res = client.post(
            "/api/studio/clips/clip-k1/kinetic-direct",
            json={"theme": "green_smooth_bounce", "brief_text": "Konsistensi"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["kinetic_theme"] == "green_smooth_bounce"
        assert body["render_fps"] == 60
        assert body["enable_color_grade"] is True
        assert len(body["kinetic_beats"]) >= 3

        # Verify persisted via GET /api/studio/clips/{clip_id}
        get_res = client.get("/api/studio/clips/clip-k1")
        assert get_res.status_code == 200
        clip_data = get_res.json()
        assert clip_data["kinetic_theme"] == "green_smooth_bounce"
        assert clip_data["render_fps"] == 60
        assert clip_data["enable_color_grade"] is True
        assert len(clip_data["kinetic_beats"]) == len(body["kinetic_beats"])

        # Verify PUT can update theme and color grade
        put_res = client.put(
            "/api/studio/clips/clip-k1",
            json={"kinetic_theme": "amber_cinema", "enable_color_grade": False},
        )
        assert put_res.status_code == 200
        assert put_res.json()["kinetic_theme"] == "amber_cinema"
        assert put_res.json()["enable_color_grade"] is False

        # Invalid theme returns 400
        bad_res = client.post(
            "/api/studio/clips/clip-k1/kinetic-direct",
            json={"theme": "nonexistent_theme"},
        )
        assert bad_res.status_code == 400

    # Verify build_render_props forwards fps=60, kineticTheme, kineticBeats, faceBoxes, enableColorGrade
    reframe_plan = compute_reframe_from_faces(
        frame_faces=[(0.0, [(600.0, 200.0, 360.0, 300.0)])],
        source_width=1920,
        source_height=1080,
    ).model_dump()

    props = build_render_props(
        clip={"id": "clip-k1", "start_sec": 0.0, "end_sec": 16.0, "edit_state": {}},
        media_path=media_path,
        words=words,
        reframe_plan=reframe_plan,
        kinetic_theme="obsidian_violet",
        kinetic_beats=body["kinetic_beats"],
        enable_color_grade=True,
    )
    assert props["fps"] == 60
    assert props["kineticTheme"] == "obsidian_violet"
    assert props["kineticBeats"] == body["kinetic_beats"]
    assert props["enableColorGrade"] is True
    assert len(props["faceBoxes"]) == 1
    assert set(props["faceBoxes"][0].keys()) == {"timeSec", "x", "y", "w", "h"}

    # Explicit fps override still works even when kinetic_beats is non-empty
    props_30 = build_render_props(
        clip={"id": "clip-k1", "start_sec": 0.0, "end_sec": 16.0, "edit_state": {}},
        media_path=media_path,
        words=words,
        fps=30,
        kinetic_beats=body["kinetic_beats"],
    )
    assert props_30["fps"] == 30
    assert "green_smooth_bounce" in KINETIC_THEMES
