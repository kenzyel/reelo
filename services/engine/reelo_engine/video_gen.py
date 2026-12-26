from __future__ import annotations

import base64
import mimetypes
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Literal

import httpx

SUPPORTED_VIDEO_PROVIDERS: frozenset[str] = frozenset({"fal", "veo", "local_kenburns"})

_FAL_T2V_ENDPOINT = "https://queue.fal.run/fal-ai/kling-video/v1.6/standard/text-to-video"
_FAL_I2V_ENDPOINT = "https://queue.fal.run/fal-ai/kling-video/v1.6/standard/image-to-video"
_VEO_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
_VEO_MODEL = "models/veo-2.0-generate-001"


def _sanitize_text(text: str, api_key: str) -> str:
    cleaned_key = (api_key or "").strip()
    if not cleaned_key:
        return text
    return text.replace(cleaned_key, "[REDACTED]")


def _raise_sanitized_http_error(
    response: httpx.Response,
    provider_label: str,
    api_key: str,
) -> None:
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code if exc.response is not None else "unknown"
        raise RuntimeError(
            _sanitize_text(
                f"{provider_label} video generation failed with HTTP {status_code}.",
                api_key,
            )
        ) from None


def _encode_reference_image(reference_image_path: Path) -> tuple[str, str]:
    mime_type = mimetypes.guess_type(str(reference_image_path))[0] or "image/jpeg"
    b64 = base64.b64encode(reference_image_path.read_bytes()).decode("ascii")
    return mime_type, b64


def _download_mp4(
    url: str,
    output_path: Path,
    provider_label: str,
    api_key: str,
    headers: dict[str, str] | None = None,
) -> Path:
    try:
        resp = httpx.get(
            url,
            headers=headers,
            follow_redirects=True,
            timeout=120.0,
        )
        _raise_sanitized_http_error(resp, provider_label, api_key)
    except httpx.HTTPError as exc:
        raise RuntimeError(
            _sanitize_text(
                f"{provider_label} video download failed: {type(exc).__name__}.",
                api_key,
            )
        ) from None

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(resp.content)
    return output_path


