from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from reelo_engine.affiliate import (
    HookOption,
    HookOptionList,
    ProductMetadata,
    SceneBlueprint,
    SceneBlueprintList,
    VisualProfile,
    analyze_product_photos,
    fetch_product_metadata,
    generate_affiliate_hooks,
    generate_scene_blueprint,
)
from reelo_engine.main import create_app


def test_fetch_product_metadata_degrades_gracefully_on_403_or_captcha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_get_403(url: str, **kwargs: Any) -> httpx.Response:
        request = httpx.Request("GET", url)
        return httpx.Response(
            status_code=403,
            text="Access Denied - Please verify you are human (CAPTCHA)",
            request=request,
        )

    monkeypatch.setattr(httpx, "get", fake_get_403)
    meta_403 = fetch_product_metadata("https://shopee.co.id/product-test")
    assert meta_403.status == "manual_required"
    assert meta_403.source_url == "https://shopee.co.id/product-test"
    assert meta_403.message is not None and len(meta_403.message.strip()) > 0

    def fake_get_200_captcha(url: str, **kwargs: Any) -> httpx.Response:
        request = httpx.Request("GET", url)
        html_body = (
            "<html><head><title>Security Check</title></head>"
            "<body><h1>Verify you are human</h1>"
            "<p>Complete the CAPTCHA below to prove you are not a robot.</p>"
            "</body></html>"
        )
        return httpx.Response(status_code=200, text=html_body, request=request)

    monkeypatch.setattr(httpx, "get", fake_get_200_captcha)
    meta_captcha = fetch_product_metadata("https://www.tokopedia.com/toko/produk-x")
    assert meta_captcha.status == "manual_required"
    assert meta_captcha.message is not None and len(meta_captcha.message.strip()) > 0

    def fake_get_429(url: str, **kwargs: Any) -> httpx.Response:
        request = httpx.Request("GET", url)
        return httpx.Response(status_code=429, text="Too many requests", request=request)

    monkeypatch.setattr(httpx, "get", fake_get_429)
    meta_429 = fetch_product_metadata("https://www.lazada.co.id/products/abc")
    assert meta_429.status == "manual_required"
    assert meta_429.message is not None

    def fake_get_timeout(url: str, **kwargs: Any) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(httpx, "get", fake_get_timeout)
    meta_timeout = fetch_product_metadata("https://www.tiktok.com/@shop/product/123")
    assert meta_timeout.status == "manual_required"
    assert meta_timeout.message is not None


def test_fetch_product_metadata_parses_opengraph_tags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_get(url: str, **kwargs: Any) -> httpx.Response:
        captured["url"] = url
        captured["timeout"] = kwargs.get("timeout")
        captured["headers"] = kwargs.get("headers")
        request = httpx.Request("GET", url)
        html_body = """
        <!doctype html>
        <html>
          <head>
            <meta name="robots" content="index, follow" />
            <title>Fallback Title | Toko</title>
            <meta property="og:title" content="Kabel Charger Fast Charging 100W Braided" />
            <meta property="og:description" content="Kabel nylon anti putus dengan konektor aluminium." />
            <meta property="product:price:amount" content="49000" />
            <meta property="product:price:currency" content="IDR" />
          </head>
          <body><h1>Produk</h1></body>
        </html>
        """
        return httpx.Response(status_code=200, text=html_body, request=request)

    monkeypatch.setattr(httpx, "get", fake_get)

    meta = fetch_product_metadata("https://example.com/produk/kabel-100w")
    assert captured["timeout"] == 10.0
    assert "User-Agent" in (captured["headers"] or {})
    assert meta.status == "ok"
    assert meta.title == "Kabel Charger Fast Charging 100W Braided"
    assert meta.description == "Kabel nylon anti putus dengan konektor aluminium."
    assert "49000" in meta.price
    assert meta.source_url == "https://example.com/produk/kabel-100w"


