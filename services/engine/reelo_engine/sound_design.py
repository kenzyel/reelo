from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Callable


def _sanitize_ranges(
    ranges: list[tuple[float, float]] | None,
) -> list[tuple[float, float]]:
    valid: list[tuple[float, float]] = []
    if not ranges:
        return valid
    for start, end in ranges:
        s = round(max(0.0, float(start)), 3)
        e = round(float(end), 3)
        if e > s:
            valid.append((s, e))
    valid.sort(key=lambda pair: (pair[0], pair[1]))
    return valid


def _between_expression(ranges: list[tuple[float, float]]) -> str:
    return "+".join(f"between(t,{s:.3f},{e:.3f})" for s, e in ranges)


def map_source_range_to_output_ranges(
    start_sec: float,
    end_sec: float,
    segments: list[dict[str, Any]],
) -> list[tuple[float, float]]:
    """Map a source timeline interval [start_sec, end_sec] onto concatenated output segments.

    Returns every overlapping interval on the output timeline (including both a prepended
    teaser segment and the main body segment if both contain the source range).
    """
    src_start = float(start_sec)
    src_end = float(end_sec)
    if src_end <= src_start or not segments:
        return []

    mapped: list[tuple[float, float]] = []
    cursor = 0.0
    for seg in segments:
        seg_start = float(seg["startSec"])
        seg_end = float(seg["endSec"])
        seg_dur = seg_end - seg_start
        if seg_dur <= 0.0:
            continue

        ov_start = max(src_start, seg_start)
        ov_end = min(src_end, seg_end)
        if ov_end > ov_start:
            out_start = round(cursor + (ov_start - seg_start), 3)
            out_end = round(cursor + (ov_end - seg_start), 3)
            if out_end > out_start:
                mapped.append((out_start, out_end))
        cursor += seg_dur

    return mapped


def map_source_sec_to_output_sec(
    source_sec: float,
    segments: list[dict[str, Any]],
) -> float | None:
    """Map a source timestamp onto the concatenated output timeline.

    When a prepended teaser duplicates part of the main body, prefers the main body
    segment (last matching segment). Returns None if the timestamp falls in a deleted gap.
    """
    if not segments:
        return None

    target = float(source_sec)
    matched_output: float | None = None
    cursor = 0.0
    for seg in segments:
        seg_start = float(seg["startSec"])
        seg_end = float(seg["endSec"])
        seg_dur = seg_end - seg_start
        if seg_dur <= 0.0:
            continue

        if seg_start <= target <= seg_end:
            matched_output = round(cursor + (target - seg_start), 3)
        cursor += seg_dur

    return matched_output


