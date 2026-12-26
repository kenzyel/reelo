from __future__ import annotations

import json
import math
import random
import re
import shutil
import struct
import uuid
import wave
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import httpx

from reelo_engine.db import get_db, init_db

SAMPLE_RATE = 44100

ALLOWED_ASSET_EXTENSIONS: dict[str, frozenset[str]] = {
    "sfx": frozenset({".wav", ".mp3", ".ogg", ".m4a", ".aac"}),
    "bgm": frozenset({".wav", ".mp3", ".ogg", ".m4a", ".aac"}),
    "lottie": frozenset({".json"}),
    "broll": frozenset({".mp4", ".mov", ".webm", ".mkv"}),
    "watermark": frozenset({".png", ".webp", ".jpg", ".jpeg", ".svg"}),
}

STOCK_BROLL_PROVIDERS: frozenset[str] = frozenset({"pexels", "pixabay"})

_PEXELS_TRAILING_ID_RE = re.compile(r"-\d+$")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_asset(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "category": row["category"],
        "file_path": row["file_path"],
        "is_starter": bool(row["is_starter"]),
        "tags": json.loads(row["tags_json"]) if row["tags_json"] else [],
        "created_at": row["created_at"],
    }


def _validate_category(category: str) -> str:
    normalized = category.strip().lower()
    if normalized not in ALLOWED_ASSET_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_ASSET_EXTENSIONS))
        raise ValueError(
            f"Unsupported asset category '{category}'. Allowed: {allowed}"
        )
    return normalized