def _generate_via_fal(
    *,
    prompt_en: str,
    negative_prompt: str,
    output_path: Path,
    api_key: str,
    reference_image_path: Path | None,
    duration_sec: int,
    poll_interval: float,
    max_polls: int,
) -> dict[str, Any]:
    headers = {
        "Authorization": f"Key {api_key}",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {
        "prompt": prompt_en,
        "negative_prompt": negative_prompt,
        "duration": str(int(duration_sec)),
        "aspect_ratio": "9:16",
    }

    endpoint = _FAL_T2V_ENDPOINT
    if reference_image_path is not None and reference_image_path.is_file():
        mime_type, b64 = _encode_reference_image(reference_image_path)
        body["image_url"] = f"data:{mime_type};base64,{b64}"
        endpoint = _FAL_I2V_ENDPOINT

    try:
        submit_resp = httpx.post(endpoint, headers=headers, json=body, timeout=60.0)
        _raise_sanitized_http_error(submit_resp, "Fal.ai", api_key)
        submit_data = submit_resp.json()
    except httpx.HTTPError as exc:
        raise RuntimeError(
            _sanitize_text(
                f"Fal.ai video generation submit failed: {type(exc).__name__}.",
                api_key,
            )
        ) from None

    video_url = ""
    if isinstance(submit_data.get("video"), dict) and submit_data["video"].get("url"):
        video_url = str(submit_data["video"]["url"])
    else:
        request_id = str(submit_data.get("request_id") or "")
        status_url = str(
            submit_data.get("status_url")
            or (f"{endpoint}/requests/{request_id}/status" if request_id else "")
        )
        response_url = str(
            submit_data.get("response_url")
            or (f"{endpoint}/requests/{request_id}" if request_id else "")
        )
        if not status_url or not response_url:
            raise RuntimeError("Fal.ai response missing request_id / status_url.")

        completed = False
        for _ in range(max(1, max_polls)):
            try:
                status_resp = httpx.get(status_url, headers=headers, timeout=30.0)
                _raise_sanitized_http_error(status_resp, "Fal.ai", api_key)
                status_data = status_resp.json()
            except httpx.HTTPError as exc:
                raise RuntimeError(
                    _sanitize_text(
                        f"Fal.ai status poll failed: {type(exc).__name__}.",
                        api_key,
                    )
                ) from None

            status = str(status_data.get("status") or "").upper()
            if status == "COMPLETED":
                completed = True
                break
            if status in ("FAILED", "CANCELLED", "ERROR"):
                raise RuntimeError(f"Fal.ai video generation ended with status: {status}.")
            if poll_interval > 0:
                time.sleep(poll_interval)

        if not completed:
            raise RuntimeError("Fal.ai video generation timed out while polling.")

        try:
            result_resp = httpx.get(response_url, headers=headers, timeout=60.0)
            _raise_sanitized_http_error(result_resp, "Fal.ai", api_key)
            result_data = result_resp.json()
        except httpx.HTTPError as exc:
            raise RuntimeError(
                _sanitize_text(
                    f"Fal.ai result fetch failed: {type(exc).__name__}.",
                    api_key,
                )
            ) from None

        video_obj = result_data.get("video") or {}
        if isinstance(video_obj, dict) and video_obj.get("url"):
            video_url = str(video_obj["url"])

    if not video_url:
        raise RuntimeError("Fal.ai completed without returning a video URL.")

    _download_mp4(video_url, output_path, "Fal.ai", api_key)
    return {
        "video_path": str(output_path),
        "provider": "fal",
        "duration_sec": int(duration_sec),
    }


def _extract_veo_video_uri(op_data: dict[str, Any]) -> str:
    resp = op_data.get("response") or {}
    if not isinstance(resp, dict):
        return ""
    gen_resp = resp.get("generateVideoResponse") or {}
    if isinstance(gen_resp, dict):
        samples = gen_resp.get("generatedSamples") or []
        if samples and isinstance(samples[0], dict):
            video = samples[0].get("video") or {}
            if isinstance(video, dict) and video.get("uri"):
                return str(video["uri"])
    for key in ("generatedVideos", "videos"):
        items = resp.get(key) or []
        if items and isinstance(items[0], dict):
            video = items[0].get("video") if isinstance(items[0].get("video"), dict) else items[0]
            if isinstance(video, dict) and video.get("uri"):
                return str(video["uri"])
    return ""


def _generate_via_veo(
    *,
    prompt_en: str,
    negative_prompt: str,
    output_path: Path,
    api_key: str,
    reference_image_path: Path | None,
    duration_sec: int,
    poll_interval: float,
    max_polls: int,
) -> dict[str, Any]:
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    }
    instance: dict[str, Any] = {"prompt": prompt_en}
    if reference_image_path is not None and reference_image_path.is_file():
        mime_type, b64 = _encode_reference_image(reference_image_path)
        instance["image"] = {
            "bytesBase64Encoded": b64,
            "mimeType": mime_type,
        }

    parameters: dict[str, Any] = {
        "aspectRatio": "9:16",
        "durationSeconds": int(duration_sec),
    }
    if negative_prompt.strip():
        parameters["negativePrompt"] = negative_prompt.strip()

    endpoint = f"{_VEO_BASE_URL}/{_VEO_MODEL}:predictLongRunning"
    try:
        submit_resp = httpx.post(
            endpoint,
            headers=headers,
            json={"instances": [instance], "parameters": parameters},
            timeout=60.0,
        )
        _raise_sanitized_http_error(submit_resp, "Veo", api_key)
        op_data = submit_resp.json()
    except httpx.HTTPError as exc:
        raise RuntimeError(
            _sanitize_text(
                f"Veo video generation submit failed: {type(exc).__name__}.",
                api_key,
            )
        ) from None

    if not op_data.get("done"):
        op_name = str(op_data.get("name") or "").lstrip("/")
        if not op_name:
            raise RuntimeError("Veo response missing operation name.")
        poll_url = f"{_VEO_BASE_URL}/{op_name}"

        done = False
        for _ in range(max(1, max_polls)):
            try:
                poll_resp = httpx.get(poll_url, headers={"x-goog-api-key": api_key}, timeout=30.0)
                _raise_sanitized_http_error(poll_resp, "Veo", api_key)
                op_data = poll_resp.json()
            except httpx.HTTPError as exc:
                raise RuntimeError(
                    _sanitize_text(
                        f"Veo status poll failed: {type(exc).__name__}.",
                        api_key,
                    )
                ) from None

            if op_data.get("done"):
                done = True
                break
            if poll_interval > 0:
                time.sleep(poll_interval)

        if not done:
            raise RuntimeError("Veo video generation timed out while polling.")

    if op_data.get("error"):
        err_msg = str((op_data["error"] or {}).get("message") or "Operation failed")
        raise RuntimeError(_sanitize_text(f"Veo video generation failed: {err_msg}", api_key))

    video_uri = _extract_veo_video_uri(op_data)
    if not video_uri:
        raise RuntimeError("Veo operation completed without returning a video URI.")

    _download_mp4(
        video_uri,
        output_path,
        "Veo",
        api_key,
        headers={"x-goog-api-key": api_key},
    )
    return {
        "video_path": str(output_path),
        "provider": "veo",
        "duration_sec": int(duration_sec),
    }


