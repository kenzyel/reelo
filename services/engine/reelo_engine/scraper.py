from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright
from pydantic import BaseModel, Field

from reelo_engine.affiliate import (
    _ProductMetaHTMLParser,
    _clean_text,
    _format_price,
    _has_captcha_markers,
)
from reelo_engine.ai_client import AIClient

MarketplaceName = Literal["shopee", "tiktok_shop", "tokopedia", "lazada", "generic"]

_MARKETPLACE_LABELS: dict[MarketplaceName, str] = {
    "shopee": "Shopee",
    "tiktok_shop": "TikTok Shop",
    "tokopedia": "Tokopedia",
    "lazada": "Lazada",
    "generic": "situs produk",
}

_ANTI_BOT_EXTRA_MARKERS: tuple[str, ...] = (
    "are you human",
    "security check",
    "slider verification",
    "slide to verify",
    "geser untuk verifikasi",
    "verifikasi keamanan",
    "login to continue",
    "log in to continue",
    "masuk untuk melanjutkan",
    "silakan masuk",
    "please sign in",
    "cf-challenge",
    "turnstile",
    "datadome",
)

_LOGIN_GATE_PATH_FRAGMENTS: tuple[str, ...] = (
    "/login",
    "/signin",
    "/verify",
    "/captcha",
    "/checkpoint",
    "/security-check",
)

_EXTRACT_DOM_SCRIPT = """() => {
  const pickText = (selectors) => {
    for (const sel of selectors) {
      const el = document.querySelector(sel);
      if (el) {
        const text = (el.getAttribute('content') || el.innerText || el.textContent || '').trim();
        if (text) return text;
      }
    }
    return '';
  };

  const title = pickText([
    'meta[property="og:title"]',
    '[data-testid="lblPDPDetailProductName"]',
    'h1',
    'title'
  ]);

  const price = pickText([
    '[data-testid="lblPDPDetailProductPrice"]',
    '.pqTWkA',
    '.pdp-price',
    'meta[property="product:price:amount"]',
    'meta[property="og:price:amount"]',
    '[itemprop="price"]'
  ]);

  const description = pickText([
    '[data-testid="lblPDPDescriptionProduk"]',
    'meta[property="og:description"]',
    'meta[name="description"]',
    '[itemprop="description"]',
    '.product-detail'
  ]);

  const reviewSelectors = [
    '[data-testid="lblItemUlasan"]',
    '.shopee-product-rating__content',
    '.review-content',
    '[data-e2e="review-content"]',
    '.item-content .content',
    '[itemprop="reviewBody"]'
  ];
  const seen = new Set();
  const reviews = [];
  for (const sel of reviewSelectors) {
    const nodes = document.querySelectorAll(sel);
    for (const node of nodes) {
      const text = (node.innerText || node.textContent || '').replace(/\\s+/g, ' ').trim();
      if (text && text.length >= 4 && !seen.has(text)) {
        seen.add(text);
        reviews.push(text);
        if (reviews.length >= 25) break;
      }
    }
    if (reviews.length >= 25) break;
  }

  return { title, price, description, reviews };
}"""

_CLAUSE_SPLIT_RE = re.compile(r"[.!?\n;]+")
_CONTRAST_SPLIT_RE = re.compile(
    r"\b(?:tapi|tetapi|namun|sayangnya|sayang|minus|cuma|but|however|unfortunately)\b",
    re.IGNORECASE,
)
_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s*")

_NEGATED_NEGATIVE_RE = re.compile(
    r"\b(?:tidak|nggak|enggak|gak|ga|anti|bebas|no|not|never)\s+"
    r"(?:bocor|lengket|mahal|lama|lambat|bau|panas|mengecewakan|kecewa|pecah|rusak|luntur|ngelupas|leak)\b",
    re.IGNORECASE,
)

