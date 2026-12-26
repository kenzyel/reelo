from __future__ import annotations

import math
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from reelo_engine.ai_client import AIClient

KINETIC_THEMES: tuple[str, ...] = (
    "green_smooth_bounce",
    "obsidian_violet",
    "amber_cinema",
)

KINETIC_BEAT_MODES: tuple[str, ...] = (
    "semantic_pill",
    "behind_subject",
    "ar_reticle",
    "fullscreen_race",
    "fullscreen_clock_cards",
    "fullscreen_curve_slam",
    "fullscreen_staircase",
    "punchline_kinetic",
)

FULLSCREEN_METAPHOR_MODES: tuple[str, ...] = (
    "fullscreen_race",
    "fullscreen_clock_cards",
    "fullscreen_curve_slam",
    "fullscreen_staircase",
)

_DETERMINISTIC_MODE_CYCLE: tuple[str, ...] = (
    "semantic_pill",
    "behind_subject",
    "fullscreen_race",
    "fullscreen_clock_cards",
    "ar_reticle",
    "fullscreen_curve_slam",
    "fullscreen_staircase",
    "punchline_kinetic",
)

KineticThemeLiteral = Literal[
    "green_smooth_bounce",
    "obsidian_violet",
    "amber_cinema",
]

KineticBeatModeLiteral = Literal[
    "semantic_pill",
    "behind_subject",
    "ar_reticle",
    "fullscreen_race",
    "fullscreen_clock_cards",
    "fullscreen_curve_slam",
    "fullscreen_staircase",
    "punchline_kinetic",
]

AccentVariantLiteral = Literal["primary", "gold", "danger"]
TransitionInLiteral = Literal["whip_zoom", "slide_up", "slide_left", "bounce_pop", "cut"]
SfxTypeLiteral = Literal["whoosh", "pop", "impact", "riser"]

_FILLER_WORDS: frozenset[str] = frozenset(
    {
        # Indonesian casual / filler words
        "tuh",
        "gitu",
        "aja",
        "yang",
        "dan",
        "jadi",
        "kayak",
        "sih",
        "itu",
        "ini",
        "nya",
        "kan",
        "dong",
        "deh",
        "nih",
        "yah",
        "ya",
        "di",
        "ke",
        "dari",
        "untuk",
        "atau",
        "tapi",
        "kalo",
        "kalau",
        "sama",
        "juga",
        "udah",
        "sudah",
        "lagi",
        "banget",
        "bgt",
        "aku",
        "kamu",
        "kita",
        "mereka",
        "dia",
        "ada",
        "bisa",
        "buat",
        "gue",
        "gw",
        "lo",
        "lu",
        "nah",
        "eh",
        "kok",
        "gak",
        "ga",
        "enggak",
        "nggak",
        "cuma",
        "cuman",
        "pada",
        "dalam",
        "dengan",
        "karena",
        "karna",
        "biar",
        "agar",
        "supaya",
        "bahkan",
        "memang",
        "emang",
        # English common filler words
        "the",
        "and",
        "or",
        "to",
        "of",
        "in",
        "is",
        "it",
        "a",
        "an",
        "for",
        "that",
        "this",
        "with",
        "you",
        "we",
        "they",
        "like",
        "just",
        "so",
        "um",
        "uh",
        "actually",
        "basically",
        "literally",
        "really",
        "very",
    }
)

_PHONETIC_CORRECTIONS: dict[str, str] = {
    "risal": "RESULT",
    "risalt": "RESULT",
    "ngerah": "NYERAH",
    "nyera": "NYERAH",
    "konsiten": "KONSISTEN",
    "prosses": "PROSES",
    "ekponensial": "EKSPONENSIAL",
    "eksponensil": "EKSPONENSIAL",
    "kompaunding": "COMPOUNDING",
    "komponding": "COMPOUNDING",
    "mindset": "MINDSET",
    "maenset": "MINDSET",
    "displin": "DISIPLIN",
    "sukses": "SUKSES",
}

_NON_ALNUM_RE = re.compile(r"[^a-zA-Z0-9]+")

