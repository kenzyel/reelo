from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from reelo_engine.sound_design import apply_audio_mix, probe_has_audio_stream

SUPPORTED_SUBTITLE_PRESETS: frozenset[str] = frozenset(
    {"hormozi", "ali_abdaal", "minimalis", "karaoke"}
)
SUPPORTED_OVERLAY_TEMPLATES: frozenset[str] = frozenset(
    {
        # 1. Trading / Finansial (8)
        "CandlestickChart",
        "StatCounter",
        "PriceTargetCard",
        "PortfolioPieChart",
        "RiskRewardMeter",
        "TickerTape",
        "ProfitLossBadge",
        "MarketSentimentGauge",
        # 2. Edukasi / Sains / Bisnis (8)
        "PointCard",
        "StepChecklist",
        "TimelineMilestone",
        "FormulaCallout",
        "QuoteHighlight",
        "DefinitionCard",
        "FunnelBreakdown",
        "MythVsFactCard",
        # 3. Berita / Kontroversi (8)
        "HeadlineCallout",
        "BreakingNewsTicker",
        "FactCheckStamp",
        "SourceCitationBadge",
        "TimelineEventCard",
        "PollResultBar",
        "LocationDateline",
        "ControversyDebateSplit",
        # 4. Review / Affiliate (8)
        "ComparisonSplit",
        "StarRatingCard",
        "ProsConsList",
        "PriceDiscountTag",
        "SpecsHighlightCard",
        "AffiliateCtaBanner",
        "VerdictScoreBadge",
        "UnboxingFeatureTag",
    }
)
DEFAULT_SUBTITLE_PRESET = "hormozi"
DEFAULT_FPS = 30
VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920


def _extract_word_bounds(item: dict[str, Any]) -> tuple[float, float]:
    raw_start = item.get("start") if "start" in item else item.get("startSec", 0.0)
    raw_end = item.get("end") if "end" in item else item.get("endSec", raw_start)
    start = float(raw_start)
    end = float(raw_end)
    return start, end


def build_active_segments(
    words: list[dict[str, Any]],
    clip_start: float,
    clip_end: float,
    allow_empty_words: bool = False,
) -> list[dict[str, float]]:
    """Merge contiguous non-deleted word ranges within [clip_start, clip_end].

    Raises ValueError("Timeline has no active words") if no active duration remains.
    When ``allow_empty_words=True`` and ``words`` is empty (e.g. an Affiliate clip
    imported without a script), returns the full ``[clip_start, clip_end]`` range.
    """
    c_start = float(clip_start)
    c_end = float(clip_end)
    if c_end <= c_start:
        raise ValueError("Timeline has no active words")
    if not words:
        if allow_empty_words:
            return [{"startSec": round(c_start, 3), "endSec": round(c_end, 3)}]
        raise ValueError("Timeline has no active words")

    in_range: list[tuple[float, float, bool]] = []
    for item in words:
        w_start, w_end = _extract_word_bounds(item)
        if w_end <= c_start or w_start >= c_end:
            continue
        clamped_start = max(c_start, w_start)
        clamped_end = min(c_end, w_end)
        if clamped_end <= clamped_start:
            continue
        deleted = bool(item.get("deleted", False))
        in_range.append((clamped_start, clamped_end, deleted))

    in_range.sort(key=lambda entry: (entry[0], entry[1]))

    segments: list[dict[str, float]] = []
    current: dict[str, float] | None = None

    for start, end, deleted in in_range:
        if deleted:
            if current is not None:
                segments.append(current)
                current = None
            continue

        if current is None:
            current = {
                "startSec": round(start, 3),
                "endSec": round(end, 3),
            }
        else:
            current["endSec"] = round(max(current["endSec"], end), 3)

    if current is not None:
        segments.append(current)

    segments = [seg for seg in segments if seg["endSec"] > seg["startSec"]]
    if not segments:
        raise ValueError("Timeline has no active words")

    return segments


def select_ffmpeg_codec(nvenc_available: bool) -> str:
    """Return 'h264_nvenc' when NVENC is available, otherwise fall back to 'libx264'."""
    return "h264_nvenc" if nvenc_available else "libx264"


