from __future__ import annotations

import html
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from reelo_engine.ai_client import AIClient

SUPPORTED_PHOTO_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".webp"}
)
MAX_PRODUCT_PHOTOS = 5

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

MarketingAngle = Literal[
    "Pain-Point / Relatable Problem",
    "Visual Curiosity / Pattern Interrupt",
    "Social Proof & Skeptic Flip",
    "Direct Comparison",
]

_CAPTCHA_WORD_RE = re.compile(r"\brobot\b", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")

_MANUAL_GUIDANCE_BLOCKED = (
    "Halaman produk memblokir akses otomatis atau menampilkan verifikasi CAPTCHA. "
    "Silakan salin dan tempel judul, harga, deskripsi, serta ulasan produk secara manual."
)
_MANUAL_GUIDANCE_NETWORK = (
    "Gagal mengambil halaman produk karena koneksi timeout atau situs tidak dapat dijangkau. "
    "Silakan isi judul, harga, deskripsi, dan ulasan produk secara manual."
)
_MANUAL_GUIDANCE_EMPTY = (
    "Halaman tidak memuat metadata produk secara statis. "
    "Silakan lengkapi judul, harga, deskripsi, dan ulasan produk secara manual."
)


class ProductMetadata(BaseModel):
    status: Literal["ok", "manual_required"]
    title: str = ""
    price: str = ""
    description: str = ""
    reviews_text: str = ""
    source_url: str = ""
    message: str | None = None


class VisualProfile(BaseModel):
    accurate_colors: list[str]
    materials: list[str]
    hand_proportion: str
    logo_placement: str
    key_details: str


class HookOption(BaseModel):
    angle: MarketingAngle
    hook_text: str
    why_it_works: str


class HookOptionList(BaseModel):
    hooks: list[HookOption]


class SceneBlueprint(BaseModel):
    scene_number: int = Field(ge=1)
    timing: str
    reference_image_index: int = Field(ge=1)
    master_visual_prompt_en: str
    physics_guardrails: str
    negative_prompt: str
    audio_sfx_vo_id: str
    text_overlay_cta: str


class SceneBlueprintList(BaseModel):
    scenes: list[SceneBlueprint]


class CharacterProfile(BaseModel):
    id: str
    name: str
    persona_description: str
    setting_description: str
    lighting_style: str = ""
    wardrobe_notes: str = ""


_AFFILIATE_COMPLIANCE_RULES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(
            r"\bdijamin\s+100%\s+putih\s+dalam\s+\d+\s+(?:hari|minggu|jam)\b",
            re.IGNORECASE,
        ),
        "Klaim hasil instan & persentase mutlak dilarang oleh kebijakan TikTok Shop / Shopee.",
        "membantu kulit tampak lebih cerah terawat",
    ),
    (
        re.compile(r"\bdijamin\s+100%\s+putih\b", re.IGNORECASE),
        "Klaim garansi pemutihan 100% berisiko pelanggaran kebijakan marketplace.",
        "membantu mencerahkan kulit secara bertahap",
    ),
    (
        re.compile(
            r"\b100%\s+putih\s+dalam(?:\s+\d+\s+(?:hari|minggu|jam))?\b",
            re.IGNORECASE,
        ),
        "Klaim putih instan 100% melanggar pedoman promosi kosmetik.",
        "membantu kulit tampak lebih cerah",
    ),
    (
        re.compile(
            r"\bmenghilangkan\s+jerawat\s+dalam\s+\d+\s+(?:hari|minggu|jam)\b",
            re.IGNORECASE,
        ),
        "Klaim menghilangkan jerawat dengan batas waktu pasti memicu penolakan iklan.",
        "membantu merawat kulit berjerawat",
    ),
    (
        re.compile(
            r"\bmenurunkan\s+berat\s+badan\s+\d+\s+kg\b",
            re.IGNORECASE,
        ),
        "Klaim penurunan berat badan angka spesifik melanggar aturan produk diet.",
        "membantu mendukung pola hidup dan diet sehat",
    ),
    (
        re.compile(r"\bampuh\s+menyembuhkan\b", re.IGNORECASE),
        "Klaim penyembuhan medis dilarang untuk konten afiliasi non-resep.",
        "membantu meredakan dan menjaga kenyamanan",
    ),
    (
        re.compile(r"\bmenyembuhkan\s+diabetes\b", re.IGNORECASE),
        "Klaim menyembuhkan penyakit kronis (diabetes) berisiko ban akun.",
        "membantu menjaga kebugaran tubuh",
    ),
    (
        re.compile(r"\bobat\s+kanker\b", re.IGNORECASE),
        "Klaim pengobatan penyakit berat (kanker) dilarang keras di marketplace.",
        "produk pendamping gaya hidup sehat",
    ),
    (
        re.compile(r"\bpasti\s+sembuh\b", re.IGNORECASE),
        "Janji kesembuhan mutlak ('pasti sembuh') merupakan pelanggaran klaim medis.",
        "membantu proses pemulihan",
    ),
    (
        re.compile(r"\bgaransi\s+sembuh\b", re.IGNORECASE),
        "Garansi kesembuhan dilarang oleh kebijakan konten afiliasi.",
        "mendukung kenyamanan dan pemulihan",
    ),
    (
        re.compile(r"\btanpa\s+efek\s+samping\b", re.IGNORECASE),
        "Klaim mutlak 'tanpa efek samping' tidak diperbolehkan pada iklan produk.",
        "nyaman digunakan sesuai petunjuk pemakaian",
    ),
)


