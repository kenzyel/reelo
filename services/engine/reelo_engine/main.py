from __future__ import annotations

import json
import mimetypes
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal

from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator

from reelo_engine.ai_client import AIClient
from reelo_engine.assets import (
    STOCK_BROLL_PROVIDERS,
    download_stock_broll,
    ensure_starter_pack,
    import_local_asset,
    list_assets,
    search_stock_broll,
)
from reelo_engine.affiliate import (
    MAX_PRODUCT_PHOTOS,
    CharacterProfile,
    ProductMetadata,
    VisualProfile,
    analyze_product_photos,
    check_affiliate_compliance,
    fetch_product_metadata,
    generate_affiliate_hooks,
    generate_scene_blueprint,
    validate_photo_extension,
)
from reelo_engine.batch_export import (
    generate_auto_post_metadata,
    write_metadata_sidecars,
)
from reelo_engine.clipper import BriefRequest, find_brief_clips
from reelo_engine.compliance import check_clip_compliance
from reelo_engine.config import get_appdata_dir, get_db_path, get_vault_key_path
from reelo_engine.db import get_db, init_db
from reelo_engine.director import (
    KINETIC_THEMES,
    direct_kinetic_storyboard,
    normalize_kinetic_beats,
)
from reelo_engine.health import check_environment, pull_ollama_model
from reelo_engine.ingestion import (
    ingest_url,
    inspect_cookies_file,
    probe_media_metadata,
    validate_media_extension,
)
from reelo_engine.queue import JobQueue
from reelo_engine.reframe import ReframePlan, analyze_video_reframe
from reelo_engine.scraper import (
    ReviewMiningResult,
    mine_reviews_insights,
    scrape_product_with_playwright,
)
from reelo_engine.sound_design import (
    build_sfx_events_from_kinetic_beats,
    build_sfx_events_from_overlays,
    map_source_range_to_output_ranges,
)
from reelo_engine.storage import cleanup_storage, get_storage_summary
from reelo_engine.stt import (
    SUPPORTED_STT_MODES,
    TranscriptResult,
    WordTimestamp,
    transcribe_audio,
)
from reelo_engine.studio import (
    DEFAULT_SUBTITLE_PRESET,
    SUPPORTED_OVERLAY_TEMPLATES,
    SUPPORTED_SUBTITLE_PRESETS,
    build_active_segments,
    build_render_props,
    normalize_broll_cutaways,
    normalize_lottie_overlays,
    normalize_overlays,
    post_process_rendered_audio,
    render_clip_with_fallback,
    stitch_video_clips,
)
from reelo_engine.tts import DEFAULT_TTS_VOICE, synthesize_voiceover
from reelo_engine.vault import SecretVault
from reelo_engine.video_gen import generate_scene_video


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    type: Literal["clipper", "affiliate"] = "clipper"
    source_url: str | None = None
    source_path: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ApiKeyUpdate(BaseModel):
    provider: str = Field(min_length=1)
    api_key: str


class OllamaPullRequest(BaseModel):
    model: str = Field(min_length=1)


class ClipperIngestUrlRequest(BaseModel):
    project_id: str = Field(min_length=1)
    url: str = Field(min_length=1)
    cookies_from_browser: str | None = None


class ClipperTranscribeRequest(BaseModel):
    mode: str | None = None
    model_size: str = "medium"


class ClipperReframeRequest(BaseModel):
    sample_fps: float = Field(default=2.0, gt=0.0, le=30.0)


class AffiliateFetchUrlRequest(BaseModel):
    url: str = Field(min_length=1)
    use_playwright: bool = False


class AffiliateReviewMiningRequest(BaseModel):
    reviews_text: str | None = None
    use_playwright: bool = False


class AffiliateItemUpsertRequest(BaseModel):
    source_url: str | None = None
    title: str = ""
    description: str = ""
    price: str = ""
    reviews_text: str = ""
    reviews: list[str] | None = None


class AffiliateBlueprintRequest(BaseModel):
    chosen_hook: str = Field(min_length=1)
    video_style: str = Field(min_length=1)
    target_generator: str = Field(min_length=1)
    character_id: str | None = None


class CharacterProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    persona_description: str = Field(min_length=1)
    setting_description: str = Field(min_length=1)
    lighting_style: str = ""
    wardrobe_notes: str = ""


class AffiliateComplianceRequest(BaseModel):
    script_text: str = ""


class AffiliateVoiceoverRequest(BaseModel):
    text: str = Field(min_length=1)
    voice: str | None = None


class StudioWordItem(BaseModel):
    word: str
    start: float | None = None
    end: float | None = None
    startSec: float | None = None
    endSec: float | None = None
    deleted: bool = False
    speaker: str | None = None


class StudioOverlayItem(BaseModel):
    id: str | None = None
    template: str
    startSec: float = Field(ge=0.0)
    durationSec: float = Field(gt=0.0, default=3.0)
    title: str
    value: str | None = None
    subtitle: str | None = None
    accentColor: str = "#22c55e"

    @field_validator("template")
    @classmethod
    def _validate_template(cls, v: str) -> str:
        if v not in SUPPORTED_OVERLAY_TEMPLATES:
            raise ValueError(f"Unsupported overlay template: '{v}'")
        return v


class StudioLottieOverlayItem(BaseModel):
    id: str | None = None
    src: str = Field(min_length=1)
    startSec: float = Field(ge=0.0, default=0.0)
    durationSec: float = Field(gt=0.0, default=2.0)
    position: str = "top-right"


class StudioBrollCutawayItem(BaseModel):
    id: str | None = None
    src: str = Field(min_length=1)
    startSec: float = Field(ge=0.0, default=0.0)
    durationSec: float = Field(gt=0.0, default=3.0)


class StudioClipUpdateRequest(BaseModel):
    words: list[StudioWordItem] | None = None
    subtitle_preset: Literal["hormozi", "ali_abdaal", "minimalis", "karaoke"] | None = None
    overlays: list[StudioOverlayItem] | None = None
    watermark_path: str | None = None
    sound_design_options: dict[str, Any] | None = None
    lottie_overlays: list[StudioLottieOverlayItem] | None = None
    broll_cutaways: list[StudioBrollCutawayItem] | None = None
    kinetic_theme: str | None = None
    kinetic_beats: list[dict[str, Any]] | None = None
    enable_color_grade: bool | None = None
    render_fps: int | None = None


class StudioKineticDirectRequest(BaseModel):
    theme: str = "green_smooth_bounce"
    brief_text: str = ""


class StudioComplianceRequest(BaseModel):
    brief_text: str = ""
    watermark_path: str | None = None
    min_sec: float | None = None
    max_sec: float | None = None
    banned_words: list[str] | None = None


class BatchExportRequest(BaseModel):
    clip_ids: list[str] | None = None
    brief_text: str = ""
    watermark_path: str | None = None
    enable_auto_sfx: bool = False
    enable_bgm_ducking: bool = False
    enable_auto_bleep: bool = False
    enable_normalize: bool = False
    enable_denoise: bool = False
    bgm_path: str | None = None


class SystemRevealRequest(BaseModel):
    path: str = Field(min_length=1)


class SystemCleanupRequest(BaseModel):
    targets: list[str] = Field(default_factory=list)


class BriefPresetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    brief_text: str = Field(min_length=1)
    clip_count: int = Field(default=5, ge=1, le=50)
    min_sec: int = Field(default=30, ge=5, le=600)
    max_sec: int = Field(default=60, ge=5, le=600)
    hook_style: str = "Edukatif/Fakta Mengejutkan"
    allow_hook_reorder: bool = True
    banned_words: list[str] = Field(default_factory=list)
    watermark_path: str | None = None


class BrandProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    watermark_path: str | None = None
    subtitle_preset: str = "hormozi"
    default_hashtags: str = ""
    default_cta: str = ""
    bgm_path: str | None = None


class StockBrollDownloadRequest(BaseModel):
    download_url: str = Field(min_length=1)
    title: str = "Stock B-Roll"


class AffiliateGenerateVideoRequest(BaseModel):
    scene_number: int = Field(ge=1)
    prompt_en: str = Field(min_length=1)
    negative_prompt: str = ""
    provider: Literal["fal", "veo", "local_kenburns"]
    reference_image_index: int | None = Field(default=None, ge=0)
    duration_sec: int = Field(default=5, ge=3, le=15)


def _resolve_inside_appdata(raw_path: str) -> Path:
    if not raw_path or not raw_path.strip():
        raise HTTPException(status_code=400, detail="Path is required.")
    appdata_root = get_appdata_dir().resolve()
    try:
        target = Path(raw_path).resolve()
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Invalid path.") from exc
    if target != appdata_root and appdata_root not in target.parents:
        raise HTTPException(
            status_code=403,
            detail="Access denied: path must be inside Reelo AppData directory.",
        )
    return target


def _normalize_studio_word(item: dict[str, Any]) -> dict[str, Any]:
    start = float(item["start"] if item.get("start") is not None else item.get("startSec", 0.0))
    end = float(item["end"] if item.get("end") is not None else item.get("endSec", start))
    normalized: dict[str, Any] = {
        "word": str(item.get("word") or ""),
        "start": round(start, 3),
        "end": round(end, 3),
        "deleted": bool(item.get("deleted", False)),
    }
    if item.get("speaker") is not None:
        normalized["speaker"] = str(item["speaker"])
    return normalized


def _load_studio_clip_state(conn: Any, clip_id: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT c.*, p.source_path, p.type AS project_type
        FROM clips c
        JOIN projects p ON p.id = c.project_id
        WHERE c.id = ?
        """,
        (clip_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Clip not found")

    start_sec = float(row["start_sec"])
    end_sec = float(row["end_sec"])
    edit_state = json.loads(row["edit_state_json"]) if row["edit_state_json"] else {}
    animation_cues = (
        json.loads(row["animation_cues_json"]) if row["animation_cues_json"] else []
    )

    if "words" in edit_state and isinstance(edit_state["words"], list):
        words = [_normalize_studio_word(w) for w in edit_state["words"]]
    else:
        tr_row = conn.execute(
            """
            SELECT words_json FROM transcripts
            WHERE project_id = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (row["project_id"],),
        ).fetchone()
        raw_words = json.loads(tr_row["words_json"]) if (tr_row and tr_row["words_json"]) else []
        words = []
        for item in raw_words:
            w = _normalize_studio_word(item)
            if w["end"] > start_sec and w["start"] < end_sec:
                words.append(w)

    subtitle_preset = str(edit_state.get("subtitle_preset") or DEFAULT_SUBTITLE_PRESET)
    if subtitle_preset not in SUPPORTED_SUBTITLE_PRESETS:
        subtitle_preset = DEFAULT_SUBTITLE_PRESET

    raw_overlays = edit_state.get("overlays") if "overlays" in edit_state else None
    overlays = normalize_overlays(raw_overlays, animation_cues)
    lottie_overlays = normalize_lottie_overlays(edit_state.get("lottie_overlays"))
    broll_cutaways = normalize_broll_cutaways(edit_state.get("broll_cutaways"))
    kinetic_theme = edit_state.get("kinetic_theme")
    kinetic_beats = normalize_kinetic_beats(edit_state.get("kinetic_beats"))
    enable_color_grade = bool(edit_state.get("enable_color_grade", False))
    render_fps = (
        int(edit_state["render_fps"])
        if edit_state.get("render_fps") is not None
        else (60 if kinetic_beats else 30)
    )

    return {
        "id": row["id"],
        "clip_id": row["id"],
        "project_id": row["project_id"],
        "project_type": row["project_type"],
        "title": row["title"],
        "start_sec": start_sec,
        "end_sec": end_sec,
        "teaser_start_sec": (
            float(row["teaser_start_sec"]) if row["teaser_start_sec"] is not None else None
        ),
        "teaser_end_sec": (
            float(row["teaser_end_sec"]) if row["teaser_end_sec"] is not None else None
        ),
        "words": words,
        "subtitle_preset": subtitle_preset,
        "overlays": overlays,
        "lottie_overlays": lottie_overlays,
        "broll_cutaways": broll_cutaways,
        "kinetic_theme": kinetic_theme,
        "kinetic_beats": kinetic_beats,
        "enable_color_grade": enable_color_grade,
        "render_fps": render_fps,
        "animation_cues": animation_cues,
        "edit_state": edit_state,
        "voiceover_path": edit_state.get("voiceover_path"),
        "media_path": row["source_path"],
        "render_output_path": row["output_path"],
        "status": row["status"],
        "updated_at": row["updated_at"],
    }


def _row_to_brief_preset(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "brief_text": row["brief_text"],
        "clip_count": int(row["clip_count"]),
        "min_sec": int(row["min_sec"]),
        "max_sec": int(row["max_sec"]),
        "hook_style": row["hook_style"],
        "allow_hook_reorder": bool(row["allow_hook_reorder"]),
        "banned_words": json.loads(row["banned_words_json"]) if row["banned_words_json"] else [],
        "watermark_path": row["watermark_path"],
        "created_at": row["created_at"],
    }


def _row_to_brand_profile(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "watermark_path": row["watermark_path"],
        "subtitle_preset": row["subtitle_preset"],
        "default_hashtags": row["default_hashtags"],
        "default_cta": row["default_cta"],
        "bgm_path": row["bgm_path"],
        "created_at": row["created_at"],
    }


def _parse_reviews(reviews_json: str | None) -> tuple[list[str], str]:
    raw = json.loads(reviews_json) if reviews_json else []
    reviews = [str(item) for item in raw if str(item).strip()]
    return reviews, "\n".join(reviews)


def _load_latest_affiliate_hooks(conn: Any, item_id: str) -> list[dict[str, Any]]:
    bp_rows = conn.execute(
        """
        SELECT hooks_json FROM affiliate_blueprints
        WHERE item_id = ?
        ORDER BY created_at DESC
        """,
        (item_id,),
    ).fetchall()
    for bp_row in bp_rows:
        hooks = json.loads(bp_row["hooks_json"]) if bp_row["hooks_json"] else []
        if hooks:
            return hooks
    return []