def _write_wav_samples(
    dest_path: Path,
    samples: list[float],
    sample_rate: int = SAMPLE_RATE,
) -> None:
    """Write normalized mono float samples [-1.0, 1.0] as 16-bit PCM WAV."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    pcm = bytearray()
    for sample in samples:
        clamped = max(-1.0, min(1.0, sample))
        pcm.extend(struct.pack("<h", int(round(clamped * 32767.0))))

    with wave.open(str(dest_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(pcm))


def _generate_whoosh_samples() -> list[float]:
    duration = 0.35
    total = int(SAMPLE_RATE * duration)
    rng = random.Random(42)
    lp = 0.0
    samples: list[float] = []
    for i in range(total):
        t = i / SAMPLE_RATE
        norm = i / max(1, total - 1)
        env = math.sin(math.pi * norm) ** 1.4
        alpha = 0.05 + 0.35 * math.sin(math.pi * norm)
        noise = rng.uniform(-1.0, 1.0)
        lp = lp + alpha * (noise - lp)
        sweep_freq = 180.0 + 720.0 * math.sin(math.pi * norm)
        tone = math.sin(2.0 * math.pi * sweep_freq * t)
        samples.append(env * (0.55 * lp + 0.2 * tone))
    return samples


def _generate_pop_samples() -> list[float]:
    duration = 0.12
    total = int(SAMPLE_RATE * duration)
    phase = 0.0
    samples: list[float] = []
    for i in range(total):
        norm = i / max(1, total - 1)
        freq = 220.0 + 680.0 * math.exp(-16.0 * norm)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        env = min(1.0, i / (0.005 * SAMPLE_RATE)) * math.exp(-14.0 * norm)
        samples.append(0.75 * env * math.sin(phase))
    return samples


def _generate_cash_register_samples() -> list[float]:
    duration = 0.45
    total = int(SAMPLE_RATE * duration)
    chime2_start = int(0.11 * SAMPLE_RATE)
    samples: list[float] = []
    for i in range(total):
        t = i / SAMPLE_RATE
        val = 0.0
        env1 = math.exp(-10.0 * t)
        val += env1 * (
            0.35 * math.sin(2.0 * math.pi * 1567.98 * t)
            + 0.2 * math.sin(2.0 * math.pi * 3135.96 * t)
        )
        if i >= chime2_start:
            t2 = (i - chime2_start) / SAMPLE_RATE
            env2 = math.exp(-8.5 * t2)
            val += env2 * (
                0.4 * math.sin(2.0 * math.pi * 2093.0 * t2)
                + 0.2 * math.sin(2.0 * math.pi * 4186.0 * t2)
            )
        samples.append(val * 0.65)
    return samples


def _generate_riser_samples() -> list[float]:
    duration = 1.2
    total = int(SAMPLE_RATE * duration)
    phase = 0.0
    samples: list[float] = []
    for i in range(total):
        norm = i / max(1, total - 1)
        freq = 180.0 * (8.0 ** norm)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        fade_out = 1.0 if norm < 0.92 else max(0.0, (1.0 - norm) / 0.08)
        env = (norm ** 1.6) * fade_out
        val = 0.6 * math.sin(phase) + 0.2 * math.sin(2.0 * phase)
        samples.append(0.65 * env * val)
    return samples


def _generate_bgm_neutral_samples() -> list[float]:
    duration = 6.0
    total = int(SAMPLE_RATE * duration)
    fade_samples = int(0.15 * SAMPLE_RATE)
    chord_freqs = (261.63, 329.63, 392.00, 493.88)  # Cmaj7
    samples: list[float] = []
    for i in range(total):
        t = i / SAMPLE_RATE
        fade_in = min(1.0, i / max(1, fade_samples))
        fade_out = min(1.0, (total - 1 - i) / max(1, fade_samples))
        lfo = 0.8 + 0.2 * math.sin(2.0 * math.pi * 0.25 * t)
        chord = sum(
            math.sin(2.0 * math.pi * freq * t) / len(chord_freqs)
            for freq in chord_freqs
        )
        samples.append(0.22 * fade_in * fade_out * lfo * chord)
    return samples


def _generate_impact_samples() -> list[float]:
    """Punchy 65Hz sub-bass drop with a sharp transient snap."""
    duration = 0.45
    total = int(SAMPLE_RATE * duration)
    rng = random.Random(101)
    phase = 0.0
    samples: list[float] = []
    for i in range(total):
        t = i / SAMPLE_RATE
        norm = i / max(1, total - 1)
        # Pitch drops rapidly into a 65Hz sub-bass thump
        freq = 65.0 + 75.0 * math.exp(-18.0 * norm)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        sub_env = min(1.0, i / (0.004 * SAMPLE_RATE)) * math.exp(-6.2 * norm)
        sub = 0.85 * sub_env * math.sin(phase)
        # Sharp transient snap in the first ~18ms
        snap_env = math.exp(-160.0 * t)
        snap = 0.55 * snap_env * (
            rng.uniform(-1.0, 1.0) + 0.5 * math.sin(2.0 * math.pi * 1850.0 * t)
        )
        samples.append(max(-1.0, min(1.0, sub + snap)))
    return samples


def _generate_bgm_electronic_samples() -> list[float]:
    """Rhythmic driving subtle electronic pulse pad (120 BPM, seamless 6s loop)."""
    duration = 6.0
    total = int(SAMPLE_RATE * duration)
    fade_samples = int(0.12 * SAMPLE_RATE)
    # Dark modern electronic minor9 voicing (A2, E3, G3, B3, C4)
    pad_freqs = (110.0, 164.81, 196.00, 246.94, 261.63)
    beat_hz = 2.0  # 120 BPM quarter-note pulse
    eighth_hz = 4.0  # 8th-note rhythmic drive
    samples: list[float] = []
    for i in range(total):
        t = i / SAMPLE_RATE
        fade_in = min(1.0, i / max(1, fade_samples))
        fade_out = min(1.0, (total - 1 - i) / max(1, fade_samples))
        # Subtle sidechain-style pumping pulse
        beat_phase = (t * beat_hz) % 1.0
        pump = 0.45 + 0.55 * (1.0 - math.exp(-8.0 * beat_phase))
        sub_pulse = 0.5 + 0.5 * math.sin(2.0 * math.pi * eighth_hz * t)
        pad = sum(
            math.sin(2.0 * math.pi * freq * t) / len(pad_freqs)
            for freq in pad_freqs
        )
        sub_bass = 0.35 * math.sin(2.0 * math.pi * 55.0 * t) * (0.4 + 0.6 * sub_pulse)
        samples.append(0.24 * fade_in * fade_out * pump * (pad + sub_bass))
    return samples


def _lottie_keyframe(
    t: int,
    start: list[float],
    end: list[float] | None = None,
) -> dict[str, Any]:
    kf: dict[str, Any] = {"t": t, "s": start}
    if end is not None:
        kf["e"] = end
        kf["i"] = {"x": [0.42], "y": [1.0]}
        kf["o"] = {"x": [0.58], "y": [0.0]}
    return kf


def _lottie_doc(
    name: str,
    shapes: list[dict[str, Any]],
    *,
    opacity_kfs: Any = None,
    scale_kfs: Any = None,
    pos_kfs: Any = None,
    rot_kfs: Any = None,
    op: int = 60,
) -> dict[str, Any]:
    """Build a compact, valid Bodymovin v5 Lottie JSON document."""
    transform = {
        "o": opacity_kfs if opacity_kfs is not None else {"a": 0, "k": 100},
        "r": rot_kfs if rot_kfs is not None else {"a": 0, "k": 0},
        "p": pos_kfs if pos_kfs is not None else {"a": 0, "k": [100, 100, 0]},
        "a": {"a": 0, "k": [0, 0, 0]},
        "s": scale_kfs if scale_kfs is not None else {"a": 0, "k": [100, 100, 100]},
    }
    return {
        "v": "5.7.4",
        "fr": 30,
        "ip": 0,
        "op": op,
        "w": 200,
        "h": 200,
        "nm": name,
        "ddd": 0,
        "assets": [],
        "layers": [
            {
                "ddd": 0,
                "ind": 1,
                "ty": 4,
                "nm": f"{name}_layer",
                "sr": 1,
                "ks": transform,
                "ao": 0,
                "shapes": [
                    {
                        "ty": "gr",
                        "it": [
                            *shapes,
                            {
                                "ty": "tr",
                                "p": {"a": 0, "k": [0, 0]},
                                "a": {"a": 0, "k": [0, 0]},
                                "s": {"a": 0, "k": [100, 100]},
                                "r": {"a": 0, "k": 0},
                                "o": {"a": 0, "k": 100},
                            },
                        ],
                        "nm": "ShapeGroup",
                    }
                ],
                "ip": 0,
                "op": op,
                "st": 0,
            }
        ],
    }


def _lottie_fill(rgba: list[float]) -> dict[str, Any]:
    return {
        "ty": "fl",
        "c": {"a": 0, "k": rgba},
        "o": {"a": 0, "k": 100},
        "r": 1,
        "nm": "Fill",
    }


def _lottie_stroke(rgba: list[float], width: float = 8.0) -> dict[str, Any]:
    return {
        "ty": "st",
        "c": {"a": 0, "k": rgba},
        "o": {"a": 0, "k": 100},
        "w": {"a": 0, "k": width},
        "lc": 2,
        "lj": 2,
        "nm": "Stroke",
    }


def _build_starter_lotties() -> dict[str, dict[str, Any]]:
    pulse_scale = {
        "a": 1,
        "k": [
            _lottie_keyframe(0, [75, 75, 100], [112, 112, 100]),
            _lottie_keyframe(30, [112, 112, 100], [75, 75, 100]),
            _lottie_keyframe(60, [75, 75, 100]),
        ],
    }
    return {
        "sparkle.json": _lottie_doc(
            "sparkle",
            [
                {
                    "ty": "sr",
                    "sy": 1,
                    "d": 1,
                    "pt": {"a": 0, "k": 4},
                    "p": {"a": 0, "k": [0, 0]},
                    "r": {"a": 0, "k": 0},
                    "ir": {"a": 0, "k": 18},
                    "is": {"a": 0, "k": 0},
                    "or": {"a": 0, "k": 55},
                    "os": {"a": 0, "k": 0},
                    "nm": "SparkleStar",
                },
                _lottie_fill([0.98, 0.80, 0.08, 1.0]),
            ],
            scale_kfs=pulse_scale,
            rot_kfs={
                "a": 1,
                "k": [_lottie_keyframe(0, [0], [90]), _lottie_keyframe(60, [90])],
            },
        ),
        "arrow_up.json": _lottie_doc(
            "arrow_up",
            [
                {
                    "ty": "sr",
                    "sy": 2,
                    "d": 1,
                    "pt": {"a": 0, "k": 3},
                    "p": {"a": 0, "k": [0, 0]},
                    "r": {"a": 0, "k": 0},
                    "or": {"a": 0, "k": 46},
                    "os": {"a": 0, "k": 0},
                    "nm": "UpTriangle",
                },
                _lottie_fill([0.13, 0.77, 0.37, 1.0]),
            ],
            pos_kfs={
                "a": 1,
                "k": [
                    _lottie_keyframe(0, [100, 125, 0], [100, 75, 0]),
                    _lottie_keyframe(30, [100, 75, 0], [100, 125, 0]),
                    _lottie_keyframe(60, [100, 125, 0]),
                ],
            },
        ),
        "check_badge.json": _lottie_doc(
            "check_badge",
            [
                {
                    "ty": "el",
                    "d": 1,
                    "s": {"a": 0, "k": [110, 110]},
                    "p": {"a": 0, "k": [0, 0]},
                    "nm": "BadgeCircle",
                },
                _lottie_fill([0.13, 0.77, 0.37, 1.0]),
                _lottie_stroke([1.0, 1.0, 1.0, 1.0], width=6.0),
            ],
            scale_kfs={
                "a": 1,
                "k": [
                    _lottie_keyframe(0, [40, 40, 100], [108, 108, 100]),
                    _lottie_keyframe(20, [108, 108, 100], [100, 100, 100]),
                    _lottie_keyframe(60, [100, 100, 100]),
                ],
            },
        ),
        "alert_pulse.json": _lottie_doc(
            "alert_pulse",
            [
                {
                    "ty": "el",
                    "d": 1,
                    "s": {"a": 0, "k": [100, 100]},
                    "p": {"a": 0, "k": [0, 0]},
                    "nm": "PulseRing",
                },
                _lottie_stroke([0.94, 0.27, 0.27, 1.0], width=10.0),
            ],
            scale_kfs={
                "a": 1,
                "k": [
                    _lottie_keyframe(0, [60, 60, 100], [135, 135, 100]),
                    _lottie_keyframe(60, [135, 135, 100]),
                ],
            },
            opacity_kfs={
                "a": 1,
                "k": [
                    _lottie_keyframe(0, [100], [15]),
                    _lottie_keyframe(60, [15]),
                ],
            },
        ),
        "price_tag.json": _lottie_doc(
            "price_tag",
            [
                {
                    "ty": "rc",
                    "d": 1,
                    "s": {"a": 0, "k": [128, 72]},
                    "p": {"a": 0, "k": [0, 0]},
                    "r": {"a": 0, "k": 18},
                    "nm": "PricePill",
                },
                _lottie_fill([0.96, 0.62, 0.04, 1.0]),
            ],
            scale_kfs=pulse_scale,
            rot_kfs={
                "a": 1,
                "k": [
                    _lottie_keyframe(0, [-4], [4]),
                    _lottie_keyframe(30, [4], [-4]),
                    _lottie_keyframe(60, [-4]),
                ],
            },
        ),
    }


@dataclass(frozen=True)
class _StarterSpec:
    id: str
    name: str
    category: str
    filename: str
    tags: tuple[str, ...]
    wav_builder: Callable[[], list[float]] | None = None


_STARTER_SPECS: tuple[_StarterSpec, ...] = (
    _StarterSpec("starter-sfx-whoosh", "Whoosh", "sfx", "whoosh.wav", ("sfx", "transition", "whoosh"), _generate_whoosh_samples),
    _StarterSpec("starter-sfx-pop", "Pop", "sfx", "pop.wav", ("sfx", "ui", "pop"), _generate_pop_samples),
    _StarterSpec("starter-sfx-cash_register", "Cash Register", "sfx", "cash_register.wav", ("sfx", "money", "cash"), _generate_cash_register_samples),
    _StarterSpec("starter-sfx-riser", "Riser", "sfx", "riser.wav", ("sfx", "tension", "riser"), _generate_riser_samples),
    _StarterSpec("starter-sfx-impact", "Impact", "sfx", "impact.wav", ("sfx", "impact", "drop", "kinetic"), _generate_impact_samples),
    _StarterSpec("starter-bgm-bgm_neutral", "Neutral Ambient BGM", "bgm", "bgm_neutral.wav", ("bgm", "ambient", "neutral"), _generate_bgm_neutral_samples),
    _StarterSpec("starter-bgm-bgm_electronic", "Electronic Pulse BGM", "bgm", "bgm_electronic.wav", ("bgm", "electronic", "pulse", "kinetic"), _generate_bgm_electronic_samples),
    _StarterSpec("starter-lottie-sparkle", "Sparkle", "lottie", "sparkle.json", ("lottie", "accent", "sparkle")),
    _StarterSpec("starter-lottie-arrow_up", "Arrow Up", "lottie", "arrow_up.json", ("lottie", "growth", "arrow")),
    _StarterSpec("starter-lottie-check_badge", "Check Badge", "lottie", "check_badge.json", ("lottie", "verified", "check")),
    _StarterSpec("starter-lottie-alert_pulse", "Alert Pulse", "lottie", "alert_pulse.json", ("lottie", "warning", "alert")),
    _StarterSpec("starter-lottie-price_tag", "Price Tag", "lottie", "price_tag.json", ("lottie", "affiliate", "price")),
)


def ensure_starter_pack(assets_dir: Path, db_path: Path) -> list[dict[str, Any]]:
    """Idempotently generate local CC0 starter SFX/BGM/Lottie files and register them in SQLite."""
    resolved_assets_dir = Path(assets_dir)
    resolved_db_path = Path(db_path)
    init_db(resolved_db_path)

    lotties = _build_starter_lotties()
    now = _utc_now()
    conn = get_db(resolved_db_path)
    try:
        for spec in _STARTER_SPECS:
            target_path = resolved_assets_dir / spec.category / spec.filename
            target_path.parent.mkdir(parents=True, exist_ok=True)
            if not target_path.exists() or target_path.stat().st_size == 0:
                if spec.wav_builder is not None:
                    _write_wav_samples(target_path, spec.wav_builder())
                else:
                    lottie_payload = lotties[spec.filename]
                    target_path.write_text(
                        json.dumps(lottie_payload, indent=2),
                        encoding="utf-8",
                    )

            conn.execute(
                """
                INSERT INTO asset_library (
                    id, name, category, file_path, is_starter, tags_json, created_at
                )
                VALUES (?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    category = excluded.category,
                    file_path = excluded.file_path,
                    is_starter = 1,
                    tags_json = excluded.tags_json
                """,
                (
                    spec.id,
                    spec.name,
                    spec.category,
                    str(target_path),
                    json.dumps(list(spec.tags)),
                    now,
                ),
            )
        conn.commit()
        rows = conn.execute(
            """
            SELECT * FROM asset_library
            WHERE is_starter = 1
            ORDER BY category ASC, name ASC
            """
        ).fetchall()
        return [_row_to_asset(row) for row in rows]
    finally:
        conn.close()


def import_local_asset(
    src_path: Path,
    category: str,
    assets_dir: Path,
    db_path: Path,
    name: str | None = None,
) -> dict[str, Any]:
    """Validate, copy, and persist a local media/Lottie/watermark asset into asset_library."""
    resolved_src = Path(src_path)
    resolved_assets_dir = Path(assets_dir)
    resolved_db_path = Path(db_path)

    normalized_category = _validate_category(category)
    if not resolved_src.exists() or not resolved_src.is_file():
        raise FileNotFoundError(f"Source asset not found: {resolved_src}")

    ext = resolved_src.suffix.lower()
    allowed_exts = ALLOWED_ASSET_EXTENSIONS[normalized_category]
    if ext not in allowed_exts:
        raise ValueError(
            f"Unsupported file extension '{ext or '(none)'}' for category '{normalized_category}'. "
            f"Allowed: {', '.join(sorted(allowed_exts))}"
        )

    if normalized_category == "lottie":
        try:
            parsed = json.loads(resolved_src.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid Lottie JSON file: {exc}") from exc
        if not isinstance(parsed, dict) or "layers" not in parsed:
            raise ValueError("Invalid Lottie JSON: expected object with 'layers'.")

    asset_id = str(uuid.uuid4())
    dest_dir = resolved_assets_dir / normalized_category
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / resolved_src.name
    if dest_path.exists():
        dest_path = dest_dir / f"{resolved_src.stem}_{asset_id[:8]}{ext}"

    shutil.copy2(resolved_src, dest_path)

    display_name = name.strip() if name and name.strip() else resolved_src.stem
    now = _utc_now()

    init_db(resolved_db_path)
    conn = get_db(resolved_db_path)
    try:
        conn.execute(
            """
            INSERT INTO asset_library (
                id, name, category, file_path, is_starter, tags_json, created_at
            )
            VALUES (?, ?, ?, ?, 0, ?, ?)
            """,
            (
                asset_id,
                display_name,
                normalized_category,
                str(dest_path),
                json.dumps([normalized_category]),
                now,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM asset_library WHERE id = ?",
            (asset_id,),
        ).fetchone()
        return _row_to_asset(row)
    finally:
        conn.close()


def list_assets(
    db_path: Path,
    category: str | None = None,
) -> list[dict[str, Any]]:
    """List registered assets from asset_library, optionally filtered by category."""
    resolved_db_path = Path(db_path)
    normalized_category = _validate_category(category) if category is not None else None
    init_db(resolved_db_path)

    conn = get_db(resolved_db_path)
    try:
        if normalized_category is not None:
            rows = conn.execute(
                """
                SELECT * FROM asset_library
                WHERE category = ?
                ORDER BY is_starter DESC, created_at ASC, name ASC
                """,
                (normalized_category,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM asset_library
                ORDER BY is_starter DESC, created_at ASC, name ASC
                """
            ).fetchall()
        return [_row_to_asset(row) for row in rows]
    finally:
        conn.close()


