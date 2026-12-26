from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from reelo_engine.affiliate import (
    CharacterProfile,
    ProductMetadata,
    SceneBlueprint,
    SceneBlueprintList,
    VisualProfile,
    check_affiliate_compliance,
    generate_scene_blueprint,
)
from reelo_engine.main import create_app
from reelo_engine.tts import synthesize_voiceover


def test_affiliate_compliance_deterministically_flags_and_rewrites_banned_claims() -> None:
    risky_script = (
        "Serum ini pasti sembuh untuk masalah kulit kamu! "
        "Dijamin 100% putih dalam 1 hari, bahkan aman sebagai obat kanker alami. "
        "Juga ampuh menyembuhkan gatal, tanpa efek samping, "
        "menghilangkan jerawat dalam 1 hari, menurunkan berat badan 10 kg, "
        "garansi sembuh total, dan menyembuhkan diabetes."
    )

    result = check_affiliate_compliance(risky_script)
    assert result["passed"] is False
    violations = result["violations"]
    assert len(violations) >= 9

    matched_lower = " | ".join(v["matched_phrase"].lower() for v in violations)
    for expected_trigger in (
        "pasti sembuh",
        "dijamin 100% putih dalam 1 hari",
        "obat kanker",
        "ampuh menyembuhkan",
        "tanpa efek samping",
        "menghilangkan jerawat dalam 1 hari",
        "menurunkan berat badan 10 kg",
        "garansi sembuh",
        "menyembuhkan diabetes",
    ):
        assert expected_trigger in matched_lower

    for v in violations:
        assert v["matched_phrase"]
        assert v["reason"]
        assert v["suggested_replacement"]

    safe_script = result["safe_script"]
    assert isinstance(safe_script, str) and len(safe_script) > 0
    safe_lower = safe_script.lower()
    for banned in (
        "pasti sembuh",
        "dijamin 100% putih",
        "100% putih dalam",
        "obat kanker",
        "ampuh menyembuhkan",
        "tanpa efek samping",
        "menghilangkan jerawat dalam 1 hari",
        "menurunkan berat badan 10 kg",
        "garansi sembuh",
        "menyembuhkan diabetes",
    ):
        assert banned not in safe_lower

    # Re-checking the rewritten safe_script should pass cleanly
    recheck = check_affiliate_compliance(safe_script)
    assert recheck["passed"] is True
    assert recheck["violations"] == []

    # Clean script passes immediately
    clean = "Serum vitamin C ringan untuk bantu kulit tampak lebih cerah terawat setiap hari."
    clean_res = check_affiliate_compliance(clean)
    assert clean_res["passed"] is True
    assert clean_res["violations"] == []
    assert clean_res["safe_script"] == clean