def probe_has_audio_stream(video_path: Path) -> bool:
    """Return True if the media file contains at least one audio stream."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "a",
        "-show_entries",
        "stream=index",
        "-of",
        "csv=p=0",
        str(video_path),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError:
        return False
    return proc.returncode == 0 and bool(proc.stdout.strip())


def build_audio_mix_command(
    video_path: Path,
    output_path: Path,
    speech_ranges: list[tuple[float, float]],
    sfx_events: list[dict[str, Any]],
    bleep_ranges: list[tuple[float, float]],
    bgm_path: Path | None = None,
    bgm_volume: float = 0.22,
    duck_volume: float = 0.06,
    voiceover_path: Path | None = None,
    voiceover_volume: float = 1.0,
    has_video_audio: bool = True,
    enable_normalize: bool = False,
    enable_denoise: bool = False,
    smooth_ducking: bool = True,
) -> list[str]:
    """Build a Windows-safe FFmpeg command for BGM ducking, SFX overlay, 1000Hz auto-bleep, voiceover mix, denoise, and -14 LUFS normalization.

    All input file paths are passed as separate `-i <path>` CLI arguments and never embedded
    inside the `-filter_complex` string. Returns `[]` when no audio post-processing is needed.
    """
    valid_bleeps = _sanitize_ranges(bleep_ranges)
    valid_speech = _sanitize_ranges(speech_ranges)

    valid_sfx: list[tuple[str, float, float]] = []
    for event in sfx_events or []:
        raw_path = event.get("path")
        if raw_path is None:
            continue
        path_str = str(raw_path).strip()
        if not path_str:
            continue
        at_sec = max(0.0, float(event.get("at_sec", 0.0)))
        vol = max(0.0, float(event.get("volume", 0.75)))
        valid_sfx.append((path_str, at_sec, vol))

    bgm_str = str(bgm_path).strip() if bgm_path is not None else ""
    has_bgm = bool(bgm_str)
    vo_str = str(voiceover_path).strip() if voiceover_path is not None else ""
    has_vo = bool(vo_str)

    if (
        not has_bgm
        and not valid_sfx
        and not valid_bleeps
        and not has_vo
        and not enable_normalize
        and not enable_denoise
    ):
        return []

    cmd: list[str] = ["ffmpeg", "-y", "-i", str(video_path)]
    next_input_idx = 1

    bgm_idx: int | None = None
    if has_bgm:
        cmd.extend(["-stream_loop", "-1", "-i", bgm_str])
        bgm_idx = next_input_idx
        next_input_idx += 1

    vo_idx: int | None = None
    if has_vo:
        cmd.extend(["-i", vo_str])
        vo_idx = next_input_idx
        next_input_idx += 1

    sfx_inputs: list[tuple[int, float, float]] = []
    for path_str, at_sec, vol in valid_sfx:
        cmd.extend(["-i", path_str])
        sfx_inputs.append((next_input_idx, at_sec, vol))
        next_input_idx += 1

    filter_parts: list[str] = []
    mix_labels: list[str] = []

    # 1. Main audio + optional voice denoise + optional 1000Hz auto-bleep censoring
    if has_video_audio:
        main_chain: list[str] = []
        if enable_denoise:
            main_chain.append("afftdn=nf=-25")
        if valid_bleeps:
            bleep_expr = _between_expression(valid_bleeps)
            main_chain.append(f"volume=0:enable='{bleep_expr}'")
            filter_parts.append(f"[0:a]{','.join(main_chain)}[main_a]")
            filter_parts.append(
                f"sine=frequency=1000:sample_rate=44100,volume=0.35,"
                f"volume=0:enable='not({bleep_expr})'[bleep]"
            )
            mix_labels.extend(["[main_a]", "[bleep]"])
        else:
            chain_str = ",".join(main_chain) if main_chain else "anull"
            filter_parts.append(f"[0:a]{chain_str}[main_a]")
            mix_labels.append("[main_a]")
    else:
        # Silent AI clips (e.g. Kling/Veo/Runway) have no [0:a] stream; synthesize stereo silence.
        if has_vo:
            filter_parts.append(
                "anullsrc=channel_layout=stereo:sample_rate=44100,atrim=0:0.1[main_a]"
            )
        else:
            filter_parts.append(
                "anullsrc=channel_layout=stereo:sample_rate=44100[main_a]"
            )
        mix_labels.append("[main_a]")
        if valid_bleeps:
            bleep_expr = _between_expression(valid_bleeps)
            filter_parts.append(
                f"sine=frequency=1000:sample_rate=44100,volume=0.35,"
                f"volume=0:enable='not({bleep_expr})'[bleep]"
            )
            mix_labels.append("[bleep]")

    # 2. Optional BGM with speech-triggered ducking
    if bgm_idx is not None:
        base_vol = max(0.0, float(bgm_volume))
        duck_vol = max(0.0, float(duck_volume))
        if valid_speech and base_vol > 0.0:
            if smooth_ducking and has_video_audio:
                # Split main speech stream to drive smooth sidechain compression on BGM
                mix_labels = [
                    "[main_a_mix]" if label == "[main_a]" else label
                    for label in mix_labels
                ]
                filter_parts.append("[main_a]asplit=2[main_a_mix][main_a_sc]")
                filter_parts.append(f"[{bgm_idx}:a]volume={base_vol:.3f}[bgm_raw]")
                filter_parts.append(
                    "[bgm_raw][main_a_sc]"
                    "sidechaincompress=threshold=0.03:ratio=6:attack=35:release=250[bgm_a]"
                )
            else:
                speech_expr = _between_expression(valid_speech)
                duck_ratio = min(1.0, duck_vol / base_vol)
                filter_parts.append(
                    f"[{bgm_idx}:a]volume={base_vol:.3f},"
                    f"volume={duck_ratio:.4f}:enable='{speech_expr}'[bgm_a]"
                )
        else:
            filter_parts.append(f"[{bgm_idx}:a]volume={base_vol:.3f}[bgm_a]")
        mix_labels.append("[bgm_a]")

    # 3. Optional Affiliate voiceover track mixed over clip audio
    if vo_idx is not None:
        vo_vol = max(0.0, float(voiceover_volume))
        filter_parts.append(f"[{vo_idx}:a]volume={vo_vol:.3f}[vo_a]")
        mix_labels.append("[vo_a]")

    # 4. Optional SFX events positioned via adelay
    for i, (inp_idx, at_sec, vol) in enumerate(sfx_inputs):
        delay_ms = max(0, int(round(at_sec * 1000.0)))
        filter_parts.append(
            f"[{inp_idx}:a]volume={vol:.3f},adelay={delay_ms}:all=1[sfx_{i}]"
        )
        mix_labels.append(f"[sfx_{i}]")

    # 5. Mix all active streams; preserve full voiceover length when VO is present
    amix_duration = "longest" if has_vo else "first"
    mix_out_label = "[mix_a]" if enable_normalize else "[aout]"
    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}"
        f":duration={amix_duration}:dropout_transition=0:normalize=0{mix_out_label}"
    )
    if enable_normalize:
        filter_parts.append("[mix_a]loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "0:v",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
        ]
    )
    if not has_vo:
        cmd.append("-shortest")
    cmd.append(str(output_path))
    return cmd


TEMPLATE_TO_SFX: dict[str, str] = {
    # 1. Trading / Finansial (8)
    "CandlestickChart": "riser",
    "StatCounter": "cash_register",
    "PriceTargetCard": "cash_register",
    "PortfolioPieChart": "cash_register",
    "RiskRewardMeter": "riser",
    "TickerTape": "riser",
    "ProfitLossBadge": "cash_register",
    "MarketSentimentGauge": "riser",
    # 2. Edukasi / Sains / Bisnis (8)
    "PointCard": "pop",
    "StepChecklist": "pop",
    "TimelineMilestone": "whoosh",
    "FormulaCallout": "pop",
    "QuoteHighlight": "whoosh",
    "DefinitionCard": "pop",
    "FunnelBreakdown": "riser",
    "MythVsFactCard": "whoosh",
    # 3. Berita / Kontroversi (8)
    "HeadlineCallout": "whoosh",
    "BreakingNewsTicker": "riser",
    "FactCheckStamp": "pop",
    "SourceCitationBadge": "pop",
    "TimelineEventCard": "whoosh",
    "PollResultBar": "riser",
    "LocationDateline": "whoosh",
    "ControversyDebateSplit": "whoosh",
    # 4. Review / Affiliate (8)
    "ComparisonSplit": "whoosh",
    "StarRatingCard": "pop",
    "ProsConsList": "pop",
    "PriceDiscountTag": "cash_register",
    "SpecsHighlightCard": "pop",
    "AffiliateCtaBanner": "cash_register",
    "VerdictScoreBadge": "pop",
    "UnboxingFeatureTag": "pop",
}


def build_sfx_events_from_overlays(
    overlays: list[dict[str, Any]],
    starter_assets: list[dict[str, Any]],
    clip_start: float = 0.0,
    segments: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Map clip overlays/animation cues to starter SFX assets at output timeline timestamps."""
    sfx_by_stem: dict[str, str] = {}
    for asset in starter_assets:
        if asset.get("category") != "sfx":
            continue
        file_path = str(asset.get("file_path") or "").strip()
        if not file_path:
            continue
        sfx_by_stem[Path(file_path).stem.lower()] = file_path

    if not sfx_by_stem:
        return []

    template_to_sfx = TEMPLATE_TO_SFX
    fallback_sfx = (
        sfx_by_stem.get("whoosh")
        or sfx_by_stem.get("pop")
        or next(iter(sfx_by_stem.values()))
    )

    events: list[dict[str, Any]] = []
    for ov in overlays or []:
        template = str(ov.get("template") or "")
        preferred_stem = template_to_sfx.get(template, "whoosh")
        sfx_path = sfx_by_stem.get(preferred_stem, fallback_sfx)
        raw_start = float(
            ov.get("startSec")
            if "startSec" in ov
            else ov.get("at_sec", ov.get("start_sec", 0.0))
        )
        if segments is not None:
            mapped_sec = map_source_sec_to_output_sec(raw_start, segments)
            if mapped_sec is None:
                continue
            rel_sec = mapped_sec
        else:
            rel_sec = round(max(0.0, raw_start - float(clip_start)), 3)
        events.append({"path": sfx_path, "at_sec": rel_sec, "volume": 0.7})
    return events