def _match_leading_case(original: str, replacement: str) -> str:
    if original and original[0].isupper() and replacement:
        return replacement[0].upper() + replacement[1:]
    return replacement


def check_affiliate_compliance(script_text: str) -> dict[str, Any]:
    """Deterministically flag TikTok Shop / Shopee ban-trigger claims and rewrite safe copy."""
    text = script_text or ""
    if not text.strip():
        return {"passed": True, "violations": [], "safe_script": text}

    accepted: list[tuple[int, int, str, str, str]] = []
    for pattern, reason, replacement in _AFFILIATE_COMPLIANCE_RULES:
        for match in pattern.finditer(text):
            start, end = match.span()
            if any(not (end <= a_start or start >= a_end) for a_start, a_end, *_ in accepted):
                continue
            matched_phrase = match.group(0)
            adjusted_rep = _match_leading_case(matched_phrase, replacement)
            accepted.append((start, end, matched_phrase, reason, adjusted_rep))

    accepted.sort(key=lambda item: item[0])

    parts: list[str] = []
    cursor = 0
    violations: list[dict[str, str]] = []
    for start, end, matched_phrase, reason, adjusted_rep in accepted:
        parts.append(text[cursor:start])
        parts.append(adjusted_rep)
        cursor = end
        violations.append(
            {
                "matched_phrase": matched_phrase,
                "reason": reason,
                "suggested_replacement": adjusted_rep,
            }
        )
    parts.append(text[cursor:])
    safe_script = "".join(parts)

    return {
        "passed": len(violations) == 0,
        "violations": violations,
        "safe_script": safe_script,
    }