_MODE_CONFIG: dict[str, dict[str, Any]] = {
    "semantic_pill": {
        "top_badge": "REALITA SEKARANG",
        "accent": "primary",
        "transition": "whip_zoom",
        "sfx": "whoosh",
        "icons": ("sparkles", "zap", "target"),
    },
    "behind_subject": {
        "top_badge": "POIN UTAMA",
        "accent": "primary",
        "transition": "bounce_pop",
        "sfx": "impact",
        "icons": ("flame", "zap", "star"),
    },
    "ar_reticle": {
        "top_badge": "FOKUS INTI",
        "accent": "primary",
        "transition": "slide_up",
        "sfx": "pop",
        "icons": ("target", "eye", "check"),
    },
    "fullscreen_race": {
        "top_badge": "PERBANDINGAN",
        "accent": "primary",
        "transition": "slide_left",
        "sfx": "riser",
        "icons": ("flame", "trending_up", "trophy"),
    },
    "fullscreen_clock_cards": {
        "top_badge": "WAKTU & PROSES",
        "accent": "primary",
        "transition": "slide_up",
        "sfx": "whoosh",
        "icons": ("clock", "thumbs_up", "check"),
    },
    "fullscreen_curve_slam": {
        "top_badge": "TITIK KRITIS",
        "accent": "danger",
        "transition": "whip_zoom",
        "sfx": "impact",
        "icons": ("trending_up", "alert", "zap"),
    },
    "fullscreen_staircase": {
        "top_badge": "NAIK LEVEL",
        "accent": "gold",
        "transition": "slide_up",
        "sfx": "riser",
        "icons": ("steps", "trending_up", "trophy"),
    },
    "punchline_kinetic": {
        "top_badge": "KESIMPULAN",
        "accent": "gold",
        "transition": "bounce_pop",
        "sfx": "impact",
        "icons": ("trophy", "sparkles", "flame"),
    },
}


