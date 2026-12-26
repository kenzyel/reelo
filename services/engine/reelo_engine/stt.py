from __future__ import annotations

import gc
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

import httpx
import numpy as np
from pydantic import BaseModel, Field

_REGISTERED_DLL_DIRS: list[Any] = []

SUPPORTED_STT_MODES: frozenset[str] = frozenset({"local", "groq", "deepgram"})


class WordTimestamp(BaseModel):
    word: str
    start: float
    end: float
    speaker: str | None = None


class TranscriptResult(BaseModel):
    language: str
    duration: float
    words: list[WordTimestamp] = Field(default_factory=list)
    full_text: str


def normalize_word_timestamps(
    raw_words: list[dict[str, Any]],
    language: str,
    duration: float,
) -> TranscriptResult:
    """Clean empty tokens and enforce monotonically non-decreasing word timestamps."""
    normalized: list[WordTimestamp] = []
    prev_start = 0.0
    prev_end = 0.0

    for item in raw_words:
        token = str(item.get("word") or "").strip()
        if not token:
            continue

        try:
            start = float(item.get("start", prev_end))
        except (TypeError, ValueError):
            start = prev_end

        try:
            end = float(item.get("end", start))
        except (TypeError, ValueError):
            end = start

        start = max(0.0, start, prev_start)
        end = max(start, end, prev_end)

        start = round(start, 3)
        end = round(end, 3)
        if end < start:
            end = start

        speaker_raw = item.get("speaker")
        speaker = str(speaker_raw) if speaker_raw is not None else None

        normalized.append(
            WordTimestamp(
                word=token,
                start=start,
                end=end,
                speaker=speaker,
            )
        )
        prev_start = start
        prev_end = end

    full_text = " ".join(w.word for w in normalized)
    final_duration = max(float(duration or 0.0), normalized[-1].end if normalized else 0.0)
    return TranscriptResult(
        language=language or "id",
        duration=round(final_duration, 3),
        words=normalized,
        full_text=full_text,
    )


def _cuda_available() -> bool:
    try:
        import ctranslate2  # type: ignore[import-untyped]

        if ctranslate2.get_cuda_device_count() > 0:
            return True
    except Exception:
        pass

    try:
        import torch  # type: ignore[import-not-found]

        return bool(torch.cuda.is_available())
    except Exception:
        return False


def _release_vram() -> None:
    gc.collect()
    try:
        import torch  # type: ignore[import-not-found]

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def decode_audio_ffmpeg(media_path: Path, sample_rate: int = 16000) -> np.ndarray:
    """Decode any media file into a 1-D 16kHz mono float32 numpy array via FFmpeg.

    Passing a numpy array directly to faster-whisper bypasses PyAV's
    `av.open(..., metadata_errors="ignore")` call, which fails on PyAV >= 19.
    """
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-threads",
        "0",
        "-i",
        str(media_path),
        "-f",
        "f32le",
        "-ac",
        "1",
        "-acodec",
        "pcm_f32le",
        "-ar",
        str(sample_rate),
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=False)
    if proc.returncode != 0:
        err_text = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"FFmpeg audio decode failed (exit {proc.returncode}): {err_text[-400:]}")
    if not proc.stdout:
        raise RuntimeError(f"FFmpeg decoded empty audio stream for {media_path.name}")
    return np.frombuffer(proc.stdout, dtype=np.float32).copy()


def _register_nvidia_dll_dirs() -> None:
    """Register pip-installed nvidia-cublas/cudnn bin directories on Windows DLL search path."""
    if os.name != "nt":
        return
    candidate_roots = [Path(p) / "nvidia" for p in sys.path if p]
    current_path = os.environ.get("PATH", "")
    added_to_path: list[str] = []
    for nvidia_root in candidate_roots:
        if not nvidia_root.is_dir():
            continue
        for bin_dir in nvidia_root.glob("*/bin"):
            if not bin_dir.is_dir():
                continue
            bin_str = str(bin_dir)
            if hasattr(os, "add_dll_directory"):
                try:
                    _REGISTERED_DLL_DIRS.append(os.add_dll_directory(bin_str))
                except OSError:
                    pass
            if bin_str.lower() not in current_path.lower():
                added_to_path.append(bin_str)
    if added_to_path:
        os.environ["PATH"] = os.pathsep.join(added_to_path + ([current_path] if current_path else []))


