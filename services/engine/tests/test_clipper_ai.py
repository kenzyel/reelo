from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from reelo_engine.ai_client import (
    AIClient,
    AIParseError,
    extract_and_validate_json,
)
from reelo_engine.clipper import (
    AnimationCue,
    BriefRequest,
    ClipCandidate,
    ClipCandidateList,
    find_brief_clips,
)
from reelo_engine.db import get_db
from reelo_engine.main import create_app
from reelo_engine.stt import TranscriptResult, WordTimestamp


class _SamplePayload(BaseModel):
    name: str
    score: int


def test_extract_json_handles_markdown_fences_and_raises_on_garbage() -> None:
    fenced = '```json\n{"name": "alpha", "score": 88}\n```'
    parsed = extract_and_validate_json(fenced, _SamplePayload)
    assert parsed.name == "alpha"
    assert parsed.score == 88

    with_preamble = (
        'Sure! Here is the JSON output you requested:\n'
        '{"name": "beta", "score": 95}\n'
        'Hope this helps!'
    )
    parsed_preamble = extract_and_validate_json(with_preamble, _SamplePayload)
    assert parsed_preamble.name == "beta"
    assert parsed_preamble.score == 95

    with pytest.raises(AIParseError):
        extract_and_validate_json("not json at all %%%", _SamplePayload)

    with pytest.raises(AIParseError):
        extract_and_validate_json('{"name": "missing_score"}', _SamplePayload)


def test_ai_client_retries_once_on_malformed_json_and_sets_ollama_keep_alive_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_requests: list[dict[str, Any]] = []
    responses = [
        {"message": {"content": "BROKEN { not valid json"}},
        {"message": {"content": '```json\n{"name": "repaired", "score": 77}\n```'}},
    ]

    class FakeResponse:
        def __init__(self, body: dict[str, Any]) -> None:
            self._body = body

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return self._body

    def fake_post(url: str, **kwargs: Any) -> FakeResponse:
        captured_requests.append({"url": url, "json": kwargs.get("json")})
        idx = len(captured_requests) - 1
        return FakeResponse(responses[idx])

    monkeypatch.setattr(httpx, "post", fake_post)

    client = AIClient(mode="local", ollama_base_url="http://127.0.0.1:11434")
    result = client.complete_json(
        system_prompt="Return JSON only.",
        user_prompt="Give me a payload.",
        schema=_SamplePayload,
    )

    assert result.name == "repaired"
    assert result.score == 77
    assert len(captured_requests) == 2
    for req in captured_requests:
        assert req["url"].endswith("/api/chat")
        payload = req["json"]
        assert payload["keep_alive"] == 0
        assert payload["stream"] is False
        assert payload["format"] == "json"
        assert payload["model"] == "qwen2.5:7b"

    # Both attempts returning garbage must raise AIParseError after exactly 2 attempts
    captured_requests.clear()
    responses[:] = [
        {"message": {"content": "garbage 1"}},
        {"message": {"content": "garbage 2"}},
    ]
    with pytest.raises(AIParseError):
        client.complete_json(
            system_prompt="Return JSON only.",
            user_prompt="Give me a payload.",
            schema=_SamplePayload,
        )
    assert len(captured_requests) == 2