_COMPLAINT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:kurang|jelek|rusak|bocor|pecah|penyok|lama|lambat|telat|mahal|"
        r"kecil|sempit|tipis|panas|bau|kasar|susah|keras|ribet|beda|kecewa|"
        r"sayang|sayangnya|minus|cacat|sobek|patah|mati|error|lengket|luntur|"
        r"ngelupas|mengecewakan|bikin\s+panas|agak\s+berat)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:tidak|nggak|enggak|gak|ga)\s+(?:sesuai|tahan|awet|rapat|rapi|cocok|berfungsi|nyala)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:bad|poor|broken|slow|leak|leaks|expensive|small|hard|"
        r"disappointed|issue|problem|defective|flimsy|overpriced)\b",
        re.IGNORECASE,
    ),
)

_PRAISE_PATTERNS: tuple[re.Pattern[str], ...] = (
    _NEGATED_NEGATIVE_RE,
    re.compile(
        r"\b(?:bagus|baik|mantap|keren|cepat|kilat|awet|tahan|kokoh|tebal|"
        r"nyaman|adem|lembut|harum|wangi|rapi|aman|recommended|rekomen|puas|"
        r"suka|worth|ori|original|sesuai|murah|terjangkau|halus|ringan|"
        r"cepat\s+meresap|enak\s+dipakai|juara|terbaik|oke|ok)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:good|great|fast|durable|comfortable|love|sturdy|worth\s+it|"
        r"clean|smooth|awesome|nice|solid)\b",
        re.IGNORECASE,
    ),
)


class ReviewMiningResult(BaseModel):
    status: Literal["ok", "manual_required"]
    complaints: list[str] = Field(default_factory=list)
    praises: list[str] = Field(default_factory=list)
    raw_reviews: list[str] = Field(default_factory=list)
    message: str | None = None


class _ReviewInsightsLLM(BaseModel):
    complaints: list[str] = Field(default_factory=list)
    praises: list[str] = Field(default_factory=list)


def detect_marketplace(url: str) -> MarketplaceName:
    """Identify supported Indonesian e-commerce marketplace from a product URL."""
    cleaned = (url or "").strip()
    if not cleaned:
        return "generic"
    parsed = urlparse(cleaned)
    host = parsed.netloc.lower()
    if not host:
        return "generic"

    if "shopee." in host or host == "shp.ee" or host.endswith(".shp.ee"):
        return "shopee"
    if "tiktok.com" in host or "tiktokv.com" in host:
        return "tiktok_shop"
    if "tokopedia.com" in host or host == "tokopedia.link" or host.endswith(".tokopedia.link"):
        return "tokopedia"
    if "lazada." in host:
        return "lazada"
    return "generic"


def _is_anti_bot_or_login_gate(html_text: str, page_title: str = "", page_url: str = "") -> bool:
    combined = f"{page_title}\n{html_text}"
    if _has_captcha_markers(combined):
        return True
    lower = combined.lower()
    if any(marker in lower for marker in _ANTI_BOT_EXTRA_MARKERS):
        return True

    if page_url:
        parsed_page = urlparse(page_url.lower())
        path = parsed_page.path or ""
        host = parsed_page.netloc or ""
        if any(frag in path for frag in _LOGIN_GATE_PATH_FRAGMENTS):
            return True
        if host.startswith(("login.", "accounts.", "captcha.")):
            return True
    return False


def _manual_result(
    marketplace: MarketplaceName,
    message: str,
) -> dict[str, Any]:
    return {
        "status": "manual_required",
        "marketplace": marketplace,
        "title": "",
        "price": "",
        "description": "",
        "reviews": [],
        "message": message,
    }


def _dedup_preserve_order(items: list[str], limit: int = 25) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw in items:
        cleaned = _clean_text(str(raw))
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
        if len(result) >= limit:
            break
    return result


def _parse_html_meta_fallback(html_text: str) -> tuple[str, str, str]:
    if not html_text:
        return "", "", ""
    parser = _ProductMetaHTMLParser()
    parser.feed(html_text)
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
    return title, price, description