class KineticSubBeat(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    at_sec: float = Field(alias="atSec", ge=0.0)
    label: str = ""
    icon: str = ""
    sfx: SfxTypeLiteral = "pop"
    danger: bool = False
    slam_word: str = Field(default="", alias="slamWord")


class KineticBeat(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str = "beat-1"
    start_sec: float = Field(alias="startSec", ge=0.0)
    end_sec: float = Field(alias="endSec", ge=0.0)
    mode: KineticBeatModeLiteral = "semantic_pill"
    top_badge: str = Field(default="", alias="topBadge")
    hero_word: str = Field(default="", alias="heroWord")
    sub_headline: str = Field(default="", alias="subHeadline")
    bottom_pill: str = Field(default="", alias="bottomPill")
    accent_variant: AccentVariantLiteral = Field(default="primary", alias="accentVariant")
    transition_in: TransitionInLiteral = Field(default="whip_zoom", alias="transitionIn")
    sfx_in: SfxTypeLiteral = Field(default="whoosh", alias="sfxIn")
    sub_beats: list[KineticSubBeat] = Field(default_factory=list, alias="subBeats")


class KineticStoryboard(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    beats: list[KineticBeat] = Field(default_factory=list)


def _beat_to_dict(beat: KineticBeat) -> dict[str, Any]:
    """Serialize a KineticBeat into the exact camelCase contract expected by Remotion."""
    return {
        "id": beat.id,
        "startSec": round(float(beat.start_sec), 3),
        "endSec": round(float(beat.end_sec), 3),
        "mode": beat.mode,
        "topBadge": beat.top_badge,
        "heroWord": beat.hero_word,
        "subHeadline": beat.sub_headline,
        "bottomPill": beat.bottom_pill,
        "accentVariant": beat.accent_variant,
        "transitionIn": beat.transition_in,
        "sfxIn": beat.sfx_in,
        "subBeats": [
            {
                "atSec": round(float(sb.at_sec), 3),
                "label": sb.label,
                "icon": sb.icon,
                "sfx": sb.sfx,
                "danger": bool(sb.danger),
                "slamWord": sb.slam_word,
            }
            for sb in beat.sub_beats
        ],
    }


def normalize_kinetic_beats(
    raw_beats: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Validate and normalize raw kinetic beat dicts into the canonical camelCase contract."""
    if not isinstance(raw_beats, list):
        return []
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_beats):
        if not isinstance(item, dict):
            continue
        candidate = dict(item)
        if not candidate.get("id"):
            candidate["id"] = f"beat-{idx + 1}"
        try:
            beat = KineticBeat.model_validate(candidate)
        except Exception:
            continue
        if beat.end_sec <= beat.start_sec:
            continue
        normalized.append(_beat_to_dict(beat))
    return normalized


def _extract_word_entry(item: dict[str, Any]) -> tuple[str, float, float, bool]:
    word = str(item.get("word") or "").strip()
    raw_start = item.get("start") if "start" in item else item.get("startSec", 0.0)
    raw_end = item.get("end") if "end" in item else item.get("endSec", raw_start)
    start = float(raw_start)
    end = float(raw_end)
    deleted = bool(item.get("deleted", False))
    return word, start, end, deleted


def _clean_token(raw: str) -> str:
    cleaned = _NON_ALNUM_RE.sub("", raw).strip()
    if not cleaned:
        return ""
    lower = cleaned.lower()
    if lower in _PHONETIC_CORRECTIONS:
        return _PHONETIC_CORRECTIONS[lower]
    return cleaned.upper()


def _extract_keywords(
    window_words: list[tuple[str, float, float]],
    max_keywords: int = 4,
) -> list[tuple[str, float]]:
    """Distill salient non-filler keywords from a beat's words with their timestamps."""
    seen: set[str] = set()
    candidates: list[tuple[str, float, int]] = []
    for idx, (raw_word, w_start, _w_end) in enumerate(window_words):
        cleaned_lower = _NON_ALNUM_RE.sub("", raw_word).strip().lower()
        if not cleaned_lower or len(cleaned_lower) <= 2:
            continue
        if cleaned_lower in _FILLER_WORDS:
            continue
        token = _PHONETIC_CORRECTIONS.get(cleaned_lower, cleaned_lower.upper())
        if token in seen:
            continue
        seen.add(token)
        # Prefer longer, higher-signal content words while preserving early order
        score = len(token) + (3 if cleaned_lower in _PHONETIC_CORRECTIONS else 0)
        candidates.append((token, w_start, score - idx // 6))

    candidates.sort(key=lambda item: (-item[2], item[1]))
    picked = candidates[:max_keywords]
    picked.sort(key=lambda item: item[1])
    return [(tok, ts) for tok, ts, _ in picked]


def _build_deterministic_storyboard(
    active_words: list[tuple[str, float, float]],
    clip_start: float,
    clip_end: float,
    brief_text: str = "",
) -> list[dict[str, Any]]:
    """Deterministic fallback storyboard builder producing 3.5-5.0s kinetic beats."""
    duration = clip_end - clip_start
    if duration <= 0.0:
        return []

    # Target ~4.0s per beat (staying within 3.5-5.0s when duration allows)
    if duration <= 5.0:
        beat_count = 1
    else:
        beat_count = max(2, int(round(duration / 4.0)))
        # Ensure beat duration stays within ~3.5-5.0s where mathematically possible
        while beat_count > 1 and (duration / beat_count) < 3.5:
            beat_count -= 1
        while (duration / beat_count) > 5.0:
            beat_count += 1

    beat_len = duration / beat_count
    brief_hint = brief_text.strip().upper()[:36]

    beats: list[KineticBeat] = []
    for idx in range(beat_count):
        b_start = round(clip_start + idx * beat_len, 3)
        b_end = round(clip_end if idx == beat_count - 1 else clip_start + (idx + 1) * beat_len, 3)
        if b_end <= b_start:
            continue

        mode = _DETERMINISTIC_MODE_CYCLE[idx % len(_DETERMINISTIC_MODE_CYCLE)]
        cfg = _MODE_CONFIG[mode]

        window_words = [
            (w, s, e) for (w, s, e) in active_words if e > b_start and s < b_end
        ]
        keywords = _extract_keywords(window_words, max_keywords=4)

        if keywords:
            hero_word = keywords[0][0]
            if len(keywords) >= 2 and len(hero_word) <= 6:
                hero_word = f"{keywords[0][0]} {keywords[1][0]}"
        else:
            hero_word = f"FASE {idx + 1}"

        # Distill subHeadline (2-3 punchy words) and bottomPill (up to 6 words)
        cleaned_phrase = [
            _clean_token(w)
            for (w, _s, _e) in window_words
            if _clean_token(w) and _clean_token(w).lower() not in _FILLER_WORDS
        ]
        if len(cleaned_phrase) >= 2:
            sub_headline = " ".join(cleaned_phrase[:2])
        elif cleaned_phrase:
            sub_headline = cleaned_phrase[0]
        else:
            sub_headline = brief_hint or "FOKUS PROSES"

        if cleaned_phrase:
            bottom_pill = " ".join(cleaned_phrase[:6])
        else:
            bottom_pill = f"LANGKAH {idx + 1} MENUJU HASIL"

        top_badge = cfg["top_badge"]

        # Build 2-3 timed subBeats within [b_start, b_end]
        b_dur = b_end - b_start
        sub_count = 3 if b_dur >= 3.6 else 2
        icons: tuple[str, ...] = cfg["icons"]
        sub_beats: list[KineticSubBeat] = []
        for s_idx in range(sub_count):
            frac = 0.22 + (0.62 * s_idx / max(1, sub_count - 1)) if sub_count > 1 else 0.45
            at_sec = round(min(b_end - 0.1, max(b_start + 0.1, b_start + b_dur * frac)), 3)
            if s_idx < len(keywords):
                sb_label = keywords[s_idx][0]
            elif s_idx < len(cleaned_phrase):
                sb_label = cleaned_phrase[s_idx]
            else:
                sb_label = f"STEP {s_idx + 1}"

            is_danger = mode == "fullscreen_curve_slam" and s_idx == sub_count - 1
            sb_sfx: SfxTypeLiteral = (
                "impact"
                if (is_danger or (mode == "punchline_kinetic" and s_idx == sub_count - 1))
                else "pop"
            )
            slam_word = (
                sb_label
                if (is_danger or mode == "punchline_kinetic")
                else ""
            )
            sub_beats.append(
                KineticSubBeat(
                    at_sec=at_sec,
                    label=sb_label,
                    icon=icons[s_idx % len(icons)],
                    sfx=sb_sfx,
                    danger=is_danger,
                    slam_word=slam_word,
                )
            )

        beats.append(
            KineticBeat(
                id=f"beat-{idx + 1}",
                start_sec=b_start,
                end_sec=b_end,
                mode=mode,  # type: ignore[arg-type]
                top_badge=top_badge,
                hero_word=hero_word,
                sub_headline=sub_headline,
                bottom_pill=bottom_pill,
                accent_variant=cfg["accent"],
                transition_in=cfg["transition"],
                sfx_in=cfg["sfx"],
                sub_beats=sub_beats,
            )
        )

    return [_beat_to_dict(b) for b in beats]


def _sanitize_ai_storyboard(
    storyboard: KineticStoryboard,
    clip_start: float,
    clip_end: float,
) -> list[dict[str, Any]]:
    """Clamp and sanitize AI-generated beats to [clip_start, clip_end]."""
    sanitized: list[dict[str, Any]] = []
    for idx, beat in enumerate(storyboard.beats):
        s = max(clip_start, min(clip_end, float(beat.start_sec)))
        e = max(clip_start, min(clip_end, float(beat.end_sec)))
        if not math.isfinite(s) or not math.isfinite(e) or e <= s + 0.2:
            continue

        clean_subs: list[KineticSubBeat] = []
        for sb in beat.sub_beats:
            at = max(s, min(e, float(sb.at_sec)))
            clean_subs.append(
                KineticSubBeat(
                    at_sec=round(at, 3),
                    label=sb.label.strip().upper()[:32],
                    icon=sb.icon.strip().lower()[:24],
                    sfx=sb.sfx,
                    danger=bool(sb.danger),
                    slam_word=sb.slam_word.strip().upper()[:24],
                )
            )
        clean_subs.sort(key=lambda item: item.at_sec)

        cleaned_beat = KineticBeat(
            id=beat.id.strip() if beat.id and beat.id.strip() else f"beat-{idx + 1}",
            start_sec=round(s, 3),
            end_sec=round(e, 3),
            mode=beat.mode,
            top_badge=beat.top_badge.strip().upper()[:36],
            hero_word=beat.hero_word.strip().upper()[:24],
            sub_headline=beat.sub_headline.strip().upper()[:42],
            bottom_pill=beat.bottom_pill.strip().upper()[:64],
            accent_variant=beat.accent_variant,
            transition_in=beat.transition_in,
            sfx_in=beat.sfx_in,
            sub_beats=clean_subs,
        )
        sanitized.append(_beat_to_dict(cleaned_beat))

    sanitized.sort(key=lambda item: item["startSec"])
    return sanitized


def direct_kinetic_storyboard(
    words: list[dict[str, Any]],
    clip_start: float,
    clip_end: float,
    brief_text: str = "",
    theme: str = "green_smooth_bounce",
    ai: AIClient | None = None,
) -> list[dict[str, Any]]:
    """Generate a choreographed 3-tier kinetic motion storyboard for a video clip.

    Uses the configured LLM when `ai` is provided, falling back cleanly to a smart
    deterministic storyboard builder when `ai` is None or raises an error.
    """
    c_start = round(max(0.0, float(clip_start)), 3)
    c_end = round(float(clip_end), 3)
    if c_end <= c_start:
        return []

    resolved_theme = theme if theme in KINETIC_THEMES else "green_smooth_bounce"

    active_words: list[tuple[str, float, float]] = []
    for item in words or []:
        if not isinstance(item, dict):
            continue
        w, s, e, deleted = _extract_word_entry(item)
        if deleted or not w:
            continue
        if e <= c_start or s >= c_end:
            continue
        active_words.append((w, max(c_start, s), min(c_end, e)))
    active_words.sort(key=lambda entry: (entry[1], entry[2]))

    if ai is not None:
        transcript_lines = [
            f"[{s:.2f}-{e:.2f}] {w}" for (w, s, e) in active_words
        ]
        transcript_block = " ".join(transcript_lines) if transcript_lines else "(no transcript)"

        system_prompt = (
            "You are an elite Indonesian/English short-form motion graphics director.\n"
            "Distill the clip transcript into a choreographed 3-tier semantic kinetic storyboard.\n"
            "Rules:\n"
            "1. Fix Indonesian/English ASR phonetic errors (e.g. 'risal' -> 'RESULT', 'ngerah' -> 'NYERAH').\n"
            "2. Segment the clip into beats every 2.5 to 5.5 seconds covering the full clip range.\n"
            "3. Alternate ~50-60% fullscreen animated metaphor scenes "
            "(fullscreen_race, fullscreen_clock_cards, fullscreen_curve_slam, fullscreen_staircase) "
            "with speaker-overlay scenes (behind_subject, ar_reticle, semantic_pill, punchline_kinetic).\n"
            "4. Keep text ultra-punchy and uppercase: topBadge (2-3 words), heroWord (1-2 impact words), "
            "subHeadline (2-4 words), bottomPill (3-6 words).\n"
            "5. Add 2-3 timed subBeats per beat with atSec strictly inside [startSec, endSec], "
            "label, icon, sfx (whoosh|pop|impact|riser), danger (bool), and slamWord.\n"
            "6. Return ONLY valid JSON matching the KineticStoryboard schema."
        )
        user_prompt = (
            f"Theme: {resolved_theme}\n"
            f"Clip range: {c_start:.3f}s to {c_end:.3f}s (duration {c_end - c_start:.2f}s)\n"
            f"Creative brief: {brief_text.strip() or 'High-retention viral short-form edit'}\n"
            f"Allowed modes: {', '.join(KINETIC_BEAT_MODES)}\n"
            f"Timestamped words:\n{transcript_block}\n"
        )
        try:
            storyboard = ai.complete_json(system_prompt, user_prompt, KineticStoryboard)
            sanitized = _sanitize_ai_storyboard(storyboard, c_start, c_end)
            if sanitized:
                return sanitized
        except Exception:
            pass

    return _build_deterministic_storyboard(
        active_words=active_words,
        clip_start=c_start,
        clip_end=c_end,
        brief_text=brief_text,
    )