def normalize_overlays(
    raw_overlays: list[dict[str, Any]] | None,
    animation_cues: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Normalize studio overlays or convert Clipper animation_cues into ClipOverlay dicts."""
    source = raw_overlays if raw_overlays is not None else (animation_cues or [])
    normalized: list[dict[str, Any]] = []

    for idx, item in enumerate(source):
        template = str(item.get("template") or "HeadlineCallout")
        if template not in SUPPORTED_OVERLAY_TEMPLATES:
            continue

        start_sec = float(
            item.get("startSec")
            if "startSec" in item
            else item.get("at_sec", item.get("start_sec", 0.0))
        )
        duration_sec = float(
            item.get("durationSec")
            if "durationSec" in item
            else item.get("duration_sec", 3.0)
        )
        accent_color = str(
            item.get("accentColor")
            if "accentColor" in item
            else item.get("accent_color") or "#22c55e"
        )
        overlay: dict[str, Any] = {
            "id": str(item.get("id") or f"cue-{idx}"),
            "template": template,
            "startSec": round(max(0.0, start_sec), 3),
            "durationSec": round(max(0.2, duration_sec), 3),
            "title": str(item.get("title") or ""),
            "accentColor": accent_color,
        }
        if item.get("value") is not None:
            overlay["value"] = str(item["value"])
        if item.get("subtitle") is not None:
            overlay["subtitle"] = str(item["subtitle"])
        normalized.append(overlay)

    return normalized


def normalize_lottie_overlays(
    raw_lotties: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Normalize Lottie overlay entries for Remotion ClipRenderProps."""
    if not isinstance(raw_lotties, list):
        return []
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_lotties):
        if not isinstance(item, dict):
            continue
        src = str(item.get("src") or "").strip()
        if not src:
            continue
        start_sec = float(
            item.get("startSec")
            if "startSec" in item
            else item.get("start_sec", 0.0)
        )
        duration_sec = float(
            item.get("durationSec")
            if "durationSec" in item
            else item.get("duration_sec", 2.0)
        )
        position = str(item.get("position") or "top-right").strip() or "top-right"
        normalized.append(
            {
                "id": str(item.get("id") or f"lottie-{idx}"),
                "src": src,
                "startSec": round(max(0.0, start_sec), 3),
                "durationSec": round(max(0.2, duration_sec), 3),
                "position": position,
            }
        )
    return normalized