def assign_local_speakers(
    words: list[dict[str, Any]],
    audio_array: np.ndarray,
    sample_rate: int = 16000,
) -> list[dict[str, Any]]:
    """Assign lightweight offline speaker labels (SPEAKER_0 / SPEAKER_1) using pure numpy."""
    if not words:
        return []

    audio = np.asarray(audio_array, dtype=np.float32).reshape(-1)
    if audio.size == 0 or sample_rate <= 0:
        return [{**w, "speaker": "SPEAKER_0"} for w in words]

    # Group words into utterance segments split on pauses > 0.6s
    segments: list[list[int]] = []
    current_seg: list[int] = []
    prev_end: float | None = None

    for idx, w in enumerate(words):
        try:
            w_start = float(w.get("start", prev_end or 0.0))
        except (TypeError, ValueError):
            w_start = prev_end or 0.0
        try:
            w_end = float(w.get("end", w_start))
        except (TypeError, ValueError):
            w_end = w_start

        if prev_end is not None and (w_start - prev_end) > 0.6 and current_seg:
            segments.append(current_seg)
            current_seg = []
        current_seg.append(idx)
        prev_end = max(w_end, w_start)

    if current_seg:
        segments.append(current_seg)

    if len(segments) < 2:
        return [{**w, "speaker": "SPEAKER_0"} for w in words]

    # Extract per-segment acoustic features: [RMS energy, zero-crossing rate, spectral centroid]
    features = np.zeros((len(segments), 3), dtype=np.float64)
    n_samples = audio.size

    for s_idx, word_indices in enumerate(segments):
        try:
            seg_start = float(words[word_indices[0]].get("start", 0.0))
            seg_end = float(words[word_indices[-1]].get("end", seg_start))
        except (TypeError, ValueError):
            seg_start, seg_end = 0.0, 0.0

        start_i = max(0, min(n_samples - 1, int(round(seg_start * sample_rate))))
        end_i = max(start_i + 1, min(n_samples, int(round(seg_end * sample_rate))))
        chunk = audio[start_i:end_i]
        if chunk.size < 4:
            continue

        rms = float(np.sqrt(np.mean(chunk * chunk)))
        zcr = float(np.mean(np.abs(np.diff(np.signbit(chunk).astype(np.int8)))))
        spectrum = np.abs(np.fft.rfft(chunk))
        spec_sum = float(np.sum(spectrum))
        if spec_sum > 1e-8:
            freqs = np.fft.rfftfreq(chunk.size, d=1.0 / float(sample_rate))
            centroid = float(np.sum(freqs * spectrum) / spec_sum)
        else:
            centroid = 0.0

        features[s_idx] = (rms, zcr, centroid)

    # Check if acoustic variance is large enough to indicate 2 distinct speakers
    col_means = np.mean(features, axis=0)
    col_ranges = np.max(features, axis=0) - np.min(features, axis=0)
    rel_spread = col_ranges / (np.abs(col_means) + 1e-8)

    if float(np.max(rel_spread)) < 0.25:
        return [{**w, "speaker": "SPEAKER_0"} for w in words]

    col_stds = np.std(features, axis=0)
    norm_features = np.zeros_like(features)
    for col in range(3):
        if col_stds[col] > 1e-8 and rel_spread[col] >= 0.15:
            norm_features[:, col] = (features[:, col] - col_means[col]) / col_stds[col]

    # Deterministic 2-means initialized with the two farthest segments
    diff_mat = norm_features[:, None, :] - norm_features[None, :, :]
    dist_mat = np.linalg.norm(diff_mat, axis=2)
    flat_idx = int(np.argmax(dist_mat))
    i0, i1 = divmod(flat_idx, len(segments))
    if dist_mat[i0, i1] < 1e-6:
        return [{**w, "speaker": "SPEAKER_0"} for w in words]

    c0 = norm_features[i0].copy()
    c1 = norm_features[i1].copy()
    labels = np.zeros(len(segments), dtype=np.int32)

    for _ in range(15):
        d0 = np.linalg.norm(norm_features - c0, axis=1)
        d1 = np.linalg.norm(norm_features - c1, axis=1)
        new_labels = (d1 < d0).astype(np.int32)
        if np.array_equal(new_labels, labels):
            break
        labels = new_labels
        mask0 = labels == 0
        mask1 = labels == 1
        if np.any(mask0):
            c0 = np.mean(norm_features[mask0], axis=0)
        if np.any(mask1):
            c1 = np.mean(norm_features[mask1], axis=0)

    if not (np.any(labels == 0) and np.any(labels == 1)):
        return [{**w, "speaker": "SPEAKER_0"} for w in words]

    between_dist = float(np.linalg.norm(c0 - c1))
    within_dists = [
        float(np.linalg.norm(norm_features[i] - (c0 if labels[i] == 0 else c1)))
        for i in range(len(segments))
    ]
    mean_within = float(np.mean(within_dists))

    if between_dist <= 1.2 * (mean_within + 0.15):
        return [{**w, "speaker": "SPEAKER_0"} for w in words]

    # Deterministic naming: first segment's cluster is always SPEAKER_0
    first_cluster = int(labels[0])
    result = [dict(w) for w in words]
    for s_idx, word_indices in enumerate(segments):
        speaker_label = "SPEAKER_0" if int(labels[s_idx]) == first_cluster else "SPEAKER_1"
        for w_idx in word_indices:
            result[w_idx]["speaker"] = speaker_label
    return result


