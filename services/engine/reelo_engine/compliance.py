from __future__ import annotations

import re
from pathlib import Path
from typing import Any

DEFAULT_SHADOWBAN_WORDS: tuple[str, ...] = (
    "anjing",
    "bangsat",
    "kontol",
    "memek",
    "bajingan",
    "tolol",
    "goblok",
    "judi",
    "slot",
    "bokep",
    "bunuh",
    "narkoba",
    "fuck",
    "shit",
)

_WATERMARK_KEYWORDS = ("watermark", "logo", "stempel", "branding")
_TOKEN_CLEAN_RE = re.compile(r"[^\w]+", re.UNICODE)
_DURATION_RANGE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*(?:detik|dtk|sec|s\b)",
    re.IGNORECASE,
)


def _normalize_token(text: str) -> str:
    return _TOKEN_CLEAN_RE.sub("", text.strip().lower())


def _extract_word_bounds(item: dict[str, Any]) -> tuple[float, float]:
    raw_start = item.get("start") if "start" in item else item.get("startSec", 0.0)
    raw_end = item.get("end") if "end" in item else item.get("endSec", raw_start)
    return float(raw_start), float(raw_end)


def _infer_duration_bounds(
    brief_text: str,
    min_sec: float | None,
    max_sec: float | None,
) -> tuple[float | None, float | None]:
    resolved_min = float(min_sec) if min_sec is not None else None
    resolved_max = float(max_sec) if max_sec is not None else None
    if resolved_min is None and resolved_max is None and brief_text:
        match = _DURATION_RANGE_RE.search(brief_text)
        if match:
            low, high = float(match.group(1)), float(match.group(2))
            if high >= low:
                resolved_min, resolved_max = low, high
    return resolved_min, resolved_max


def _compute_clip_duration(
    clip: dict[str, Any],
    words: list[dict[str, Any]],
) -> float:
    clip_start = float(clip.get("start_sec", 0.0))
    clip_end = float(clip.get("end_sec", 0.0))
    base_duration = max(0.0, clip_end - clip_start)

    teaser_start = clip.get("teaser_start_sec")
    teaser_end = clip.get("teaser_end_sec")
    teaser_duration = 0.0
    if (
        teaser_start is not None
        and teaser_end is not None
        and float(teaser_end) > float(teaser_start)
    ):
        teaser_duration = float(teaser_end) - float(teaser_start)

    deleted_duration = 0.0
    for item in words:
        if not bool(item.get("deleted", False)):
            continue
        w_start, w_end = _extract_word_bounds(item)
        clamped_start = max(clip_start, w_start)
        clamped_end = min(clip_end, w_end)
        if clamped_end > clamped_start:
            deleted_duration += clamped_end - clamped_start

    return round(max(0.0, base_duration - deleted_duration + teaser_duration), 3)


def check_clip_compliance(
    clip: dict[str, Any],
    brief_text: str,
    words: list[dict[str, Any]],
    watermark_path: str | None = None,
    min_sec: float | None = None,
    max_sec: float | None = None,
    banned_words: list[str] | None = None,
) -> dict[str, Any]:
    """Validate a clip against client brief requirements (watermark, duration, banned words)."""
    brief_lower = (brief_text or "").lower()
    edit_state = clip.get("edit_state") if isinstance(clip.get("edit_state"), dict) else {}
    effective_watermark = (
        watermark_path
        if watermark_path is not None
        else clip.get("watermark_path") or edit_state.get("watermark_path")
    )

    # 1. Watermark check
    requires_watermark = any(kw in brief_lower for kw in _WATERMARK_KEYWORDS)
    if effective_watermark and str(effective_watermark).strip():
        wm_path = Path(str(effective_watermark).strip())
        if wm_path.exists() and wm_path.is_file():
            watermark_check = {
                "id": "watermark",
                "passed": True,
                "message": f"Watermark terpasang: {wm_path.name}.",
            }
        else:
            watermark_check = {
                "id": "watermark",
                "passed": False,
                "message": f"File watermark tidak ditemukan: {wm_path}.",
            }
    elif requires_watermark:
        watermark_check = {
            "id": "watermark",
            "passed": False,
            "message": "Brief mewajibkan watermark/logo, tetapi belum dipasang.",
        }
    else:
        watermark_check = {
            "id": "watermark",
            "passed": True,
            "message": "Tidak ada kewajiban watermark pada brief.",
        }

    # 2. Duration check
    resolved_min, resolved_max = _infer_duration_bounds(brief_text, min_sec, max_sec)
    duration = _compute_clip_duration(clip, words)
    if resolved_min is not None and duration < resolved_min:
        duration_check = {
            "id": "duration",
            "passed": False,
            "message": f"Durasi klip {duration:.1f}s terlalu pendek (minimal {resolved_min:.1f}s).",
        }
    elif resolved_max is not None and duration > resolved_max:
        duration_check = {
            "id": "duration",
            "passed": False,
            "message": f"Durasi klip {duration:.1f}s terlalu panjang (maksimal {resolved_max:.1f}s).",
        }
    else:
        duration_check = {
            "id": "duration",
            "passed": True,
            "message": f"Durasi klip {duration:.1f}s sesuai dengan brief.",
        }

    # 3. Banned / shadowban words check
    banned_set: set[str] = {_normalize_token(w) for w in DEFAULT_SHADOWBAN_WORDS}
    if banned_words:
        for custom_word in banned_words:
            cleaned = _normalize_token(str(custom_word))
            if cleaned:
                banned_set.add(cleaned)
    banned_set.discard("")

    has_clip_bounds = "start_sec" in clip and "end_sec" in clip
    clip_start = float(clip.get("start_sec", 0.0))
    clip_end = float(clip.get("end_sec", 0.0))

    bleep_ranges: list[dict[str, Any]] = []
    for item in words:
        if bool(item.get("deleted", False)):
            continue
        w_start, w_end = _extract_word_bounds(item)
        if has_clip_bounds and clip_end > clip_start:
            if w_end <= clip_start or w_start >= clip_end:
                continue
        raw_word = str(item.get("word") or "").strip()
        if not raw_word:
            continue
        normalized = _normalize_token(raw_word)
        if normalized and normalized in banned_set:
            bleep_ranges.append(
                {
                    "word": raw_word,
                    "start_sec": round(w_start, 3),
                    "end_sec": round(w_end, 3),
                }
            )

    if bleep_ranges:
        flagged = ", ".join(dict.fromkeys(item["word"] for item in bleep_ranges))
        banned_check = {
            "id": "banned_words",
            "passed": False,
            "message": f"Terdeteksi {len(bleep_ranges)} kata terlarang/shadowban ({flagged}). Aktifkan Auto-Bleep.",
        }
    else:
        banned_check = {
            "id": "banned_words",
            "passed": True,
            "message": "Tidak ada kata terlarang atau pemicu shadowban.",
        }

    checks = [watermark_check, duration_check, banned_check]
    return {
        "passed": all(c["passed"] for c in checks),
        "checks": checks,
        "bleep_ranges": bleep_ranges,
    }
