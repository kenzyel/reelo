from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from reelo_engine.main import create_app
from reelo_engine.scraper import (
    ReviewMiningResult,
    detect_marketplace,
    mine_reviews_insights,
    scrape_product_with_playwright,
)


def test_detect_marketplace_identifies_indonesian_platforms() -> None:
    assert detect_marketplace("https://shopee.co.id/Tumbler-Stainless-i.123.456") == "shopee"
    assert detect_marketplace("https://shp.ee/abcd123") == "shopee"
    assert detect_marketplace("https://www.tiktok.com/@toko/product/12345") == "tiktok_shop"
    assert detect_marketplace("https://shop.tiktok.com/view/product/12345") == "tiktok_shop"
    assert detect_marketplace("https://vt.tiktok.com/ZS12345/") == "tiktok_shop"
    assert detect_marketplace("https://www.tokopedia.com/toko/produk-keren") == "tokopedia"
    assert detect_marketplace("https://tokopedia.link/xyz123") == "tokopedia"
    assert detect_marketplace("https://www.lazada.co.id/products/kabel-i123.html") == "lazada"
    assert detect_marketplace("https://s.lazada.co.id/s.abc") == "lazada"
    assert detect_marketplace("https://example.com/product/abc") == "generic"
    assert detect_marketplace("") == "generic"


