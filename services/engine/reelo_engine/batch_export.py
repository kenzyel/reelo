from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from reelo_engine.ai_client import AIClient

_STOPWORDS_ID = frozenset(
    {
        "yang",
        "dan",
        "di",
        "ke",
        "dari",
        "untuk",
        "ini",
        "itu",
        "dengan",
        "pada",
        "atau",
        "jadi",
        "bisa",
        "akan",
        "ada",
        "tidak",
        "juga",
        "agar",
        "biar",
        "buat",
        "cara",
        "tips",
        "trik",
        "dalam",
        "oleh",
        "para",
        "lebih",
        "the",
        "and",
        "for",
        "with",
    }
)
_WORD_RE = re.compile(r"[a-zA-Z0-9]{3,}")


class PlatformPostMetadata(BaseModel):
    title: str = Field(min_length=1)
    caption: str = Field(min_length=1)
    hashtags: list[str] = Field(min_length=1)


class AutoPostMetadata(BaseModel):
    tiktok: PlatformPostMetadata
    reels: PlatformPostMetadata
    shorts: PlatformPostMetadata


def _extract_topic_hashtags(text: str, limit: int = 4) -> list[str]:
    seen: list[str] = []
    for match in _WORD_RE.findall(text.lower()):
        if match in _STOPWORDS_ID or match.isdigit():
            continue
        tag = f"#{match}"
        if tag not in seen:
            seen.append(tag)
        if len(seen) >= limit:
            break
    return seen


def _build_deterministic_metadata(
    clip: dict[str, Any],
    brief_text: str,
    transcript_text: str,
) -> dict[str, dict[str, Any]]:
    raw_title = str(clip.get("title") or "Klip Viral Reelo").strip()
    short_title = raw_title[:80]

    snippet = " ".join((transcript_text or "").strip().split())
    if len(snippet) > 140:
        snippet = snippet[:137].rstrip() + "..."

    topic_tags = _extract_topic_hashtags(f"{raw_title} {brief_text} {transcript_text}", limit=4)

    def _dedup(tags: list[str]) -> list[str]:
        out: list[str] = []
        for tag in tags:
            normalized = tag if tag.startswith("#") else f"#{tag}"
            if normalized not in out:
                out.append(normalized)
        return out

    tiktok_caption = (
        f"{short_title} — {snippet} Simpan video ini biar nggak lupa!"
        if snippet
        else f"{short_title}. Tonton sampai habis dan simpan biar nggak lupa!"
    )
    reels_caption = (
        f"{short_title}\n\n{snippet}\n\nBagikan ke teman yang butuh info ini!"
        if snippet
        else f"{short_title}\n\nBagikan ke teman yang butuh info ini!"
    )
    shorts_caption = (
        f"{short_title} | {snippet} Subscribe untuk tips singkat lainnya."
        if snippet
        else f"{short_title} | Subscribe untuk tips singkat lainnya."
    )

    return {
        "tiktok": {
            "title": short_title,
            "caption": tiktok_caption,
            "hashtags": _dedup([*topic_tags, "#fyp", "#tiktokindonesia", "#viral"]),
        },
        "reels": {
            "title": short_title,
            "caption": reels_caption,
            "hashtags": _dedup([*topic_tags, "#reelsindonesia", "#edukasi", "#kontenviral"]),
        },
        "shorts": {
            "title": short_title,
            "caption": shorts_caption,
            "hashtags": _dedup([*topic_tags, "#shorts", "#youtubeshorts", "#tips"]),
        },
    }


def generate_auto_post_metadata(
    clip: dict[str, Any],
    brief_text: str,
    transcript_text: str,
    ai: AIClient | None = None,
) -> dict[str, dict[str, Any]]:
    """Generate platform-ready Indonesian posting metadata for TikTok, Reels, and Shorts.

    Uses `ai.complete_json` when an `AIClient` is provided and reachable, and falls back
    deterministically at $0 cost when `ai is None` or AI generation fails.
    """
    if ai is not None:
        system_prompt = (
            "Kamu adalah social media strategist Indonesia. "
            "Buat judul, caption menarik, dan hashtag relevan untuk TikTok, Instagram Reels, "
            "dan YouTube Shorts dalam Bahasa Indonesia. "
            "Semua hashtag harus diawali '#'. Kembalikan JSON sesuai skema."
        )
        user_prompt = (
            f"Judul klip: {clip.get('title', '')}\n"
            f"Brief klien: {brief_text or '-'}\n"
            f"Transkrip klip: {transcript_text or '-'}\n"
        )
        try:
            parsed = ai.complete_json(system_prompt, user_prompt, AutoPostMetadata)
            result = parsed.model_dump()
            for platform in ("tiktok", "reels", "shorts"):
                result[platform]["hashtags"] = [
                    tag if str(tag).startswith("#") else f"#{tag}"
                    for tag in result[platform]["hashtags"]
                ]
            return result
        except Exception:
            pass

    return _build_deterministic_metadata(clip, brief_text, transcript_text)


def write_metadata_sidecars(
    mp4_path: Path,
    metadata: dict[str, Any],
) -> tuple[Path, Path]:
    """Write `<stem>_metadata.json` and `<stem>_metadata.txt` alongside the exported MP4."""
    target_mp4 = Path(mp4_path)
    target_mp4.parent.mkdir(parents=True, exist_ok=True)
    stem = target_mp4.stem

    json_path = target_mp4.parent / f"{stem}_metadata.json"
    txt_path = target_mp4.parent / f"{stem}_metadata.txt"

    json_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    sections = (
        ("TIKTOK", "tiktok"),
        ("INSTAGRAM REELS", "reels"),
        ("YOUTUBE SHORTS", "shorts"),
    )
    lines: list[str] = []
    for heading, key in sections:
        entry = metadata.get(key) or {}
        title = str(entry.get("title") or "")
        caption = str(entry.get("caption") or "")
        hashtags = " ".join(str(t) for t in (entry.get("hashtags") or []))
        lines.append(f"=== {heading} ===")
        lines.append(f"Title: {title}")
        lines.append(f"Caption: {caption}")
        lines.append(f"Hashtags: {hashtags}")
        lines.append("")

    txt_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return json_path, txt_path
