from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from reelo_engine.clipper import (
    BriefRequest,
    ClipCandidate,
    ClipCandidateList,
    find_brief_clips,
    snap_clip_to_word_boundaries,
)
from reelo_engine.ingestion import ingest_url, inspect_cookies_file
from reelo_engine.main import create_app
from reelo_engine.sound_design import build_audio_mix_command
from reelo_engine.stt import TranscriptResult, WordTimestamp


# ---------------------------------------------------------------------------
# 1. YouTube Cookie Inspector Tests
# ---------------------------------------------------------------------------


def test_inspect_cookies_file_all_statuses(tmp_path: Path) -> None:
    now_ts = 1_750_000_000.0

    # 1. Missing file -> empty
    missing = inspect_cookies_file(tmp_path / "does_not_exist.txt", now=now_ts)
    assert missing == {
        "configured": False,
        "status": "empty",
        "has_youtube_auth": False,
        "expired": False,
        "path": None,
    }

    # 2. Blank file -> empty
    blank_file = tmp_path / "blank.txt"
    blank_file.write_text("   \n\n", encoding="utf-8")
    blank = inspect_cookies_file(blank_file, now=now_ts)
    assert blank["configured"] is False
    assert blank["status"] == "empty"
    assert blank["has_youtube_auth"] is False
    assert blank["expired"] is False

    # 3. Invalid format -> invalid
    invalid_file = tmp_path / "invalid.txt"
    invalid_file.write_text("not a netscape cookie file\njust random text\n", encoding="utf-8")
    inv = inspect_cookies_file(invalid_file, now=now_ts)
    assert inv["configured"] is True
    assert inv["status"] == "invalid"
    assert inv["has_youtube_auth"] is False
    assert inv["expired"] is False

    # 4. Valid Netscape rows without YouTube auth -> no_youtube_login
    no_yt_file = tmp_path / "no_yt.txt"
    no_yt_file.write_text(
        "# Netscape HTTP Cookie File\n"
        ".example.com\tTRUE\t/\tTRUE\t1800000000\tsession_id\tSECRET_VAL_1\n"
        ".youtube.com\tTRUE\t/\tFALSE\t1800000000\tPREF\ttheme=dark\n",
        encoding="utf-8",
    )
    no_yt = inspect_cookies_file(no_yt_file, now=now_ts)
    assert no_yt["configured"] is True
    assert no_yt["status"] == "no_youtube_login"
    assert no_yt["has_youtube_auth"] is False
    assert no_yt["expired"] is False
    assert "SECRET_VAL_1" not in json.dumps(no_yt)

    # 5. Expired YouTube auth cookie -> expired
    expired_file = tmp_path / "expired.txt"
    expired_file.write_text(
        "# Netscape HTTP Cookie File\n"
        "#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t1700000000\t__Secure-3PSID\tSECRET_EXPIRED\n",
        encoding="utf-8",
    )
    exp = inspect_cookies_file(expired_file, now=now_ts)
    assert exp["configured"] is True
    assert exp["status"] == "expired"
    assert exp["has_youtube_auth"] is True
    assert exp["expired"] is True
    assert "SECRET_EXPIRED" not in json.dumps(exp)

    # 6. Active YouTube auth cookie (with #HttpOnly_ prefix) -> ready
    ready_file = tmp_path / "ready.txt"
    ready_file.write_text(
        "# Netscape HTTP Cookie File\n"
        "#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t1800000000\tSAPISID\tSECRET_ACTIVE_VALUE\n",
        encoding="utf-8",
    )
    ready = inspect_cookies_file(ready_file, now=now_ts)
    assert ready["configured"] is True
    assert ready["status"] == "ready"
    assert ready["has_youtube_auth"] is True
    assert ready["expired"] is False
    assert ready["path"] == str(ready_file)
    assert "SECRET_ACTIVE_VALUE" not in json.dumps(ready)


def test_clipper_cookies_api_returns_full_inspection_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REELO_APPDATA_DIR", str(tmp_path / "appdata"))
    app = create_app(db_path=tmp_path / "reelo.db")
    with TestClient(app) as client:
        r0 = client.get("/api/clipper/cookies")
        assert r0.status_code == 200
        d0 = r0.json()
        assert d0["status"] == "empty"
        assert d0["configured"] is False
        assert d0["has_youtube_auth"] is False
        assert d0["expired"] is False

        payload = (
            b"# Netscape HTTP Cookie File\n"
            b"#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t4102444800\tLOGIN_INFO\tTOP_SECRET\n"
        )
        r_up = client.post(
            "/api/clipper/cookies",
            files={"file": ("cookies.txt", payload, "text/plain")},
        )
        assert r_up.status_code == 200
        d_up = r_up.json()
        assert d_up["configured"] is True
        assert d_up["status"] == "ready"
        assert d_up["has_youtube_auth"] is True
        assert d_up["expired"] is False
        assert "TOP_SECRET" not in r_up.text


