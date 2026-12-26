from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Coroutine, TypeVar

import edge_tts
import httpx

SUPPORTED_TTS_MODES: frozenset[str] = frozenset({"local", "elevenlabs"})
DEFAULT_TTS_VOICE = "id-ID-GadisNeural"
SUPPORTED_LOCAL_VOICES: tuple[str, ...] = ("id-ID-GadisNeural", "id-ID-ArdiNeural")
DEFAULT_ELEVENLABS_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"

_T = TypeVar("_T")


def _run_async(coro: Coroutine[object, object, _T]) -> _T:
    """Execute an async coroutine safely whether or not an event loop is running."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, coro).result()


def synthesize_voiceover(
    text: str,
    output_path: Path,
    mode: str = "local",
    voice: str = DEFAULT_TTS_VOICE,
    api_key: str | None = None,
) -> Path:
    """Synthesize Indonesian (or multilingual) voiceover MP3 via local Edge-TTS or ElevenLabs BYOK."""
    cleaned_text = (text or "").strip()
    if not cleaned_text:
        raise ValueError("Voiceover text cannot be empty.")

    normalized_mode = (mode or "local").strip().lower()
    if normalized_mode not in SUPPORTED_TTS_MODES:
        allowed = ", ".join(sorted(SUPPORTED_TTS_MODES))
        raise ValueError(
            f"Unsupported TTS mode '{mode}'. Allowed: {allowed}"
        )

    resolved_voice = (voice or DEFAULT_TTS_VOICE).strip() or DEFAULT_TTS_VOICE
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    if normalized_mode == "local":
        try:
            communicator = edge_tts.Communicate(cleaned_text, resolved_voice)
            _run_async(communicator.save(str(target)))
        except Exception as exc:
            raise RuntimeError(
                f"Edge-TTS synthesis failed ({type(exc).__name__})"
            ) from None
        return target

    cleaned_key = (api_key or "").strip()
    if not cleaned_key:
        raise ValueError("ElevenLabs API key is required when TTS mode is 'elevenlabs'.")

    voice_id = (
        DEFAULT_ELEVENLABS_VOICE_ID
        if resolved_voice.lower().startswith("id-id-")
        else resolved_voice
    )
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": cleaned_key,
        "Accept": "audio/mpeg",
        "Content-Type": "application/json",
    }
    payload = {
        "text": cleaned_text,
        "model_id": "eleven_multilingual_v2",
    }

    try:
        response = httpx.post(url, headers=headers, json=payload, timeout=30.0)
    except httpx.HTTPError as exc:
        raise RuntimeError(f"ElevenLabs TTS request failed: {exc.__class__.__name__}") from exc

    if response.status_code >= 400:
        raise RuntimeError(
            f"ElevenLabs TTS failed with HTTP {response.status_code}."
        )

    target.write_bytes(response.content)
    return target