def scrape_product_with_playwright(
    url: str,
    profile_dir: Path,
    timeout_ms: int = 15000,
) -> dict[str, Any]:
    """Scrape marketplace product metadata & reviews using a persistent headless Chromium context.

    Never attempts to solve or bypass CAPTCHAs/anti-bot gates; closes context in `finally`
    and degrades cleanly to `status="manual_required"` with Indonesian guidance.
    """
    cleaned_url = (url or "").strip()
    marketplace = detect_marketplace(cleaned_url)
    marketplace_label = _MARKETPLACE_LABELS[marketplace]

    parsed = urlparse(cleaned_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return _manual_result(
            marketplace,
            "URL produk tidak valid. Pastikan diawali http:// atau https:// atau tempel data secara manual.",
        )

    resolved_profile = Path(profile_dir)
    resolved_profile.mkdir(parents=True, exist_ok=True)

    context: Any = None
    try:
        with sync_playwright() as p:
            try:
                context = p.chromium.launch_persistent_context(
                    user_data_dir=str(resolved_profile),
                    headless=True,
                    viewport={"width": 1280, "height": 800},
                    locale="id-ID",
                )
                pages = getattr(context, "pages", None) or []
                page = pages[0] if pages else context.new_page()
                page.set_default_timeout(timeout_ms)
                page.goto(cleaned_url, wait_until="domcontentloaded", timeout=timeout_ms)
                try:
                    page.wait_for_load_state("networkidle", timeout=min(timeout_ms, 4000))
                except Exception:
                    pass

                html_content = page.content() or ""
                page_title = page.title() or ""
                page_url = str(getattr(page, "url", "") or cleaned_url)

                if _is_anti_bot_or_login_gate(
                    html_content, page_title=page_title, page_url=page_url
                ):
                    return _manual_result(
                        marketplace,
                        (
                            f"Terdeteksi CAPTCHA atau gerbang login di {marketplace_label}. "
                            "Reelo tidak melewati verifikasi anti-bot secara otomatis — silakan "
                            "salin dan tempel detail serta ulasan produk secara manual."
                        ),
                    )

                extracted = page.evaluate(_EXTRACT_DOM_SCRIPT)
                dom_data = extracted if isinstance(extracted, dict) else {}
                meta_title, meta_price, meta_desc = _parse_html_meta_fallback(html_content)

                title = _clean_text(str(dom_data.get("title") or "")) or meta_title
                price = _clean_text(str(dom_data.get("price") or "")) or meta_price
                description = (
                    _clean_text(str(dom_data.get("description") or "")) or meta_desc
                )
                raw_reviews = dom_data.get("reviews") or []
                reviews = _dedup_preserve_order(
                    [str(r) for r in raw_reviews if str(r).strip()],
                    limit=25,
                )

                if not title and not description and not reviews:
                    return _manual_result(
                        marketplace,
                        (
                            f"Halaman {marketplace_label} tidak menampilkan detail produk secara langsung "
                            "(kemungkinan memerlukan login). Silakan salin dan tempel data secara manual."
                        ),
                    )

                return {
                    "status": "ok",
                    "marketplace": marketplace,
                    "title": title,
                    "price": price,
                    "description": description,
                    "reviews": reviews,
                    "message": None,
                }
            finally:
                if context is not None:
                    try:
                        context.close()
                    except Exception:
                        pass
    except Exception as exc:
        err_lower = str(exc).lower()
        if "executable doesn't exist" in err_lower or "playwright install" in err_lower:
            return _manual_result(
                marketplace,
                (
                    "Browser Chromium Playwright belum terpasang (jalankan "
                    "`playwright install chromium`). Sementara ini, silakan tempel detail "
                    "dan ulasan produk secara manual."
                ),
            )
        if isinstance(exc, TimeoutError) or "timeout" in err_lower:
            return _manual_result(
                marketplace,
                (
                    f"Koneksi ke {marketplace_label} melebihi batas waktu ({timeout_ms} ms). "
                    "Silakan coba lagi atau tempel detail serta ulasan produk secara manual."
                ),
            )
        return _manual_result(
            marketplace,
            (
                f"Gagal membaca halaman {marketplace_label} secara otomatis. "
                "Silakan salin dan tempel detail serta ulasan produk secara manual."
            ),
        )


def _split_review_lines(reviews_text: str) -> list[str]:
    lines: list[str] = []
    for raw_line in (reviews_text or "").splitlines():
        cleaned = _BULLET_PREFIX_RE.sub("", raw_line).strip()
        if cleaned:
            lines.append(cleaned)
    return _dedup_preserve_order(lines, limit=50)


def _split_clauses(review_line: str) -> list[str]:
    clauses: list[str] = []
    for sentence in _CLAUSE_SPLIT_RE.split(review_line):
        for part in _CONTRAST_SPLIT_RE.split(sentence):
            cleaned = _clean_text(part)
            if len(cleaned) >= 4:
                clauses.append(cleaned)
    return clauses


def _extract_reviews_deterministically(
    raw_reviews: list[str],
) -> tuple[list[str], list[str]]:
    complaints: list[str] = []
    praises: list[str] = []

    for line in raw_reviews:
        for clause in _split_clauses(line):
            has_negated_negative = _NEGATED_NEGATIVE_RE.search(clause) is not None
            clause_without_negated = (
                _NEGATED_NEGATIVE_RE.sub(" ", clause)
                if has_negated_negative
                else clause
            )
            is_complaint = any(
                pat.search(clause_without_negated) is not None
                for pat in _COMPLAINT_PATTERNS
            )
            is_praise = has_negated_negative or any(
                pat.search(clause) is not None for pat in _PRAISE_PATTERNS
            )

            if is_complaint:
                complaints.append(clause)
            if is_praise and not is_complaint:
                praises.append(clause)

    return (
        _dedup_preserve_order(complaints, limit=12),
        _dedup_preserve_order(praises, limit=12),
    )


def mine_reviews_insights(
    reviews_text: str,
    ai: AIClient | None = None,
) -> ReviewMiningResult:
    """Extract structured buyer complaints (objection handling) and praises (selling points).

    Uses `ai.complete_json` when provided and falls back deterministically when `ai is None`
    or AI fails, ensuring zero mandatory cloud cost.
    """
    raw_reviews = _split_review_lines(reviews_text)
    if not raw_reviews:
        return ReviewMiningResult(
            status="manual_required",
            complaints=[],
            praises=[],
            raw_reviews=[],
            message=(
                "Belum ada ulasan pembeli untuk dianalisis. "
                "Tempelkan ulasan produk secara manual atau ambil dari halaman produk."
            ),
        )

    if ai is not None:
        schema_json = json.dumps(_ReviewInsightsLLM.model_json_schema(), ensure_ascii=False)
        system_prompt = (
            "Kamu adalah analis riset pasar e-commerce Indonesia.\n"
            "Ekstrak daftar keluhan/keberatan utama pembeli (complaints) untuk bahan objection handling "
            "dan poin pujian/keunggulan produk (praises) untuk bahan selling point video afiliasi.\n"
            "Tulis ringkas dalam Bahasa Indonesia sesuai fakta ulasan. "
            "Kembalikan HANYA JSON yang valid sesuai skema."
        )
        joined_reviews = "\n".join(f"- {r}" for r in raw_reviews[:30])
        user_prompt = (
            f"Ulasan pembeli:\n{joined_reviews}\n\n"
            f"Required JSON Schema:\n{schema_json}"
        )
        try:
            parsed = ai.complete_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema=_ReviewInsightsLLM,
            )
            ai_complaints = _dedup_preserve_order(parsed.complaints, limit=12)
            ai_praises = _dedup_preserve_order(parsed.praises, limit=12)
            if ai_complaints or ai_praises:
                return ReviewMiningResult(
                    status="ok",
                    complaints=ai_complaints,
                    praises=ai_praises,
                    raw_reviews=raw_reviews,
                    message=None,
                )
        except Exception:
            pass

    det_complaints, det_praises = _extract_reviews_deterministically(raw_reviews)
    return ReviewMiningResult(
        status="ok",
        complaints=det_complaints,
        praises=det_praises,
        raw_reviews=raw_reviews,
        message=None,
    )