def test_character_consistency_lock_injects_profile_into_blueprint_prompt() -> None:
    captured_prompts: dict[str, str] = {}

    class FakeAI:
        def complete_json(
            self,
            system_prompt: str,
            user_prompt: str,
            schema: type[SceneBlueprintList],
            images: list[Path] | None = None,
        ) -> SceneBlueprintList:
            captured_prompts["system"] = system_prompt
            captured_prompts["user"] = user_prompt
            return SceneBlueprintList(
                scenes=[
                    SceneBlueprint(
                        scene_number=i,
                        timing=f"00:{(i - 1) * 4:02d}-00:{i * 4:02d}",
                        reference_image_index=1,
                        master_visual_prompt_en=f"Scene {i} consistent creator shot",
                        physics_guardrails="Keep five natural fingers and product logo intact.",
                        negative_prompt="extra fingers, face drift",
                        audio_sfx_vo_id=f"Narasi {i} natural.",
                        text_overlay_cta="Cek keranjang kuning!" if i == 4 else f"Step {i}",
                    )
                    for i in range(1, 5)
                ]
            )

    product = ProductMetadata(
        status="ok",
        title="Tumbler Stainless 1L",
        price="Rp129.000",
        description="Tahan dingin 24 jam.",
        reviews_text="Tidak bocor.",
    )
    visual = VisualProfile(
        accurate_colors=["sage green"],
        materials=["stainless steel"],
        hand_proportion="fits palm",
        logo_placement="lower front",
        key_details="flip straw",
    )
    character = CharacterProfile(
        id="char-rina",
        name="Rina Minimalis",
        persona_description="Wanita Indonesia usia 26 tahun, ramah, ekspresif, rambut bob sebahu.",
        setting_description="Kamar kos estetik dengan meja kayu terang dan tanaman monstera.",
        lighting_style="Warm golden hour window light dari sisi kiri",
        wardrobe_notes="Kemeja linen oversized warna krem",
    )

    scenes = generate_scene_blueprint(
        product=product,
        visual=visual,
        chosen_hook="Es batu tahan seharian?",
        video_style="UGC Natural / Review HP",
        target_generator="Google Veo",
        ai=FakeAI(),  # type: ignore[arg-type]
        character=character,
    )
    assert len(scenes) == 4
    combined_prompt = f"{captured_prompts['system']}\n{captured_prompts['user']}"
    assert "Rina Minimalis" in combined_prompt
    assert "Wanita Indonesia usia 26 tahun" in combined_prompt
    assert "Kamar kos estetik dengan meja kayu terang" in combined_prompt
    assert "Warm golden hour window light" in combined_prompt
    assert "Kemeja linen oversized warna krem" in combined_prompt


def test_synthesize_voiceover_validates_inputs_and_elevenlabs_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out_mp3 = tmp_path / "vo" / "sample.mp3"

    with pytest.raises(ValueError):
        synthesize_voiceover("   ", out_mp3, mode="local")

    with pytest.raises(ValueError):
        synthesize_voiceover("Halo teman-teman!", out_mp3, mode="elevenlabs", api_key=None)

    with pytest.raises(ValueError):
        synthesize_voiceover("Halo teman-teman!", out_mp3, mode="elevenlabs", api_key="  ")

    with pytest.raises(ValueError):
        synthesize_voiceover("Halo teman-teman!", out_mp3, mode="unknown-engine")

    # Mock local edge_tts.Communicate
    called_local: dict[str, Any] = {}

    class FakeCommunicate:
        def __init__(self, text: str, voice: str = "id-ID-GadisNeural") -> None:
            called_local["text"] = text
            called_local["voice"] = voice

        async def save(self, audio_fname: str) -> None:
            called_local["audio_fname"] = audio_fname
            Path(audio_fname).write_bytes(b"ID3-fake-edge-tts-mp3")

    monkeypatch.setattr("reelo_engine.tts.edge_tts.Communicate", FakeCommunicate)
    local_res = synthesize_voiceover(
        "Cek keranjang kuning sekarang!",
        out_mp3,
        mode="local",
        voice="id-ID-ArdiNeural",
    )
    assert local_res == out_mp3
    assert out_mp3.exists()
    assert out_mp3.read_bytes() == b"ID3-fake-edge-tts-mp3"
    assert called_local["voice"] == "id-ID-ArdiNeural"

    # Mock ElevenLabs HTTP call
    captured_req: dict[str, Any] = {}

    def fake_httpx_post(url: str, **kwargs: Any) -> httpx.Response:
        captured_req["url"] = url
        captured_req["headers"] = kwargs.get("headers")
        captured_req["json"] = kwargs.get("json")
        request = httpx.Request("POST", url)
        return httpx.Response(status_code=200, content=b"ID3-elevenlabs-mp3", request=request)

    monkeypatch.setattr("reelo_engine.tts.httpx.post", fake_httpx_post)
    el_out = tmp_path / "vo" / "eleven.mp3"
    el_res = synthesize_voiceover(
        "Ini versi ElevenLabs.",
        el_out,
        mode="elevenlabs",
        voice="id-ID-GadisNeural",
        api_key="el-secret-key-123",
    )
    assert el_res == el_out
    assert el_out.read_bytes() == b"ID3-elevenlabs-mp3"
    assert captured_req["headers"]["xi-api-key"] == "el-secret-key-123"
    assert "api.elevenlabs.io/v1/text-to-speech/" in captured_req["url"]


