from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

SUPPORTED_MEDIA_EXTENSIONS: frozenset[str] = frozenset(
    {".mp4", ".mov", ".mkv", ".webm", ".mp3", ".wav", ".m4a"}
)

LIVE_STREAM_ERROR_MESSAGE = (
    "Active live broadcasts are not supported; please wait until the VOD replay is available."
)


def validate_media_extension(path: Path) -> None:
    """Validate that the file path has a supported audio or video extension."""
    suffix = Path(path).suffix.lower()
    if suffix not in SUPPORTED_MEDIA_EXTENSIONS:
        display = suffix if suffix else "<none>"
        raise ValueError(f"Unsupported media format: {display}")


def _parse_fps(rate_str: str | None) -> float:
    if not rate_str or rate_str in ("0/0", "N/A"):
        return 0.0
    if "/" in rate_str:
        num_s, den_s = rate_str.split("/", 1)
        try:
            num = float(num_s)
            den = float(den_s)
            return round(num / den, 3) if den > 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return round(float(rate_str), 3)
    except ValueError:
        return 0.0


def probe_media_metadata(path: Path) -> dict[str, Any]:
    """Use ffprobe to extract duration, width, height, and fps from a media file."""
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"Media file not found: {target}")

    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(target),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise RuntimeError(f"ffprobe failed for {target}: {detail}")

    data = json.loads(proc.stdout or "{}")
    fmt = data.get("format") or {}
    streams = data.get("streams") or []

    video_stream = next(
        (s for s in streams if s.get("codec_type") == "video"),
        None,
    )
    audio_stream = next(
        (s for s in streams if s.get("codec_type") == "audio"),
        None,
    )

    duration_raw = (
        fmt.get("duration")
        or (video_stream.get("duration") if video_stream else None)
        or (audio_stream.get("duration") if audio_stream else None)
        or 0.0
    )
    try:
        duration = float(duration_raw)
    except (TypeError, ValueError):
        duration = 0.0

    width = int(video_stream.get("width") or 0) if video_stream else 0
    height = int(video_stream.get("height") or 0) if video_stream else 0
    fps = (
        _parse_fps(
            video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate")
        )
        if video_stream
        else 0.0
    )

    return {
        "duration": duration,
        "width": width,
        "height": height,
        "fps": fps,
    }


SUPPORTED_COOKIE_BROWSERS: frozenset[str] = frozenset(
    {"firefox", "edge", "chrome", "brave"}
)

YOUTUBE_AUTH_COOKIE_NAMES: frozenset[str] = frozenset(
    {
        "SAPISID",
        "SID",
        "__Secure-3PSID",
        "__Secure-1PSID",
        "LOGIN_INFO",
        "HSID",
        "SSID",
        "APISID",
    }
)

_YOUTUBE_ID_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:youtube\.com/watch\?[^#\s]*\bv=)([A-Za-z0-9_-]{11})"),
    re.compile(r"(?:youtu\.be/)([A-Za-z0-9_-]{11})"),
    re.compile(r"(?:youtube\.com/(?:shorts|live|embed)/)([A-Za-z0-9_-]{11})"),
)


def _extract_youtube_video_id(url: str) -> str | None:
    for pattern in _YOUTUBE_ID_PATTERNS:
        match = pattern.search(url)
        if match:
            return match.group(1)
    return None


