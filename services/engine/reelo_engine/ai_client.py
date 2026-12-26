from __future__ import annotations

import base64
import json
import mimetypes
import re
from pathlib import Path
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

SUPPORTED_AI_MODES: frozenset[str] = frozenset({"local", "gemini", "openai"})
OLLAMA_TEXT_MODEL = "qwen2.5:7b"
OLLAMA_VISION_MODEL = "qwen2.5vl:7b"
GEMINI_MODEL = "gemini-2.5-flash"
OPENAI_MODEL = "gpt-4o-mini"

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


class AIParseError(Exception):
    """Raised when an LLM response cannot be parsed or validated against the target schema."""


def _iter_json_candidates(text: str) -> list[Any]:
    """Extract candidate JSON objects/arrays from raw text, including embedded blocks."""
    candidates: list[Any] = []
    decoder = json.JSONDecoder()

    # 1. Try direct parse first
    stripped = text.strip()
    if stripped:
        try:
            candidates.append(json.loads(stripped))
            return candidates
        except json.JSONDecodeError:
            pass

    # 2. Scan for opening braces/brackets and use raw_decode
    idx = 0
    length = len(text)
    while idx < length:
        ch = text[idx]
        if ch in "{[":
            try:
                parsed, end_idx = decoder.raw_decode(text, idx)
                candidates.append(parsed)
                idx = max(end_idx, idx + 1)
                continue
            except json.JSONDecodeError:
                pass
        idx += 1

    return candidates


def extract_and_validate_json(raw_text: str, schema: type[T]) -> T:
    """Strip markdown fences, extract JSON robustly, and validate against a Pydantic schema."""
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise AIParseError("Empty response received from AI model.")

    blocks_to_try: list[str] = []
    for match in _CODE_FENCE_RE.finditer(raw_text):
        inner = match.group(1).strip()
        if inner:
            blocks_to_try.append(inner)
    blocks_to_try.append(raw_text.strip())

    last_error: Exception | None = None
    for block in blocks_to_try:
        parsed_values = _iter_json_candidates(block)
        for value in parsed_values:
            try:
                return schema.model_validate(value)
            except ValidationError as exc:
                last_error = exc

    if last_error is not None:
        raise AIParseError(f"JSON did not match schema {schema.__name__}: {last_error}") from last_error
    raise AIParseError(f"No valid JSON found in AI response for schema {schema.__name__}.")


def _encode_image_b64(path: Path) -> str:
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"Image file not found: {target}")
    return base64.b64encode(target.read_bytes()).decode("ascii")


def _guess_mime_type(path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(path))
    if mime and mime.startswith("image/"):
        return mime
    return "image/jpeg"