def test_analyze_product_photos_validates_bounds_and_passes_images(
    tmp_path: Path,
) -> None:
    img1 = tmp_path / "photo1.png"
    img2 = tmp_path / "photo2.jpg"
    img1.write_bytes(b"\x89PNG\r\n\x1a\nfake1")
    img2.write_bytes(b"\xff\xd8\xff\xe0fake2")

    captured_images: list[Path] = []

    class FakeVisionAI:
        def complete_json(
            self,
            system_prompt: str,
            user_prompt: str,
            schema: type[VisualProfile],
            images: list[Path] | None = None,
        ) -> VisualProfile:
            if images:
                captured_images.extend(images)
            return VisualProfile(
                accurate_colors=["matte black", "gunmetal grey"],
                materials=["braided nylon", "anodized aluminum"],
                hand_proportion="connector head is 2.5cm, comfortably fits between thumb and index finger",
                logo_placement="engraved silver wordmark on top connector collar",
                key_details="reinforced rubber strain-relief neck with gold-plated USB-C pins",
            )

    with pytest.raises(ValueError):
        analyze_product_photos([], FakeVisionAI())  # type: ignore[arg-type]

    too_many = [img1] * 6
    with pytest.raises(ValueError):
        analyze_product_photos(too_many, FakeVisionAI())  # type: ignore[arg-type]

    missing = tmp_path / "missing.png"
    with pytest.raises(FileNotFoundError):
        analyze_product_photos([missing], FakeVisionAI())  # type: ignore[arg-type]

    profile = analyze_product_photos([img1, img2], FakeVisionAI())  # type: ignore[arg-type]
    assert captured_images == [img1, img2]
    assert "matte black" in profile.accurate_colors
    assert "braided nylon" in profile.materials
    assert "collar" in profile.logo_placement


def test_generate_affiliate_hooks_returns_5_to_10_hooks() -> None:
    class FakeHookAI:
        def complete_json(
            self,
            system_prompt: str,
            user_prompt: str,
            schema: type[HookOptionList],
            images: list[Path] | None = None,
        ) -> HookOptionList:
            return HookOptionList(
                hooks=[
                    HookOption(
                        angle="Pain-Point / Relatable Problem",
                        hook_text="Capek banget baru 2 bulan kabel charger udah patah di leher?",
                        why_it_works="Menyentuh frustrasi umum pembeli kabel murah.",
                    ),
                    HookOption(
                        angle="Visual Curiosity / Pattern Interrupt",
                        hook_text="Jangan beli kabel USB-C sebelum lihat uji tarik 10 kg ini!",
                        why_it_works="Memicu rasa penasaran visual di 3 detik pertama.",
                    ),
                    HookOption(
                        angle="Social Proof & Skeptic Flip",
                        hook_text="Awalnya aku kira review bintang 5-nya bohongan, ternyata...",
                        why_it_works="Mengubah keraguan audiens menjadi bukti nyata.",
                    ),
                    HookOption(
                        angle="Direct Comparison",
                        hook_text="Kabel bawaan Rp20 ribuan vs kabel braided 100W ini, bedanya jauh!",
                        why_it_works="Membandingkan value dan daya tahan secara langsung.",
                    ),
                    HookOption(
                        angle="Pain-Point / Relatable Problem",
                        hook_text="HP flagship tapi ngecasnya masih lemot? Cek kabel kamu sekarang.",
                        why_it_works="Menghubungkan masalah charging lambat dengan solusi produk.",
                    ),
                ]
            )

    product = ProductMetadata(
        status="ok",
        title="Kabel Charger Fast 100W",
        price="Rp49.000",
        description="Braided nylon anti putus",
        reviews_text="Awet banget dipakai 6 bulan, ngecas ngebut.",
    )
    visual = VisualProfile(
        accurate_colors=["matte black"],
        materials=["braided nylon"],
        hand_proportion="fits palm",
        logo_placement="top connector",
        key_details="reinforced neck",
    )

    hooks = generate_affiliate_hooks(product, visual, FakeHookAI())  # type: ignore[arg-type]
    assert 5 <= len(hooks) <= 10
    assert {h.angle for h in hooks} == {
        "Pain-Point / Relatable Problem",
        "Visual Curiosity / Pattern Interrupt",
        "Social Proof & Skeptic Flip",
        "Direct Comparison",
    }


def test_generate_scene_blueprint_returns_4_to_6_complete_scenes() -> None:
    class FakeAI:
        def complete_json(
            self,
            system_prompt: str,
            user_prompt: str,
            schema: type[SceneBlueprintList],
            images: list[Path] | None = None,
        ) -> SceneBlueprintList:
            return SceneBlueprintList(
                scenes=[
                    SceneBlueprint(
                        scene_number=i,
                        timing=f"00:{(i - 1) * 4:02d}–00:{i * 4:02d}",
                        reference_image_index=1 if i % 2 == 1 else 2,
                        master_visual_prompt_en=(
                            "35mm handheld smartphone shot, warm indoor desk lighting, "
                            "creator holding matte black braided cable close to lens."
                        ),
                        physics_guardrails=(
                            "Keep five natural fingers, rigid anodized connector, "
                            "preserve silver logo on collar."
                        ),
                        negative_prompt="morphing, extra fingers, distorted logo, overly glossy CGI",
                        audio_sfx_vo_id=(
                            "Jujur awalnya nggak nyangka kabel ini sekuat ini! [whoosh, ambient room tone]"
                        ),
                        text_overlay_cta="Cek keranjang kuning sekarang" if i == 4 else "Anti patah!",
                    )
                    for i in range(1, 5)
                ]
            )

    product = ProductMetadata(
        status="ok",
        title="Kabel Charger Fast",
        price="Rp49.000",
        description="Braided nylon",
        reviews_text="Awet banget",
    )
    visual = VisualProfile(
        accurate_colors=["matte black"],
        materials=["braided nylon"],
        hand_proportion="fits palm",
        logo_placement="top connector",
        key_details="reinforced neck",
    )

    scenes = generate_scene_blueprint(
        product,
        visual,
        "Capek kabel 2 bulan patah?",
        "UGC Natural / Review HP",
        "Google Veo",
        FakeAI(),  # type: ignore[arg-type]
    )
    assert 4 <= len(scenes) <= 6
    for idx, scene in enumerate(scenes, start=1):
        assert scene.scene_number == idx
        assert scene.timing
        assert scene.reference_image_index >= 1
        assert scene.master_visual_prompt_en.startswith("35mm")
        assert scene.physics_guardrails
        assert scene.negative_prompt
        assert scene.audio_sfx_vo_id
        assert scene.text_overlay_cta