def build_sfx_events_from_kinetic_beats(
    beats: list[dict[str, Any]],
    segments: list[dict[str, Any]],
    starter_sfx_map: dict[str, Path],
) -> list[dict[str, Any]]:
    """Schedule beat-entry SFX and sub-beat SFX mapped onto concatenated output segments."""
    if not beats or not segments or not starter_sfx_map:
        return []

    sfx_by_stem: dict[str, str] = {
        str(stem).strip().lower(): str(path)
        for stem, path in starter_sfx_map.items()
        if str(stem).strip() and str(path).strip()
    }
    if not sfx_by_stem:
        return []

    fallback_sfx = (
        sfx_by_stem.get("whoosh")
        or sfx_by_stem.get("pop")
        or next(iter(sfx_by_stem.values()))
    )

    events: list[dict[str, Any]] = []
    for beat in beats:
        if not isinstance(beat, dict):
            continue

        # 1. Beat-entry SFX
        raw_start = beat.get("startSec") if "startSec" in beat else beat.get("start_sec")
        if raw_start is not None:
            mapped_start = map_source_sec_to_output_sec(float(raw_start), segments)
            if mapped_start is not None:
                sfx_in = str(beat.get("sfxIn") or beat.get("sfx_in") or "whoosh").strip().lower()
                sfx_path = sfx_by_stem.get(sfx_in, fallback_sfx)
                vol = 0.78 if sfx_in == "impact" else 0.72
                events.append({"path": sfx_path, "at_sec": mapped_start, "volume": vol})

        # 2. Sub-beat SFX cues
        sub_beats = beat.get("subBeats") if "subBeats" in beat else beat.get("sub_beats")
        if isinstance(sub_beats, list):
            for sb in sub_beats:
                if not isinstance(sb, dict):
                    continue
                raw_at = sb.get("atSec") if "atSec" in sb else sb.get("at_sec")
                if raw_at is None:
                    continue
                mapped_at = map_source_sec_to_output_sec(float(raw_at), segments)
                if mapped_at is None:
                    continue
                sb_sfx = str(sb.get("sfx") or "pop").strip().lower()
                sb_path = sfx_by_stem.get(sb_sfx, fallback_sfx)
                sb_vol = 0.72 if sb_sfx == "impact" else 0.65
                events.append({"path": sb_path, "at_sec": mapped_at, "volume": sb_vol})

    events.sort(key=lambda item: float(item["at_sec"]))
    return events