class AIClient:
    """Dual-engine AI client supporting local Ollama (with keep_alive=0) and BYOK Gemini/OpenAI."""

    def __init__(
        self,
        mode: str,
        api_key: str | None = None,
        ollama_base_url: str = "http://127.0.0.1:11434",
    ) -> None:
        normalized_mode = (mode or "").strip().lower()
        if normalized_mode not in SUPPORTED_AI_MODES:
            raise ValueError(
                f"Unsupported AI mode: '{mode}'. Allowed: {', '.join(sorted(SUPPORTED_AI_MODES))}"
            )
        if normalized_mode in ("gemini", "openai") and not (api_key and api_key.strip()):
            raise ValueError(f"API key is required for '{normalized_mode}' AI mode.")

        self.mode = normalized_mode
        self.api_key = api_key.strip() if api_key else None
        self.ollama_base_url = ollama_base_url.rstrip("/")

    def _call_ollama(
        self,
        system_prompt: str,
        user_prompt: str,
        images: list[Path] | None = None,
    ) -> str:
        encoded_images = [_encode_image_b64(Path(p)) for p in images] if images else []
        model = OLLAMA_VISION_MODEL if encoded_images else OLLAMA_TEXT_MODEL

        user_msg: dict[str, Any] = {"role": "user", "content": user_prompt}
        if encoded_images:
            user_msg["images"] = encoded_images

        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                user_msg,
            ],
            "stream": False,
            "format": "json",
            "keep_alive": 0,
            "options": {"num_ctx": 8192},
        }
        response = httpx.post(
            f"{self.ollama_base_url}/api/chat",
            json=payload,
            timeout=300.0,
        )
        self._raise_for_status_sanitized(response, "Ollama")
        data = response.json()
        return str(data.get("message", {}).get("content") or "")

    def _call_gemini(
        self,
        system_prompt: str,
        user_prompt: str,
        images: list[Path] | None = None,
    ) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{GEMINI_MODEL}:generateContent"
        )
        headers = {"x-goog-api-key": self.api_key or ""}
        parts: list[dict[str, Any]] = [{"text": user_prompt}]
        if images:
            for img in images:
                img_path = Path(img)
                parts.append(
                    {
                        "inline_data": {
                            "mime_type": _guess_mime_type(img_path),
                            "data": _encode_image_b64(img_path),
                        }
                    }
                )

        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "responseMimeType": "application/json",
            },
        }
        response = httpx.post(
            url,
            headers=headers,
            json=payload,
            timeout=300.0,
        )
        self._raise_for_status_sanitized(response, "Gemini")
        data = response.json()
        candidates = data.get("candidates") or []
        if not candidates:
            return ""
        content_parts = candidates[0].get("content", {}).get("parts") or []
        return "".join(str(p.get("text") or "") for p in content_parts)

    def _call_openai(
        self,
        system_prompt: str,
        user_prompt: str,
        images: list[Path] | None = None,
    ) -> str:
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}"}

        user_content: Any
        if images:
            content_parts: list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]
            for img in images:
                img_path = Path(img)
                mime = _guess_mime_type(img_path)
                b64 = _encode_image_b64(img_path)
                content_parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{b64}"},
                    }
                )
            user_content = content_parts
        else:
            user_content = user_prompt

        payload: dict[str, Any] = {
            "model": OPENAI_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "response_format": {"type": "json_object"},
        }
        response = httpx.post(
            url,
            headers=headers,
            json=payload,
            timeout=300.0,
        )
        self._raise_for_status_sanitized(response, "OpenAI")
        data = response.json()
        choices = data.get("choices") or []
        if not choices:
            return ""
        return str(choices[0].get("message", {}).get("content") or "")

    def _raise_for_status_sanitized(self, response: Any, provider_name: str) -> None:
        """Raise a sanitized RuntimeError on HTTP error without leaking secrets or URLs."""
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code if exc.response is not None else "unknown"
            raise RuntimeError(
                f"{provider_name} API request failed with HTTP {status_code}."
            ) from None

    def _dispatch(
        self,
        system_prompt: str,
        user_prompt: str,
        images: list[Path] | None = None,
    ) -> str:
        if self.mode == "local":
            return self._call_ollama(system_prompt, user_prompt, images=images)
        if self.mode == "gemini":
            return self._call_gemini(system_prompt, user_prompt, images=images)
        return self._call_openai(system_prompt, user_prompt, images=images)

    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        images: list[Path] | None = None,
    ) -> T:
        """Call the configured AI provider and validate JSON output, retrying once with a repair prompt."""
        raw_text = self._dispatch(system_prompt, user_prompt, images=images)
        try:
            return extract_and_validate_json(raw_text, schema)
        except AIParseError as first_error:
            schema_json = json.dumps(schema.model_json_schema(), ensure_ascii=False)
            repair_prompt = (
                "Your previous response was invalid JSON or failed schema validation.\n"
                f"Error: {first_error}\n\n"
                f"Required JSON Schema:\n{schema_json}\n\n"
                f"Previous invalid output:\n{raw_text}\n\n"
                "Return ONLY a single valid JSON object matching the schema. "
                "Do not include markdown code fences or any explanatory text."
            )
            repaired_text = self._dispatch(system_prompt, repair_prompt, images=None)
            try:
                return extract_and_validate_json(repaired_text, schema)
            except AIParseError as second_error:
                raise AIParseError(
                    f"AI response failed JSON validation after repair retry: {second_error}"
                ) from second_error
