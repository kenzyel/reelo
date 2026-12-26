from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from reelo_engine.ai_client import AIClient
from reelo_engine.stt import TranscriptResult, WordTimestamp
from reelo_engine.studio import SUPPORTED_OVERLAY_TEMPLATES

ALLOWED_ANIMATION_TEMPLATES: tuple[str, ...] = tuple(sorted(SUPPORTED_OVERLAY_TEMPLATES))
AnimationTemplate = Literal[ALLOWED_ANIMATION_TEMPLATES]  # type: ignore[valid-type]

LONG_VOD_DURATION_THRESHOLD_SEC = 900.0
LONG_VOD_CHAR_THRESHOLD = 14000
CHUNK_WINDOW_SEC = 720.0
CHUNK_OVERLAP_SEC = 30.0
DEDUP_IOU_THRESHOLD = 0.5


def _clamp_score(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return max(0, min(100, int(round(value))))
    if isinstance(value, str):
        stripped = value.strip()
        try:
            return max(0, min(100, int(round(float(stripped)))))
        except ValueError:
            pass
    return value  # Let Pydantic raise a ValidationError for non-numeric values


class BriefRequest(BaseModel):
    brief_text: str
    clip_count: int = Field(ge=1, le=20, default=5)
    min_sec: int = Field(ge=5, default=30)
    max_sec: int = Field(le=180, default=60)
    hook_style: str = "Edukatif/Fakta Mengejutkan"
    allow_hook_reorder: bool = True

    @model_validator(mode="after")
    def _validate_duration_bounds(self) -> "BriefRequest":
        if self.min_sec > self.max_sec:
            raise ValueError("min_sec must be less than or equal to max_sec")
        return self


class AnimationCue(BaseModel):
    template: AnimationTemplate
    at_sec: float
    duration_sec: float = 3.0
    title: str
    value: str | None = None
    accent_color: str = "#22c55e"


class ClipCandidate(BaseModel):
    title: str
    start_sec: float
    end_sec: float
    teaser_start_sec: float | None = None
    teaser_end_sec: float | None = None
    brief_match_score: int = Field(ge=0, le=100)
    viral_score: int = Field(ge=0, le=100)
    reasoning: str
    animation_cues: list[AnimationCue] = Field(default_factory=list)

    @field_validator("brief_match_score", "viral_score", mode="before")
    @classmethod
    def _clamp_scores(cls, value: Any) -> Any:
        return _clamp_score(value)


class ClipCandidateList(BaseModel):
    clips: list[ClipCandidate]


def _format_timed_transcript(transcript: TranscriptResult, chunk_sec: float = 15.0) -> str:
    """Render transcript into timestamped lines so the LLM can pick accurate clip boundaries."""
    if not transcript.words:
        return f"[0.0s - {transcript.duration:.1f}s] {transcript.full_text}"

    lines: list[str] = []
    bucket_start = transcript.words[0].start
    bucket_end = transcript.words[0].end
    bucket_words: list[str] = []

    for word in transcript.words:
        if bucket_words and (word.start - bucket_start) >= chunk_sec:
            lines.append(f"[{bucket_start:.1f}s - {bucket_end:.1f}s] {' '.join(bucket_words)}")
            bucket_start = word.start
            bucket_words = []
        bucket_words.append(word.word)
        bucket_end = word.end

    if bucket_words:
        lines.append(f"[{bucket_start:.1f}s - {bucket_end:.1f}s] {' '.join(bucket_words)}")

    return "\n".join(lines)


def _build_system_prompt() -> str:
    return (
        "You are an expert short-form video editor and viral content strategist for Indonesian "
        "TikTok, Instagram Reels, and YouTube Shorts.\n"
        "Your job is to find the best clip segments from a timestamped transcript that match "
        "the user's editorial brief.\n"
        "Return ONLY valid JSON matching the requested schema. Never include markdown fences "
        "or prose outside the JSON object."
    )


_SENTENCE_END_PUNCT = (".", "?", "!")
_TRAILING_CLOSERS = "\"'”’)]}»"


def _ends_sentence(token: str) -> bool:
    stripped = token.strip().rstrip(_TRAILING_CLOSERS)
    return bool(stripped) and stripped.endswith(_SENTENCE_END_PUNCT)


def snap_clip_to_word_boundaries(
    start_sec: float,
    end_sec: float,
    words: list[WordTimestamp],
    punctuation_window_sec: float = 1.5,
) -> tuple[float, float]:
    """Snap clip start/end cleanly to word or sentence boundaries so clips never slice mid-word.

    Prefers sentence-ending punctuation ('.', '?', '!') within ``punctuation_window_sec``
    (default 1.5s) before falling back to a nearby word boundary (within ``punctuation_window_sec``
    or containing the cut timestamp). Boundaries far from any spoken word are left unchanged.
    """
    orig_start = round(max(0.0, float(start_sec)), 3)
    orig_end = round(max(0.0, float(end_sec)), 3)
    if not words or orig_end <= orig_start:
        return orig_start, orig_end

    ordered = sorted(words, key=lambda w: (w.start, w.end))

    # 1. Snap start_sec: prefer a word starting a sentence within punctuation_window_sec
    sentence_starts: list[WordTimestamp] = []
    for idx, word in enumerate(ordered):
        if idx == 0 or _ends_sentence(ordered[idx - 1].word):
            if abs(word.start - orig_start) <= punctuation_window_sec and word.start < orig_end:
                sentence_starts.append(word)

    if sentence_starts:
        snapped_start = min(sentence_starts, key=lambda w: abs(w.start - orig_start)).start
    else:
        nearby_starts = [
            w
            for w in ordered
            if (
                abs(w.start - orig_start) <= punctuation_window_sec
                or (w.start <= orig_start <= w.end)
            )
            and w.start < orig_end
        ]
        snapped_start = (
            min(nearby_starts, key=lambda w: abs(w.start - orig_start)).start
            if nearby_starts
            else orig_start
        )

    # 2. Snap end_sec: prefer a word ending with sentence punctuation within punctuation_window_sec
    sentence_ends = [
        w
        for w in ordered
        if _ends_sentence(w.word)
        and abs(w.end - orig_end) <= punctuation_window_sec
        and w.end > snapped_start
    ]
    if sentence_ends:
        snapped_end = min(sentence_ends, key=lambda w: abs(w.end - orig_end)).end
    else:
        nearby_ends = [
            w
            for w in ordered
            if (
                abs(w.end - orig_end) <= punctuation_window_sec
                or (w.start <= orig_end <= w.end)
            )
            and w.end > snapped_start
        ]
        snapped_end = (
            min(nearby_ends, key=lambda w: abs(w.end - orig_end)).end
            if nearby_ends
            else orig_end
        )

    snapped_start = round(max(0.0, float(snapped_start)), 3)
    snapped_end = round(max(0.0, float(snapped_end)), 3)
    if snapped_end <= snapped_start:
        return orig_start, orig_end
    return snapped_start, snapped_end


def _format_heatmap_and_chapters(
    heatmap: list[dict[str, Any]] | None = None,
    chapters: list[dict[str, Any]] | None = None,
) -> str:
    sections: list[str] = []
    if heatmap:
        peak_lines: list[str] = []
        for item in heatmap[:15]:
            if not isinstance(item, dict):
                continue
            try:
                s = float(item.get("start", item.get("start_time", 0.0)))
                e = float(item.get("end", item.get("end_time", 0.0)))
                v = float(item.get("value", 0.0))
            except (TypeError, ValueError):
                continue
            if e > s:
                peak_lines.append(f"- [{s:.1f}s - {e:.1f}s] replay_intensity={v:.2f}")
        if peak_lines:
            sections.append(
                "YouTube High-Replay Heatmap Peaks (strong audience retention signals):\n"
                + "\n".join(peak_lines)
            )
    if chapters:
        chapter_lines: list[str] = []
        for item in chapters[:30]:
            if not isinstance(item, dict):
                continue
            try:
                s = float(item.get("start", item.get("start_time", 0.0)))
                e = float(item.get("end", item.get("end_time", 0.0)))
            except (TypeError, ValueError):
                continue
            title = str(item.get("title") or "").strip()
            if e > s:
                chapter_lines.append(f"- [{s:.1f}s - {e:.1f}s] {title or 'Chapter'}")
        if chapter_lines:
            sections.append("YouTube Chapters:\n" + "\n".join(chapter_lines))
    return "\n\n".join(sections)


def _build_user_prompt(
    transcript: TranscriptResult,
    req: BriefRequest,
    timed_transcript: str | None = None,
    heatmap: list[dict[str, Any]] | None = None,
    chapters: list[dict[str, Any]] | None = None,
) -> str:
    schema_json = json.dumps(ClipCandidateList.model_json_schema(), ensure_ascii=False)
    rendered_transcript = (
        timed_transcript
        if timed_transcript is not None
        else _format_timed_transcript(transcript)
    )
    allowed_templates_str = ", ".join(ALLOWED_ANIMATION_TEMPLATES)
    reorder_instruction = (
        "Hook Reordering is ENABLED: if the most attention-grabbing 2-5 second climax occurs "
        "later inside a clip, set teaser_start_sec and teaser_end_sec to that climax so it "
        "can be placed at the start of the clip as a teaser hook."
        if req.allow_hook_reorder
        else "Hook Reordering is DISABLED: set teaser_start_sec and teaser_end_sec to null."
    )
    extra_signals = _format_heatmap_and_chapters(heatmap=heatmap, chapters=chapters)
    extra_block = f"{extra_signals}\n\n" if extra_signals else ""

    return (
        f"Editorial Brief:\n{req.brief_text}\n\n"
        f"Constraints:\n"
        f"- Target clip count: up to {req.clip_count}\n"
        f"- Clip duration range: {req.min_sec}s to {req.max_sec}s\n"
        f"- Hook style: {req.hook_style}\n"
        f"- {reorder_instruction}\n"
        f"- Video total duration: {transcript.duration:.1f}s (language: {transcript.language})\n"
        f"- Suggest relevant animation_cues using only allowed templates: "
        f"{allowed_templates_str}.\n"
        f"- Scores (brief_match_score, viral_score) must be integers between 0 and 100.\n\n"
        f"{extra_block}"
        f"Required JSON Schema:\n{schema_json}\n\n"
        f"Timestamped Transcript:\n{rendered_transcript}"
    )


def _normalize_candidate(
    clip: ClipCandidate,
    duration: float,
    allow_hook_reorder: bool,
) -> ClipCandidate | None:
    start = max(0.0, float(clip.start_sec))
    end = max(0.0, float(clip.end_sec))
    if duration > 0.0:
        start = min(start, duration)
        end = min(end, duration)

    start = round(start, 3)
    end = round(end, 3)
    if end <= start:
        return None

    teaser_start: float | None = None
    teaser_end: float | None = None
    if (
        allow_hook_reorder
        and clip.teaser_start_sec is not None
        and clip.teaser_end_sec is not None
    ):
        ts = max(start, min(end, float(clip.teaser_start_sec)))
        te = max(start, min(end, float(clip.teaser_end_sec)))
        ts = round(ts, 3)
        te = round(te, 3)
        if te > ts:
            teaser_start = ts
            teaser_end = te

    normalized_cues: list[AnimationCue] = []
    for cue in clip.animation_cues:
        clamped_at = max(0.0, float(cue.at_sec))
        if duration > 0.0:
            clamped_at = min(clamped_at, duration)
        normalized_cues.append(
            cue.model_copy(update={"at_sec": round(clamped_at, 3)})
        )

    return ClipCandidate(
        title=clip.title,
        start_sec=start,
        end_sec=end,
        teaser_start_sec=teaser_start,
        teaser_end_sec=teaser_end,
        brief_match_score=_clamp_score(clip.brief_match_score),
        viral_score=_clamp_score(clip.viral_score),
        reasoning=clip.reasoning,
        animation_cues=normalized_cues,
    )


def _clip_iou(a: ClipCandidate, b: ClipCandidate) -> float:
    inter = max(0.0, min(a.end_sec, b.end_sec) - max(a.start_sec, b.start_sec))
    if inter <= 0.0:
        return 0.0
    union = max(a.end_sec, b.end_sec) - min(a.start_sec, b.start_sec)
    return inter / union if union > 0.0 else 0.0


def _deduplicate_candidates(
    candidates: list[ClipCandidate],
    iou_threshold: float = DEDUP_IOU_THRESHOLD,
) -> list[ClipCandidate]:
    """Keep highest-ranked non-overlapping candidates (dropping IoU > threshold)."""
    kept: list[ClipCandidate] = []
    for cand in candidates:
        if any(_clip_iou(cand, existing) > iou_threshold for existing in kept):
            continue
        kept.append(cand)
    return kept


def _split_transcript_chunks(
    transcript: TranscriptResult,
    window_sec: float = CHUNK_WINDOW_SEC,
    overlap_sec: float = CHUNK_OVERLAP_SEC,
) -> list[TranscriptResult]:
    """Split a long transcript into overlapping time windows preserving global timestamps."""
    if not transcript.words:
        text = transcript.full_text or ""
        char_window = 12000
        char_step = 11500
        if len(text) <= char_window:
            return [transcript]
        chunks: list[TranscriptResult] = []
        pos = 0
        while pos < len(text):
            piece = text[pos : pos + char_window]
            chunks.append(
                TranscriptResult(
                    language=transcript.language,
                    duration=transcript.duration,
                    words=[],
                    full_text=piece,
                )
            )
            if pos + char_window >= len(text):
                break
            pos += char_step
        return chunks

    start_time = float(transcript.words[0].start)
    end_time = max(float(transcript.duration or 0.0), float(transcript.words[-1].end))
    span = end_time - start_time

    effective_window = window_sec
    effective_overlap = overlap_sec
    if span <= effective_window:
        # Dense short VOD exceeding character budget: split into smaller overlapping time windows
        effective_window = max(60.0, span / 2.0)
        effective_overlap = min(overlap_sec, effective_window * 0.15)

    step = max(1.0, effective_window - effective_overlap)
    chunks = []
    win_start = start_time
    while win_start < end_time:
        win_end = win_start + effective_window
        chunk_words = [
            w for w in transcript.words if w.end >= win_start and w.start <= win_end
        ]
        if chunk_words:
            chunks.append(
                TranscriptResult(
                    language=transcript.language,
                    duration=transcript.duration,
                    words=chunk_words,
                    full_text=" ".join(w.word for w in chunk_words),
                )
            )
        if win_end >= end_time:
            break
        win_start += step

    return chunks if chunks else [transcript]


def find_brief_clips(
    transcript: TranscriptResult,
    req: BriefRequest,
    ai: AIClient,
    heatmap: list[dict[str, Any]] | None = None,
    chapters: list[dict[str, Any]] | None = None,
) -> list[ClipCandidate]:
    """Analyze a transcript against a user brief and return ranked ClipCandidates."""
    system_prompt = _build_system_prompt()
    full_formatted = _format_timed_transcript(transcript)
    needs_chunking = (
        float(transcript.duration or 0.0) > LONG_VOD_DURATION_THRESHOLD_SEC
        or len(full_formatted) > LONG_VOD_CHAR_THRESHOLD
    )

    if needs_chunking:
        chunks = _split_transcript_chunks(transcript)
    else:
        chunks = [transcript]

    normalized: list[ClipCandidate] = []
    for chunk in chunks:
        chunk_formatted = (
            full_formatted if len(chunks) == 1 else _format_timed_transcript(chunk)
        )
        user_prompt = _build_user_prompt(
            chunk,
            req,
            timed_transcript=chunk_formatted,
            heatmap=heatmap,
            chapters=chapters,
        )
        raw_result = ai.complete_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=ClipCandidateList,
        )
        for clip in raw_result.clips:
            candidate = _normalize_candidate(
                clip,
                duration=float(transcript.duration or 0.0),
                allow_hook_reorder=req.allow_hook_reorder,
            )
            if candidate is not None:
                if transcript.words:
                    snapped_start, snapped_end = snap_clip_to_word_boundaries(
                        candidate.start_sec,
                        candidate.end_sec,
                        transcript.words,
                    )
                    update_fields: dict[str, Any] = {
                        "start_sec": snapped_start,
                        "end_sec": snapped_end,
                    }
                    if (
                        candidate.teaser_start_sec is not None
                        and candidate.teaser_end_sec is not None
                    ):
                        ts = round(max(snapped_start, min(snapped_end, candidate.teaser_start_sec)), 3)
                        te = round(max(snapped_start, min(snapped_end, candidate.teaser_end_sec)), 3)
                        if te > ts:
                            update_fields["teaser_start_sec"] = ts
                            update_fields["teaser_end_sec"] = te
                        else:
                            update_fields["teaser_start_sec"] = None
                            update_fields["teaser_end_sec"] = None
                    candidate = candidate.model_copy(update=update_fields)
                normalized.append(candidate)

    normalized.sort(
        key=lambda c: (c.brief_match_score, c.viral_score),
        reverse=True,
    )
    if len(chunks) > 1:
        normalized = _deduplicate_candidates(normalized)
    return normalized[: req.clip_count]