# ---------------------------------------------------------------------------
# 2. ingest_url: Heatmap, Chapters, Shared Cache & js_runtimes
# ---------------------------------------------------------------------------


def test_ingest_url_heatmap_chapters_cache_and_js_runtimes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen_opts: list[dict[str, Any]] = []
    download_calls = 0

    raw_heatmap = [
        {"start_time": float(i * 10), "end_time": float(i * 10 + 10), "value": round(i / 20.0, 3)}
        for i in range(20)
    ]
    raw_chapters = [
        {"start_time": 0.0, "end_time": 60.0, "title": "Intro"},
        {"start_time": 60.0, "end_time": 180.0, "title": "Deep Dive"},
    ]

    out_dir = tmp_path / "out"
    cache_dir = tmp_path / "vod_cache"

    class FakeYoutubeDL:
        def __init__(self, opts: dict[str, Any]) -> None:
            self.opts = opts
            seen_opts.append(dict(opts))

        def __enter__(self) -> "FakeYoutubeDL":
            return self

        def __exit__(self, *_args: Any) -> bool:
            return False

        def extract_info(self, url: str, download: bool = False) -> dict[str, Any]:
            nonlocal download_calls
            if not download:
                return {
                    "id": "dQw4w9WgXcQ",
                    "title": "Sample VOD",
                    "duration": 200.0,
                    "width": 1920,
                    "height": 1080,
                    "is_live": False,
                    "heatmap": raw_heatmap,
                    "chapters": raw_chapters,
                }
            download_calls += 1
            media_file = out_dir / "dQw4w9WgXcQ.mp4"
            media_file.parent.mkdir(parents=True, exist_ok=True)
            media_file.write_bytes(b"fake-mp4-data")
            return {
                "id": "dQw4w9WgXcQ",
                "title": "Sample VOD",
                "duration": 200.0,
                "width": 1920,
                "height": 1080,
                "heatmap": raw_heatmap,
                "chapters": raw_chapters,
                "requested_downloads": [{"filepath": str(media_file)}],
            }

    fake_mod = types.ModuleType("yt_dlp")
    fake_mod.YoutubeDL = FakeYoutubeDL  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "yt_dlp", fake_mod)
    monkeypatch.setattr("reelo_engine.ingestion.shutil.which", lambda cmd: "C:/node.exe" if cmd == "node" else None)

    # First call: downloads and populates cache
    res1 = ingest_url(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        out_dir,
        cache_dir=cache_dir,
    )
    assert download_calls == 1
    assert len(res1["heatmap"]) == 15
    assert res1["heatmap"][0]["value"] >= res1["heatmap"][-1]["value"]
    assert res1["heatmap"][0]["value"] == pytest.approx(0.95)
    assert len(res1["chapters"]) == 2
    assert res1["chapters"][0] == {"start": 0.0, "end": 60.0, "title": "Intro"}

    # Verify yt-dlp tuned options & js_runtimes
    dl_opts = seen_opts[-1]
    assert dl_opts["socket_timeout"] == 15
    assert dl_opts["retries"] == 5
    assert dl_opts["fragment_retries"] == 5
    assert dl_opts["concurrent_fragment_downloads"] == 4
    assert dl_opts["format_sort"] == ["lang", "res", "fps", "proto:https", "vbr"]
    assert dl_opts["js_runtimes"] == {"node": {}}

    # Verify shared cache files were written
    assert (cache_dir / "source_dQw4w9WgXcQ.mp4").is_file()
    assert (cache_dir / "source_dQw4w9WgXcQ.meta.json").is_file()

    # Second call: reuses shared cache immediately without calling yt-dlp download
    res2 = ingest_url(
        "https://youtu.be/dQw4w9WgXcQ",
        tmp_path / "out_second_project",
        cache_dir=cache_dir,
    )
    assert download_calls == 1
    assert res2["media_path"] == str(cache_dir / "source_dQw4w9WgXcQ.mp4")
    assert res2["title"] == "Sample VOD"
    assert len(res2["heatmap"]) == 15
    assert len(res2["chapters"]) == 2


# ---------------------------------------------------------------------------
# 3. Sentence-Boundary Snapping & Heatmap-Aware Clipping
# ---------------------------------------------------------------------------