def _row_to_affiliate_item(
    row: Any,
    hooks: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    reviews_list, reviews_text = _parse_reviews(row["reviews_json"])
    photos = json.loads(row["photos_json"]) if row["photos_json"] else []
    visual_raw = (
        json.loads(row["visual_grounding_json"])
        if row["visual_grounding_json"]
        else {}
    )
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "source_url": row["source_url"],
        "title": row["title"],
        "description": row["description"],
        "price": row["price"],
        "reviews": reviews_list,
        "reviews_text": reviews_text,
        "photos": photos,
        "visual_profile": visual_raw if visual_raw else None,
        "hooks": hooks if hooks is not None else [],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _row_to_affiliate_blueprint(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "item_id": row["item_id"],
        "hooks": json.loads(row["hooks_json"]) if row["hooks_json"] else [],
        "selected_hook": row["selected_hook"],
        "scenes": json.loads(row["scenes_json"]) if row["scenes_json"] else [],
        "metadata": json.loads(row["metadata_json"]) if row["metadata_json"] else {},
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _row_to_character(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "persona_description": row["persona_description"],
        "setting_description": row["setting_description"],
        "lighting_style": row["lighting_style"] or "",
        "wardrobe_notes": row["wardrobe_notes"] or "",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _build_affiliate_words(
    script_text: str,
    probed_duration: float,
) -> tuple[list[dict[str, Any]], float]:
    tokens = [tok for tok in (script_text or "").split() if tok]
    if not tokens:
        effective_end = round(probed_duration, 3) if probed_duration > 0 else 15.0
        return [], effective_end

    effective_end = (
        round(probed_duration, 3)
        if probed_duration > 0
        else round(max(5.0, len(tokens) * 0.4), 3)
    )
    step = effective_end / len(tokens)
    words: list[dict[str, Any]] = []
    for idx, tok in enumerate(tokens):
        w_start = round(idx * step, 3)
        w_end = round((idx + 1) * step, 3)
        if w_end <= w_start:
            w_end = round(w_start + 0.05, 3)
        words.append(
            {
                "word": tok,
                "start": w_start,
                "end": w_end,
                "deleted": False,
            }
        )
    return words, max(effective_end, words[-1]["end"])


def _close_uploads(files: list[UploadFile]) -> None:
    for upload in files:
        try:
            upload.file.close()
        except Exception:
            pass


def _require_affiliate_item(conn: Any, project_id: str) -> Any:
    proj_row = conn.execute(
        "SELECT id FROM projects WHERE id = ?",
        (project_id,),
    ).fetchone()
    if proj_row is None:
        raise HTTPException(status_code=404, detail="Project not found")

    item_row = conn.execute(
        "SELECT * FROM affiliate_items WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
        (project_id,),
    ).fetchone()
    if item_row is None:
        raise HTTPException(
            status_code=400,
            detail="Project does not have an affiliate item yet.",
        )
    return item_row


def _build_product_and_visual(row: Any) -> tuple[ProductMetadata, VisualProfile]:
    _, reviews_text = _parse_reviews(row["reviews_json"])
    product = ProductMetadata(
        status="ok",
        title=row["title"] or "",
        price=row["price"] or "",
        description=row["description"] or "",
        reviews_text=reviews_text,
        source_url=row["source_url"] or "",
        message=None,
    )
    visual_raw = (
        json.loads(row["visual_grounding_json"])
        if row["visual_grounding_json"]
        else {}
    )
    if visual_raw:
        visual = VisualProfile(**visual_raw)
    else:
        visual = VisualProfile(
            accurate_colors=[],
            materials=[],
            hand_proportion="",
            logo_placement="",
            key_details="",
        )
    return product, visual


def _row_to_project(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "type": row["type"],
        "source_url": row["source_url"],
        "source_path": row["source_path"],
        "status": row["status"],
        "metadata": json.loads(row["metadata_json"]) if row["metadata_json"] else {},
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _row_to_clip(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "title": row["title"],
        "start_sec": float(row["start_sec"]),
        "end_sec": float(row["end_sec"]),
        "teaser_start_sec": (
            float(row["teaser_start_sec"]) if row["teaser_start_sec"] is not None else None
        ),
        "teaser_end_sec": (
            float(row["teaser_end_sec"]) if row["teaser_end_sec"] is not None else None
        ),
        "brief_match_score": int(row["brief_match_score"]),
        "viral_score": int(row["viral_score"]),
        "reasoning": row["reasoning"],
        "animation_cues": (
            json.loads(row["animation_cues_json"]) if row["animation_cues_json"] else []
        ),
        "edit_state": json.loads(row["edit_state_json"]) if row["edit_state_json"] else {},
        "output_path": row["output_path"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def create_app(
    db_path: Path | None = None,
    cleanup_gpu: Callable[[], None] | None = None,
    key_path: Path | None = None,
) -> FastAPI:
    resolved_db_path = Path(db_path) if db_path is not None else get_db_path()
    if key_path is not None:
        resolved_key_path = Path(key_path)
    elif db_path is not None:
        resolved_key_path = resolved_db_path.parent / "vault.key"
    else:
        resolved_key_path = get_vault_key_path()
    job_queue = JobQueue(db_path=resolved_db_path, cleanup_gpu=cleanup_gpu)
    vault = SecretVault(db_path=resolved_db_path, key_path=resolved_key_path)

    def _get_cookies_file() -> Path:
        return get_appdata_dir() / "cookies" / "youtube_cookies.txt"

    def _handle_clipper_ingest_url(payload: dict[str, Any]) -> dict[str, Any]:
        project_id = str(payload["project_id"])
        url = str(payload["url"])
        cookies_from_browser = payload.get("cookies_from_browser")
        media_dir = get_appdata_dir() / "media" / project_id
        vod_cache_dir = get_appdata_dir() / "cache" / "vod"
        cookies_file = _get_cookies_file()
        if cookies_file.is_file():
            result = ingest_url(
                url,
                media_dir,
                cookies_path=cookies_file,
                cache_dir=vod_cache_dir,
            )
        elif cookies_from_browser:
            result = ingest_url(
                url,
                media_dir,
                cookies_from_browser=str(cookies_from_browser),
                cache_dir=vod_cache_dir,
            )
        else:
            result = ingest_url(url, media_dir, cache_dir=vod_cache_dir)

        now = _utc_now()
        conn = get_db(resolved_db_path)
        try:
            row = conn.execute(
                "SELECT metadata_json FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            existing_meta = (
                json.loads(row["metadata_json"])
                if row and row["metadata_json"]
                else {}
            )
            existing_meta.update(
                {
                    "title": result.get("title"),
                    "duration": result.get("duration", 0.0),
                    "width": result.get("width", 0),
                    "height": result.get("height", 0),
                    "heatmap": result.get("heatmap", []),
                    "chapters": result.get("chapters", []),
                }
            )
            conn.execute(
                """
                UPDATE projects
                SET source_url = ?, source_path = ?, status = ?, metadata_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    url,
                    result["media_path"],
                    "ingested",
                    json.dumps(existing_meta),
                    now,
                    project_id,
                ),
            )
            conn.commit()
        finally:
            conn.close()
        return result

    def _handle_clipper_transcribe(payload: dict[str, Any]) -> dict[str, Any]:
        import inspect

        project_id = str(payload["project_id"])
        media_path = Path(str(payload["media_path"]))
        mode = str(payload.get("mode") or "local")
        model_size = str(payload.get("model_size") or "medium")
        api_key = vault.get_key(mode) if mode != "local" else None
        current_jid = job_queue.current_job_id()

        # Reuse cached sidecar transcript for identical media file (size + mtime)
        cache_sidecar = media_path.with_suffix(media_path.suffix + ".transcript.json")
        transcript: TranscriptResult | None = None
        media_sig: dict[str, Any] | None = None
        if media_path.is_file():
            st = media_path.stat()
            media_sig = {"size": st.st_size, "mtime": round(st.st_mtime, 2), "mode": mode, "model_size": model_size}
            if cache_sidecar.is_file():
                try:
                    cached_obj = json.loads(cache_sidecar.read_text(encoding="utf-8"))
                    if cached_obj.get("signature") == media_sig and isinstance(cached_obj.get("transcript"), dict):
                        transcript = TranscriptResult(**cached_obj["transcript"])
                        if current_jid:
                            job_queue.update_progress(current_jid, 0.95, "Memuat transkrip dari cache lokal")
                except Exception:
                    transcript = None

        if transcript is None:
            fn_params = inspect.signature(transcribe_audio).parameters
            kwargs: dict[str, Any] = {
                "mode": mode,
                "api_key": api_key,
                "model_size": model_size,
            }
            if "on_progress" in fn_params and current_jid:
                kwargs["on_progress"] = lambda pct: job_queue.update_progress(
                    current_jid, pct, f"Transkripsi {int(round(pct * 100))}%"
                )
            if "should_cancel" in fn_params and current_jid:
                kwargs["should_cancel"] = lambda: job_queue.is_cancelled(current_jid)

            transcript = transcribe_audio(media_path, **kwargs)
            if media_sig is not None:
                try:
                    cache_sidecar.write_text(
                        json.dumps({"signature": media_sig, "transcript": transcript.model_dump()}),
                        encoding="utf-8",
                    )
                except OSError:
                    pass

        transcript_id = str(uuid.uuid4())
        now = _utc_now()
        words_json = json.dumps([w.model_dump() for w in transcript.words])
        conn = get_db(resolved_db_path)
        try:
            conn.execute(
                "DELETE FROM transcripts WHERE project_id = ?",
                (project_id,),
            )
            conn.execute(
                """
                INSERT INTO transcripts (
                    id, project_id, language, duration, full_text, words_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    transcript_id,
                    project_id,
                    transcript.language,
                    transcript.duration,
                    transcript.full_text,
                    words_json,
                    now,
                ),
            )
            conn.execute(
                "UPDATE projects SET status = ?, updated_at = ? WHERE id = ?",
                ("transcribed", now, project_id),
            )
            conn.commit()
        finally:
            conn.close()

        return {
            "transcript_id": transcript_id,
            "project_id": project_id,
            "language": transcript.language,
            "duration": transcript.duration,
            "word_count": len(transcript.words),
        }

    def _handle_clipper_analyze(payload: dict[str, Any]) -> dict[str, Any]:
        project_id = str(payload["project_id"])
        brief_req = BriefRequest(**payload["brief"])
        mode = str(payload.get("mode") or "local")
        api_key = vault.get_key(mode) if mode != "local" else None

        conn = get_db(resolved_db_path)
        try:
            row = conn.execute(
                """
                SELECT language, duration, full_text, words_json
                FROM transcripts
                WHERE project_id = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (project_id,),
            ).fetchone()
            if row is None:
                raise RuntimeError(f"Transcript not found for project '{project_id}'.")
            raw_words = json.loads(row["words_json"]) if row["words_json"] else []
            transcript = TranscriptResult(
                language=row["language"],
                duration=float(row["duration"]),
                words=[WordTimestamp(**item) for item in raw_words],
                full_text=row["full_text"],
            )
            proj_meta_row = conn.execute(
                "SELECT metadata_json FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            proj_meta = (
                json.loads(proj_meta_row["metadata_json"])
                if proj_meta_row and proj_meta_row["metadata_json"]
                else {}
            )
        finally:
            conn.close()

        heatmap = proj_meta.get("heatmap") if isinstance(proj_meta.get("heatmap"), list) else None
        chapters = proj_meta.get("chapters") if isinstance(proj_meta.get("chapters"), list) else None

        ai = AIClient(mode=mode, api_key=api_key)
        if heatmap or chapters:
            clips = find_brief_clips(
                transcript,
                brief_req,
                ai,
                heatmap=heatmap,
                chapters=chapters,
            )
        else:
            clips = find_brief_clips(transcript, brief_req, ai)

        now = _utc_now()
        clip_ids: list[str] = []
        conn = get_db(resolved_db_path)
        try:
            conn.execute("DELETE FROM clips WHERE project_id = ?", (project_id,))
            for clip in clips:
                clip_id = str(uuid.uuid4())
                clip_ids.append(clip_id)
                conn.execute(
                    """
                    INSERT INTO clips (
                        id, project_id, title, start_sec, end_sec,
                        teaser_start_sec, teaser_end_sec,
                        brief_match_score, viral_score, reasoning,
                        animation_cues_json, edit_state_json, status,
                        created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        clip_id,
                        project_id,
                        clip.title,
                        clip.start_sec,
                        clip.end_sec,
                        clip.teaser_start_sec,
                        clip.teaser_end_sec,
                        clip.brief_match_score,
                        clip.viral_score,
                        clip.reasoning,
                        json.dumps([cue.model_dump() for cue in clip.animation_cues]),
                        "{}",
                        "draft",
                        now,
                        now,
                    ),
                )
            conn.execute(
                "UPDATE projects SET status = ?, updated_at = ? WHERE id = ?",
                ("analyzed", now, project_id),
            )
            conn.commit()
        finally:
            conn.close()

        return {
            "project_id": project_id,
            "clip_count": len(clip_ids),
            "clip_ids": clip_ids,
        }

    def _handle_affiliate_grounding(payload: dict[str, Any]) -> dict[str, Any]:
        project_id = str(payload["project_id"])
        item_id = str(payload["item_id"])
        photo_paths = [Path(str(p)) for p in payload["photo_paths"]]
        mode = str(payload.get("mode") or "local")
        api_key = vault.get_key(mode) if mode != "local" else None

        ai = AIClient(mode=mode, api_key=api_key)
        visual_profile = analyze_product_photos(photo_paths, ai)

        now = _utc_now()
        conn = get_db(resolved_db_path)
        try:
            conn.execute(
                """
                UPDATE affiliate_items
                SET visual_grounding_json = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    json.dumps(visual_profile.model_dump()),
                    "grounded",
                    now,
                    item_id,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        return {
            "project_id": project_id,
            "item_id": item_id,
            "visual_profile": visual_profile.model_dump(),
        }

    def _handle_affiliate_hooks(payload: dict[str, Any]) -> dict[str, Any]:
        project_id = str(payload["project_id"])
        item_id = str(payload["item_id"])
        mode = str(payload.get("mode") or "local")
        api_key = vault.get_key(mode) if mode != "local" else None

        conn = get_db(resolved_db_path)
        try:
            row = conn.execute(
                "SELECT * FROM affiliate_items WHERE id = ?",
                (item_id,),
            ).fetchone()
            if row is None:
                raise RuntimeError(f"Affiliate item '{item_id}' not found.")
            product, visual = _build_product_and_visual(row)
        finally:
            conn.close()

        ai = AIClient(mode=mode, api_key=api_key)
        hooks = generate_affiliate_hooks(product, visual, ai)
        hooks_payload = [h.model_dump() for h in hooks]
        hooks_json = json.dumps(hooks_payload)
        now = _utc_now()

        conn = get_db(resolved_db_path)
        try:
            draft_row = conn.execute(
                """
                SELECT id FROM affiliate_blueprints
                WHERE item_id = ? AND selected_hook IS NULL
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (item_id,),
            ).fetchone()
            if draft_row is not None:
                conn.execute(
                    """
                    UPDATE affiliate_blueprints
                    SET hooks_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (hooks_json, now, draft_row["id"]),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO affiliate_blueprints (
                        id, item_id, hooks_json, selected_hook,
                        scenes_json, metadata_json, created_at, updated_at
                    )
                    VALUES (?, ?, ?, NULL, '[]', '{}', ?, ?)
                    """,
                    (str(uuid.uuid4()), item_id, hooks_json, now, now),
                )
            conn.execute(
                "UPDATE affiliate_items SET status = ?, updated_at = ? WHERE id = ?",
                ("hooks_generated", now, item_id),
            )
            conn.commit()
        finally:
            conn.close()

        return {
            "project_id": project_id,
            "item_id": item_id,
            "hook_count": len(hooks_payload),
            "hooks": hooks_payload,
        }

    def _handle_affiliate_blueprint(payload: dict[str, Any]) -> dict[str, Any]:
        project_id = str(payload["project_id"])
        item_id = str(payload["item_id"])
        chosen_hook = str(payload["chosen_hook"])
        video_style = str(payload["video_style"])
        target_generator = str(payload["target_generator"])
        character_id = payload.get("character_id")
        mode = str(payload.get("mode") or "local")
        api_key = vault.get_key(mode) if mode != "local" else None

        character: CharacterProfile | None = None
        conn = get_db(resolved_db_path)
        try:
            row = conn.execute(
                "SELECT * FROM affiliate_items WHERE id = ?",
                (item_id,),
            ).fetchone()
            if row is None:
                raise RuntimeError(f"Affiliate item '{item_id}' not found.")
            product, visual = _build_product_and_visual(row)

            if character_id:
                char_row = conn.execute(
                    "SELECT * FROM character_profiles WHERE id = ?",
                    (str(character_id),),
                ).fetchone()
                if char_row is None:
                    raise RuntimeError(f"Character profile '{character_id}' not found.")
                character = CharacterProfile(
                    id=char_row["id"],
                    name=char_row["name"],
                    persona_description=char_row["persona_description"],
                    setting_description=char_row["setting_description"],
                    lighting_style=char_row["lighting_style"] or "",
                    wardrobe_notes=char_row["wardrobe_notes"] or "",
                )
        finally:
            conn.close()

        ai = AIClient(mode=mode, api_key=api_key)
        if character is not None:
            scenes = generate_scene_blueprint(
                product,
                visual,
                chosen_hook,
                video_style,
                target_generator,
                ai,
                character=character,
            )
        else:
            scenes = generate_scene_blueprint(
                product,
                visual,
                chosen_hook,
                video_style,
                target_generator,
                ai,
            )
        scenes_payload = [s.model_dump() for s in scenes]
        scenes_json = json.dumps(scenes_payload)
        meta_payload: dict[str, Any] = {
            "video_style": video_style,
            "target_generator": target_generator,
        }
        if character_id:
            meta_payload["character_id"] = str(character_id)
        meta_json = json.dumps(meta_payload)
        now = _utc_now()

        conn = get_db(resolved_db_path)
        try:
            draft_row = conn.execute(
                """
                SELECT id, hooks_json FROM affiliate_blueprints
                WHERE item_id = ? AND selected_hook IS NULL
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (item_id,),
            ).fetchone()
            if draft_row is not None:
                blueprint_id = draft_row["id"]
                conn.execute(
                    """
                    UPDATE affiliate_blueprints
                    SET selected_hook = ?, scenes_json = ?, metadata_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (chosen_hook, scenes_json, meta_json, now, blueprint_id),
                )
            else:
                latest_hooks_row = conn.execute(
                    """
                    SELECT hooks_json FROM affiliate_blueprints
                    WHERE item_id = ?
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    (item_id,),
                ).fetchone()
                hooks_json = (
                    latest_hooks_row["hooks_json"]
                    if latest_hooks_row and latest_hooks_row["hooks_json"]
                    else "[]"
                )
                blueprint_id = str(uuid.uuid4())
                conn.execute(
                    """
                    INSERT INTO affiliate_blueprints (
                        id, item_id, hooks_json, selected_hook,
                        scenes_json, metadata_json, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        blueprint_id,
                        item_id,
                        hooks_json,
                        chosen_hook,
                        scenes_json,
                        meta_json,
                        now,
                        now,
                    ),
                )

            conn.execute(
                "UPDATE affiliate_items SET status = ?, updated_at = ? WHERE id = ?",
                ("blueprint_ready", now, item_id),
            )
            conn.execute(
                "UPDATE projects SET status = ?, updated_at = ? WHERE id = ?",
                ("blueprint_ready", now, project_id),
            )
            conn.commit()
        finally:
            conn.close()

        return {
            "project_id": project_id,
            "item_id": item_id,
            "blueprint_id": blueprint_id,
            "scene_count": len(scenes_payload),
        }

    def _handle_studio_render(payload: dict[str, Any]) -> dict[str, Any]:
        clip_id = str(payload["clip_id"])
        job_id = job_queue.current_job_id()
        if job_id:
            job_queue.update_progress(job_id, 0.15, "Preparing render props")

        conn = get_db(resolved_db_path)
        try:
            state = _load_studio_clip_state(conn, clip_id)
            reframe_row = conn.execute(
                "SELECT plan_json FROM reframe_plans WHERE project_id = ?",
                (state["project_id"],),
            ).fetchone()
            reframe_plan = (
                json.loads(reframe_row["plan_json"])
                if (reframe_row and reframe_row["plan_json"])
                else None
            )
        finally:
            conn.close()

        media_path_str = state.get("media_path")
        if not media_path_str:
            raise RuntimeError(f"Clip '{clip_id}' has no source media path.")

        media_path = Path(str(media_path_str))
        edit_state = state["edit_state"]
        watermark_path = edit_state.get("watermark_path")
        raw_sd_opts = edit_state.get("sound_design_options")
        sound_design_options = raw_sd_opts if isinstance(raw_sd_opts, dict) else {}
        enable_auto_sfx = bool(sound_design_options.get("enable_auto_sfx", False))
        enable_bgm_ducking = bool(sound_design_options.get("enable_bgm_ducking", False))
        enable_auto_bleep = bool(sound_design_options.get("enable_auto_bleep", False))
        enable_normalize = bool(sound_design_options.get("enable_normalize", False))
        enable_denoise = bool(sound_design_options.get("enable_denoise", False))
        custom_bgm_raw = sound_design_options.get("bgm_path")
        custom_bgm_path = (
            Path(str(custom_bgm_raw))
            if custom_bgm_raw and str(custom_bgm_raw).strip() and Path(str(custom_bgm_raw)).is_file()
            else None
        )

        raw_vo = state.get("voiceover_path")
        vo_path = (
            Path(str(raw_vo))
            if raw_vo and str(raw_vo).strip() and Path(str(raw_vo)).is_file()
            else None
        )

        bleep_items: list[dict[str, Any]] = []
        if enable_auto_bleep:
            compliance = check_clip_compliance(
                clip=state,
                brief_text="",
                words=state["words"],
                watermark_path=watermark_path,
            )
            bleep_items = compliance["bleep_ranges"]

        allow_empty_words = (
            state.get("project_type") == "affiliate" and len(state["words"]) == 0
        )

        clip_edit_state: dict[str, Any] = {
            "subtitle_preset": state["subtitle_preset"],
            "overlays": state["overlays"],
            "watermark_path": watermark_path,
        }
        if "lottie_overlays" in edit_state:
            clip_edit_state["lottie_overlays"] = state["lottie_overlays"]
        if "broll_cutaways" in edit_state:
            clip_edit_state["broll_cutaways"] = state["broll_cutaways"]

        kinetic_theme = state.get("kinetic_theme")
        kinetic_beats = state.get("kinetic_beats") or []
        enable_color_grade = bool(state.get("enable_color_grade", False))
        explicit_render_fps = (
            int(edit_state["render_fps"])
            if edit_state.get("render_fps") is not None
            else (60 if kinetic_beats else None)
        )

        render_props = build_render_props(
            clip={
                "id": state["id"],
                "start_sec": state["start_sec"],
                "end_sec": state["end_sec"],
                "teaser_start_sec": state["teaser_start_sec"],
                "teaser_end_sec": state["teaser_end_sec"],
                "animation_cues": state["animation_cues"],
                "edit_state": clip_edit_state,
            },
            media_path=media_path,
            words=state["words"],
            watermark_path=watermark_path,
            reframe_plan=reframe_plan,
            sound_design_options=raw_sd_opts if isinstance(raw_sd_opts, dict) else None,
            bleep_ranges=bleep_items if enable_auto_bleep else None,
            allow_empty_words=allow_empty_words,
            fps=explicit_render_fps,
            kinetic_theme=kinetic_theme,
            kinetic_beats=kinetic_beats if kinetic_beats else None,
            enable_color_grade=enable_color_grade,
        )

        render_dir = get_appdata_dir() / "renders" / state["project_id"]
        render_dir.mkdir(parents=True, exist_ok=True)
        props_path = render_dir / f"{clip_id}.props.json"
        output_path = render_dir / f"{clip_id}.mp4"
        props_path.write_text(json.dumps(render_props, indent=2), encoding="utf-8")

        if job_id:
            job_queue.update_progress(job_id, 0.5, "Rendering video")

        env = check_environment()
        use_nvenc = bool(env.get("nvenc", False))
        render_result = render_clip_with_fallback(
            props_path=props_path,
            output_path=output_path,
            use_nvenc=use_nvenc,
        )
        final_mp4 = Path(render_result["output_path"])

        if (
            enable_auto_sfx
            or bool(kinetic_beats)
            or enable_bgm_ducking
            or enable_auto_bleep
            or enable_normalize
            or enable_denoise
            or custom_bgm_path is not None
            or vo_path is not None
        ):
            if job_id:
                job_queue.update_progress(job_id, 0.85, "Mixing audio")

            starter_assets: list[dict[str, Any]] = []
            bgm_path: Path | None = custom_bgm_path
            if (
                enable_auto_sfx
                or bool(kinetic_beats)
                or (enable_bgm_ducking and bgm_path is None)
            ):
                assets_dir = get_appdata_dir() / "assets"
                starter_assets = ensure_starter_pack(
                    assets_dir=assets_dir,
                    db_path=resolved_db_path,
                )
                if enable_bgm_ducking and bgm_path is None:
                    for asset in starter_assets:
                        if asset.get("category") == "bgm" and asset.get("file_path"):
                            bgm_path = Path(str(asset["file_path"]))
                            break

            output_segments = render_props["segments"]
            rel_bleep_ranges: list[tuple[float, float]] = []
            if enable_auto_bleep:
                for item in bleep_items:
                    rel_bleep_ranges.extend(
                        map_source_range_to_output_ranges(
                            float(item["start_sec"]),
                            float(item["end_sec"]),
                            output_segments,
                        )
                    )

            rel_speech_ranges: list[tuple[float, float]] = []
            cursor = 0.0
            for seg in output_segments:
                seg_dur = float(seg["endSec"]) - float(seg["startSec"])
                if seg_dur > 0.0:
                    rel_speech_ranges.append(
                        (round(cursor, 3), round(cursor + seg_dur, 3))
                    )
                    cursor += seg_dur

            sfx_events = (
                build_sfx_events_from_overlays(
                    state["overlays"],
                    starter_assets,
                    clip_start=float(state["start_sec"]),
                    segments=output_segments,
                )
                if enable_auto_sfx
                else []
            )
            if kinetic_beats:
                starter_sfx_map = {
                    Path(str(asset["file_path"])).stem.lower(): Path(str(asset["file_path"]))
                    for asset in starter_assets
                    if asset.get("category") == "sfx" and asset.get("file_path")
                }
                sfx_events.extend(
                    build_sfx_events_from_kinetic_beats(
                        beats=kinetic_beats,
                        segments=output_segments,
                        starter_sfx_map=starter_sfx_map,
                    )
                )

            mastering_kwargs: dict[str, Any] = {}
            if enable_normalize:
                mastering_kwargs["enable_normalize"] = True
            if enable_denoise:
                mastering_kwargs["enable_denoise"] = True

            final_mp4 = post_process_rendered_audio(
                rendered_path=final_mp4,
                speech_ranges=rel_speech_ranges,
                sfx_events=sfx_events,
                bleep_ranges=rel_bleep_ranges,
                bgm_path=bgm_path,
                voiceover_path=vo_path,
                **mastering_kwargs,
            )

        now = _utc_now()
        conn = get_db(resolved_db_path)
        try:
            conn.execute(
                """
                UPDATE clips
                SET output_path = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (str(final_mp4), "rendered", now, clip_id),
            )
            conn.commit()
        finally:
            conn.close()

        return {
            "clip_id": clip_id,
            "output_path": str(final_mp4),
            "codec": render_result["codec"],
            "fallback_used": render_result["fallback_used"],
        }

    def _handle_clipper_reframe(payload: dict[str, Any]) -> dict[str, Any]:
        project_id = str(payload["project_id"])
        media_path = Path(str(payload["media_path"]))
        sample_fps = float(payload.get("sample_fps", 2.0))

        plan = analyze_video_reframe(media_path, sample_fps=sample_fps)
        plan_json = json.dumps(plan.model_dump())
        now = _utc_now()

        conn = get_db(resolved_db_path)
        try:
            conn.execute(
                """
                INSERT INTO reframe_plans (project_id, plan_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    plan_json = excluded.plan_json,
                    updated_at = excluded.updated_at
                """,
                (project_id, plan_json, now),
            )
            conn.commit()
        finally:
            conn.close()

        return {
            "project_id": project_id,
            "dominant_mode": plan.dominant_mode,
            "keyframe_count": len(plan.keyframes),
        }

    def _handle_batch_export(payload: dict[str, Any]) -> dict[str, Any]:
        batch_id = str(payload["batch_id"])
        project_id = str(payload["project_id"])
        clip_ids: list[str] = [str(cid) for cid in payload.get("clip_ids") or []]
        brief_text = str(payload.get("brief_text") or "")
        watermark_path = payload.get("watermark_path")
        enable_auto_sfx = bool(payload.get("enable_auto_sfx", False))
        enable_bgm_ducking = bool(payload.get("enable_bgm_ducking", False))
        enable_auto_bleep = bool(payload.get("enable_auto_bleep", False))
        enable_normalize = bool(payload.get("enable_normalize", False))
        enable_denoise = bool(payload.get("enable_denoise", False))
        batch_bgm_raw = payload.get("bgm_path")
        batch_bgm_path = (
            Path(str(batch_bgm_raw))
            if batch_bgm_raw and str(batch_bgm_raw).strip() and Path(str(batch_bgm_raw)).is_file()
            else None
        )
        job_id = job_queue.current_job_id()
        total_clips = max(1, len(clip_ids))

        def _update_batch(
            *,
            status: str,
            completed_clips: int | None = None,
            results: list[dict[str, Any]] | None = None,
        ) -> None:
            now = _utc_now()
            conn = get_db(resolved_db_path)
            try:
                fields = ["status = ?", "updated_at = ?"]
                params: list[Any] = [status, now]
                if completed_clips is not None:
                    fields.append("completed_clips = ?")
                    params.append(completed_clips)
                if results is not None:
                    fields.append("results_json = ?")
                    params.append(json.dumps(results, ensure_ascii=False))
                params.append(batch_id)
                conn.execute(
                    f"UPDATE batch_exports SET {', '.join(fields)} WHERE id = ?",
                    tuple(params),
                )
                conn.commit()
            finally:
                conn.close()

        _update_batch(status="running")
        if job_id:
            job_queue.update_progress(job_id, 0.05, "Preparing batch export")
        results: list[dict[str, Any]] = []
        try:
            starter_assets: list[dict[str, Any]] = []
            default_bgm_path: Path | None = batch_bgm_path
            if enable_auto_sfx or (enable_bgm_ducking and default_bgm_path is None):
                assets_dir = get_appdata_dir() / "assets"
                starter_assets = ensure_starter_pack(
                    assets_dir=assets_dir,
                    db_path=resolved_db_path,
                )
                if enable_bgm_ducking and default_bgm_path is None:
                    for asset in starter_assets:
                        if asset.get("category") == "bgm" and asset.get("file_path"):
                            default_bgm_path = Path(str(asset["file_path"]))
                            break

            conn = get_db(resolved_db_path)
            try:
                reframe_row = conn.execute(
                    "SELECT plan_json FROM reframe_plans WHERE project_id = ?",
                    (project_id,),
                ).fetchone()
                reframe_plan = (
                    json.loads(reframe_row["plan_json"])
                    if (reframe_row and reframe_row["plan_json"])
                    else None
                )
            finally:
                conn.close()

            env = check_environment()
            use_nvenc = bool(env.get("nvenc", False))

            llm_mode = vault.get_engine_modes().get("llm", "local").strip().lower()
            ai_client: AIClient | None = None
            if llm_mode == "local" and env.get("ollama_running", False):
                ai_client = AIClient(mode="local")
            elif llm_mode in ("gemini", "openai"):
                llm_key = vault.get_key(llm_mode)
                if llm_key:
                    ai_client = AIClient(mode=llm_mode, api_key=llm_key)

            export_dir = get_appdata_dir() / "renders" / project_id / f"batch_{batch_id}"
            export_dir.mkdir(parents=True, exist_ok=True)

            for idx, clip_id in enumerate(clip_ids):
                if job_id and job_queue.is_cancelled(job_id):
                    _update_batch(
                        status="cancelled",
                        completed_clips=len(results),
                        results=results,
                    )
                    return {
                        "batch_id": batch_id,
                        "project_id": project_id,
                        "completed_clips": len(results),
                        "total_clips": len(clip_ids),
                        "cancelled": True,
                    }

                conn = get_db(resolved_db_path)
                try:
                    state = _load_studio_clip_state(conn, clip_id)
                finally:
                    conn.close()

                media_path_str = state.get("media_path")
                if not media_path_str:
                    raise RuntimeError(f"Clip '{clip_id}' has no source media path.")

                clip_start = float(state["start_sec"])
                clip_end = float(state["end_sec"])
                edit_state = state["edit_state"]
                effective_watermark = watermark_path or edit_state.get("watermark_path")
                clip_sd_opts = edit_state.get("sound_design_options")
                clip_bgm_raw = (
                    clip_sd_opts.get("bgm_path")
                    if isinstance(clip_sd_opts, dict)
                    else None
                )
                effective_bgm_path: Path | None = (
                    Path(str(clip_bgm_raw))
                    if clip_bgm_raw and str(clip_bgm_raw).strip() and Path(str(clip_bgm_raw)).is_file()
                    else default_bgm_path
                )
                raw_vo = state.get("voiceover_path")
                vo_path = (
                    Path(str(raw_vo))
                    if raw_vo and str(raw_vo).strip() and Path(str(raw_vo)).is_file()
                    else None
                )
                allow_empty_words = (
                    state.get("project_type") == "affiliate" and len(state["words"]) == 0
                )

                bleep_items: list[dict[str, Any]] = []
                if enable_auto_bleep:
                    compliance = check_clip_compliance(
                        clip=state,
                        brief_text=brief_text,
                        words=state["words"],
                        watermark_path=effective_watermark,
                    )
                    bleep_items = compliance["bleep_ranges"]

                clip_enable_normalize = enable_normalize or (
                    bool(clip_sd_opts.get("enable_normalize", False))
                    if isinstance(clip_sd_opts, dict)
                    else False
                )
                clip_enable_denoise = enable_denoise or (
                    bool(clip_sd_opts.get("enable_denoise", False))
                    if isinstance(clip_sd_opts, dict)
                    else False
                )

                sound_design_options: dict[str, Any] = {
                    "enable_auto_sfx": enable_auto_sfx,
                    "enable_bgm_ducking": enable_bgm_ducking,
                    "enable_auto_bleep": enable_auto_bleep,
                    "enable_normalize": clip_enable_normalize,
                    "enable_denoise": clip_enable_denoise,
                }
                if effective_bgm_path is not None:
                    sound_design_options["bgm_path"] = str(effective_bgm_path)

                clip_edit_state: dict[str, Any] = {
                    "subtitle_preset": state["subtitle_preset"],
                    "overlays": state["overlays"],
                    "watermark_path": effective_watermark,
                }
                if "lottie_overlays" in edit_state:
                    clip_edit_state["lottie_overlays"] = state["lottie_overlays"]
                if "broll_cutaways" in edit_state:
                    clip_edit_state["broll_cutaways"] = state["broll_cutaways"]

                render_props = build_render_props(
                    clip={
                        "id": state["id"],
                        "start_sec": clip_start,
                        "end_sec": clip_end,
                        "teaser_start_sec": state["teaser_start_sec"],
                        "teaser_end_sec": state["teaser_end_sec"],
                        "animation_cues": state["animation_cues"],
                        "edit_state": clip_edit_state,
                    },
                    media_path=Path(str(media_path_str)),
                    words=state["words"],
                    watermark_path=effective_watermark,
                    reframe_plan=reframe_plan,
                    sound_design_options=sound_design_options,
                    bleep_ranges=bleep_items if enable_auto_bleep else None,
                    allow_empty_words=allow_empty_words,
                )

                output_segments = render_props["segments"]

                rel_bleep_ranges: list[tuple[float, float]] = []
                if enable_auto_bleep:
                    for item in bleep_items:
                        rel_bleep_ranges.extend(
                            map_source_range_to_output_ranges(
                                float(item["start_sec"]),
                                float(item["end_sec"]),
                                output_segments,
                            )
                        )

                rel_speech_ranges: list[tuple[float, float]] = []
                cursor = 0.0
                for seg in output_segments:
                    seg_dur = float(seg["endSec"]) - float(seg["startSec"])
                    if seg_dur > 0.0:
                        rel_speech_ranges.append(
                            (round(cursor, 3), round(cursor + seg_dur, 3))
                        )
                        cursor += seg_dur

                sfx_events = (
                    build_sfx_events_from_overlays(
                        state["overlays"],
                        starter_assets,
                        clip_start=clip_start,
                        segments=output_segments,
                    )
                    if enable_auto_sfx
                    else []
                )

                props_path = export_dir / f"{clip_id}.props.json"
                output_path = export_dir / f"{clip_id}.mp4"
                props_path.write_text(
                    json.dumps(render_props, indent=2),
                    encoding="utf-8",
                )

                render_result = render_clip_with_fallback(
                    props_path=props_path,
                    output_path=output_path,
                    use_nvenc=use_nvenc,
                )
                final_mp4 = Path(render_result["output_path"])

                if (
                    enable_auto_sfx
                    or enable_bgm_ducking
                    or enable_auto_bleep
                    or clip_enable_normalize
                    or clip_enable_denoise
                    or effective_bgm_path is not None
                    or vo_path is not None
                ):
                    batch_mastering_kwargs: dict[str, Any] = {}
                    if clip_enable_normalize:
                        batch_mastering_kwargs["enable_normalize"] = True
                    if clip_enable_denoise:
                        batch_mastering_kwargs["enable_denoise"] = True
                    final_mp4 = post_process_rendered_audio(
                        rendered_path=final_mp4,
                        speech_ranges=rel_speech_ranges,
                        sfx_events=sfx_events,
                        bleep_ranges=rel_bleep_ranges,
                        bgm_path=effective_bgm_path,
                        voiceover_path=vo_path,
                        **batch_mastering_kwargs,
                    )

                transcript_text = " ".join(
                    str(w.get("word") or "")
                    for w in state["words"]
                    if not bool(w.get("deleted", False))
                ).strip()
                metadata = generate_auto_post_metadata(
                    clip=state,
                    brief_text=brief_text,
                    transcript_text=transcript_text,
                    ai=ai_client,
                )
                meta_json_path, meta_txt_path = write_metadata_sidecars(
                    final_mp4,
                    metadata,
                )

                now = _utc_now()
                conn = get_db(resolved_db_path)
                try:
                    conn.execute(
                        """
                        UPDATE clips
                        SET output_path = ?, status = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (str(final_mp4), "rendered", now, clip_id),
                    )
                    conn.commit()
                finally:
                    conn.close()

                results.append(
                    {
                        "clip_id": clip_id,
                        "mp4_path": str(final_mp4),
                        "metadata_json_path": str(meta_json_path),
                        "metadata_txt_path": str(meta_txt_path),
                        "metadata": metadata,
                    }
                )
                _update_batch(
                    status="running",
                    completed_clips=len(results),
                    results=results,
                )
                if job_id:
                    job_queue.update_progress(
                        job_id,
                        (idx + 1) / total_clips,
                        f"Completed clip {idx + 1}/{total_clips}",
                    )

            _update_batch(
                status="completed",
                completed_clips=len(results),
                results=results,
            )
            return {
                "batch_id": batch_id,
                "project_id": project_id,
                "completed_clips": len(results),
                "total_clips": len(clip_ids),
            }
        except Exception:
            _update_batch(
                status="failed",
                completed_clips=len(results),
                results=results,
            )
            raise

    def _handle_affiliate_generate_video(payload: dict[str, Any]) -> dict[str, Any]:
        project_id = str(payload["project_id"])
        scene_number = int(payload["scene_number"])
        prompt_en = str(payload["prompt_en"])
        negative_prompt = str(payload.get("negative_prompt") or "")
        provider: Literal["fal", "veo", "local_kenburns"] = payload["provider"]
        duration_sec = int(payload.get("duration_sec") or 5)
        ref_path_raw = payload.get("reference_image_path")
        ref_path = Path(str(ref_path_raw)) if ref_path_raw else None

        job_id = job_queue.current_job_id()
        if job_id:
            job_queue.update_progress(job_id, 0.15, f"Rendering scene {scene_number} via {provider}")

        api_key = ""
        if provider != "local_kenburns":
            key_provider = "fal" if provider == "fal" else "gemini"
            api_key = vault.get_key(key_provider) or ""
            if not api_key:
                raise RuntimeError(f"API key for '{key_provider}' is not configured.")

        output_path = (
            get_appdata_dir()
            / "generated_videos"
            / project_id
            / f"scene_{scene_number}.mp4"
        )

        result = generate_scene_video(
            prompt_en=prompt_en,
            negative_prompt=negative_prompt,
            output_path=output_path,
            provider=provider,
            api_key=api_key,
            reference_image_path=ref_path,
            duration_sec=duration_sec,
            scene_number=scene_number,
        )
        if job_id:
            job_queue.update_progress(job_id, 0.9, f"Saved scene {scene_number} video")

        return {
            "project_id": project_id,
            "scene_number": scene_number,
            **result,
        }

    job_queue.register_handler("clipper_ingest_url", _handle_clipper_ingest_url)
    job_queue.register_handler("clipper_transcribe", _handle_clipper_transcribe)
    job_queue.register_handler("clipper_analyze", _handle_clipper_analyze)
    job_queue.register_handler("clipper_reframe", _handle_clipper_reframe)
    job_queue.register_handler("affiliate_grounding", _handle_affiliate_grounding)
    job_queue.register_handler("affiliate_hooks", _handle_affiliate_hooks)
    job_queue.register_handler("affiliate_blueprint", _handle_affiliate_blueprint)
    job_queue.register_handler("affiliate_generate_video", _handle_affiliate_generate_video)
    job_queue.register_handler("studio_render", _handle_studio_render)
    job_queue.register_handler("batch_export", _handle_batch_export)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db(resolved_db_path)
        job_queue.start()
        try:
            yield
        finally:
            job_queue.stop()

    app = FastAPI(
        title="Reelo Desktop Engine",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.db_path = resolved_db_path
    app.state.job_queue = job_queue
    app.state.vault = vault

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
        ],
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health/ping")
    def health_ping() -> dict[str, str]:
        return {"status": "ok", "service": "reelo-engine"}

    @app.get("/api/health/environment")
    def health_environment() -> dict[str, Any]:
        return check_environment()

    @app.post("/api/health/ollama/pull")
    def health_ollama_pull(payload: OllamaPullRequest) -> dict[str, Any]:
        try:
            return pull_ollama_model(payload.model)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/settings")
    def get_settings(request: Request) -> dict[str, Any]:
        vault_inst: SecretVault = request.app.state.vault
        return {
            "modes": vault_inst.get_engine_modes(),
            "configured_providers": vault_inst.list_configured_providers(),
        }

    @app.put("/api/settings/modes")
    def update_settings_modes(
        payload: dict[str, str],
        request: Request,
    ) -> dict[str, Any]:
        vault_inst: SecretVault = request.app.state.vault
        try:
            updated = vault_inst.set_engine_modes(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "modes": updated,
            "configured_providers": vault_inst.list_configured_providers(),
        }

    @app.put("/api/settings/keys")
    def update_settings_key(
        payload: ApiKeyUpdate,
        request: Request,
    ) -> dict[str, Any]:
        vault_inst: SecretVault = request.app.state.vault
        try:
            vault_inst.set_key(payload.provider, payload.api_key)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        configured = vault_inst.list_configured_providers()
        return {
            "provider": payload.provider,
            "configured": configured[payload.provider],
            "configured_providers": configured,
        }

    @app.get("/api/projects")
    def list_projects(request: Request) -> list[dict[str, Any]]:
        conn = get_db(request.app.state.db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM projects ORDER BY created_at DESC"
            ).fetchall()
            return [_row_to_project(row) for row in rows]
        finally:
            conn.close()

    @app.post("/api/projects", status_code=201)
    def create_project(payload: ProjectCreate, request: Request) -> dict[str, Any]:
        project_id = str(uuid.uuid4())
        now = _utc_now()
        conn = get_db(request.app.state.db_path)
        try:
            conn.execute(
                """
                INSERT INTO projects (
                    id, name, type, source_url, source_path,
                    status, metadata_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project_id,
                    payload.name,
                    payload.type,
                    payload.source_url,
                    payload.source_path,
                    "created",
                    json.dumps(payload.metadata),
                    now,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
            return _row_to_project(row)
        finally:
            conn.close()

    @app.delete("/api/projects/{project_id}")
    def delete_project(project_id: str, request: Request) -> dict[str, Any]:
        conn = get_db(request.app.state.db_path)
        try:
            existing = conn.execute(
                "SELECT id FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if existing is None:
                raise HTTPException(status_code=404, detail="Project not found")
            conn.execute("DELETE FROM batch_exports WHERE project_id = ?", (project_id,))
            conn.execute("DELETE FROM affiliate_items WHERE project_id = ?", (project_id,))
            conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            conn.commit()
            return {"deleted": True, "id": project_id}
        finally:
            conn.close()

    @app.get("/api/jobs")
    def list_jobs(request: Request) -> list[dict[str, Any]]:
        return request.app.state.job_queue.list_jobs()

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str, request: Request) -> dict[str, Any]:
        job = request.app.state.job_queue.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return job

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str, request: Request) -> dict[str, Any]:
        try:
            return request.app.state.job_queue.cancel_job(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Job not found") from exc

    @app.get("/api/brief-presets")
    def brief_presets_list(request: Request) -> dict[str, Any]:
        conn = get_db(request.app.state.db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM brief_presets ORDER BY created_at DESC"
            ).fetchall()
            return {"presets": [_row_to_brief_preset(r) for r in rows]}
        finally:
            conn.close()

    @app.post("/api/brief-presets", status_code=201)
    def brief_presets_create(
        payload: BriefPresetCreate,
        request: Request,
    ) -> dict[str, Any]:
        preset_id = str(uuid.uuid4())
        now = _utc_now()
        conn = get_db(request.app.state.db_path)
        try:
            conn.execute(
                """
                INSERT INTO brief_presets (
                    id, name, brief_text, clip_count, min_sec, max_sec,
                    hook_style, allow_hook_reorder, banned_words_json,
                    watermark_path, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    preset_id,
                    payload.name.strip(),
                    payload.brief_text.strip(),
                    payload.clip_count,
                    payload.min_sec,
                    payload.max_sec,
                    payload.hook_style.strip() or "Edukatif/Fakta Mengejutkan",
                    1 if payload.allow_hook_reorder else 0,
                    json.dumps([w.strip() for w in payload.banned_words if w.strip()]),
                    payload.watermark_path.strip() if payload.watermark_path and payload.watermark_path.strip() else None,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM brief_presets WHERE id = ?",
                (preset_id,),
            ).fetchone()
            return _row_to_brief_preset(row)
        finally:
            conn.close()

    @app.delete("/api/brief-presets/{preset_id}")
    def brief_presets_delete(preset_id: str, request: Request) -> dict[str, Any]:
        conn = get_db(request.app.state.db_path)
        try:
            cur = conn.execute(
                "DELETE FROM brief_presets WHERE id = ?",
                (preset_id,),
            )
            conn.commit()
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Brief preset not found")
            return {"deleted": True, "id": preset_id}
        finally:
            conn.close()

    @app.get("/api/brand-profiles")
    def brand_profiles_list(request: Request) -> dict[str, Any]:
        conn = get_db(request.app.state.db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM brand_profiles ORDER BY created_at DESC"
            ).fetchall()
            return {"profiles": [_row_to_brand_profile(r) for r in rows]}
        finally:
            conn.close()

    @app.post("/api/brand-profiles", status_code=201)
    def brand_profiles_create(
        payload: BrandProfileCreate,
        request: Request,
    ) -> dict[str, Any]:
        profile_id = str(uuid.uuid4())
        now = _utc_now()
        subtitle_preset = payload.subtitle_preset.strip() or DEFAULT_SUBTITLE_PRESET
        if subtitle_preset not in SUPPORTED_SUBTITLE_PRESETS:
            subtitle_preset = DEFAULT_SUBTITLE_PRESET
        conn = get_db(request.app.state.db_path)
        try:
            conn.execute(
                """
                INSERT INTO brand_profiles (
                    id, name, watermark_path, subtitle_preset,
                    default_hashtags, default_cta, bgm_path, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    profile_id,
                    payload.name.strip(),
                    payload.watermark_path.strip() if payload.watermark_path and payload.watermark_path.strip() else None,
                    subtitle_preset,
                    payload.default_hashtags.strip(),
                    payload.default_cta.strip(),
                    payload.bgm_path.strip() if payload.bgm_path and payload.bgm_path.strip() else None,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM brand_profiles WHERE id = ?",
                (profile_id,),
            ).fetchone()
            return _row_to_brand_profile(row)
        finally:
            conn.close()

    @app.delete("/api/brand-profiles/{profile_id}")
    def brand_profiles_delete(profile_id: str, request: Request) -> dict[str, Any]:
        conn = get_db(request.app.state.db_path)
        try:
            cur = conn.execute(
                "DELETE FROM brand_profiles WHERE id = ?",
                (profile_id,),
            )
            conn.commit()
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Brand profile not found")
            return {"deleted": True, "id": profile_id}
        finally:
            conn.close()

    @app.get("/api/clipper/cookies")
    def clipper_get_cookies() -> dict[str, Any]:
        cookies_file = _get_cookies_file()
        return inspect_cookies_file(cookies_file)

    @app.post("/api/clipper/cookies")
    def clipper_upload_cookies(file: UploadFile = File(...)) -> dict[str, Any]:
        safe_name = Path(file.filename or "").name
        if not safe_name.lower().endswith(".txt"):
            try:
                file.file.close()
            except Exception:
                pass
            raise HTTPException(
                status_code=400,
                detail="File cookies harus berformat .txt (Netscape cookies.txt).",
            )
        cookies_file = _get_cookies_file()
        cookies_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            content = file.file.read(5 * 1024 * 1024 + 1)
            if len(content) > 5 * 1024 * 1024:
                raise HTTPException(
                    status_code=400,
                    detail="Ukuran file cookies maksimal 5 MB.",
                )
            cookies_file.write_bytes(content)
        finally:
            try:
                file.file.close()
            except Exception:
                pass
        return inspect_cookies_file(cookies_file)

    @app.delete("/api/clipper/cookies")
    def clipper_delete_cookies() -> dict[str, Any]:
        cookies_file = _get_cookies_file()
        if cookies_file.exists():
            cookies_file.unlink(missing_ok=True)
        return inspect_cookies_file(cookies_file)

    @app.post("/api/clipper/ingest/url")
    def clipper_ingest_url(
        payload: ClipperIngestUrlRequest,
        request: Request,
    ) -> dict[str, str]:
        conn = get_db(request.app.state.db_path)
        try:
            row = conn.execute(
                "SELECT id FROM projects WHERE id = ?",
                (payload.project_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Project not found")
        finally:
            conn.close()

        job_id = request.app.state.job_queue.enqueue(
            "clipper_ingest_url",
            {
                "project_id": payload.project_id,
                "url": payload.url,
                "cookies_from_browser": payload.cookies_from_browser,
            },
            requires_gpu=False,
        )
        return {"job_id": job_id}

    @app.post("/api/clipper/ingest/upload")
    def clipper_ingest_upload(
        request: Request,
        project_id: str = Form(...),
        file: UploadFile = File(...),
    ) -> dict[str, Any]:
        safe_name = Path(file.filename or "").name
        try:
            validate_media_extension(Path(safe_name))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        conn = get_db(request.app.state.db_path)
        try:
            row = conn.execute(
                "SELECT id, metadata_json FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Project not found")
            existing_meta = (
                json.loads(row["metadata_json"]) if row["metadata_json"] else {}
            )
        finally:
            conn.close()

        media_dir = get_appdata_dir() / "media" / project_id
        media_dir.mkdir(parents=True, exist_ok=True)
        dest_path = media_dir / safe_name
        try:
            with dest_path.open("wb") as out_fh:
                shutil.copyfileobj(file.file, out_fh)
        finally:
            file.file.close()

        try:
            meta = probe_media_metadata(dest_path)
        except Exception as exc:
            dest_path.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        now = _utc_now()
        existing_meta.update(
            {
                "filename": safe_name,
                "duration": meta["duration"],
                "width": meta["width"],
                "height": meta["height"],
                "fps": meta["fps"],
            }
        )

        conn = get_db(request.app.state.db_path)
        try:
            conn.execute(
                """
                UPDATE projects
                SET source_path = ?, status = ?, metadata_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    str(dest_path),
                    "ingested",
                    json.dumps(existing_meta),
                    now,
                    project_id,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        return {
            "project_id": project_id,
            "media_path": str(dest_path),
            "filename": safe_name,
            "duration": meta["duration"],
            "width": meta["width"],
            "height": meta["height"],
            "fps": meta["fps"],
        }

    @app.post("/api/clipper/projects/{project_id}/transcribe")
    def clipper_transcribe_project(
        project_id: str,
        request: Request,
        payload: ClipperTranscribeRequest | None = Body(default=None),
    ) -> dict[str, str]:
        conn = get_db(request.app.state.db_path)
        try:
            row = conn.execute(
                "SELECT id, source_path FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Project not found")
            source_path = row["source_path"]
        finally:
            conn.close()

        if not source_path:
            raise HTTPException(
                status_code=400,
                detail="Project does not have an ingested media file yet.",
            )

        vault_inst: SecretVault = request.app.state.vault
        mode = (
            payload.mode
            if payload is not None and payload.mode
            else vault_inst.get_engine_modes().get("stt", "local")
        ).strip().lower()
        if mode not in SUPPORTED_STT_MODES:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported STT mode: '{mode}'.",
            )
        model_size = payload.model_size if payload is not None else "medium"
        requires_gpu = mode == "local"

        job_id = request.app.state.job_queue.enqueue(
            "clipper_transcribe",
            {
                "project_id": project_id,
                "media_path": source_path,
                "mode": mode,
                "model_size": model_size,
            },
            requires_gpu=requires_gpu,
        )
        return {"job_id": job_id}

    @app.get("/api/clipper/projects/{project_id}/transcript", response_model=TranscriptResult)
    def clipper_get_transcript(
        project_id: str,
        request: Request,
    ) -> TranscriptResult:
        conn = get_db(request.app.state.db_path)
        try:
            row = conn.execute(
                """
                SELECT language, duration, full_text, words_json
                FROM transcripts
                WHERE project_id = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (project_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Transcript not found")
            raw_words = json.loads(row["words_json"]) if row["words_json"] else []
            words = [WordTimestamp(**item) for item in raw_words]
            return TranscriptResult(
                language=row["language"],
                duration=float(row["duration"]),
                words=words,
                full_text=row["full_text"],
            )
        finally:
            conn.close()

    @app.post("/api/clipper/projects/{project_id}/analyze")
    def clipper_analyze_project(
        project_id: str,
        payload: BriefRequest,
        request: Request,
    ) -> dict[str, str]:
        conn = get_db(request.app.state.db_path)
        try:
            proj_row = conn.execute(
                "SELECT id FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if proj_row is None:
                raise HTTPException(status_code=404, detail="Project not found")

            tr_row = conn.execute(
                "SELECT id FROM transcripts WHERE project_id = ? LIMIT 1",
                (project_id,),
            ).fetchone()
            if tr_row is None:
                raise HTTPException(
                    status_code=400,
                    detail="Project does not have a transcript yet.",
                )
        finally:
            conn.close()

        vault_inst: SecretVault = request.app.state.vault
        mode = vault_inst.get_engine_modes().get("llm", "local").strip().lower()
        requires_gpu = mode == "local"

        job_id = request.app.state.job_queue.enqueue(
            "clipper_analyze",
            {
                "project_id": project_id,
                "brief": payload.model_dump(),
                "mode": mode,
            },
            requires_gpu=requires_gpu,
        )
        return {"job_id": job_id}

    @app.get("/api/clipper/projects/{project_id}/clips")
    def clipper_list_clips(
        project_id: str,
        request: Request,
    ) -> list[dict[str, Any]]:
        conn = get_db(request.app.state.db_path)
        try:
            proj_row = conn.execute(
                "SELECT id FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if proj_row is None:
                raise HTTPException(status_code=404, detail="Project not found")

            rows = conn.execute(
                """
                SELECT *
                FROM clips
                WHERE project_id = ?
                ORDER BY brief_match_score DESC, viral_score DESC, created_at ASC
                """,
                (project_id,),
            ).fetchall()
            return [_row_to_clip(row) for row in rows]
        finally:
            conn.close()

    @app.post("/api/clipper/projects/{project_id}/reframe")
    def clipper_reframe_project(
        project_id: str,
        request: Request,
        payload: ClipperReframeRequest | None = Body(default=None),
    ) -> dict[str, str]:
        conn = get_db(request.app.state.db_path)
        try:
            row = conn.execute(
                "SELECT id, source_path FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Project not found")
            source_path = row["source_path"]
        finally:
            conn.close()

        if not source_path:
            raise HTTPException(
                status_code=400,
                detail="Project does not have an ingested media file yet.",
            )

        sample_fps = payload.sample_fps if payload is not None else 2.0
        job_id = request.app.state.job_queue.enqueue(
            "clipper_reframe",
            {
                "project_id": project_id,
                "media_path": source_path,
                "sample_fps": sample_fps,
            },
            requires_gpu=True,
        )
        return {"job_id": job_id}

    @app.get("/api/clipper/projects/{project_id}/reframe", response_model=ReframePlan)
    def clipper_get_reframe(
        project_id: str,
        request: Request,
    ) -> ReframePlan:
        conn = get_db(request.app.state.db_path)
        try:
            row = conn.execute(
                "SELECT plan_json FROM reframe_plans WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Reframe plan not found")
            return ReframePlan(**json.loads(row["plan_json"]))
        finally:
            conn.close()

    @app.get("/api/characters")
    def characters_list(request: Request) -> dict[str, Any]:
        conn = get_db(request.app.state.db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM character_profiles ORDER BY created_at DESC"
            ).fetchall()
            return {"characters": [_row_to_character(r) for r in rows]}
        finally:
            conn.close()

    @app.post("/api/characters", status_code=201)
    def characters_create(
        payload: CharacterProfileCreate,
        request: Request,
    ) -> dict[str, Any]:
        character_id = str(uuid.uuid4())
        now = _utc_now()
        conn = get_db(request.app.state.db_path)
        try:
            conn.execute(
                """
                INSERT INTO character_profiles (
                    id, name, persona_description, setting_description,
                    lighting_style, wardrobe_notes, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    character_id,
                    payload.name.strip(),
                    payload.persona_description.strip(),
                    payload.setting_description.strip(),
                    payload.lighting_style.strip(),
                    payload.wardrobe_notes.strip(),
                    now,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM character_profiles WHERE id = ?",
                (character_id,),
            ).fetchone()
            return _row_to_character(row)
        finally:
            conn.close()

    @app.delete("/api/characters/{character_id}")
    def characters_delete(character_id: str, request: Request) -> dict[str, Any]:
        conn = get_db(request.app.state.db_path)
        try:
            cur = conn.execute(
                "DELETE FROM character_profiles WHERE id = ?",
                (character_id,),
            )
            conn.commit()
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Character profile not found")
            return {"deleted": True, "id": character_id}
        finally:
            conn.close()

    @app.post("/api/affiliate/fetch-url", response_model=ProductMetadata)
    def affiliate_fetch_url(payload: AffiliateFetchUrlRequest) -> ProductMetadata:
        if payload.use_playwright:
            profile_dir = get_appdata_dir() / "browser_profile"
            scraped = scrape_product_with_playwright(
                payload.url,
                profile_dir=profile_dir,
            )
            reviews_list = [
                str(r).strip() for r in (scraped.get("reviews") or []) if str(r).strip()
            ]
            return ProductMetadata(
                status=scraped["status"],
                title=str(scraped.get("title") or ""),
                price=str(scraped.get("price") or ""),
                description=str(scraped.get("description") or ""),
                reviews_text="\n".join(reviews_list),
                source_url=payload.url,
                message=scraped.get("message"),
            )
        return fetch_product_metadata(payload.url)

    @app.post(
        "/api/affiliate/projects/{project_id}/review-mining",
        response_model=ReviewMiningResult,
    )
    def affiliate_review_mining(
        project_id: str,
        payload: AffiliateReviewMiningRequest,
        request: Request,
    ) -> ReviewMiningResult:
        conn = get_db(request.app.state.db_path)
        try:
            proj_row = conn.execute(
                "SELECT id, source_url FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if proj_row is None:
                raise HTTPException(status_code=404, detail="Project not found")

            item_row = conn.execute(
                "SELECT * FROM affiliate_items WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
                (project_id,),
            ).fetchone()
        finally:
            conn.close()

        effective_reviews_text = (payload.reviews_text or "").strip()
        target_url = (
            (item_row["source_url"] if item_row is not None else None)
            or proj_row["source_url"]
            or ""
        )

        if not effective_reviews_text and payload.use_playwright:
            if not target_url:
                return ReviewMiningResult(
                    status="manual_required",
                    message=(
                        "URL produk belum tersedia untuk scraping ulasan. "
                        "Masukkan URL produk atau tempel ulasan pembeli secara manual."
                    ),
                )
            scraped = scrape_product_with_playwright(
                str(target_url),
                profile_dir=get_appdata_dir() / "browser_profile",
            )
            if scraped["status"] == "manual_required":
                return ReviewMiningResult(
                    status="manual_required",
                    message=scraped.get("message"),
                )
            scraped_reviews = [
                str(r).strip() for r in (scraped.get("reviews") or []) if str(r).strip()
            ]
            if not scraped_reviews:
                return ReviewMiningResult(
                    status="manual_required",
                    message=(
                        "Halaman produk berhasil dibuka, namun tidak ada ulasan yang terbaca. "
                        "Silakan salin dan tempel ulasan pembeli secara manual."
                    ),
                )
            effective_reviews_text = "\n".join(scraped_reviews)

        if not effective_reviews_text and item_row is not None:
            _, existing_reviews_text = _parse_reviews(item_row["reviews_json"])
            effective_reviews_text = existing_reviews_text.strip()

        vault_inst: SecretVault = request.app.state.vault
        mode = vault_inst.get_engine_modes().get("llm", "local").strip().lower()
        ai_client: AIClient | None = None
        if mode == "local":
            ai_client = AIClient(mode="local")
        elif mode in ("gemini", "openai"):
            api_key = vault_inst.get_key(mode)
            if api_key:
                ai_client = AIClient(mode=mode, api_key=api_key)

        mining_result = mine_reviews_insights(effective_reviews_text, ai=ai_client)

        if mining_result.raw_reviews:
            reviews_json = json.dumps(mining_result.raw_reviews, ensure_ascii=False)
            now = _utc_now()
            conn = get_db(request.app.state.db_path)
            try:
                if item_row is not None:
                    conn.execute(
                        """
                        UPDATE affiliate_items
                        SET reviews_json = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (reviews_json, now, item_row["id"]),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO affiliate_items (
                            id, project_id, source_url, title, description, price,
                            reviews_json, photos_json, visual_grounding_json,
                            status, created_at, updated_at
                        )
                        VALUES (?, ?, ?, '', '', '', ?, '[]', '{}', ?, ?, ?)
                        """,
                        (
                            str(uuid.uuid4()),
                            project_id,
                            target_url or None,
                            reviews_json,
                            "draft",
                            now,
                            now,
                        ),
                    )
                conn.commit()
            finally:
                conn.close()

        return mining_result

    @app.post("/api/affiliate/compliance-check")
    def affiliate_compliance_check(
        payload: AffiliateComplianceRequest,
    ) -> dict[str, Any]:
        return check_affiliate_compliance(payload.script_text)

    @app.post("/api/affiliate/projects/{project_id}/item")
    def affiliate_upsert_item(
        project_id: str,
        payload: AffiliateItemUpsertRequest,
        request: Request,
    ) -> dict[str, Any]:
        if payload.reviews is not None:
            reviews_list = [str(r).strip() for r in payload.reviews if str(r).strip()]
        else:
            reviews_list = [
                line.strip()
                for line in payload.reviews_text.splitlines()
                if line.strip()
            ]
        reviews_json = json.dumps(reviews_list)
        now = _utc_now()

        conn = get_db(request.app.state.db_path)
        try:
            proj_row = conn.execute(
                "SELECT id FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if proj_row is None:
                raise HTTPException(status_code=404, detail="Project not found")

            existing = conn.execute(
                "SELECT id FROM affiliate_items WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
                (project_id,),
            ).fetchone()
            if existing is not None:
                item_id = existing["id"]
                conn.execute(
                    """
                    UPDATE affiliate_items
                    SET source_url = ?, title = ?, description = ?, price = ?,
                        reviews_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        payload.source_url,
                        payload.title,
                        payload.description,
                        payload.price,
                        reviews_json,
                        now,
                        item_id,
                    ),
                )
            else:
                item_id = str(uuid.uuid4())
                conn.execute(
                    """
                    INSERT INTO affiliate_items (
                        id, project_id, source_url, title, description, price,
                        reviews_json, photos_json, visual_grounding_json,
                        status, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, '[]', '{}', ?, ?, ?)
                    """,
                    (
                        item_id,
                        project_id,
                        payload.source_url,
                        payload.title,
                        payload.description,
                        payload.price,
                        reviews_json,
                        "draft",
                        now,
                        now,
                    ),
                )
            conn.commit()
            item_row = conn.execute(
                "SELECT * FROM affiliate_items WHERE id = ?",
                (item_id,),
            ).fetchone()
            latest_hooks = _load_latest_affiliate_hooks(conn, item_id)
            return _row_to_affiliate_item(item_row, hooks=latest_hooks)
        finally:
            conn.close()

    @app.post("/api/affiliate/projects/{project_id}/photos")
    def affiliate_upload_photos(
        project_id: str,
        request: Request,
        files: list[UploadFile] = File(...),
        auto_ground: bool = Form(default=False),
    ) -> dict[str, Any]:
        if not files or len(files) > MAX_PRODUCT_PHOTOS:
            _close_uploads(files)
            raise HTTPException(
                status_code=400,
                detail=f"Upload between 1 and {MAX_PRODUCT_PHOTOS} product photos.",
            )

        validated_files: list[tuple[UploadFile, str]] = []
        try:
            for upload in files:
                safe_name = Path(upload.filename or "").name
                if not safe_name:
                    raise ValueError("Uploaded file is missing a filename.")
                validate_photo_extension(Path(safe_name))
                validated_files.append((upload, safe_name))
        except ValueError as exc:
            _close_uploads(files)
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        conn = get_db(request.app.state.db_path)
        try:
            proj_row = conn.execute(
                "SELECT id FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if proj_row is None:
                _close_uploads(files)
                raise HTTPException(status_code=404, detail="Project not found")
        finally:
            conn.close()

        photos_dir = get_appdata_dir() / "affiliate" / project_id / "photos"
        photos_dir.mkdir(parents=True, exist_ok=True)
        saved_paths: list[str] = []
        for idx, (upload, safe_name) in enumerate(validated_files, start=1):
            dest_path = photos_dir / f"{idx:02d}_{safe_name}"
            try:
                with dest_path.open("wb") as out_fh:
                    shutil.copyfileobj(upload.file, out_fh)
            finally:
                upload.file.close()
            saved_paths.append(str(dest_path))

        now = _utc_now()
        photos_json = json.dumps(saved_paths)
        conn = get_db(request.app.state.db_path)
        try:
            existing = conn.execute(
                "SELECT id FROM affiliate_items WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
                (project_id,),
            ).fetchone()
            if existing is not None:
                item_id = existing["id"]
                conn.execute(
                    """
                    UPDATE affiliate_items
                    SET photos_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (photos_json, now, item_id),
                )
            else:
                item_id = str(uuid.uuid4())
                conn.execute(
                    """
                    INSERT INTO affiliate_items (
                        id, project_id, source_url, title, description, price,
                        reviews_json, photos_json, visual_grounding_json,
                        status, created_at, updated_at
                    )
                    VALUES (?, ?, NULL, '', '', '', '[]', ?, '{}', ?, ?, ?)
                    """,
                    (item_id, project_id, photos_json, "photos_uploaded", now, now),
                )
            conn.commit()
            item_row = conn.execute(
                "SELECT * FROM affiliate_items WHERE id = ?",
                (item_id,),
            ).fetchone()
            latest_hooks = _load_latest_affiliate_hooks(conn, item_id)
            item_dict = _row_to_affiliate_item(item_row, hooks=latest_hooks)
        finally:
            conn.close()

        job_id: str | None = None
        if auto_ground:
            vault_inst: SecretVault = request.app.state.vault
            mode = vault_inst.get_engine_modes().get("vision", "local").strip().lower()
            job_id = request.app.state.job_queue.enqueue(
                "affiliate_grounding",
                {
                    "project_id": project_id,
                    "item_id": item_id,
                    "photo_paths": saved_paths,
                    "mode": mode,
                },
                requires_gpu=(mode == "local"),
            )

        return {
            "project_id": project_id,
            "photos": saved_paths,
            "item": item_dict,
            "job_id": job_id,
        }

    @app.post("/api/affiliate/projects/{project_id}/grounding")
    def affiliate_grounding(
        project_id: str,
        request: Request,
    ) -> dict[str, str]:
        conn = get_db(request.app.state.db_path)
        try:
            item_row = _require_affiliate_item(conn, project_id)
            photos = json.loads(item_row["photos_json"]) if item_row["photos_json"] else []
            if not photos:
                raise HTTPException(
                    status_code=400,
                    detail="Upload at least 1 product photo before running Visual Grounding.",
                )
            item_id = item_row["id"]
        finally:
            conn.close()

        vault_inst: SecretVault = request.app.state.vault
        mode = vault_inst.get_engine_modes().get("vision", "local").strip().lower()
        job_id = request.app.state.job_queue.enqueue(
            "affiliate_grounding",
            {
                "project_id": project_id,
                "item_id": item_id,
                "photo_paths": photos,
                "mode": mode,
            },
            requires_gpu=(mode == "local"),
        )
        return {"job_id": job_id}

    @app.post("/api/affiliate/projects/{project_id}/hooks")
    def affiliate_hooks(
        project_id: str,
        request: Request,
    ) -> dict[str, str]:
        conn = get_db(request.app.state.db_path)
        try:
            item_row = _require_affiliate_item(conn, project_id)
            item_id = item_row["id"]
        finally:
            conn.close()

        vault_inst: SecretVault = request.app.state.vault
        mode = vault_inst.get_engine_modes().get("llm", "local").strip().lower()
        job_id = request.app.state.job_queue.enqueue(
            "affiliate_hooks",
            {
                "project_id": project_id,
                "item_id": item_id,
                "mode": mode,
            },
            requires_gpu=(mode == "local"),
        )
        return {"job_id": job_id}

    @app.post("/api/affiliate/projects/{project_id}/blueprint")
    def affiliate_blueprint(
        project_id: str,
        payload: AffiliateBlueprintRequest,
        request: Request,
    ) -> dict[str, str]:
        conn = get_db(request.app.state.db_path)
        try:
            item_row = _require_affiliate_item(conn, project_id)
            item_id = item_row["id"]
            if payload.character_id:
                char_row = conn.execute(
                    "SELECT id FROM character_profiles WHERE id = ?",
                    (payload.character_id,),
                ).fetchone()
                if char_row is None:
                    raise HTTPException(
                        status_code=404,
                        detail="Character profile not found",
                    )
        finally:
            conn.close()

        vault_inst: SecretVault = request.app.state.vault
        mode = vault_inst.get_engine_modes().get("llm", "local").strip().lower()
        job_payload: dict[str, Any] = {
            "project_id": project_id,
            "item_id": item_id,
            "chosen_hook": payload.chosen_hook,
            "video_style": payload.video_style,
            "target_generator": payload.target_generator,
            "mode": mode,
        }
        if payload.character_id:
            job_payload["character_id"] = payload.character_id

        job_id = request.app.state.job_queue.enqueue(
            "affiliate_blueprint",
            job_payload,
            requires_gpu=(mode == "local"),
        )
        return {"job_id": job_id}

    @app.post("/api/affiliate/projects/{project_id}/voiceover")
    def affiliate_voiceover(
        project_id: str,
        payload: AffiliateVoiceoverRequest,
        request: Request,
    ) -> dict[str, str]:
        conn = get_db(request.app.state.db_path)
        try:
            proj_row = conn.execute(
                "SELECT id FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if proj_row is None:
                raise HTTPException(status_code=404, detail="Project not found")
        finally:
            conn.close()

        vault_inst: SecretVault = request.app.state.vault
        mode = vault_inst.get_engine_modes().get("tts", "local").strip().lower()
        api_key = vault_inst.get_key("elevenlabs") if mode == "elevenlabs" else None
        resolved_voice = (
            payload.voice.strip()
            if payload.voice and payload.voice.strip()
            else DEFAULT_TTS_VOICE
        )
        output_path = (
            get_appdata_dir()
            / "affiliate"
            / project_id
            / "voiceover"
            / f"{uuid.uuid4().hex[:12]}.mp3"
        )

        try:
            saved_path = synthesize_voiceover(
                text=payload.text,
                output_path=output_path,
                mode=mode,
                voice=resolved_voice,
                api_key=api_key,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        return {
            "audio_path": str(saved_path),
            "mode": mode,
            "voice": resolved_voice,
        }

    @app.post("/api/affiliate/projects/{project_id}/generate-scene-video")
    def affiliate_generate_scene_video(
        project_id: str,
        payload: AffiliateGenerateVideoRequest,
        request: Request,
    ) -> dict[str, str]:
        conn = get_db(request.app.state.db_path)
        try:
            proj_row = conn.execute(
                "SELECT id FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if proj_row is None:
                raise HTTPException(status_code=404, detail="Project not found")

            reference_image_path: str | None = None
            item_row = conn.execute(
                """
                SELECT photos_json FROM affiliate_items
                WHERE project_id = ?
                ORDER BY updated_at DESC
                LIMIT 1
                """,
                (project_id,),
            ).fetchone()
            photos: list[Any] = (
                json.loads(item_row["photos_json"])
                if (item_row and item_row["photos_json"])
                else []
            )
            if isinstance(photos, list) and photos:
                if payload.reference_image_index is not None and payload.reference_image_index < len(photos):
                    reference_image_path = str(photos[payload.reference_image_index])
                elif payload.provider == "local_kenburns":
                    fallback_idx = (payload.scene_number - 1) % len(photos)
                    reference_image_path = str(photos[fallback_idx])
        finally:
            conn.close()

        if payload.provider == "local_kenburns":
            if not reference_image_path or not Path(reference_image_path).is_file():
                raise HTTPException(
                    status_code=400,
                    detail="Unggah minimal 1 foto produk di Langkah 1 untuk Render Lokal Gratis.",
                )
        else:
            vault_inst: SecretVault = request.app.state.vault
            key_provider = "fal" if payload.provider == "fal" else "gemini"
            api_key = vault_inst.get_key(key_provider)
            if not api_key:
                raise HTTPException(
                    status_code=400,
                    detail=f"API key for '{key_provider}' is not configured in Settings.",
                )

        job_id = request.app.state.job_queue.enqueue(
            "affiliate_generate_video",
            {
                "project_id": project_id,
                "scene_number": payload.scene_number,
                "prompt_en": payload.prompt_en,
                "negative_prompt": payload.negative_prompt,
                "provider": payload.provider,
                "reference_image_path": reference_image_path,
                "duration_sec": payload.duration_sec,
            },
            requires_gpu=payload.provider == "local_kenburns",
        )
        return {"job_id": job_id}

    @app.post("/api/affiliate/projects/{project_id}/send-to-studio")
    async def affiliate_send_to_studio(
        project_id: str,
        request: Request,
    ) -> dict[str, str]:
        conn = get_db(request.app.state.db_path)
        try:
            proj_row = conn.execute(
                "SELECT id, name FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if proj_row is None:
                raise HTTPException(status_code=404, detail="Project not found")
            project_name = str(proj_row["name"] or "Affiliate Clip")
        finally:
            conn.close()

        content_type = (request.headers.get("content-type") or "").lower()
        uploaded_files: list[UploadFile] = []
        raw_media_path: str | None = None
        raw_media_paths: list[str] = []
        voiceover_path: str | None = None
        title: str | None = None
        script_text = ""
        price_badge: str | None = None

        if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
            form = await request.form()
            for field_name in ("files", "file"):
                for item in form.getlist(field_name):
                    if hasattr(item, "file") and hasattr(item, "filename"):
                        if item.filename:
                            uploaded_files.append(item)  # type: ignore[arg-type]
                        else:
                            try:
                                item.file.close()
                            except Exception:
                                pass
            raw_media_path = (
                str(form.get("media_path")) if form.get("media_path") else None
            )
            voiceover_path = (
                str(form.get("voiceover_path")) if form.get("voiceover_path") else None
            )
            title = str(form.get("title")) if form.get("title") else None
            script_text = str(form.get("script_text") or "")
            price_badge = (
                str(form.get("price_badge")) if form.get("price_badge") else None
            )
        else:
            try:
                body = await request.json()
            except Exception as exc:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid JSON payload.",
                ) from exc
            if not isinstance(body, dict):
                raise HTTPException(
                    status_code=400,
                    detail="Request body must be a JSON object.",
                )
            raw_media_path = (
                str(body.get("media_path")) if body.get("media_path") else None
            )
            if isinstance(body.get("media_paths"), list):
                raw_media_paths = [
                    str(p).strip() for p in body["media_paths"] if isinstance(p, str) and p.strip()
                ]
            voiceover_path = (
                str(body.get("voiceover_path")) if body.get("voiceover_path") else None
            )
            title = str(body.get("title")) if body.get("title") else None
            script_text = str(body.get("script_text") or "")
            price_badge = (
                str(body.get("price_badge")) if body.get("price_badge") else None
            )

        saved_media_paths: list[str] = []
        if uploaded_files:
            validated_uploads: list[tuple[UploadFile, str]] = []
            try:
                for upload in uploaded_files:
                    safe_name = Path(upload.filename or "").name
                    if not safe_name:
                        raise ValueError("Uploaded file is missing a filename.")
                    validate_media_extension(Path(safe_name))
                    validated_uploads.append((upload, safe_name))
            except ValueError as exc:
                _close_uploads(uploaded_files)
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            media_dir = get_appdata_dir() / "media" / project_id
            media_dir.mkdir(parents=True, exist_ok=True)
            for idx, (upload, safe_name) in enumerate(validated_uploads, start=1):
                dest_path = media_dir / f"aff_{uuid.uuid4().hex[:8]}_{idx:02d}_{safe_name}"
                try:
                    with dest_path.open("wb") as out_fh:
                        shutil.copyfileobj(upload.file, out_fh)
                finally:
                    upload.file.close()
                saved_media_paths.append(str(dest_path))
        elif raw_media_paths:
            for item_path in raw_media_paths:
                candidate = Path(item_path)
                try:
                    validate_media_extension(candidate)
                except ValueError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
                if not candidate.is_file():
                    raise HTTPException(
                        status_code=400,
                        detail=f"Media file not found: {candidate}",
                    )
                saved_media_paths.append(str(candidate))
        elif raw_media_path and raw_media_path.strip():
            candidate = Path(raw_media_path.strip())
            try:
                validate_media_extension(candidate)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            if not candidate.is_file():
                raise HTTPException(
                    status_code=400,
                    detail=f"Media file not found: {candidate}",
                )
            saved_media_paths.append(str(candidate))
        else:
            raise HTTPException(
                status_code=400,
                detail="Provide at least one video upload or media_path.",
            )

        if len(saved_media_paths) >= 2:
            stitched_output = (
                get_appdata_dir()
                / "media"
                / project_id
                / f"stitched_{uuid.uuid4().hex[:8]}.mp4"
            )
            try:
                primary_media = stitch_video_clips(
                    [Path(p) for p in saved_media_paths],
                    stitched_output,
                )
            except Exception:
                primary_media = Path(saved_media_paths[0])
        else:
            primary_media = Path(saved_media_paths[0])
        probed_duration = 0.0
        try:
            meta = probe_media_metadata(primary_media)
            probed_duration = float(meta.get("duration") or 0.0)
        except RuntimeError:
            probed_duration = 0.0

        resolved_title = (title or "").strip() or project_name
        words, end_sec = _build_affiliate_words(script_text, probed_duration)

        overlays: list[dict[str, Any]] = []
        if price_badge and price_badge.strip():
            overlays.append(
                {
                    "id": f"affiliate-price-{uuid.uuid4().hex[:8]}",
                    "template": "PointCard",
                    "startSec": 0.0,
                    "durationSec": min(4.0, end_sec),
                    "title": resolved_title,
                    "value": price_badge.strip(),
                    "subtitle": "Cek Keranjang Kuning",
                    "accentColor": "#f43f5e",
                }
            )

        edit_state: dict[str, Any] = {
            "subtitle_preset": DEFAULT_SUBTITLE_PRESET,
            "overlays": overlays,
        }
        if words:
            edit_state["words"] = words
        if voiceover_path and voiceover_path.strip():
            edit_state["voiceover_path"] = voiceover_path.strip()
        if len(saved_media_paths) > 1:
            edit_state["extra_media_paths"] = saved_media_paths[1:]

        clip_id = str(uuid.uuid4())
        now = _utc_now()
        conn = get_db(request.app.state.db_path)
        try:
            conn.execute(
                """
                UPDATE projects
                SET source_path = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (str(primary_media), "studio_ready", now, project_id),
            )
            conn.execute(
                """
                INSERT INTO clips (
                    id, project_id, title, start_sec, end_sec,
                    brief_match_score, viral_score, reasoning,
                    animation_cues_json, edit_state_json, status,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, 100, 90, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clip_id,
                    project_id,
                    resolved_title,
                    0.0,
                    end_sec,
                    "Imported from Affiliate Studio",
                    json.dumps(overlays),
                    json.dumps(edit_state),
                    "draft",
                    now,
                    now,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        return {
            "clip_id": clip_id,
            "studio_url": f"/studio?clipId={clip_id}",
        }

    @app.get("/api/affiliate/projects/{project_id}")
    def affiliate_get_project(
        project_id: str,
        request: Request,
    ) -> dict[str, Any]:
        conn = get_db(request.app.state.db_path)
        try:
            proj_row = conn.execute(
                "SELECT id FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if proj_row is None:
                raise HTTPException(status_code=404, detail="Project not found")

            item_row = conn.execute(
                "SELECT * FROM affiliate_items WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
                (project_id,),
            ).fetchone()
            if item_row is None:
                return {
                    "project_id": project_id,
                    "item": None,
                    "blueprints": [],
                }

            bp_rows = conn.execute(
                """
                SELECT * FROM affiliate_blueprints
                WHERE item_id = ?
                ORDER BY created_at DESC
                """,
                (item_row["id"],),
            ).fetchall()
            blueprints = [_row_to_affiliate_blueprint(r) for r in bp_rows]
            latest_hooks: list[dict[str, Any]] = []
            for bp in blueprints:
                if bp["hooks"]:
                    latest_hooks = bp["hooks"]
                    break
            return {
                "project_id": project_id,
                "item": _row_to_affiliate_item(item_row, hooks=latest_hooks),
                "blueprints": blueprints,
            }
        finally:
            conn.close()

    @app.get("/api/studio/clips")
    def studio_list_clips(
        request: Request,
        limit: int = 50,
    ) -> dict[str, Any]:
        clamped_limit = max(1, min(200, int(limit)))
        conn = get_db(request.app.state.db_path)
        try:
            rows = conn.execute(
                """
                SELECT c.id AS clip_id, c.project_id, p.name AS project_title,
                       c.title, c.start_sec, c.end_sec,
                       c.brief_match_score, c.output_path AS render_output_path,
                       c.status, c.updated_at
                FROM clips c
                JOIN projects p ON p.id = c.project_id
                ORDER BY c.updated_at DESC, c.created_at DESC
                LIMIT ?
                """,
                (clamped_limit,),
            ).fetchall()
            clips = [
                {
                    "clip_id": row["clip_id"],
                    "project_id": row["project_id"],
                    "project_title": row["project_title"],
                    "title": row["title"],
                    "start_sec": float(row["start_sec"]),
                    "end_sec": float(row["end_sec"]),
                    "brief_match_score": int(row["brief_match_score"]),
                    "render_output_path": row["render_output_path"],
                    "status": row["status"],
                    "updated_at": row["updated_at"],
                }
                for row in rows
            ]
            return {"clips": clips}
        finally:
            conn.close()

    @app.get("/api/studio/clips/{clip_id}")
    def studio_get_clip(
        clip_id: str,
        request: Request,
    ) -> dict[str, Any]:
        conn = get_db(request.app.state.db_path)
        try:
            state = _load_studio_clip_state(conn, clip_id)
            return {
                "id": state["id"],
                "clip_id": state["clip_id"],
                "project_id": state["project_id"],
                "title": state["title"],
                "start_sec": state["start_sec"],
                "end_sec": state["end_sec"],
                "words": state["words"],
                "subtitle_preset": state["subtitle_preset"],
                "overlays": state["overlays"],
                "lottie_overlays": state["lottie_overlays"],
                "broll_cutaways": state["broll_cutaways"],
                "kinetic_theme": state["kinetic_theme"],
                "kinetic_beats": state["kinetic_beats"],
                "enable_color_grade": state["enable_color_grade"],
                "render_fps": state["render_fps"],
                "watermark_path": state["edit_state"].get("watermark_path"),
                "sound_design_options": state["edit_state"].get("sound_design_options"),
                "voiceover_path": state["voiceover_path"],
                "media_path": state["media_path"],
                "render_output_path": state["render_output_path"],
                "status": state["status"],
                "updated_at": state["updated_at"],
            }
        finally:
            conn.close()

    @app.put("/api/studio/clips/{clip_id}")
    def studio_update_clip(
        clip_id: str,
        payload: StudioClipUpdateRequest,
        request: Request,
    ) -> dict[str, Any]:
        conn = get_db(request.app.state.db_path)
        try:
            state = _load_studio_clip_state(conn, clip_id)
            edit_state = dict(state["edit_state"])

            if payload.words is not None:
                edit_state["words"] = [
                    _normalize_studio_word(w.model_dump()) for w in payload.words
                ]
            if payload.subtitle_preset is not None:
                edit_state["subtitle_preset"] = payload.subtitle_preset
            if payload.overlays is not None:
                edit_state["overlays"] = normalize_overlays(
                    [ov.model_dump() for ov in payload.overlays]
                )
            if payload.watermark_path is not None:
                cleaned_wm = payload.watermark_path.strip()
                if cleaned_wm:
                    edit_state["watermark_path"] = cleaned_wm
                else:
                    edit_state.pop("watermark_path", None)
            if payload.sound_design_options is not None:
                edit_state["sound_design_options"] = payload.sound_design_options
            if payload.lottie_overlays is not None:
                edit_state["lottie_overlays"] = normalize_lottie_overlays(
                    [item.model_dump() for item in payload.lottie_overlays]
                )
            if payload.broll_cutaways is not None:
                edit_state["broll_cutaways"] = normalize_broll_cutaways(
                    [item.model_dump() for item in payload.broll_cutaways]
                )
            if payload.kinetic_theme is not None:
                cleaned_theme = payload.kinetic_theme.strip()
                if cleaned_theme:
                    if cleaned_theme not in KINETIC_THEMES:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Unsupported kinetic_theme '{cleaned_theme}'. Allowed: {', '.join(KINETIC_THEMES)}",
                        )
                    edit_state["kinetic_theme"] = cleaned_theme
                else:
                    edit_state.pop("kinetic_theme", None)
            if payload.kinetic_beats is not None:
                edit_state["kinetic_beats"] = normalize_kinetic_beats(payload.kinetic_beats)
            if payload.enable_color_grade is not None:
                edit_state["enable_color_grade"] = bool(payload.enable_color_grade)
            if payload.render_fps is not None:
                edit_state["render_fps"] = int(payload.render_fps)

            now = _utc_now()
            conn.execute(
                """
                UPDATE clips
                SET edit_state_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (json.dumps(edit_state), now, clip_id),
            )
            conn.commit()
            updated = _load_studio_clip_state(conn, clip_id)
            return {
                "id": updated["id"],
                "clip_id": updated["clip_id"],
                "project_id": updated["project_id"],
                "title": updated["title"],
                "start_sec": updated["start_sec"],
                "end_sec": updated["end_sec"],
                "words": updated["words"],
                "subtitle_preset": updated["subtitle_preset"],
                "overlays": updated["overlays"],
                "lottie_overlays": updated["lottie_overlays"],
                "broll_cutaways": updated["broll_cutaways"],
                "kinetic_theme": updated["kinetic_theme"],
                "kinetic_beats": updated["kinetic_beats"],
                "enable_color_grade": updated["enable_color_grade"],
                "render_fps": updated["render_fps"],
                "watermark_path": updated["edit_state"].get("watermark_path"),
                "sound_design_options": updated["edit_state"].get("sound_design_options"),
                "voiceover_path": updated["voiceover_path"],
                "media_path": updated["media_path"],
                "render_output_path": updated["render_output_path"],
                "status": updated["status"],
                "updated_at": updated["updated_at"],
            }
        finally:
            conn.close()

    @app.post("/api/studio/clips/{clip_id}/kinetic-direct")
    def studio_kinetic_direct(
        clip_id: str,
        request: Request,
        payload: StudioKineticDirectRequest = Body(default_factory=StudioKineticDirectRequest),
    ) -> dict[str, Any]:
        theme = (payload.theme or "green_smooth_bounce").strip()
        if theme not in KINETIC_THEMES:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported kinetic theme '{theme}'. Allowed: {', '.join(KINETIC_THEMES)}",
            )

        conn = get_db(request.app.state.db_path)
        try:
            state = _load_studio_clip_state(conn, clip_id)
            edit_state = dict(state["edit_state"])

            vault_inst: SecretVault = request.app.state.vault
            ai_mode = vault_inst.get_engine_modes().get("llm", "local").strip().lower()
            ai_client: AIClient | None = None
            try:
                if ai_mode in ("gemini", "openai"):
                    api_key = vault_inst.get_key(ai_mode)
                    if api_key:
                        ai_client = AIClient(mode=ai_mode, api_key=api_key)
                elif ai_mode == "local":
                    ai_client = AIClient(mode="local")
            except ValueError:
                ai_client = None

            beats = direct_kinetic_storyboard(
                words=state["words"],
                clip_start=state["start_sec"],
                clip_end=state["end_sec"],
                brief_text=payload.brief_text,
                theme=theme,
                ai=ai_client,
            )

            edit_state["kinetic_theme"] = theme
            edit_state["kinetic_beats"] = beats
            edit_state["render_fps"] = 60
            edit_state["enable_color_grade"] = True

            now = _utc_now()
            conn.execute(
                """
                UPDATE clips
                SET edit_state_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (json.dumps(edit_state), now, clip_id),
            )
            conn.commit()
            return {
                "kinetic_theme": theme,
                "kinetic_beats": beats,
                "render_fps": 60,
                "enable_color_grade": True,
            }
        finally:
            conn.close()

    @app.post("/api/studio/clips/{clip_id}/render")
    def studio_render_clip(
        clip_id: str,
        request: Request,
    ) -> dict[str, str]:
        conn = get_db(request.app.state.db_path)
        try:
            state = _load_studio_clip_state(conn, clip_id)
        finally:
            conn.close()

        allow_empty_words = (
            state.get("project_type") == "affiliate" and len(state["words"]) == 0
        )
        try:
            build_active_segments(
                state["words"],
                state["start_sec"],
                state["end_sec"],
                allow_empty_words=allow_empty_words,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        job_id = request.app.state.job_queue.enqueue(
            "studio_render",
            {"clip_id": clip_id},
            requires_gpu=True,
        )
        return {"job_id": job_id}

    @app.post("/api/studio/clips/{clip_id}/compliance")
    def studio_clip_compliance(
        clip_id: str,
        payload: StudioComplianceRequest,
        request: Request,
    ) -> dict[str, Any]:
        conn = get_db(request.app.state.db_path)
        try:
            state = _load_studio_clip_state(conn, clip_id)
        finally:
            conn.close()

        return check_clip_compliance(
            clip=state,
            brief_text=payload.brief_text,
            words=state["words"],
            watermark_path=payload.watermark_path,
            min_sec=payload.min_sec,
            max_sec=payload.max_sec,
            banned_words=payload.banned_words,
        )

    @app.post("/api/clipper/projects/{project_id}/batch-export")
    def clipper_batch_export(
        project_id: str,
        payload: BatchExportRequest,
        request: Request,
    ) -> dict[str, str]:
        conn = get_db(request.app.state.db_path)
        try:
            proj_row = conn.execute(
                "SELECT id FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if proj_row is None:
                raise HTTPException(status_code=404, detail="Project not found")

            rows = conn.execute(
                """
                SELECT id FROM clips
                WHERE project_id = ?
                ORDER BY brief_match_score DESC, viral_score DESC, created_at ASC
                """,
                (project_id,),
            ).fetchall()
            available_ids = [row["id"] for row in rows]
            available_set = set(available_ids)

            if payload.clip_ids is not None:
                if len(payload.clip_ids) == 0:
                    raise HTTPException(
                        status_code=400,
                        detail="Pilih minimal 1 klip untuk Batch Export.",
                    )
                missing_ids = [cid for cid in payload.clip_ids if cid not in available_set]
                if missing_ids:
                    raise HTTPException(
                        status_code=404,
                        detail="One or more requested clip_ids do not belong to this project.",
                    )
                target_clip_ids = list(dict.fromkeys(payload.clip_ids))
            else:
                target_clip_ids = available_ids
                if not target_clip_ids:
                    raise HTTPException(
                        status_code=400,
                        detail="Project does not have any clips to export.",
                    )

            batch_id = str(uuid.uuid4())
            now = _utc_now()
            conn.execute(
                """
                INSERT INTO batch_exports (
                    id, project_id, status, total_clips, completed_clips,
                    results_json, created_at, updated_at
                )
                VALUES (?, ?, 'queued', ?, 0, '[]', ?, ?)
                """,
                (batch_id, project_id, len(target_clip_ids), now, now),
            )
            conn.commit()
        finally:
            conn.close()

        job_id = request.app.state.job_queue.enqueue(
            "batch_export",
            {
                "batch_id": batch_id,
                "project_id": project_id,
                "clip_ids": target_clip_ids,
                "brief_text": payload.brief_text,
                "watermark_path": payload.watermark_path,
                "enable_auto_sfx": payload.enable_auto_sfx,
                "enable_bgm_ducking": payload.enable_bgm_ducking,
                "enable_auto_bleep": payload.enable_auto_bleep,
                "enable_normalize": payload.enable_normalize,
                "enable_denoise": payload.enable_denoise,
                "bgm_path": payload.bgm_path,
            },
            requires_gpu=True,
        )
        return {"batch_id": batch_id, "job_id": job_id}

    @app.get("/api/batch-exports/{batch_id}")
    def get_batch_export(
        batch_id: str,
        request: Request,
    ) -> dict[str, Any]:
        conn = get_db(request.app.state.db_path)
        try:
            row = conn.execute(
                "SELECT * FROM batch_exports WHERE id = ?",
                (batch_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Batch export not found")
            return {
                "id": row["id"],
                "batch_id": row["id"],
                "project_id": row["project_id"],
                "status": row["status"],
                "total_clips": int(row["total_clips"]),
                "completed_clips": int(row["completed_clips"]),
                "results": (
                    json.loads(row["results_json"]) if row["results_json"] else []
                ),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
        finally:
            conn.close()

    @app.get("/api/assets")
    def assets_list(
        request: Request,
        category: str | None = None,
    ) -> dict[str, Any]:
        clean_category = category.strip() if category and category.strip() else None
        try:
            items = list_assets(request.app.state.db_path, category=clean_category)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"assets": items}

    @app.post("/api/assets/starter-pack")
    def assets_init_starter_pack(request: Request) -> dict[str, Any]:
        assets_dir = get_appdata_dir() / "assets"
        items = ensure_starter_pack(
            assets_dir=assets_dir,
            db_path=request.app.state.db_path,
        )
        return {"assets": items}

    @app.post("/api/assets/import")
    def assets_import(
        request: Request,
        category: str = Form(...),
        file: UploadFile = File(...),
        name: str | None = Form(default=None),
    ) -> dict[str, Any]:
        safe_name = Path(file.filename or "").name
        if safe_name in {"", ".", ".."}:
            file.file.close()
            raise HTTPException(
                status_code=400,
                detail="Uploaded file is missing a filename.",
            )

        assets_dir = get_appdata_dir() / "assets"
        try:
            with tempfile.TemporaryDirectory() as tmp_dir:
                tmp_src = Path(tmp_dir) / safe_name
                try:
                    with tmp_src.open("wb") as out_fh:
                        shutil.copyfileobj(file.file, out_fh)
                finally:
                    file.file.close()

                return import_local_asset(
                    src_path=tmp_src,
                    category=category,
                    assets_dir=assets_dir,
                    db_path=request.app.state.db_path,
                    name=name,
                )
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/assets/stock-broll")
    def assets_stock_broll(
        request: Request,
        query: str = "",
        provider: str = "pexels",
    ) -> dict[str, Any]:
        normalized_provider = provider.strip().lower()
        if normalized_provider not in STOCK_BROLL_PROVIDERS:
            allowed = ", ".join(sorted(STOCK_BROLL_PROVIDERS))
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported stock B-roll provider '{provider}'. Allowed: {allowed}",
            )

        vault_inst: SecretVault = request.app.state.vault
        api_key = vault_inst.get_key(normalized_provider)
        if not api_key:
            raise HTTPException(
                status_code=400,
                detail=f"API key for '{normalized_provider}' is not configured in Settings.",
            )

        try:
            results = search_stock_broll(
                query=query,
                provider=normalized_provider,
                api_key=api_key,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        return {"results": results}

    @app.post("/api/assets/stock-broll/download")
    def assets_stock_broll_download(
        payload: StockBrollDownloadRequest,
        request: Request,
    ) -> dict[str, Any]:
        assets_dir = get_appdata_dir() / "assets"
        try:
            return download_stock_broll(
                download_url=payload.download_url,
                title=payload.title,
                assets_dir=assets_dir,
                db_path=request.app.state.db_path,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.delete("/api/assets/{asset_id}")
    def assets_delete(asset_id: str, request: Request) -> dict[str, Any]:
        conn = get_db(request.app.state.db_path)
        try:
            row = conn.execute(
                "SELECT id, file_path, is_starter FROM asset_library WHERE id = ?",
                (asset_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Asset not found")
            conn.execute("DELETE FROM asset_library WHERE id = ?", (asset_id,))
            conn.commit()
        finally:
            conn.close()

        if not bool(row["is_starter"]) and row["file_path"]:
            try:
                candidate = Path(str(row["file_path"])).resolve()
                appdata_root = get_appdata_dir().resolve()
                if (
                    candidate != appdata_root
                    and appdata_root in candidate.parents
                    and candidate.is_file()
                ):
                    candidate.unlink(missing_ok=True)
            except OSError:
                pass

        return {"deleted": True, "id": asset_id}

    @app.get("/api/media/stream")
    def media_stream(path: str, request: Request):
        target = _resolve_inside_appdata(path)
        if not target.is_file():
            raise HTTPException(status_code=404, detail="Media file not found")

        media_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        file_size = target.stat().st_size
        range_header = request.headers.get("range")

        if range_header and range_header.lower().startswith("bytes="):
            spec = range_header[6:].split(",")[0].strip()
            parts = spec.split("-", 1)
            if len(parts) != 2:
                raise HTTPException(
                    status_code=416,
                    detail="Invalid Range header",
                    headers={"Content-Range": f"bytes */{file_size}"},
                )
            start_str, end_str = parts[0].strip(), parts[1].strip()
            try:
                if start_str == "" and end_str != "":
                    suffix_len = int(end_str)
                    if suffix_len <= 0:
                        raise ValueError("Non-positive suffix range")
                    start = max(0, file_size - suffix_len)
                    end = file_size - 1
                else:
                    start = int(start_str) if start_str else 0
                    end = int(end_str) if end_str else file_size - 1
            except ValueError as exc:
                raise HTTPException(
                    status_code=416,
                    detail="Invalid Range header",
                    headers={"Content-Range": f"bytes */{file_size}"},
                ) from exc

            if file_size == 0 or start < 0 or start >= file_size or end < start:
                raise HTTPException(
                    status_code=416,
                    detail="Requested range not satisfiable",
                    headers={"Content-Range": f"bytes */{file_size}"},
                )
            end = min(end, file_size - 1)
            content_length = end - start + 1

            def _iter_range(file_path: Path, offset: int, length: int):
                remaining = length
                chunk_size = 65536
                with file_path.open("rb") as fh:
                    fh.seek(offset)
                    while remaining > 0:
                        data = fh.read(min(chunk_size, remaining))
                        if not data:
                            break
                        remaining -= len(data)
                        yield data

            return StreamingResponse(
                _iter_range(target, start, content_length),
                status_code=206,
                media_type=media_type,
                headers={
                    "Content-Range": f"bytes {start}-{end}/{file_size}",
                    "Accept-Ranges": "bytes",
                    "Content-Length": str(content_length),
                },
            )

        return FileResponse(
            path=target,
            media_type=media_type,
            headers={"Accept-Ranges": "bytes"},
        )

    @app.post("/api/system/reveal")
    def system_reveal(payload: SystemRevealRequest) -> dict[str, Any]:
        target = _resolve_inside_appdata(payload.path)
        appdata_root = get_appdata_dir().resolve()

        if os.name == "nt":
            if target.is_file():
                subprocess.Popen(["explorer", f"/select,{target}"])
            else:
                dir_to_open = target if target.is_dir() else target.parent
                while (
                    not dir_to_open.exists()
                    and dir_to_open != appdata_root
                    and appdata_root in dir_to_open.parents
                ):
                    dir_to_open = dir_to_open.parent
                subprocess.Popen(["explorer", str(dir_to_open)])
        elif sys.platform == "darwin":
            if target.is_file():
                subprocess.Popen(["open", "-R", str(target)])
            else:
                subprocess.Popen(["open", str(target if target.is_dir() else target.parent)])
        else:
            subprocess.Popen(["xdg-open", str(target if target.is_dir() else target.parent)])

        return {"ok": True, "path": str(target)}

    @app.get("/api/system/storage")
    def system_storage() -> dict[str, Any]:
        return get_storage_summary(get_appdata_dir())

    @app.post("/api/system/cleanup")
    def system_cleanup(payload: SystemCleanupRequest) -> dict[str, Any]:
        try:
            return cleanup_storage(get_appdata_dir(), payload.targets)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return app


app = create_app()