def _sanitize_cache_id(video_id: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", video_id.strip())
    return cleaned[:64] if cleaned else ""


def _extract_heatmap(info: dict[str, Any], top_n: int = 15) -> list[dict[str, float]]:
    raw = info.get("heatmap")
    if not isinstance(raw, list):
        return []
    peaks: list[dict[str, float]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        raw_start = item.get("start_time", item.get("start"))
        raw_end = item.get("end_time", item.get("end"))
        raw_value = item.get("value")
        if raw_start is None or raw_end is None or raw_value is None:
            continue
        try:
            start = float(raw_start)
            end = float(raw_end)
            value = float(raw_value)
        except (TypeError, ValueError):
            continue
        if end <= start:
            continue
        peaks.append(
            {
                "start": round(max(0.0, start), 3),
                "end": round(end, 3),
                "value": round(value, 4),
            }
        )
    peaks.sort(key=lambda entry: entry["value"], reverse=True)
    return peaks[:top_n]


def _extract_chapters(info: dict[str, Any]) -> list[dict[str, Any]]:
    raw = info.get("chapters")
    if not isinstance(raw, list):
        return []
    chapters: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        raw_start = item.get("start_time", item.get("start"))
        raw_end = item.get("end_time", item.get("end"))
        if raw_start is None or raw_end is None:
            continue
        try:
            start = float(raw_start)
            end = float(raw_end)
        except (TypeError, ValueError):
            continue
        if end <= start:
            continue
        chapters.append(
            {
                "start": round(max(0.0, start), 3),
                "end": round(end, 3),
                "title": str(item.get("title") or "").strip(),
            }
        )
    return chapters


def inspect_cookies_file(
    cookie_path: Path,
    now: float | None = None,
) -> dict[str, Any]:
    """Inspect a Netscape cookies.txt file for YouTube authentication health.

    Never logs or returns cookie values.
    """
    target = Path(cookie_path)
    if not target.is_file():
        return {
            "configured": False,
            "status": "empty",
            "has_youtube_auth": False,
            "expired": False,
            "path": None,
        }

    try:
        raw_text = target.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {
            "configured": True,
            "status": "invalid",
            "has_youtube_auth": False,
            "expired": False,
            "path": str(target),
        }

    if not raw_text.strip():
        return {
            "configured": False,
            "status": "empty",
            "has_youtube_auth": False,
            "expired": False,
            "path": str(target),
        }

    current_ts = time.time() if now is None else float(now)
    valid_rows = 0
    active_yt_auth = False
    expired_yt_auth = False

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            if line.lower().startswith("#httponly_"):
                line = line[len("#HttpOnly_") :]
            else:
                continue

        parts = line.split("\t")
        if len(parts) < 7:
            continue

        domain = parts[0].strip().lower()
        expiry_str = parts[4].strip()
        cookie_name = parts[5].strip()
        if not domain or not cookie_name:
            continue

        try:
            expiry = int(float(expiry_str))
        except ValueError:
            continue

        valid_rows += 1
        is_youtube_domain = (
            domain == "youtube.com"
            or domain == ".youtube.com"
            or domain.endswith(".youtube.com")
        )
        if is_youtube_domain and cookie_name in YOUTUBE_AUTH_COOKIE_NAMES:
            if expiry == 0 or expiry > current_ts:
                active_yt_auth = True
            else:
                expired_yt_auth = True

    if valid_rows == 0:
        return {
            "configured": True,
            "status": "invalid",
            "has_youtube_auth": False,
            "expired": False,
            "path": str(target),
        }

    if active_yt_auth:
        return {
            "configured": True,
            "status": "ready",
            "has_youtube_auth": True,
            "expired": False,
            "path": str(target),
        }

    if expired_yt_auth:
        return {
            "configured": True,
            "status": "expired",
            "has_youtube_auth": True,
            "expired": True,
            "path": str(target),
        }

    return {
        "configured": True,
        "status": "no_youtube_login",
        "has_youtube_auth": False,
        "expired": False,
        "path": str(target),
    }


def _try_load_cached_vod(cache_dir: Path | None, video_id: str | None) -> dict[str, Any] | None:
    if cache_dir is None or not video_id:
        return None
    safe_id = _sanitize_cache_id(video_id)
    if not safe_id:
        return None
    cache_root = Path(cache_dir)
    cached_video = cache_root / f"source_{safe_id}.mp4"
    cached_meta = cache_root / f"source_{safe_id}.meta.json"
    if not cached_video.is_file() or not cached_meta.is_file():
        return None
    try:
        meta = json.loads(cached_meta.read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            return None
    except (OSError, json.JSONDecodeError):
        return None

    return {
        "media_path": str(cached_video),
        "title": str(meta.get("title") or cached_video.stem),
        "duration": float(meta.get("duration") or 0.0),
        "width": int(meta.get("width") or 0),
        "height": int(meta.get("height") or 0),
        "heatmap": meta.get("heatmap") if isinstance(meta.get("heatmap"), list) else [],
        "chapters": meta.get("chapters") if isinstance(meta.get("chapters"), list) else [],
    }


def ingest_url(
    url: str,
    output_dir: Path,
    cookies_path: Path | None = None,
    cookies_from_browser: str | None = None,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    """Download a completed VOD replay or standard video via yt-dlp as MP4."""
    import yt_dlp  # type: ignore[import-untyped]

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    browser_norm = (cookies_from_browser or "").strip().lower()
    if browser_norm and browser_norm not in SUPPORTED_COOKIE_BROWSERS:
        raise ValueError(
            f"Unsupported browser for cookies: '{cookies_from_browser}'. "
            f"Allowed: {', '.join(sorted(SUPPORTED_COOKIE_BROWSERS))}"
        )

    pre_vid = _extract_youtube_video_id(url)
    cached_hit = _try_load_cached_vod(cache_dir, pre_vid)
    if cached_hit is not None:
        return cached_hit

    has_node = bool(shutil.which("node"))

    probe_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 15,
        "retries": 5,
    }
    if has_node:
        probe_opts["js_runtimes"] = {"node": {}}
    if cookies_path is not None and Path(cookies_path).is_file():
        probe_opts["cookiefile"] = str(cookies_path)
    elif browser_norm:
        probe_opts["cookiesfrombrowser"] = (browser_norm,)

    with yt_dlp.YoutubeDL(probe_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    if not isinstance(info, dict):
        raise RuntimeError("yt-dlp did not return video metadata.")

    if info.get("is_live") is True or info.get("live_status") == "is_live":
        raise ValueError(LIVE_STREAM_ERROR_MESSAGE)

    info_vid = str(info.get("id") or pre_vid or "").strip()
    cached_after_probe = _try_load_cached_vod(cache_dir, info_vid)
    if cached_after_probe is not None:
        return cached_after_probe

    download_opts: dict[str, Any] = {
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "format_sort": ["lang", "res", "fps", "proto:https", "vbr"],
        "merge_output_format": "mp4",
        "outtmpl": str(out_dir / "%(id)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 15,
        "retries": 5,
        "fragment_retries": 5,
        "concurrent_fragment_downloads": 4,
    }
    if has_node:
        download_opts["js_runtimes"] = {"node": {}}
    if cookies_path is not None and Path(cookies_path).is_file():
        download_opts["cookiefile"] = str(cookies_path)
    elif browser_norm:
        download_opts["cookiesfrombrowser"] = (browser_norm,)
    with yt_dlp.YoutubeDL(download_opts) as ydl:
        downloaded = ydl.extract_info(url, download=True)
        if not isinstance(downloaded, dict):
            raise RuntimeError("yt-dlp download failed to return metadata.")

        media_path_str: str | None = None
        requested = downloaded.get("requested_downloads")
        if isinstance(requested, list) and requested:
            filepath = requested[0].get("filepath")
            if filepath:
                media_path_str = str(filepath)

        if not media_path_str:
            prepared = Path(ydl.prepare_filename(downloaded))
            mp4_candidate = prepared.with_suffix(".mp4")
            media_path_str = str(mp4_candidate if mp4_candidate.exists() else prepared)

    media_path = Path(media_path_str)
    title = str(downloaded.get("title") or info.get("title") or media_path.stem)
    duration = float(downloaded.get("duration") or info.get("duration") or 0.0)
    width = int(downloaded.get("width") or info.get("width") or 0)
    height = int(downloaded.get("height") or info.get("height") or 0)
    heatmap = _extract_heatmap(downloaded) or _extract_heatmap(info)
    chapters = _extract_chapters(downloaded) or _extract_chapters(info)

    if media_path.exists() and (duration == 0.0 or width == 0 or height == 0):
        try:
            probed = probe_media_metadata(media_path)
            duration = duration or probed["duration"]
            width = width or probed["width"]
            height = height or probed["height"]
        except Exception:
            pass

    final_vid = str(downloaded.get("id") or info_vid or "").strip()
    if cache_dir is not None and final_vid and media_path.is_file():
        safe_id = _sanitize_cache_id(final_vid)
        if safe_id:
            cache_root = Path(cache_dir)
            cache_root.mkdir(parents=True, exist_ok=True)
            cached_video = cache_root / f"source_{safe_id}.mp4"
            cached_meta = cache_root / f"source_{safe_id}.meta.json"
            try:
                if media_path.resolve() != cached_video.resolve():
                    shutil.copy2(media_path, cached_video)
                cached_meta.write_text(
                    json.dumps(
                        {
                            "video_id": final_vid,
                            "title": title,
                            "duration": duration,
                            "width": width,
                            "height": height,
                            "heatmap": heatmap,
                            "chapters": chapters,
                        },
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )
            except OSError:
                pass

    return {
        "media_path": str(media_path),
        "title": title,
        "duration": duration,
        "width": width,
        "height": height,
        "heatmap": heatmap,
        "chapters": chapters,
    }


def ingest_local_file(src_path: Path, output_dir: Path) -> dict[str, Any]:
    """Validate a local media file, copy it into output_dir, and probe metadata."""
    src = Path(src_path)
    validate_media_extension(src)
    if not src.exists():
        raise FileNotFoundError(f"Source media file not found: {src}")

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / src.name
    if src.resolve() != dest.resolve():
        shutil.copy2(src, dest)

    meta = probe_media_metadata(dest)
    return {
        "media_path": str(dest),
        "title": src.stem,
        "duration": meta["duration"],
        "width": meta["width"],
        "height": meta["height"],
        "fps": meta["fps"],
    }