def test_scrape_with_playwright_degrades_gracefully_on_missing_browser_or_captcha(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile_dir = tmp_path / "browser_profile"

    # Case 1: Playwright Chromium executable missing -> must degrade cleanly without raising
    class MissingBrowserChromium:
        def launch_persistent_context(self, **kwargs: Any) -> Any:
            raise RuntimeError(
                "BrowserType.launch_persistent_context: Executable doesn't exist at C:\\ms-playwright\\chromium\\chrome.exe"
            )

    class MissingBrowserPlaywright:
        chromium = MissingBrowserChromium()

    class MissingBrowserCtxMgr:
        def __enter__(self) -> MissingBrowserPlaywright:
            return MissingBrowserPlaywright()

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
            return False

    monkeypatch.setattr(
        "reelo_engine.scraper.sync_playwright",
        lambda: MissingBrowserCtxMgr(),
    )

    missing_res = scrape_product_with_playwright(
        "https://shopee.co.id/Produk-Test-i.1.2",
        profile_dir=profile_dir,
    )
    assert missing_res["status"] == "manual_required"
    assert missing_res["marketplace"] == "shopee"
    assert missing_res["message"] and len(missing_res["message"].strip()) > 0
    assert missing_res["reviews"] == []

    # Case 2: CAPTCHA / Login gate HTML page -> must return manual_required AND close context in finally
    closed_tracker = {"closed": False}

    class FakeCaptchaPage:
        def set_default_timeout(self, timeout_ms: int) -> None:
            return None

        def goto(self, url: str, **kwargs: Any) -> None:
            return None

        def wait_for_load_state(self, state: str, **kwargs: Any) -> None:
            return None

        def content(self) -> str:
            return (
                "<html><head><title>Verify you are human</title></head>"
                "<body><h1>Security Check</h1>"
                "<p>Silakan selesaikan CAPTCHA untuk melanjutkan.</p>"
                "</body></html>"
            )

        def title(self) -> str:
            return "Verify you are human"

        def evaluate(self, script: str) -> Any:
            return {}

    class FakeCaptchaContext:
        def __init__(self) -> None:
            self.pages = [FakeCaptchaPage()]

        def new_page(self) -> FakeCaptchaPage:
            return self.pages[0]

        def close(self) -> None:
            closed_tracker["closed"] = True

    class FakeCaptchaChromium:
        def launch_persistent_context(self, **kwargs: Any) -> FakeCaptchaContext:
            assert kwargs.get("user_data_dir") == str(profile_dir)
            assert kwargs.get("headless") is True
            return FakeCaptchaContext()

    class FakeCaptchaPlaywright:
        chromium = FakeCaptchaChromium()

    class FakeCaptchaCtxMgr:
        def __enter__(self) -> FakeCaptchaPlaywright:
            return FakeCaptchaPlaywright()

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
            return False

    monkeypatch.setattr(
        "reelo_engine.scraper.sync_playwright",
        lambda: FakeCaptchaCtxMgr(),
    )

    captcha_res = scrape_product_with_playwright(
        "https://www.tokopedia.com/toko/tumbler",
        profile_dir=profile_dir,
        timeout_ms=5000,
    )
    assert captcha_res["status"] == "manual_required"
    assert captcha_res["marketplace"] == "tokopedia"
    assert captcha_res["message"] and "manual" in captcha_res["message"].lower()
    assert closed_tracker["closed"] is True

    # Case 3: Timeout during goto -> must still close context in finally and return manual_required
    timeout_closed = {"closed": False}

    class FakeTimeoutPage:
        def set_default_timeout(self, timeout_ms: int) -> None:
            return None

        def goto(self, url: str, **kwargs: Any) -> None:
            raise TimeoutError("Navigation timeout of 5000 ms exceeded")

    class FakeTimeoutContext:
        pages: list[Any] = []

        def new_page(self) -> FakeTimeoutPage:
            return FakeTimeoutPage()

        def close(self) -> None:
            timeout_closed["closed"] = True

    class FakeTimeoutChromium:
        def launch_persistent_context(self, **kwargs: Any) -> FakeTimeoutContext:
            return FakeTimeoutContext()

    class FakeTimeoutPlaywright:
        chromium = FakeTimeoutChromium()

    class FakeTimeoutCtxMgr:
        def __enter__(self) -> FakeTimeoutPlaywright:
            return FakeTimeoutPlaywright()

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
            return False

    monkeypatch.setattr(
        "reelo_engine.scraper.sync_playwright",
        lambda: FakeTimeoutCtxMgr(),
    )

    timeout_res = scrape_product_with_playwright(
        "https://www.lazada.co.id/products/item-123.html",
        profile_dir=profile_dir,
        timeout_ms=5000,
    )
    assert timeout_res["status"] == "manual_required"
    assert timeout_res["marketplace"] == "lazada"
    assert timeout_closed["closed"] is True

    # Case 4: Clean product page -> extracts title, price, description, reviews and closes context
    ok_closed = {"closed": False}

    class FakeOkPage:
        def set_default_timeout(self, timeout_ms: int) -> None:
            return None

        def goto(self, url: str, **kwargs: Any) -> None:
            return None

        def wait_for_load_state(self, state: str, **kwargs: Any) -> None:
            return None

        def content(self) -> str:
            return (
                "<html><head>"
                '<meta property="og:title" content="Serum Vitamin C Brightening 30ml" />'
                '<meta property="og:description" content="Serum ringan cepat meresap." />'
                '<meta property="product:price:amount" content="89000" />'
                '<meta property="product:price:currency" content="IDR" />'
                "</head><body><h1>Serum Vitamin C Brightening 30ml</h1></body></html>"
            )

        def title(self) -> str:
            return "Serum Vitamin C Brightening 30ml"

        def evaluate(self, script: str) -> Any:
            return {
                "title": "Serum Vitamin C Brightening 30ml",
                "price": "Rp89.000",
                "description": "Serum ringan cepat meresap.",
                "reviews": [
                    "Cepat meresap dan tidak lengket di kulit.",
                    "Packing kurang aman, dus sedikit penyok tapi isi aman.",
                ],
            }

    class FakeOkContext:
        def __init__(self) -> None:
            self.pages = [FakeOkPage()]

        def new_page(self) -> FakeOkPage:
            return self.pages[0]

        def close(self) -> None:
            ok_closed["closed"] = True

    class FakeOkChromium:
        def launch_persistent_context(self, **kwargs: Any) -> FakeOkContext:
            return FakeOkContext()

    class FakeOkPlaywright:
        chromium = FakeOkChromium()

    class FakeOkCtxMgr:
        def __enter__(self) -> FakeOkPlaywright:
            return FakeOkPlaywright()

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
            return False

    monkeypatch.setattr(
        "reelo_engine.scraper.sync_playwright",
        lambda: FakeOkCtxMgr(),
    )

    ok_res = scrape_product_with_playwright(
        "https://shopee.co.id/Serum-Vitamin-C-i.10.20",
        profile_dir=profile_dir,
    )
    assert ok_res["status"] == "ok"
    assert ok_res["marketplace"] == "shopee"
    assert ok_res["title"] == "Serum Vitamin C Brightening 30ml"
    assert ok_res["price"] == "Rp89.000"
    assert len(ok_res["reviews"]) == 2
    assert ok_closed["closed"] is True


def test_mine_reviews_insights_extracts_complaints_and_praises_deterministically() -> None:
    reviews_text = (
        "Barang bagus banget, pengiriman cepat dan bahan adem nyaman dipakai.\n"
        "Sayang ukurannya agak kecil dan pengemasan kurang rapi.\n"
        "Kualitas mantap, tidak bocor, recommended banget buat harian!\n"
        "Minus di harga agak mahal dan warna sedikit beda dari foto."
    )
    result = mine_reviews_insights(reviews_text, ai=None)
    assert isinstance(result, ReviewMiningResult)
    assert result.status == "ok"
    assert len(result.raw_reviews) == 4
    assert len(result.praises) >= 2
    assert len(result.complaints) >= 2
    assert any("cepat" in p.lower() or "nyaman" in p.lower() or "mantap" in p.lower() for p in result.praises)
    assert any("kecil" in c.lower() or "kurang" in c.lower() or "mahal" in c.lower() for c in result.complaints)

    # When AI fails, fallback should still produce deterministic insights
    class FailingAI:
        def complete_json(self, **kwargs: Any) -> Any:
            raise RuntimeError("Ollama offline")

    fallback_res = mine_reviews_insights(reviews_text, ai=FailingAI())  # type: ignore[arg-type]
    assert fallback_res.status == "ok"
    assert len(fallback_res.praises) >= 2
    assert len(fallback_res.complaints) >= 2

    # When AI succeeds, structured AI complaints & praises are returned
    class WorkingAI:
        def complete_json(self, **kwargs: Any) -> Any:
            schema = kwargs["schema"]
            return schema(
                complaints=["Ukuran agak kecil", "Pengemasan kurang rapi"],
                praises=["Pengiriman cepat", "Bahan adem dan nyaman"],
            )

    ai_res = mine_reviews_insights(reviews_text, ai=WorkingAI())  # type: ignore[arg-type]
    assert ai_res.status == "ok"
    assert ai_res.complaints == ["Ukuran agak kecil", "Pengemasan kurang rapi"]
    assert ai_res.praises == ["Pengiriman cepat", "Bahan adem dan nyaman"]

    # Empty reviews -> manual_required
    empty_res = mine_reviews_insights("   \n  ", ai=None)
    assert empty_res.status == "manual_required"
    assert empty_res.raw_reviews == []
    assert empty_res.message is not None


def test_review_mining_and_fetch_url_playwright_endpoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REELO_APPDATA_DIR", str(tmp_path / "appdata"))
    db_path = tmp_path / "reelo.db"

    def fake_scrape(url: str, profile_dir: Path, timeout_ms: int = 15000) -> dict[str, Any]:
        if "captcha" in url:
            return {
                "status": "manual_required",
                "marketplace": "shopee",
                "title": "",
                "price": "",
                "description": "",
                "reviews": [],
                "message": "CAPTCHA terdeteksi di Shopee. Silakan tempel data produk secara manual.",
            }
        return {
            "status": "ok",
            "marketplace": "tokopedia",
            "title": "Tumbler Vacuum 1L",
            "price": "Rp129.000",
            "description": "Stainless 304 tahan dingin 24 jam.",
            "reviews": [
                "Dingin awet seharian dan anti bocor!",
                "Pengiriman agak lama tapi packing aman.",
            ],
            "message": None,
        }

    monkeypatch.setattr("reelo_engine.main.scrape_product_with_playwright", fake_scrape)
    monkeypatch.setattr("reelo_engine.main.AIClient", lambda *args, **kwargs: None)

    app = create_app(db_path=db_path)
    with TestClient(app) as client:
        # 1. fetch-url with use_playwright=True -> ok
        ok_fetch = client.post(
            "/api/affiliate/fetch-url",
            json={"url": "https://www.tokopedia.com/toko/tumbler", "use_playwright": True},
        )
        assert ok_fetch.status_code == 200
        ok_body = ok_fetch.json()
        assert ok_body["status"] == "ok"
        assert ok_body["title"] == "Tumbler Vacuum 1L"
        assert ok_body["price"] == "Rp129.000"
        assert "anti bocor" in ok_body["reviews_text"]

        # 2. fetch-url with use_playwright=True on CAPTCHA -> manual_required cleanly (HTTP 200)
        cap_fetch = client.post(
            "/api/affiliate/fetch-url",
            json={"url": "https://shopee.co.id/captcha-check", "use_playwright": True},
        )
        assert cap_fetch.status_code == 200
        cap_body = cap_fetch.json()
        assert cap_body["status"] == "manual_required"
        assert "CAPTCHA" in (cap_body["message"] or "")

        # 3. Create affiliate project + item with source_url
        proj_res = client.post(
            "/api/projects",
            json={"name": "Tumbler Scraper Test", "type": "affiliate"},
        )
        assert proj_res.status_code == 201
        project_id = proj_res.json()["id"]

        item_res = client.post(
            f"/api/affiliate/projects/{project_id}/item",
            json={
                "source_url": "https://www.tokopedia.com/toko/tumbler",
                "title": "Tumbler Vacuum 1L",
                "price": "Rp129.000",
                "description": "Stainless 304",
            },
        )
        assert item_res.status_code == 200

        # 4. Review mining with use_playwright=True (omitting reviews_text -> scrapes source_url and persists reviews)
        mine_scrape_res = client.post(
            f"/api/affiliate/projects/{project_id}/review-mining",
            json={"use_playwright": True},
        )
        assert mine_scrape_res.status_code == 200
        mine_scrape_body = mine_scrape_res.json()
        assert mine_scrape_body["status"] == "ok"
        assert len(mine_scrape_body["raw_reviews"]) == 2
        assert len(mine_scrape_body["praises"]) >= 1
        assert len(mine_scrape_body["complaints"]) >= 1

        # Verify reviews were persisted onto affiliate_items
        state_res = client.get(f"/api/affiliate/projects/{project_id}")
        assert state_res.status_code == 200
        persisted_reviews = state_res.json()["item"]["reviews_text"]
        assert "anti bocor" in persisted_reviews

        # 5. Review mining with explicit reviews_text -> updates persisted reviews & returns insights
        mine_manual_res = client.post(
            f"/api/affiliate/projects/{project_id}/review-mining",
            json={
                "reviews_text": (
                    "Bahannya tebal dan kokoh banget.\n"
                    "Sayang tutupnya agak keras dibuka."
                ),
                "use_playwright": False,
            },
        )
        assert mine_manual_res.status_code == 200
        mine_manual_body = mine_manual_res.json()
        assert mine_manual_body["status"] == "ok"
        assert any("tebal" in p.lower() or "kokoh" in p.lower() for p in mine_manual_body["praises"])
        assert any("keras" in c.lower() or "sayang" in c.lower() for c in mine_manual_body["complaints"])

        # 6. Unknown project -> 404
        missing_proj = client.post(
            "/api/affiliate/projects/nonexistent-id/review-mining",
            json={"reviews_text": "Bagus"},
        )
        assert missing_proj.status_code == 404

        # 7. CAPTCHA during review-mining with use_playwright=True -> manual_required cleanly
        client.post(
            f"/api/affiliate/projects/{project_id}/item",
            json={
                "source_url": "https://shopee.co.id/captcha-product",
                "title": "Tumbler Vacuum 1L",
                "reviews_text": "",
            },
        )
        cap_mine = client.post(
            f"/api/affiliate/projects/{project_id}/review-mining",
            json={"use_playwright": True},
        )
        assert cap_mine.status_code == 200
        assert cap_mine.json()["status"] == "manual_required"
        assert "CAPTCHA" in (cap_mine.json()["message"] or "")