def normalize_broll_cutaways(
    raw_brolls: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Normalize B-roll cutaway entries for Remotion ClipRenderProps."""
    if not isinstance(raw_brolls, list):
        return []
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_brolls):
        if not isinstance(item, dict):
            continue
        src = str(item.get("src") or "").strip()
        if not src:
            continue
        start_sec = float(
            item.get("startSec")
            if "startSec" in item
            else item.get("start_sec", 0.0)
        )
        duration_sec = float(
            item.get("durationSec")
            if "durationSec" in item
            else item.get("duration_sec", 3.0)
        )
        normalized.append(
            {
                "id": str(item.get("id") or f"broll-{idx}"),
                "src": src,
                "startSec": round(max(0.0, start_sec), 3),
                "durationSec": round(max(0.2, duration_sec), 3),
            }
        )
    return normalized


def build_render_props(
    clip: dict[str, Any],
    media_path: Path,
    words: list[dict[str, Any]],
    watermark_path: str | Path | None = None,
    reframe_plan: dict[str, Any] | None = None,
    sound_design_options: dict[str, Any] | None = None,
    bleep_ranges: list[dict[str, Any]] | list[tuple[float, float]] | None = None,
    allow_empty_words: bool = False,
    fps: int | None = None,
    kinetic_theme: str | None = None,
    kinetic_beats: list[dict[str, Any]] | None = None,
    enable_color_grade: bool = False,
) -> dict[str, Any]:
    """Build Remotion ClipRenderProps, mapping Python start/end -> startSec/endSec."""
    clip_start = float(clip["start_sec"])
    clip_end = float(clip["end_sec"])
    segments = build_active_segments(
        words,
        clip_start,
        clip_end,
        allow_empty_words=allow_empty_words,
    )

    teaser_start = clip.get("teaser_start_sec")
    teaser_end = clip.get("teaser_end_sec")
    if (
        teaser_start is not None
        and teaser_end is not None
        and float(teaser_end) > float(teaser_start)
    ):
        segments = [
            {
                "startSec": round(float(teaser_start), 3),
                "endSec": round(float(teaser_end), 3),
            },
            *segments,
        ]

    mapped_words: list[dict[str, Any]] = []
    for item in words:
        w_start, w_end = _extract_word_bounds(item)
        if w_end <= clip_start or w_start >= clip_end:
            continue
        mapped_words.append(
            {
                "word": str(item.get("word") or ""),
                "startSec": round(w_start, 3),
                "endSec": round(w_end, 3),
                "deleted": bool(item.get("deleted", False)),
            }
        )

    edit_state = clip.get("edit_state") if isinstance(clip.get("edit_state"), dict) else {}
    subtitle_preset = str(
        edit_state.get("subtitle_preset")
        or clip.get("subtitle_preset")
        or DEFAULT_SUBTITLE_PRESET
    )
    if subtitle_preset not in SUPPORTED_SUBTITLE_PRESETS:
        subtitle_preset = DEFAULT_SUBTITLE_PRESET

    raw_overlays = edit_state.get("overlays") if "overlays" in edit_state else None
    overlays = normalize_overlays(raw_overlays, clip.get("animation_cues"))

    resolved_kinetic_beats = (
        kinetic_beats
        if kinetic_beats is not None
        else (edit_state.get("kinetic_beats") if isinstance(edit_state.get("kinetic_beats"), list) else None)
    )
    resolved_kinetic_theme = (
        kinetic_theme
        if kinetic_theme is not None
        else edit_state.get("kinetic_theme")
    )
    resolved_color_grade = bool(
        enable_color_grade or edit_state.get("enable_color_grade", False)
    )

    if fps is not None:
        resolved_fps = int(fps)
    elif resolved_kinetic_beats:
        resolved_fps = 60
    elif edit_state.get("render_fps") is not None:
        resolved_fps = int(edit_state["render_fps"])
    else:
        resolved_fps = DEFAULT_FPS

    props: dict[str, Any] = {
        "videoSrc": str(media_path),
        "fps": resolved_fps,
        "width": VIDEO_WIDTH,
        "height": VIDEO_HEIGHT,
        "segments": segments,
        "words": mapped_words,
        "subtitlePreset": subtitle_preset,
        "overlays": overlays,
    }

    effective_watermark = (
        str(watermark_path)
        if watermark_path is not None and str(watermark_path).strip()
        else edit_state.get("watermark_path")
    )
    if effective_watermark:
        props["watermarkSrc"] = str(effective_watermark)
    if reframe_plan is not None:
        dominant_mode = reframe_plan.get("dominant_mode")
        if dominant_mode is not None:
            props["reframeMode"] = str(dominant_mode)
        crop_x = reframe_plan.get("crop_x_ratio")
        if crop_x is not None:
            props["reframeCropX"] = float(crop_x)
        secondary_crop_x = reframe_plan.get("secondary_crop_x_ratio")
        if secondary_crop_x is not None:
            props["reframeSecondaryCropX"] = float(secondary_crop_x)
        raw_keyframes = reframe_plan.get("keyframes")
        if isinstance(raw_keyframes, list):
            props["reframeKeyframes"] = [
                {
                    "timeSec": float(kf["time_sec"]),
                    "mode": str(kf["mode"]),
                    "cropXRatio": float(kf["crop_x_ratio"]),
                    "secondaryCropXRatio": (
                        float(kf["secondary_crop_x_ratio"])
                        if kf.get("secondary_crop_x_ratio") is not None
                        else None
                    ),
                }
                for kf in raw_keyframes
                if isinstance(kf, dict)
                and "time_sec" in kf
                and "mode" in kf
                and "crop_x_ratio" in kf
            ]
        raw_face_boxes = reframe_plan.get("face_boxes")
        if isinstance(raw_face_boxes, list):
            props["faceBoxes"] = [
                {
                    "timeSec": float(fb["time_sec"] if "time_sec" in fb else fb["timeSec"]),
                    "x": float(fb["x"]),
                    "y": float(fb["y"]),
                    "w": float(fb["w"]),
                    "h": float(fb["h"]),
                }
                for fb in raw_face_boxes
                if isinstance(fb, dict)
                and ("time_sec" in fb or "timeSec" in fb)
                and "x" in fb
                and "y" in fb
                and "w" in fb
                and "h" in fb
            ]
    if resolved_kinetic_theme:
        props["kineticTheme"] = str(resolved_kinetic_theme)
    if resolved_kinetic_beats:
        props["kineticBeats"] = resolved_kinetic_beats
    if resolved_color_grade:
        props["enableColorGrade"] = True
    if sound_design_options is not None:
        props["soundDesignOptions"] = sound_design_options
    if bleep_ranges is not None:
        props["bleepRanges"] = bleep_ranges
    if "lottie_overlays" in edit_state:
        props["lottieOverlays"] = normalize_lottie_overlays(edit_state.get("lottie_overlays"))
    if "broll_cutaways" in edit_state:
        props["brollCutaways"] = normalize_broll_cutaways(edit_state.get("broll_cutaways"))

    return props


def stitch_video_clips(
    video_paths: list[Path],
    output_path: Path,
    runner: Callable[[list[str]], Any] | None = None,
) -> Path:
    """Concatenate one or more video clips into a single 1080x1920 30fps MP4."""
    if not video_paths:
        raise ValueError("At least one video path is required to stitch.")

    paths = [Path(p) for p in video_paths]
    if len(paths) == 1:
        return paths[0]

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    all_have_audio = all(
        p.is_file() and probe_has_audio_stream(p) for p in paths
    )

    cmd: list[str] = ["ffmpeg", "-y"]
    for p in paths:
        cmd.extend(["-i", str(p)])

    n = len(paths)
    filter_parts: list[str] = []
    concat_inputs: list[str] = []
    for i in range(n):
        filter_parts.append(
            f"[{i}:v]scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:force_original_aspect_ratio=decrease,"
            f"pad={VIDEO_WIDTH}:{VIDEO_HEIGHT}:(ow-iw)/2:(oh-ih)/2,fps={DEFAULT_FPS},setsar=1[v{i}]"
        )
        if all_have_audio:
            filter_parts.append(
                f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo[a{i}]"
            )
            concat_inputs.append(f"[v{i}][a{i}]")
        else:
            concat_inputs.append(f"[v{i}]")

    if all_have_audio:
        filter_parts.append(
            f"{''.join(concat_inputs)}concat=n={n}:v=1:a=1[vout][aout]"
        )
    else:
        filter_parts.append(f"{''.join(concat_inputs)}concat=n={n}:v=1:a=0[vout]")

    cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[vout]"])
    if all_have_audio:
        cmd.extend(["-map", "[aout]"])
    cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p"])
    if all_have_audio:
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])
    cmd.append(str(target))

    if runner is not None:
        rc, _stdout, stderr = _run_command(runner, cmd)
    else:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        rc, stderr = proc.returncode, proc.stderr

    if rc != 0:
        raise RuntimeError(f"FFmpeg video stitch failed (exit {rc}): {stderr}")

    return target


def post_process_rendered_audio(
    rendered_path: Path,
    speech_ranges: list[tuple[float, float]],
    sfx_events: list[dict[str, Any]],
    bleep_ranges: list[tuple[float, float]],
    bgm_path: Path | None = None,
    voiceover_path: Path | None = None,
    enable_normalize: bool = False,
    enable_denoise: bool = False,
    runner: Callable[[list[str]], Any] | None = None,
) -> Path:
    """Apply optional SFX, BGM ducking, 1000Hz bleeping, voiceover mix, denoise, and -14 LUFS normalization in-place."""
    target = Path(rendered_path)
    temp_mixed = target.with_name(f"{target.stem}_mixed{target.suffix}")
    mixed_path = apply_audio_mix(
        video_path=target,
        output_path=temp_mixed,
        speech_ranges=speech_ranges,
        sfx_events=sfx_events,
        bleep_ranges=bleep_ranges,
        bgm_path=bgm_path,
        voiceover_path=voiceover_path,
        enable_normalize=enable_normalize,
        enable_denoise=enable_denoise,
        runner=runner,
    )
    if mixed_path == target:
        return target
    if temp_mixed.exists():
        temp_mixed.replace(target)
    return target


def _default_render_cli_path() -> Path:
    env_dir = os.environ.get("REELO_REMOTION_DIR", "").strip()
    if env_dir:
        return Path(env_dir) / "src" / "render-cli.ts"

    packaged_candidate = (
        Path(__file__).resolve().parents[2] / "remotion" / "src" / "render-cli.ts"
    )
    if packaged_candidate.exists():
        return packaged_candidate

    repo_root = Path(__file__).resolve().parents[3]
    return repo_root / "packages" / "remotion" / "src" / "render-cli.ts"


def _resolve_executable(executable: str) -> str:
    resolved = shutil.which(executable)
    if resolved:
        return resolved
    if not executable.lower().endswith(".cmd"):
        resolved_cmd = shutil.which(f"{executable}.cmd")
        if resolved_cmd:
            return resolved_cmd
    return executable


def _default_runner(
    cmd: list[str],
    cwd: Path | None = None,
) -> tuple[int, str, str]:
    resolved_cmd = (
        [_resolve_executable(cmd[0]), *cmd[1:]] if cmd else []
    )
    resolved_cwd = str(cwd) if cwd is not None else str(_default_render_cli_path().parents[1])
    proc = subprocess.run(
        resolved_cmd,
        cwd=resolved_cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _run_command(
    runner: Callable[[list[str]], Any],
    cmd: list[str],
) -> tuple[int, str, str]:
    result = runner(cmd)
    if isinstance(result, tuple) and len(result) == 3:
        return int(result[0]), str(result[1]), str(result[2])
    if hasattr(result, "returncode"):
        return (
            int(result.returncode),
            str(getattr(result, "stdout", "") or ""),
            str(getattr(result, "stderr", "") or ""),
        )
    return 0, "", ""


def render_clip_with_fallback(
    props_path: Path,
    output_path: Path,
    use_nvenc: bool,
    runner: Callable[[list[str]], Any] | None = None,
) -> dict[str, Any]:
    """Invoke Remotion render-cli.ts with NVENC and fall back to libx264 on failure."""
    cli_path = _default_render_cli_path()
    exec_runner = (
        runner
        if runner is not None
        else (lambda cmd: _default_runner(cmd, cwd=cli_path.parents[1]))
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)

    initial_codec = select_ffmpeg_codec(use_nvenc)

    def _build_cmd(codec: str) -> list[str]:
        return [
            "npx",
            "tsx",
            str(cli_path),
            "--props",
            str(props_path),
            "--output",
            str(output_path),
            "--codec",
            codec,
        ]

    try:
        rc, _stdout, stderr = _run_command(exec_runner, _build_cmd(initial_codec))
    except Exception as exc:
        rc, stderr = 1, str(exc)

    if rc == 0:
        return {
            "output_path": str(output_path),
            "codec": initial_codec,
            "fallback_used": False,
        }

    if initial_codec == "h264_nvenc":
        try:
            rc2, _stdout2, stderr2 = _run_command(exec_runner, _build_cmd("libx264"))
        except Exception as exc:
            rc2, stderr2 = 1, str(exc)

        if rc2 == 0:
            return {
                "output_path": str(output_path),
                "codec": "libx264",
                "fallback_used": True,
            }
        raise RuntimeError(
            f"Render failed with both h264_nvenc ({stderr}) and libx264 ({stderr2})"
        )

    raise RuntimeError(f"Render failed with codec {initial_codec}: {stderr}")