def test_ai_client_vision_encodes_images_for_ollama_and_gemini(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    img_path = tmp_path / "product.png"
    raw_bytes = b"\x89PNG\r\n\x1a\nfakepngbytes"
    img_path.write_bytes(raw_bytes)
    expected_b64 = base64.b64encode(raw_bytes).decode("ascii")

    captured: list[dict[str, Any]] = []

    class FakeResponse:
        def __init__(self, body: dict[str, Any]) -> None:
            self._body = body

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return self._body

    def fake_post(url: str, **kwargs: Any) -> FakeResponse:
        captured.append(
            {
                "url": url,
                "json": kwargs.get("json"),
                "params": kwargs.get("params"),
                "headers": kwargs.get("headers"),
            }
        )
        if "11434" in url:
            return FakeResponse({"message": {"content": '{"name": "ollama_v", "score": 90}'}})
        return FakeResponse(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": '{"name": "gemini_v", "score": 92}'}]
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    local_client = AIClient(mode="local")
    local_res = local_client.complete_json(
        system_prompt="Inspect image",
        user_prompt="Describe product",
        schema=_SamplePayload,
        images=[img_path],
    )
    assert local_res.name == "ollama_v"
    ollama_payload = captured[0]["json"]
    assert ollama_payload["model"] == "qwen2.5vl:7b"
    assert ollama_payload["keep_alive"] == 0
    assert ollama_payload["messages"][1]["images"] == [expected_b64]

    gemini_client = AIClient(mode="gemini", api_key="test-gemini-key")
    gemini_res = gemini_client.complete_json(
        system_prompt="Inspect image",
        user_prompt="Describe product",
        schema=_SamplePayload,
        images=[img_path],
    )
    assert gemini_res.name == "gemini_v"
    gemini_req = captured[1]
    assert "generateContent" in gemini_req["url"]
    assert gemini_req["params"] is None
    assert gemini_req["headers"]["x-goog-api-key"] == "test-gemini-key"
    assert gemini_req["json"]["generationConfig"]["responseMimeType"] == "application/json"
    parts = gemini_req["json"]["contents"][0]["parts"]
    inline_parts = [p for p in parts if "inline_data" in p]
    assert len(inline_parts) == 1
    assert inline_parts[0]["inline_data"]["mime_type"] == "image/png"
    assert inline_parts[0]["inline_data"]["data"] == expected_b64


def test_gemini_http_error_does_not_leak_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_key = "AIzaSySuperSecretGeminiKey12345"

    for status_code in (401, 500):
        def fake_post(url: str, **kwargs: Any) -> httpx.Response:
            assert kwargs.get("params") is None
            assert kwargs.get("headers", {}).get("x-goog-api-key") == secret_key
            request = httpx.Request("POST", f"{url}?key={secret_key}")
            return httpx.Response(status_code=status_code, request=request)

        monkeypatch.setattr(httpx, "post", fake_post)
        client = AIClient(mode="gemini", api_key=secret_key)

        with pytest.raises(RuntimeError) as exc_info:
            client.complete_json(
                system_prompt="Return JSON.",
                user_prompt="Hello",
                schema=_SamplePayload,
            )

        err_msg = str(exc_info.value)
        assert str(status_code) in err_msg
        assert secret_key not in err_msg


def test_ai_client_openai_text_and_vision_formatting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    img_path = tmp_path / "shot.png"
    raw_bytes = b"\x89PNG\r\n\x1a\nopenai-vision-bytes"
    img_path.write_bytes(raw_bytes)
    expected_b64 = base64.b64encode(raw_bytes).decode("ascii")

    captured: list[dict[str, Any]] = []

    class FakeResponse:
        def __init__(self, content: str) -> None:
            self._content = content

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"choices": [{"message": {"content": self._content}}]}

    def fake_post(url: str, **kwargs: Any) -> FakeResponse:
        captured.append(
            {
                "url": url,
                "headers": kwargs.get("headers"),
                "json": kwargs.get("json"),
            }
        )
        return FakeResponse('{"name": "openai_ok", "score": 85}')

    monkeypatch.setattr(httpx, "post", fake_post)

    client = AIClient(mode="openai", api_key="sk-test-openai-secret")

    # Text-only request
    text_res = client.complete_json(
        system_prompt="JSON only",
        user_prompt="Summarize",
        schema=_SamplePayload,
    )
    assert text_res.name == "openai_ok"
    assert text_res.score == 85
    req_text = captured[0]
    assert req_text["url"] == "https://api.openai.com/v1/chat/completions"
    assert req_text["headers"]["Authorization"] == "Bearer sk-test-openai-secret"
    assert req_text["json"]["response_format"] == {"type": "json_object"}
    assert req_text["json"]["messages"][1]["content"] == "Summarize"

    # Vision request with image_url data URI
    vis_res = client.complete_json(
        system_prompt="JSON only",
        user_prompt="Inspect shot",
        schema=_SamplePayload,
        images=[img_path],
    )
    assert vis_res.name == "openai_ok"
    req_vis = captured[1]
    assert req_vis["headers"]["Authorization"] == "Bearer sk-test-openai-secret"
    user_parts = req_vis["json"]["messages"][1]["content"]
    assert isinstance(user_parts, list)
    assert user_parts[0] == {"type": "text", "text": "Inspect shot"}
    assert user_parts[1] == {
        "type": "image_url",
        "image_url": {"url": f"data:image/png;base64,{expected_b64}"},
    }


def test_find_brief_clips_clamps_scores_and_preserves_hook_reorder() -> None:
    transcript = TranscriptResult(
        language="id",
        duration=120.0,
        words=[
            WordTimestamp(word="Inflasi", start=5.0, end=5.6),
            WordTimestamp(word="naik", start=5.7, end=6.1),
            WordTimestamp(word="tajam", start=6.2, end=6.8),
            WordTimestamp(word="tahun", start=40.0, end=40.5),
            WordTimestamp(word="ini", start=40.6, end=41.0),
        ],
        full_text="Inflasi naik tajam tahun ini",
    )

    class FakeAI:
        def complete_json(
            self,
            system_prompt: str,
            user_prompt: str,
            schema: type[ClipCandidateList],
            images: list[Path] | None = None,
        ) -> ClipCandidateList:
            # Construct with out-of-range scores to verify clamping
            c1 = ClipCandidate.model_construct(
                title="Inflasi Meledak",
                start_sec=5.0,
                end_sec=45.0,
                teaser_start_sec=38.0,
                teaser_end_sec=42.0,
                brief_match_score=135,
                viral_score=-12,
                reasoning="Cocok dengan brief ekonomi.",
                animation_cues=[
                    AnimationCue(
                        template="StatCounter",
                        at_sec=10.0,
                        duration_sec=3.0,
                        title="Inflasi",
                        value="5.2%",
                    )
                ],
            )
            c2 = ClipCandidate.model_construct(
                title="Tips Investasi",
                start_sec=50.0,
                end_sec=95.0,
                teaser_start_sec=80.0,
                teaser_end_sec=85.0,
                brief_match_score=72,
                viral_score=105,
                reasoning="Relevan namun sekunder.",
                animation_cues=[],
            )
            return ClipCandidateList.model_construct(clips=[c2, c1])

    req_reorder = BriefRequest(
        brief_text="Cari pembahasan inflasi dan tips investasi",
        clip_count=5,
        min_sec=30,
        max_sec=60,
        allow_hook_reorder=True,
    )
    clips = find_brief_clips(transcript, req_reorder, FakeAI())  # type: ignore[arg-type]

    assert len(clips) == 2
    # Ordered by brief_match_score DESC
    assert clips[0].title == "Inflasi Meledak"
    assert clips[0].brief_match_score == 100
    assert clips[0].viral_score == 0
    assert clips[0].teaser_start_sec == 38.0
    assert clips[0].teaser_end_sec == 42.0

    assert clips[1].title == "Tips Investasi"
    assert clips[1].brief_match_score == 72
    assert clips[1].viral_score == 100
    assert clips[1].teaser_start_sec == 80.0
    assert clips[1].teaser_end_sec == 85.0

    # When allow_hook_reorder=False, teaser timestamps must be cleared
    req_no_reorder = BriefRequest(
        brief_text="Cari pembahasan inflasi",
        clip_count=5,
        allow_hook_reorder=False,
    )
    clips_no_reorder = find_brief_clips(transcript, req_no_reorder, FakeAI())  # type: ignore[arg-type]
    assert clips_no_reorder[0].teaser_start_sec is None
    assert clips_no_reorder[0].teaser_end_sec is None


def test_find_brief_clips_drops_degenerate_clips_and_clamps_teasers_and_cues() -> None:
    transcript = TranscriptResult(
        language="id",
        duration=100.0,
        words=[WordTimestamp(word="Tes", start=1.0, end=1.5)],
        full_text="Tes",
    )

    class FakeHallucinatingAI:
        def complete_json(
            self,
            system_prompt: str,
            user_prompt: str,
            schema: type[ClipCandidateList],
            images: list[Path] | None = None,
        ) -> ClipCandidateList:
            return ClipCandidateList(
                clips=[
                    # Degenerate: start >= duration (clamps to 100..100 -> dropped)
                    ClipCandidate(
                        title="Beyond Duration",
                        start_sec=120.0,
                        end_sec=150.0,
                        brief_match_score=99,
                        viral_score=99,
                        reasoning="Hallucinated past end.",
                    ),
                    # Degenerate: end <= start -> dropped
                    ClipCandidate(
                        title="Inverted Bounds",
                        start_sec=50.0,
                        end_sec=40.0,
                        brief_match_score=95,
                        viral_score=90,
                        reasoning="Inverted.",
                    ),
                    # Valid clip with out-of-bounds teaser (partially overlapping [start, end]) and cues
                    ClipCandidate(
                        title="Valid With Clamped Teaser",
                        start_sec=20.0,
                        end_sec=60.0,
                        teaser_start_sec=10.0,
                        teaser_end_sec=75.0,
                        brief_match_score=88,
                        viral_score=80,
                        reasoning="Good clip.",
                        animation_cues=[
                            AnimationCue(
                                template="PointCard",
                                at_sec=-5.0,
                                title="Early Cue",
                            ),
                            AnimationCue(
                                template="StatCounter",
                                at_sec=140.0,
                                title="Late Cue",
                                value="99%",
                            ),
                        ],
                    ),
                    # Valid clip with teaser completely outside [start, end] -> teaser dropped to None
                    ClipCandidate(
                        title="Valid With Degenerate Teaser",
                        start_sec=20.0,
                        end_sec=60.0,
                        teaser_start_sec=80.0,
                        teaser_end_sec=90.0,
                        brief_match_score=70,
                        viral_score=75,
                        reasoning="Teaser out of clip bounds.",
                    ),
                ]
            )

    req = BriefRequest(brief_text="Test bounds", clip_count=5, allow_hook_reorder=True)
    clips = find_brief_clips(transcript, req, FakeHallucinatingAI())  # type: ignore[arg-type]

    assert len(clips) == 2
    assert clips[0].title == "Valid With Clamped Teaser"
    assert clips[0].start_sec == 20.0
    assert clips[0].end_sec == 60.0
    assert clips[0].teaser_start_sec == 20.0
    assert clips[0].teaser_end_sec == 60.0
    assert [c.at_sec for c in clips[0].animation_cues] == [0.0, 100.0]

    assert clips[1].title == "Valid With Degenerate Teaser"
    assert clips[1].teaser_start_sec is None
    assert clips[1].teaser_end_sec is None


def test_clipper_analyze_and_list_clips_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REELO_APPDATA_DIR", str(tmp_path / "appdata"))
    db_path = tmp_path / "reelo.db"

    fake_clips = [
        ClipCandidate(
            title="Clip B (Lower Match)",
            start_sec=60.0,
            end_sec=100.0,
            brief_match_score=65,
            viral_score=80,
            reasoning="Cukup cocok.",
            animation_cues=[],
        ),
        ClipCandidate(
            title="Clip A (Highest Match)",
            start_sec=10.0,
            end_sec=50.0,
            teaser_start_sec=40.0,
            teaser_end_sec=44.0,
            brief_match_score=96,
            viral_score=91,
            reasoning="Sangat cocok dengan brief.",
            animation_cues=[
                AnimationCue(
                    template="HeadlineCallout",
                    at_sec=15.0,
                    duration_sec=3.0,
                    title="Fakta Penting",
                )
            ],
        ),
    ]

    monkeypatch.setattr(
        "reelo_engine.main.find_brief_clips",
        lambda transcript, req, ai: fake_clips,
    )

    app = create_app(db_path=db_path)

    with TestClient(app) as client:
        proj_res = client.post(
            "/api/projects",
            json={"name": "Finance Podcast", "type": "clipper"},
        )
        assert proj_res.status_code == 201
        project_id = proj_res.json()["id"]

        # Seed a transcript directly in SQLite
        conn = get_db(db_path)
        try:
            conn.execute(
                """
                INSERT INTO transcripts (
                    id, project_id, language, duration, full_text, words_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "tr-1",
                    project_id,
                    "id",
                    120.0,
                    "Contoh transkrip podcast keuangan",
                    json.dumps(
                        [
                            {"word": "Contoh", "start": 10.0, "end": 10.5},
                            {"word": "transkrip", "start": 10.6, "end": 11.2},
                        ]
                    ),
                    "2026-01-01T00:00:00+00:00",
                ),
            )
            conn.commit()
        finally:
            conn.close()

        analyze_res = client.post(
            f"/api/clipper/projects/{project_id}/analyze",
            json={
                "brief_text": "Cari bagian paling mengejutkan tentang keuangan",
                "clip_count": 3,
                "min_sec": 30,
                "max_sec": 60,
                "hook_style": "Edukatif/Fakta Mengejutkan",
                "allow_hook_reorder": True,
            },
        )
        assert analyze_res.status_code == 200
        job_id = analyze_res.json()["job_id"]
        assert isinstance(job_id, str) and len(job_id) > 0

        app.state.job_queue.wait_until_idle(timeout=5.0)
        job_res = client.get(f"/api/jobs/{job_id}")
        assert job_res.status_code == 200
        assert job_res.json()["status"] == "completed"

        clips_res = client.get(f"/api/clipper/projects/{project_id}/clips")
        assert clips_res.status_code == 200
        clips_body = clips_res.json()
        assert len(clips_body) == 2
        # Ordered by brief_match_score DESC
        assert clips_body[0]["title"] == "Clip A (Highest Match)"
        assert clips_body[0]["brief_match_score"] == 96
        assert clips_body[0]["teaser_start_sec"] == 40.0
        assert clips_body[0]["teaser_end_sec"] == 44.0
        assert len(clips_body[0]["animation_cues"]) == 1
        assert clips_body[0]["animation_cues"][0]["template"] == "HeadlineCallout"

        assert clips_body[1]["title"] == "Clip B (Lower Match)"
        assert clips_body[1]["brief_match_score"] == 65