class _ProductMetaHTMLParser(HTMLParser):
    """Lightweight stdlib HTML parser for <title>, OpenGraph, and price meta tags."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_title = False
        self._title_parts: list[str] = []
        self.meta: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower_tag = tag.lower()
        if lower_tag == "title":
            self._in_title = True
            return

        if lower_tag == "meta":
            attr_map = {k.lower(): (v or "") for k, v in attrs if k}
            key = (
                attr_map.get("property")
                or attr_map.get("name")
                or attr_map.get("itemprop")
                or ""
            ).strip().lower()
            content = attr_map.get("content", "").strip()
            if key and content and key not in self.meta:
                self.meta[key] = content

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title and data:
            self._title_parts.append(data)

    @property
    def title_text(self) -> str:
        raw = "".join(self._title_parts)
        return _clean_text(raw)


def _clean_text(value: str) -> str:
    if not value:
        return ""
    unescaped = html.unescape(value)
    return _WHITESPACE_RE.sub(" ", unescaped).strip()


def _has_captcha_markers(html_text: str) -> bool:
    if not html_text:
        return False
    lower = html_text.lower()
    if "captcha" in lower or "verify you are human" in lower or "access denied" in lower:
        return True
    return _CAPTCHA_WORD_RE.search(lower) is not None


def _format_price(amount: str, currency: str) -> str:
    cleaned_amount = _clean_text(amount)
    cleaned_currency = _clean_text(currency)
    if not cleaned_amount:
        return ""
    if cleaned_currency and cleaned_currency.upper() not in cleaned_amount.upper():
        return f"{cleaned_currency} {cleaned_amount}"
    return cleaned_amount


def validate_photo_extension(path: Path) -> None:
    """Ensure uploaded product photo has a supported image extension."""
    ext = path.suffix.lower()
    if ext not in SUPPORTED_PHOTO_EXTENSIONS:
        allowed = ", ".join(sorted(SUPPORTED_PHOTO_EXTENSIONS))
        raise ValueError(
            f"Unsupported photo format '{ext or 'none'}'. Allowed: {allowed}"
        )


def fetch_product_metadata(url: str) -> ProductMetadata:
    """Fetch basic product metadata from an e-commerce URL without bypassing anti-bot gates."""
    cleaned_url = (url or "").strip()
    parsed = urlparse(cleaned_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ProductMetadata(
            status="manual_required",
            source_url=cleaned_url,
            message=(
                "URL produk tidak valid. Pastikan diawali http:// atau https:// "
                "atau isi detail produk secara manual."
            ),
        )

    headers = {
        "User-Agent": DEFAULT_USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
    }

    try:
        response = httpx.get(
            cleaned_url,
            headers=headers,
            timeout=10.0,
            follow_redirects=True,
        )
    except (httpx.HTTPError, ValueError):
        return ProductMetadata(
            status="manual_required",
            source_url=cleaned_url,
            message=_MANUAL_GUIDANCE_NETWORK,
        )

    if response.status_code in (403, 429) or response.status_code >= 400:
        return ProductMetadata(
            status="manual_required",
            source_url=cleaned_url,
            message=_MANUAL_GUIDANCE_BLOCKED,
        )

    body = response.text or ""
    if _has_captcha_markers(body):
        return ProductMetadata(
            status="manual_required",
            source_url=cleaned_url,
            message=_MANUAL_GUIDANCE_BLOCKED,
        )

    parser = _ProductMetaHTMLParser()
    parser.feed(body)
    parser.close()

    meta = parser.meta
    title = _clean_text(
        meta.get("og:title") or meta.get("twitter:title") or parser.title_text
    )
    description = _clean_text(
        meta.get("og:description")
        or meta.get("description")
        or meta.get("twitter:description")
        or ""
    )
    price_amount = (
        meta.get("product:price:amount")
        or meta.get("og:price:amount")
        or meta.get("price")
        or ""
    )
    price_currency = (
        meta.get("product:price:currency") or meta.get("og:price:currency") or ""
    )
    price = _format_price(price_amount, price_currency)

    if not title and not description:
        return ProductMetadata(
            status="manual_required",
            source_url=cleaned_url,
            message=_MANUAL_GUIDANCE_EMPTY,
        )

    return ProductMetadata(
        status="ok",
        title=title,
        price=price,
        description=description,
        reviews_text="",
        source_url=cleaned_url,
        message=None,
    )


def analyze_product_photos(photo_paths: list[Path], ai: AIClient) -> VisualProfile:
    """Analyze 1-5 product photos via Vision AI to produce an anti-hallucination VisualProfile."""
    if not photo_paths or len(photo_paths) > MAX_PRODUCT_PHOTOS:
        raise ValueError(
            f"Must provide between 1 and {MAX_PRODUCT_PHOTOS} product photos."
        )

    resolved_paths: list[Path] = []
    for raw_path in photo_paths:
        target = Path(raw_path)
        if not target.is_file():
            raise FileNotFoundError(f"Product photo not found: {target}")
        resolved_paths.append(target)

    schema_json = json.dumps(VisualProfile.model_json_schema(), ensure_ascii=False)
    system_prompt = (
        "You are a commercial product visual analyst for AI video production.\n"
        "Inspect the provided product photos carefully to lock exact colors, materials, "
        "scale/proportion relative to a human hand, logo/label placement, and structural details "
        "so downstream video generators do not hallucinate.\n"
        "Return ONLY valid JSON matching the requested schema."
    )
    user_prompt = (
        f"Analyze these {len(resolved_paths)} product reference photo(s) (indexed 1 to "
        f"{len(resolved_paths)}).\n"
        "Extract accurate visual grounding details:\n"
        "- accurate_colors: list of exact observed colors and finishes\n"
        "- materials: list of physical materials and textures\n"
        "- hand_proportion: realistic scale relative to a human hand/fingers\n"
        "- logo_placement: exact position and appearance of branding/labels\n"
        "- key_details: critical physical parts, ports, seams, or hardware\n\n"
        f"Required JSON Schema:\n{schema_json}"
    )

    return ai.complete_json(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        schema=VisualProfile,
        images=resolved_paths,
    )


def _format_product_context(product: ProductMetadata, visual: VisualProfile) -> str:
    return (
        f"Product Title: {product.title or '(unnamed)'}\n"
        f"Price: {product.price or '(not specified)'}\n"
        f"Description: {product.description or '(none)'}\n"
        f"Buyer Reviews / Objections: {product.reviews_text or '(none)'}\n\n"
        f"Visual Profile:\n"
        f"- Accurate Colors: {', '.join(visual.accurate_colors) or '(unspecified)'}\n"
        f"- Materials: {', '.join(visual.materials) or '(unspecified)'}\n"
        f"- Hand Proportion: {visual.hand_proportion or '(unspecified)'}\n"
        f"- Logo Placement: {visual.logo_placement or '(unspecified)'}\n"
        f"- Key Details: {visual.key_details or '(unspecified)'}"
    )


def generate_affiliate_hooks(
    product: ProductMetadata,
    visual: VisualProfile,
    ai: AIClient,
) -> list[HookOption]:
    """Generate 5-10 high-converting Indonesian affiliate hooks across 4 marketing angles."""
    schema_json = json.dumps(HookOptionList.model_json_schema(), ensure_ascii=False)
    system_prompt = (
        "You are an Indonesian TikTok Shop & Shopee Video affiliate strategist.\n"
        "Write scroll-stopping 0-3 second video hooks in natural conversational Indonesian "
        "that comply with marketplace rules (no exaggerated medical/cure claims or banned spam triggers).\n"
        "Return ONLY valid JSON matching the requested schema."
    )
    user_prompt = (
        f"{_format_product_context(product, visual)}\n\n"
        "Generate 5 to 10 diverse hook options covering ALL 4 marketing angles:\n"
        '1. "Pain-Point / Relatable Problem"\n'
        '2. "Visual Curiosity / Pattern Interrupt"\n'
        '3. "Social Proof & Skeptic Flip"\n'
        '4. "Direct Comparison"\n\n'
        f"Required JSON Schema:\n{schema_json}"
    )

    result = ai.complete_json(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        schema=HookOptionList,
    )
    return result.hooks[:10]


def generate_scene_blueprint(
    product: ProductMetadata,
    visual: VisualProfile,
    chosen_hook: str,
    video_style: str,
    target_generator: str,
    ai: AIClient,
    character: CharacterProfile | None = None,
) -> list[SceneBlueprint]:
    """Generate a 4-6 scene production blueprint (15-30s total) with 6 structured components per scene."""
    schema_json = json.dumps(SceneBlueprintList.model_json_schema(), ensure_ascii=False)
    character_instruction = (
        "\n7. Character Consistency Lock: keep the specified creator/character persona, "
        "setting, lighting style, and wardrobe consistent across every scene."
        if character is not None
        else ""
    )
    system_prompt = (
        "You are a commercial short-form AI video director and prompt engineer.\n"
        "Produce a 15-30 second scene-by-scene production blueprint (4 to 6 scenes, 3-5 seconds each).\n"
        "Every scene must include all 6 components:\n"
        "1. scene_number & timing\n"
        "2. reference_image_index (1-based index of the reference product photo)\n"
        "3. master_visual_prompt_en (detailed English prompt with subject, action, lens, camera move, lighting, texture)\n"
        "4. physics_guardrails (strict product consistency & hand physics constraints from the Visual Profile)\n"
        "5. negative_prompt (visual artifacts to avoid)\n"
        "6. audio_sfx_vo_id (natural Indonesian voiceover with intonation cues + SFX/ambient sound) and text_overlay_cta"
        f"{character_instruction}\n"
        "Return ONLY valid JSON matching the requested schema."
    )
    character_block = ""
    if character is not None:
        character_block = (
            "\n\nCharacter Consistency Lock (apply to EVERY scene):\n"
            f"- Name: {character.name}\n"
            f"- Persona: {character.persona_description}\n"
            f"- Setting: {character.setting_description}\n"
            f"- Lighting Style: {character.lighting_style or '(natural setting lighting)'}\n"
            f"- Wardrobe Notes: {character.wardrobe_notes or '(consistent everyday outfit)'}"
        )

    user_prompt = (
        f"{_format_product_context(product, visual)}{character_block}\n\n"
        f"Selected Hook: {chosen_hook}\n"
        f"Video Style: {video_style}\n"
        f"Target Generator: {target_generator}\n\n"
        "Ensure the final scene includes a clear keranjang kuning / checkout CTA.\n"
        f"Required JSON Schema:\n{schema_json}"
    )

    result = ai.complete_json(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        schema=SceneBlueprintList,
    )

    normalized: list[SceneBlueprint] = []
    for idx, scene in enumerate(result.scenes[:6], start=1):
        normalized.append(
            scene.model_copy(
                update={
                    "scene_number": scene.scene_number if scene.scene_number >= 1 else idx,
                    "reference_image_index": max(1, int(scene.reference_image_index)),
                }
            )
        )
    normalized.sort(key=lambda s: s.scene_number)
    return normalized