def _raise_sanitized_http_error(response: httpx.Response, provider_name: str) -> None:
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code if exc.response is not None else "unknown"
        raise RuntimeError(
            f"{provider_name} stock B-roll request failed with HTTP {status_code}."
        ) from None


def _extract_pexels_title(video: dict[str, Any], video_id: str) -> str:
    explicit = str(video.get("title") or "").strip()
    if explicit:
        return explicit
    raw_url = str(video.get("url") or "").strip()
    if raw_url:
        parts = [p for p in urlparse(raw_url).path.split("/") if p]
        if parts:
            slug = _PEXELS_TRAILING_ID_RE.sub("", parts[-1]).replace("-", " ").strip()
            if slug:
                return slug
    user_name = str((video.get("user") or {}).get("name") or "").strip()
    return user_name or f"Pexels #{video_id}"


def _normalize_pexels_videos(payload: dict[str, Any]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for video in payload.get("videos") or []:
        vid_id = str(video.get("id") or "")
        files = [
            f
            for f in (video.get("video_files") or [])
            if isinstance(f, dict) and f.get("link")
        ]
        mp4_files = [
            f for f in files if str(f.get("file_type") or "").lower() == "video/mp4"
        ]
        candidates = mp4_files or files
        candidates.sort(
            key=lambda f: (
                1 if str(f.get("quality") or "").lower() == "hd" else 0,
                int(f.get("width") or 0),
            ),
            reverse=True,
        )
        download_url = str(candidates[0]["link"]) if candidates else ""

        preview_url = str(video.get("image") or "")
        if not preview_url:
            pics = video.get("video_pictures") or []
            if pics and isinstance(pics[0], dict):
                preview_url = str(pics[0].get("picture") or "")

        results.append(
            {
                "id": vid_id,
                "title": _extract_pexels_title(video, vid_id),
                "preview_url": preview_url,
                "download_url": download_url,
                "duration": float(video.get("duration") or 0.0),
                "provider": "pexels",
            }
        )
    return results


def _normalize_pixabay_videos(payload: dict[str, Any]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for hit in payload.get("hits") or []:
        hit_id = str(hit.get("id") or "")
        videos = hit.get("videos") or {}
        download_url = ""
        preview_url = ""
        for tier in ("large", "medium", "small", "tiny"):
            entry = videos.get(tier)
            if not isinstance(entry, dict):
                continue
            if not download_url and entry.get("url"):
                download_url = str(entry["url"])
            if not preview_url and entry.get("thumbnail"):
                preview_url = str(entry["thumbnail"])

        if not preview_url:
            preview_url = str(hit.get("userImageURL") or "")

        title = str(hit.get("tags") or "").strip() or f"Pixabay #{hit_id}"
        results.append(
            {
                "id": hit_id,
                "title": title,
                "preview_url": preview_url,
                "download_url": download_url,
                "duration": float(hit.get("duration") or 0.0),
                "provider": "pixabay",
            }
        )
    return results


def search_stock_broll(
    query: str,
    provider: str,
    api_key: str,
) -> list[dict[str, Any]]:
    """Search Pexels or Pixabay stock videos and return normalized B-roll records."""
    normalized_provider = provider.strip().lower()
    if normalized_provider not in STOCK_BROLL_PROVIDERS:
        allowed = ", ".join(sorted(STOCK_BROLL_PROVIDERS))
        raise ValueError(
            f"Unsupported stock B-roll provider '{provider}'. Allowed: {allowed}"
        )

    cleaned_key = (api_key or "").strip()
    if not cleaned_key:
        raise ValueError(f"API key is required for {normalized_provider}.")

    cleaned_query = (query or "").strip()
    if not cleaned_query:
        raise ValueError("Search query must not be empty.")

    try:
        if normalized_provider == "pexels":
            response = httpx.get(
                "https://api.pexels.com/videos/search",
                headers={"Authorization": cleaned_key},
                params={"query": cleaned_query, "per_page": 10},
                timeout=20.0,
            )
            _raise_sanitized_http_error(response, "Pexels")
            return _normalize_pexels_videos(response.json())

        response = httpx.get(
            "https://pixabay.com/api/videos/",
            params={"key": cleaned_key, "q": cleaned_query, "per_page": 10},
            timeout=20.0,
        )
        _raise_sanitized_http_error(response, "Pixabay")
        return _normalize_pixabay_videos(response.json())
    except httpx.HTTPError as exc:
        raise RuntimeError(
            f"{normalized_provider.capitalize()} stock B-roll request failed: {type(exc).__name__}."
        ) from None


def download_stock_broll(
    download_url: str,
    title: str,
    assets_dir: Path,
    db_path: Path,
) -> dict[str, Any]:
    """Download a stock B-roll MP4 via HTTP, store it under assets/broll, and register it in asset_library."""
    cleaned_url = (download_url or "").strip()
    parsed = urlparse(cleaned_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("A valid http(s) download_url is required.")

    display_title = (title or "").strip() or "Stock B-Roll"
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", display_title).strip("_").lower()[:48] or "stock_broll"

    try:
        response = httpx.get(cleaned_url, follow_redirects=True, timeout=60.0)
        _raise_sanitized_http_error(response, "Stock B-roll")
    except httpx.HTTPError as exc:
        raise RuntimeError(
            f"Stock B-roll download failed: {type(exc).__name__}."
        ) from None

    if not response.content:
        raise RuntimeError("Downloaded stock B-roll file was empty.")

    asset_id = str(uuid.uuid4())
    dest_dir = Path(assets_dir) / "broll"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / f"{slug}_{asset_id[:8]}.mp4"
    dest_path.write_bytes(response.content)

    now = _utc_now()
    resolved_db_path = Path(db_path)
    init_db(resolved_db_path)
    conn = get_db(resolved_db_path)
    try:
        conn.execute(
            """
            INSERT INTO asset_library (
                id, name, category, file_path, is_starter, tags_json, created_at
            )
            VALUES (?, ?, 'broll', ?, 0, ?, ?)
            """,
            (
                asset_id,
                display_title,
                str(dest_path),
                json.dumps(["broll", "stock"]),
                now,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM asset_library WHERE id = ?",
            (asset_id,),
        ).fetchone()
        return _row_to_asset(row)
    finally:
        conn.close()