def _run_whisper_model(
    audio_array: np.ndarray,
    model_size: str,
    device: str,
    compute_type: str,
    on_progress: Callable[[float], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> TranscriptResult:
    from faster_whisper import WhisperModel  # type: ignore[import-untyped]

    model: Any = None
    try:
        if on_progress is not None:
            on_progress(0.05)
        model = WhisperModel(model_size, device=device, compute_type=compute_type)
        segments, info = model.transcribe(
            audio_array,
            word_timestamps=True,
            vad_filter=True,
        )

        total_duration = float(getattr(info, "duration", 0.0) or 0.0)
        if total_duration <= 0.0 and audio_array.size > 0:
            total_duration = float(audio_array.size) / 16000.0

        raw_words: list[dict[str, Any]] = []
        last_reported = 0.05
        for segment in segments:
            if should_cancel is not None and should_cancel():
                raise RuntimeError("Transkripsi dibatalkan oleh pengguna.")
            seg_words = getattr(segment, "words", None)
            if seg_words:
                for w in seg_words:
                    raw_words.append(
                        {
                            "word": getattr(w, "word", ""),
                            "start": getattr(w, "start", segment.start),
                            "end": getattr(w, "end", segment.end),
                        }
                    )
            else:
                text = getattr(segment, "text", "").strip()
                if text:
                    raw_words.append(
                        {
                            "word": text,
                            "start": getattr(segment, "start", 0.0),
                            "end": getattr(segment, "end", 0.0),
                        }
                    )
            if on_progress is not None and total_duration > 0.0:
                seg_end = float(getattr(segment, "end", 0.0) or 0.0)
                pct = min(0.95, 0.05 + 0.90 * (seg_end / total_duration))
                if pct - last_reported >= 0.02:
                    last_reported = pct
                    on_progress(round(pct, 3))

        language = str(getattr(info, "language", "id") or "id")
        duration = float(getattr(info, "duration", 0.0) or total_duration)
        if on_progress is not None:
            on_progress(0.97)
        raw_words = assign_local_speakers(raw_words, audio_array, sample_rate=16000)
        return normalize_word_timestamps(raw_words, language=language, duration=duration)
    finally:
        if model is not None:
            del model
        _release_vram()


def _transcribe_local(
    media_path: Path,
    model_size: str,
    on_progress: Callable[[float], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> TranscriptResult:
    _register_nvidia_dll_dirs()
    if on_progress is not None:
        on_progress(0.02)
    audio_array = decode_audio_ffmpeg(media_path, sample_rate=16000)

    extra_kwargs: dict[str, Any] = {}
    if on_progress is not None:
        extra_kwargs["on_progress"] = on_progress
    if should_cancel is not None:
        extra_kwargs["should_cancel"] = should_cancel

    if _cuda_available():
        try:
            return _run_whisper_model(
                audio_array,
                model_size=model_size,
                device="cuda",
                compute_type="int8_float16",
                **extra_kwargs,
            )
        except Exception:
            if should_cancel is not None and should_cancel():
                raise
            # Fallback cleanly to CPU int8 if CUDA DLLs (e.g. cublas/cudnn) fail at runtime.
            pass

    return _run_whisper_model(
        audio_array,
        model_size=model_size,
        device="cpu",
        compute_type="int8",
        **extra_kwargs,
    )


def _transcribe_groq(media_path: Path, api_key: str) -> TranscriptResult:
    url = "https://api.groq.com/openai/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {api_key.strip()}"}
    with media_path.open("rb") as fh:
        response = httpx.post(
            url,
            headers=headers,
            files={"file": (media_path.name, fh, "application/octet-stream")},
            data={
                "model": "whisper-large-v3-turbo",
                "response_format": "verbose_json",
                "timestamp_granularities[]": "word",
            },
            timeout=300.0,
        )
    response.raise_for_status()
    payload = response.json()
    raw_words = payload.get("words") or []
    language = str(payload.get("language") or "id")
    duration = float(payload.get("duration") or 0.0)
    return normalize_word_timestamps(raw_words, language=language, duration=duration)


def _transcribe_deepgram(media_path: Path, api_key: str) -> TranscriptResult:
    url = "https://api.deepgram.com/v1/listen"
    headers = {
        "Authorization": f"Token {api_key.strip()}",
        "Content-Type": "application/octet-stream",
    }
    params = {
        "model": "nova-2",
        "smart_format": "true",
        "punctuate": "true",
        "diarize": "true",
        "detect_language": "true",
    }
    audio_bytes = media_path.read_bytes()
    response = httpx.post(
        url,
        headers=headers,
        params=params,
        content=audio_bytes,
        timeout=300.0,
    )
    response.raise_for_status()
    payload = response.json()

    channels = payload.get("results", {}).get("channels", [])
    first_channel = channels[0] if channels else {}
    alternatives = first_channel.get("alternatives", [])
    first_alt = alternatives[0] if alternatives else {}

    raw_words: list[dict[str, Any]] = []
    for item in first_alt.get("words") or []:
        speaker = item.get("speaker")
        raw_words.append(
            {
                "word": item.get("punctuated_word") or item.get("word") or "",
                "start": item.get("start", 0.0),
                "end": item.get("end", 0.0),
                "speaker": f"SPEAKER_{speaker}" if speaker is not None else None,
            }
        )

    language = str(first_channel.get("detected_language") or "id")
    duration = float(payload.get("metadata", {}).get("duration") or 0.0)
    return normalize_word_timestamps(raw_words, language=language, duration=duration)


def transcribe_audio(
    media_path: Path,
    mode: str,
    api_key: str | None = None,
    model_size: str = "medium",
    on_progress: Callable[[float], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> TranscriptResult:
    """Transcribe media into word-level timestamps via local Faster-Whisper or BYOK APIs."""
    normalized_mode = (mode or "").strip().lower()
    if normalized_mode not in SUPPORTED_STT_MODES:
        raise ValueError(
            f"Unsupported STT mode: '{mode}'. Allowed: {', '.join(sorted(SUPPORTED_STT_MODES))}"
        )

    if normalized_mode in ("groq", "deepgram") and not (api_key and api_key.strip()):
        raise ValueError(f"API key is required for '{normalized_mode}' STT mode.")

    target = Path(media_path)
    if not target.exists():
        raise FileNotFoundError(f"Media file not found: {target}")

    if normalized_mode == "local":
        return _transcribe_local(
            target,
            model_size=model_size,
            on_progress=on_progress,
            should_cancel=should_cancel,
        )
    if normalized_mode == "groq":
        return _transcribe_groq(target, api_key=api_key or "")
    return _transcribe_deepgram(target, api_key=api_key or "")
