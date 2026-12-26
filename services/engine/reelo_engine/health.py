from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
from typing import Any

import httpx

REQUIRED_OLLAMA_MODELS: tuple[str, ...] = (
    "qwen2.5:7b",
    "qwen2.5vl:7b",
)


def _get_ollama_base_url() -> str:
    raw = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").strip()
    if not raw:
        raw = "http://127.0.0.1:11434"
    if not raw.startswith(("http://", "https://")):
        raw = f"http://{raw}"
    return raw.rstrip("/")


def _check_ffmpeg_and_nvenc() -> tuple[bool, bool]:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return False, False

    nvenc_available = False
    try:
        proc = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
        if proc.returncode == 0 and "h264_nvenc" in proc.stdout:
            nvenc_available = True
    except (subprocess.SubprocessError, OSError):
        nvenc_available = False

    return True, nvenc_available


def _check_ollama() -> tuple[bool, list[str]]:
    base_url = _get_ollama_base_url()
    try:
        resp = httpx.get(f"{base_url}/api/tags", timeout=2.0)
        if resp.status_code != 200:
            return False, []
        payload = resp.json()
        raw_models = payload.get("models", []) if isinstance(payload, dict) else []
        models = [
            item["name"]
            for item in raw_models
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        ]
        return True, models
    except (httpx.HTTPError, ValueError):
        return False, []


def _check_cuda() -> bool:
    try:
        if importlib.util.find_spec("torch") is not None:
            import torch  # type: ignore[import-not-found]

            return bool(torch.cuda.is_available())
    except Exception:
        pass

    try:
        if importlib.util.find_spec("ctranslate2") is not None:
            import ctranslate2  # type: ignore[import-not-found]

            return int(ctranslate2.get_cuda_device_count()) > 0
    except Exception:
        pass

    return False


def check_environment() -> dict[str, Any]:
    """Inspect local media, inference, and GPU dependencies without mutating state."""
    ffmpeg_ok, nvenc_ok = _check_ffmpeg_and_nvenc()
    ollama_running, ollama_models = _check_ollama()
    required_models_ready = {
        model: any(
            installed == model or installed.endswith(f"/{model}")
            for installed in ollama_models
        )
        for model in REQUIRED_OLLAMA_MODELS
    }
    yt_dlp_ok = (
        shutil.which("yt-dlp") is not None
        or importlib.util.find_spec("yt_dlp") is not None
    )
    faster_whisper_ok = importlib.util.find_spec("faster_whisper") is not None
    cuda_ok = _check_cuda()

    return {
        "ffmpeg": ffmpeg_ok,
        "nvenc": nvenc_ok,
        "ollama_running": ollama_running,
        "ollama_models": ollama_models,
        "required_models_ready": required_models_ready,
        "yt_dlp": yt_dlp_ok,
        "faster_whisper": faster_whisper_ok,
        "cuda_available": cuda_ok,
    }


def pull_ollama_model(model_name: str) -> dict[str, Any]:
    """Pull an allowlisted Ollama model via the local Ollama HTTP API."""
    if model_name not in REQUIRED_OLLAMA_MODELS:
        allowed = ", ".join(REQUIRED_OLLAMA_MODELS)
        raise ValueError(f"Model '{model_name}' is not allowed. Allowed: {allowed}")

    base_url = _get_ollama_base_url()
    try:
        resp = httpx.post(
            f"{base_url}/api/pull",
            json={"name": model_name, "stream": False},
            timeout=600.0,
        )
        resp.raise_for_status()
        data = resp.json() if resp.content else {}
        status = data.get("status", "success") if isinstance(data, dict) else "success"
        return {
            "model": model_name,
            "status": status,
            "ok": True,
        }
    except (httpx.HTTPError, ValueError) as exc:
        raise RuntimeError(f"Failed to pull Ollama model '{model_name}': {exc}") from exc