def apply_audio_mix(
    video_path: Path,
    output_path: Path,
    speech_ranges: list[tuple[float, float]],
    sfx_events: list[dict[str, Any]],
    bleep_ranges: list[tuple[float, float]],
    bgm_path: Path | None = None,
    bgm_volume: float = 0.22,
    duck_volume: float = 0.06,
    voiceover_path: Path | None = None,
    voiceover_volume: float = 1.0,
    has_video_audio: bool | None = None,
    enable_normalize: bool = False,
    enable_denoise: bool = False,
    smooth_ducking: bool = True,
    runner: Callable[[list[str]], Any] | None = None,
) -> Path:
    """Execute the FFmpeg audio mix command when post-processing is needed."""
    resolved_has_audio = (
        has_video_audio
        if has_video_audio is not None
        else (probe_has_audio_stream(video_path) if video_path.is_file() else True)
    )
    cmd = build_audio_mix_command(
        video_path=video_path,
        output_path=output_path,
        speech_ranges=speech_ranges,
        sfx_events=sfx_events,
        bleep_ranges=bleep_ranges,
        bgm_path=bgm_path,
        bgm_volume=bgm_volume,
        duck_volume=duck_volume,
        voiceover_path=voiceover_path,
        voiceover_volume=voiceover_volume,
        has_video_audio=resolved_has_audio,
        enable_normalize=enable_normalize,
        enable_denoise=enable_denoise,
        smooth_ducking=smooth_ducking,
    )
    if not cmd:
        return video_path

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if runner is not None:
        result = runner(cmd)
        if isinstance(result, tuple) and len(result) == 3:
            rc, stderr = int(result[0]), str(result[2])
        elif hasattr(result, "returncode"):
            rc = int(result.returncode)
            stderr = str(getattr(result, "stderr", "") or "")
        else:
            rc, stderr = 0, ""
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
        raise RuntimeError(f"FFmpeg audio mix failed (exit {rc}): {stderr}")

    return output_path