def test_snap_clip_to_word_boundaries_prefers_sentence_punctuation() -> None:
    words = [
        WordTimestamp(word="Halo", start=0.0, end=0.5),
        WordTimestamp(word="semua.", start=0.5, end=1.0),
        WordTimestamp(word="Hari", start=1.2, end=1.8),
        WordTimestamp(word="ini", start=1.8, end=2.3),
        WordTimestamp(word="kita", start=2.3, end=3.0),
        WordTimestamp(word="bahas", start=3.0, end=3.6),
        WordTimestamp(word="saham!", start=3.6, end=4.2),
        WordTimestamp(word="Pertama", start=4.5, end=5.1),
    ]

    # Mid-word proposal (0.8 -> 4.7) should snap to sentence start "Hari" (1.2)
    # and sentence end "saham!" (4.2), both within 1.5s.
    snapped_start, snapped_end = snap_clip_to_word_boundaries(0.8, 4.7, words)
    assert snapped_start == 1.2
    assert snapped_end == 4.2


def test_find_brief_clips_passes_heatmap_chapters_and_snaps_boundaries() -> None:
    words = [
        WordTimestamp(word="Intro", start=0.0, end=1.0),
        WordTimestamp(word="selesai.", start=1.0, end=2.0),
        WordTimestamp(word="Ini", start=2.2, end=2.8),
        WordTimestamp(word="inti", start=2.8, end=3.5),
        WordTimestamp(word="penting?", start=3.5, end=4.4),
        WordTimestamp(word="Penutup", start=4.8, end=5.5),
    ]
    transcript = TranscriptResult(
        language="id",
        duration=10.0,
        words=words,
        full_text="Intro selesai. Ini inti penting? Penutup",
    )
    captured_prompts: list[str] = []

    class DummyAI:
        def complete_json(self, system_prompt: str, user_prompt: str, schema: Any) -> ClipCandidateList:
            captured_prompts.append(user_prompt)
            return ClipCandidateList(
                clips=[
                    ClipCandidate(
                        title="Inti Penting",
                        start_sec=1.6,
                        end_sec=4.9,
                        brief_match_score=90,
                        viral_score=88,
                        reasoning="Matches brief",
                    )
                ]
            )

    req = BriefRequest(brief_text="Cari inti penting", clip_count=3, min_sec=5, max_sec=30)
    clips = find_brief_clips(
        transcript,
        req,
        DummyAI(),  # type: ignore[arg-type]
        heatmap=[{"start": 2.0, "end": 4.5, "value": 0.98}],
        chapters=[{"start": 0.0, "end": 5.5, "title": "Main Topic"}],
    )
    assert len(clips) == 1
    assert clips[0].start_sec == 2.2
    assert clips[0].end_sec == 4.4
    assert "Heatmap Peaks" in captured_prompts[0]
    assert "Main Topic" in captured_prompts[0]


# ---------------------------------------------------------------------------
# 4. Smart Audio Mastering: Broadcast -14 LUFS Normalize & Voice Denoise
# ---------------------------------------------------------------------------


def test_build_audio_mix_command_normalize_and_denoise_standalone(tmp_path: Path) -> None:
    vid = tmp_path / "in.mp4"
    out = tmp_path / "out.mp4"

    # Default (all off) -> empty command
    assert build_audio_mix_command(vid, out, [], [], []) == []

    # Only enable_normalize=True -> runs with loudnorm on [mix_a]
    cmd_norm = build_audio_mix_command(
        vid,
        out,
        speech_ranges=[],
        sfx_events=[],
        bleep_ranges=[],
        enable_normalize=True,
        enable_denoise=False,
    )
    assert cmd_norm
    fc_norm = cmd_norm[cmd_norm.index("-filter_complex") + 1]
    assert "[mix_a]loudnorm=I=-14:TP=-1.5:LRA=11[aout]" in fc_norm
    assert "afftdn" not in fc_norm

    # Only enable_denoise=True -> runs with afftdn=nf=-25 on [0:a]
    cmd_denoise = build_audio_mix_command(
        vid,
        out,
        speech_ranges=[],
        sfx_events=[],
        bleep_ranges=[],
        enable_normalize=False,
        enable_denoise=True,
    )
    assert cmd_denoise
    fc_denoise = cmd_denoise[cmd_denoise.index("-filter_complex") + 1]
    assert "[0:a]afftdn=nf=-25[main_a]" in fc_denoise
    assert "loudnorm" not in fc_denoise

    # Both enabled together with bleep
    cmd_both = build_audio_mix_command(
        vid,
        out,
        speech_ranges=[],
        sfx_events=[],
        bleep_ranges=[(1.0, 1.5)],
        enable_normalize=True,
        enable_denoise=True,
    )
    fc_both = cmd_both[cmd_both.index("-filter_complex") + 1]
    assert "[0:a]afftdn=nf=-25,volume=0:enable='between(t,1.000,1.500)'[main_a]" in fc_both
    assert "[mix_a]loudnorm=I=-14:TP=-1.5:LRA=11[aout]" in fc_both