def test_characters_crud_compliance_and_send_to_studio_endpoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REELO_APPDATA_DIR", str(tmp_path / "appdata"))
    db_path = tmp_path / "reelo.db"
    app = create_app(db_path=db_path)

    captured_char_in_blueprint: dict[str, Any] = {}

    def fake_generate_blueprint(
        product: ProductMetadata,
        visual: VisualProfile,
        chosen_hook: str,
        video_style: str,
        target_generator: str,
        ai: Any,
        character: CharacterProfile | None = None,
    ) -> list[SceneBlueprint]:
        captured_char_in_blueprint["character"] = character
        return [
            SceneBlueprint(
                scene_number=i,
                timing=f"00:{(i - 1) * 4:02d}-00:{i * 4:02d}",
                reference_image_index=1,
                master_visual_prompt_en=f"Scene {i} prompt",
                physics_guardrails="Keep fingers natural.",
                negative_prompt="blur, distortion",
                audio_sfx_vo_id=f"VO {i}",
                text_overlay_cta="Keranjang kuning" if i == 4 else f"Poin {i}",
            )
            for i in range(1, 5)
        ]

    monkeypatch.setattr(
        "reelo_engine.main.generate_scene_blueprint",
        fake_generate_blueprint,
    )

    def fake_synth(
        text: str,
        output_path: Path,
        mode: str = "local",
        voice: str = "id-ID-GadisNeural",
        api_key: str | None = None,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"ID3-mocked-vo")
        return output_path

    monkeypatch.setattr("reelo_engine.main.synthesize_voiceover", fake_synth)
    monkeypatch.setattr(
        "reelo_engine.main.probe_media_metadata",
        lambda path: {"duration": 12.5, "width": 1080, "height": 1920, "fps": 30.0},
    )

    with TestClient(app) as client:
        # 1. Character Profiles CRUD
        list_empty = client.get("/api/characters")
        assert list_empty.status_code == 200
        assert list_empty.json() == {"characters": []}

        create_res = client.post(
            "/api/characters",
            json={
                "name": "Budi Tech",
                "persona_description": "Pria Indonesia 28 tahun, kacamata tipis, antusias.",
                "setting_description": "Meja setup RGB minimalis dengan monitor ultrawide.",
                "lighting_style": "Soft key light + cyan rim light",
                "wardrobe_notes": "Kaos polo hitam polos",
            },
        )
        assert create_res.status_code in (200, 201)
        char_data = create_res.json()
        char_id = char_data["id"]
        assert char_data["name"] == "Budi Tech"

        list_res = client.get("/api/characters")
        assert list_res.status_code == 200
        assert len(list_res.json()["characters"]) == 1
        assert list_res.json()["characters"][0]["id"] == char_id

        # 2. Compliance Check Endpoint
        comp_res = client.post(
            "/api/affiliate/compliance-check",
            json={
                "script_text": "Krim ini pasti sembuh dan dijamin 100% putih dalam 1 hari!",
            },
        )
        assert comp_res.status_code == 200
        comp_body = comp_res.json()
        assert comp_body["passed"] is False
        assert len(comp_body["violations"]) >= 2
        assert "pasti sembuh" not in comp_body["safe_script"].lower()

        # 3. Affiliate project + Blueprint with character_id
        proj_res = client.post(
            "/api/projects",
            json={"name": "Affiliate Pro Test", "type": "affiliate"},
        )
        assert proj_res.status_code == 201
        project_id = proj_res.json()["id"]

        client.post(
            f"/api/affiliate/projects/{project_id}/item",
            json={
                "title": "Lampu Meja LED",
                "description": "Lampu belajar USB-C",
                "price": "Rp89.000",
                "reviews_text": "Terang banget",
            },
        )

        bp_res = client.post(
            f"/api/affiliate/projects/{project_id}/blueprint",
            json={
                "chosen_hook": "Meja kerja gelap bikin mata capek?",
                "video_style": "UGC Natural / Review HP",
                "target_generator": "Google Veo",
                "character_id": char_id,
            },
        )
        assert bp_res.status_code == 200
        bp_job_id = bp_res.json()["job_id"]
        app.state.job_queue.wait_until_idle(timeout=5.0)
        assert client.get(f"/api/jobs/{bp_job_id}").json()["status"] == "completed"
        assert captured_char_in_blueprint["character"] is not None
        assert captured_char_in_blueprint["character"].name == "Budi Tech"

        # 4. Voiceover generation endpoint
        vo_res = client.post(
            f"/api/affiliate/projects/{project_id}/voiceover",
            json={
                "text": "Lampu meja ini bikin kerja malam makin nyaman!",
                "voice": "id-ID-ArdiNeural",
            },
        )
        assert vo_res.status_code == 200
        vo_body = vo_res.json()
        assert vo_body["mode"] == "local"
        assert vo_body["voice"] == "id-ID-ArdiNeural"
        assert Path(vo_body["audio_path"]).exists()

        # 5. Send to Studio (multipart upload with price_badge)
        send_res = client.post(
            f"/api/affiliate/projects/{project_id}/send-to-studio",
            data={
                "title": "Review Lampu Meja LED",
                "script_text": "Lampu meja ini bikin kerja malam makin nyaman!",
                "voiceover_path": vo_body["audio_path"],
                "price_badge": "Rp89.000 (-40%)",
            },
            files=[("files", ("scene1.mp4", b"fake-mp4-video-bytes", "video/mp4"))],
        )
        assert send_res.status_code == 200
        send_body = send_res.json()
        clip_id = send_body["clip_id"]
        assert send_body["studio_url"] == f"/studio?clipId={clip_id}"

        # Verify clip loads cleanly in Studio API
        studio_res = client.get(f"/api/studio/clips/{clip_id}")
        assert studio_res.status_code == 200
        studio_clip = studio_res.json()
        assert studio_clip["title"] == "Review Lampu Meja LED"
        assert Path(studio_clip["media_path"]).exists()
        assert len(studio_clip["words"]) >= 1
        assert len(studio_clip["overlays"]) == 1
        assert studio_clip["overlays"][0]["template"] in ("PointCard", "DiscountBadge")
        assert studio_clip["overlays"][0]["value"] == "Rp89.000 (-40%)"

        # 5b. Send to Studio (JSON with media_path, no price_badge)
        json_media = tmp_path / "local_clip.mp4"
        json_media.write_bytes(b"fake-json-mp4")
        send_json_res = client.post(
            f"/api/affiliate/projects/{project_id}/send-to-studio",
            json={
                "media_path": str(json_media),
                "title": "JSON Clip",
                "script_text": "Promo hemat hari ini!",
            },
        )
        assert send_json_res.status_code == 200
        json_clip_id = send_json_res.json()["clip_id"]
        studio_json_clip = client.get(f"/api/studio/clips/{json_clip_id}").json()
        assert studio_json_clip["media_path"] == str(json_media)
        assert studio_json_clip["overlays"] == []

        # 5c. Switch vault TTS mode to elevenlabs & verify key routing
        mode_res = client.put("/api/settings/modes", json={"tts": "elevenlabs"})
        assert mode_res.status_code == 200
        assert mode_res.json()["modes"]["tts"] == "elevenlabs"
        client.put("/api/settings/keys", json={"provider": "elevenlabs", "api_key": "el-key-abc"})
        vo_el_res = client.post(
            f"/api/affiliate/projects/{project_id}/voiceover",
            json={"text": "Coba ElevenLabs!"},
        )
        assert vo_el_res.status_code == 200
        assert vo_el_res.json()["mode"] == "elevenlabs"

        # 6. Delete character & 404 check
        del_res = client.delete(f"/api/characters/{char_id}")
        assert del_res.status_code == 200
        del_missing = client.delete(f"/api/characters/{char_id}")
        assert del_missing.status_code == 404