def test_affiliate_endpoints_persist_item_and_blueprint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REELO_APPDATA_DIR", str(tmp_path / "appdata"))
    db_path = tmp_path / "reelo.db"

    def fake_httpx_get(url: str, **kwargs: Any) -> httpx.Response:
        request = httpx.Request("GET", url)
        html_body = (
            "<html><head>"
            '<meta property="og:title" content="Botol Minum Vacuum 1L" />'
            '<meta property="og:description" content="Tahan dingin 24 jam stainless 304." />'
            '<meta property="product:price:amount" content="129000" />'
            "</head></html>"
        )
        return httpx.Response(status_code=200, text=html_body, request=request)

    monkeypatch.setattr(httpx, "get", fake_httpx_get)

    fake_visual = VisualProfile(
        accurate_colors=["sage green", "brushed steel"],
        materials=["powder-coated stainless steel", "silicone gasket"],
        hand_proportion="bottle height matches forearm; cap twists cleanly in one hand",
        logo_placement="minimalist laser-etched badge at lower front body",
        key_details="flip-top straw lid with carry loop",
    )
    fake_hooks = [
        HookOption(
            angle="Pain-Point / Relatable Problem",
            hook_text="Es batu di tumbler kamu baru 2 jam udah cair semua?",
            why_it_works="Masalah nyata pengguna botol minum murah.",
        ),
        HookOption(
            angle="Visual Curiosity / Pattern Interrupt",
            hook_text="Tes taruh botol ini di mobil siang bolong 6 jam!",
            why_it_works="Demonstrasi ketahanan suhu secara visual.",
        ),
        HookOption(
            angle="Social Proof & Skeptic Flip",
            hook_text="Banyak yang bilang warnanya gampang ngelupas, mari kita cek!",
            why_it_works="Menjawab kekhawatiran pembeli dari ulasan.",
        ),
        HookOption(
            angle="Direct Comparison",
            hook_text="Tumbler Rp300rb vs botol stainless Rp129rb ini—jujur kaget.",
            why_it_works="Menonjolkan rasio harga vs kualitas.",
        ),
        HookOption(
            angle="Pain-Point / Relatable Problem",
            hook_text="Sering bocor di dalam tas kerja? Coba cek tutup ulirnya.",
            why_it_works="Mengangkat pain point anti-bocor.",
        ),
    ]
    fake_scenes = [
        SceneBlueprint(
            scene_number=i,
            timing=f"00:{(i - 1) * 4:02d}–00:{i * 4:02d}",
            reference_image_index=1,
            master_visual_prompt_en=f"Scene {i} 35mm handheld shot of sage green vacuum bottle.",
            physics_guardrails="Keep bottle proportions exact, five fingers gripping handle.",
            negative_prompt="deformed cap, melting bottle, extra fingers",
            audio_sfx_vo_id=f"Narasi adegan {i} bahasa Indonesia. [pop sfx]",
            text_overlay_cta="Klik keranjang kuning!" if i == 4 else f"Poin {i}",
        )
        for i in range(1, 5)
    ]

    monkeypatch.setattr(
        "reelo_engine.main.analyze_product_photos",
        lambda photo_paths, ai: fake_visual,
    )
    monkeypatch.setattr(
        "reelo_engine.main.generate_affiliate_hooks",
        lambda product, visual, ai: fake_hooks,
    )
    monkeypatch.setattr(
        "reelo_engine.main.generate_scene_blueprint",
        lambda product, visual, chosen_hook, video_style, target_generator, ai: fake_scenes,
    )

    app = create_app(db_path=db_path)

    with TestClient(app) as client:
        # 1. Create Affiliate project
        proj_res = client.post(
            "/api/projects",
            json={"name": "Tumbler Campaign", "type": "affiliate"},
        )
        assert proj_res.status_code == 201
        project_id = proj_res.json()["id"]

        # 2. Fetch product metadata from URL
        fetch_res = client.post(
            "/api/affiliate/fetch-url",
            json={"url": "https://example.com/tumbler"},
        )
        assert fetch_res.status_code == 200
        fetched = fetch_res.json()
        assert fetched["status"] == "ok"
        assert fetched["title"] == "Botol Minum Vacuum 1L"

        # 3. Save/update affiliate item (metadata + manual reviews)
        item_res = client.post(
            f"/api/affiliate/projects/{project_id}/item",
            json={
                "source_url": fetched["source_url"],
                "title": fetched["title"],
                "description": fetched["description"],
                "price": "Rp129.000",
                "reviews_text": "Dingin awet banget 24 jam, tidak bocor di tas.",
            },
        )
        assert item_res.status_code == 200
        item_body = item_res.json()
        assert item_body["title"] == "Botol Minum Vacuum 1L"
        assert item_body["price"] == "Rp129.000"
        assert "24 jam" in item_body["reviews_text"]

        # 4. Upload invalid extension -> 400, and >5 photos -> 400
        bad_ext_res = client.post(
            f"/api/affiliate/projects/{project_id}/photos",
            files=[("files", ("doc.txt", b"hello", "text/plain"))],
        )
        assert bad_ext_res.status_code == 400

        too_many_res = client.post(
            f"/api/affiliate/projects/{project_id}/photos",
            files=[
                ("files", (f"img{i}.png", b"\x89PNG\r\n\x1a\nfake", "image/png"))
                for i in range(6)
            ],
        )
        assert too_many_res.status_code == 400

        # 5. Upload 2 valid photos
        photos_res = client.post(
            f"/api/affiliate/projects/{project_id}/photos",
            files=[
                ("files", ("front.png", b"\x89PNG\r\n\x1a\nfakepng1", "image/png")),
                ("files", ("cap.webp", b"RIFFxxxxWEBP", "image/webp")),
            ],
        )
        assert photos_res.status_code == 200
        photos_body = photos_res.json()
        assert len(photos_body["photos"]) == 2
        for saved_path in photos_body["photos"]:
            assert Path(saved_path).exists()

        # 6. Enqueue Visual Grounding
        grounding_res = client.post(f"/api/affiliate/projects/{project_id}/grounding")
        assert grounding_res.status_code == 200
        grounding_job_id = grounding_res.json()["job_id"]
        app.state.job_queue.wait_until_idle(timeout=5.0)
        assert client.get(f"/api/jobs/{grounding_job_id}").json()["status"] == "completed"

        # 7. Enqueue Hook generation
        hooks_res = client.post(f"/api/affiliate/projects/{project_id}/hooks")
        assert hooks_res.status_code == 200
        hooks_job_id = hooks_res.json()["job_id"]
        app.state.job_queue.wait_until_idle(timeout=5.0)
        assert client.get(f"/api/jobs/{hooks_job_id}").json()["status"] == "completed"

        # 8. Enqueue Blueprint generation
        blueprint_res = client.post(
            f"/api/affiliate/projects/{project_id}/blueprint",
            json={
                "chosen_hook": fake_hooks[0].hook_text,
                "video_style": "UGC Natural / Review HP",
                "target_generator": "Google Veo",
            },
        )
        assert blueprint_res.status_code == 200
        blueprint_job_id = blueprint_res.json()["job_id"]
        app.state.job_queue.wait_until_idle(timeout=5.0)
        assert client.get(f"/api/jobs/{blueprint_job_id}").json()["status"] == "completed"

        # 9. Retrieve persisted affiliate project state
        get_res = client.get(f"/api/affiliate/projects/{project_id}")
        assert get_res.status_code == 200
        state = get_res.json()
        assert state["item"]["title"] == "Botol Minum Vacuum 1L"
        assert len(state["item"]["photos"]) == 2
        assert state["item"]["visual_profile"]["accurate_colors"] == ["sage green", "brushed steel"]
        assert len(state["item"]["hooks"]) == 5
        assert len(state["blueprints"]) == 1
        bp = state["blueprints"][0]
        assert bp["selected_hook"] == fake_hooks[0].hook_text
        assert bp["metadata"]["video_style"] == "UGC Natural / Review HP"
        assert bp["metadata"]["target_generator"] == "Google Veo"
        assert len(bp["scenes"]) == 4
        assert bp["scenes"][0]["master_visual_prompt_en"].startswith("Scene 1")