def _generate_via_local_kenburns(
    *,
    reference_image_path: Path | None,
    output_path: Path,
    duration_sec: int,
    scene_number: int = 1,
) -> dict[str, Any]:
    """Render a vertical 1080x1920 30fps Ken Burns motion video locally from a product photo."""
    if reference_image_path is None or not reference_image_path.is_file():
        raise ValueError(
            "Foto referensi produk tidak ditemukan. Unggah minimal 1 foto produk di Langkah 1."
        )

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("FFmpeg tidak ditemukan di PATH.")

    safe_duration = max(3, min(15, int(duration_sec or 5)))
    fps = 30
    total_frames = safe_duration * fps
    variant = int(scene_number or 1) % 4

    # Varied smooth Ken Burns motion per scene so consecutive clips feel dynamic
    if variant == 1:
        # Smooth slow zoom-in
        z_expr = f"1+0.12*on/{total_frames}"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif variant == 2:
        # Smooth slow zoom-out
        z_expr = f"1.12-0.12*on/{total_frames}"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif variant == 3:
        # Gentle pan left -> right
        z_expr = "1.10"
        x_expr = f"(iw-iw/zoom)*on/{total_frames}"
        y_expr = "ih/2-(ih/zoom/2)"
    else:
        # Gentle pan right -> left
        z_expr = "1.10"
        x_expr = f"(iw-iw/zoom)*(1-on/{total_frames})"
        y_expr = "ih/2-(ih/zoom/2)"

    # 2-layer 9:16 studio composition:
    # - Layer 1: full-bleed blurred dark backdrop (no black bars)
    # - Layer 2: sharp foreground product photo with Ken Burns motion (preserves full packaging & logos)
    filter_complex = (
        "[0:v]split=2[bg_src][fg_src];"
        "[bg_src]scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,gblur=sigma=28,eq=brightness=-0.16:saturation=1.15[bg];"
        "[fg_src]scale=1080:1500:force_original_aspect_ratio=decrease,"
        "pad=1080:1500:(ow-iw)/2:(oh-ih)/2:color=black@0,"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={total_frames}:s=1080x1500:fps={fps}[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2:format=auto,format=yuv420p[vout]"
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    base_cmd = [
        ffmpeg_bin,
        "-y",
        "-loop",
        "1",
        "-t",
        str(safe_duration),
        "-i",
        str(reference_image_path),
        "-f",
        "lavfi",
        "-t",
        str(safe_duration),
        "-i",
        "anullsrc=channel_layout=stereo:sample_rate=44100",
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
        "-map",
        "1:a",
        "-t",
        str(safe_duration),
        "-r",
        str(fps),
    ]

    # Try NVENC first for speed on RTX GPU, fallback cleanly to libx264
    attempts = [
        base_cmd + ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "22", "-c:a", "aac", "-movflags", "+faststart", str(output_path)],
        base_cmd + ["-c:v", "libx264", "-preset", "fast", "-crf", "20", "-c:a", "aac", "-movflags", "+faststart", str(output_path)],
    ]

    last_err = ""
    for cmd in attempts:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
        if proc.returncode == 0 and output_path.is_file() and output_path.stat().st_size > 0:
            return {
                "video_path": str(output_path),
                "provider": "local_kenburns",
                "duration_sec": safe_duration,
            }
        last_err = (proc.stderr or proc.stdout or "").strip()[-400:]

    raise RuntimeError(f"Render video lokal Ken Burns gagal: {last_err}")


def generate_scene_video(
    prompt_en: str,
    negative_prompt: str,
    output_path: Path,
    provider: Literal["fal", "veo", "local_kenburns"],
    api_key: str = "",
    reference_image_path: Path | None = None,
    duration_sec: int = 5,
    poll_interval: float = 2.0,
    max_polls: int = 120,
    scene_number: int = 1,
) -> dict[str, Any]:
    """Generate a vertical scene video via local Ken Burns (free) or Fal.ai / Gemini Veo APIs."""
    normalized_provider = str(provider or "").strip().lower()
    if normalized_provider not in SUPPORTED_VIDEO_PROVIDERS:
        allowed = ", ".join(sorted(SUPPORTED_VIDEO_PROVIDERS))
        raise ValueError(
            f"Unsupported video provider '{provider}'. Allowed: {allowed}"
        )

    target_output = Path(output_path)
    resolved_ref = Path(reference_image_path) if reference_image_path is not None else None

    if normalized_provider == "local_kenburns":
        return _generate_via_local_kenburns(
            reference_image_path=resolved_ref,
            output_path=target_output,
            duration_sec=duration_sec,
            scene_number=scene_number,
        )

    cleaned_key = (api_key or "").strip()
    if not cleaned_key:
        raise ValueError(f"API key is required for '{normalized_provider}' video generation.")

    cleaned_prompt = (prompt_en or "").strip()
    if not cleaned_prompt:
        raise ValueError("prompt_en must not be empty.")

    if normalized_provider == "fal":
        return _generate_via_fal(
            prompt_en=cleaned_prompt,
            negative_prompt=(negative_prompt or "").strip(),
            output_path=target_output,
            api_key=cleaned_key,
            reference_image_path=resolved_ref,
            duration_sec=duration_sec,
            poll_interval=poll_interval,
            max_polls=max_polls,
        )

    return _generate_via_veo(
        prompt_en=cleaned_prompt,
        negative_prompt=(negative_prompt or "").strip(),
        output_path=target_output,
        api_key=cleaned_key,
        reference_image_path=resolved_ref,
        duration_sec=duration_sec,
        poll_interval=poll_interval,
        max_polls=max_polls,
    )
