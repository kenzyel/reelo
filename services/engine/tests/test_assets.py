from __future__ import annotations

import json
import sqlite3
import wave
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient

from reelo_engine.assets import (
    ensure_starter_pack,
    import_local_asset,
    list_assets,
    search_stock_broll,
)
from reelo_engine.db import get_db, init_db
from reelo_engine.main import create_app
from reelo_engine.vault import SecretVault


def test_init_db_migrates_fase1_db_with_phase2_tables(tmp_path: Path) -> None:
    db_path = tmp_path / "fase1.db"
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                type TEXT NOT NULL DEFAULT 'clipper',
                source_url TEXT,
                source_path TEXT,
                status TEXT NOT NULL DEFAULT 'created',
                metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            INSERT INTO projects (id, name, type, created_at, updated_at)
            VALUES ('proj-1', 'Existing Fase 1 Project', 'clipper', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z');
            """
        )
        conn.commit()
    finally:
        conn.close()

    init_db(db_path)

    migrated = get_db(db_path)
    try:
        tables = {
            row["name"]
            for row in migrated.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert {"character_profiles", "asset_library", "batch_exports"}.issubset(tables)

        existing = migrated.execute(
            "SELECT name FROM projects WHERE id = 'proj-1'"
        ).fetchone()
        assert existing is not None
        assert existing["name"] == "Existing Fase 1 Project"

        char_cols = {
            row["name"]
            for row in migrated.execute("PRAGMA table_info(character_profiles)").fetchall()
        }
        assert {
            "id",
            "name",
            "persona_description",
            "setting_description",
            "lighting_style",
            "wardrobe_notes",
            "created_at",
            "updated_at",
        }.issubset(char_cols)

        asset_cols = {
            row["name"]
            for row in migrated.execute("PRAGMA table_info(asset_library)").fetchall()
        }
        assert {
            "id",
            "name",
            "category",
            "file_path",
            "is_starter",
            "tags_json",
            "created_at",
        }.issubset(asset_cols)

        batch_cols = {
            row["name"]
            for row in migrated.execute("PRAGMA table_info(batch_exports)").fetchall()
        }
        assert {
            "id",
            "project_id",
            "status",
            "total_clips",
            "completed_clips",
            "results_json",
            "created_at",
            "updated_at",
        }.issubset(batch_cols)
    finally:
        migrated.close()


def test_vault_supports_pixabay_provider(tmp_path: Path) -> None:
    db_path = tmp_path / "vault.db"
    key_path = tmp_path / "vault.key"
    vault = SecretVault(db_path=db_path, key_path=key_path)
    vault.set_key("pixabay", "pix-secret-123")
    assert vault.get_key("pixabay") == "pix-secret-123"
    assert vault.list_configured_providers()["pixabay"] is True


def test_ensure_starter_pack_creates_valid_assets_idempotently(tmp_path: Path) -> None:
    assets_dir = tmp_path / "assets"
    db_path = tmp_path / "reelo.db"

    first = ensure_starter_pack(assets_dir=assets_dir, db_path=db_path)
    assert len(first) == 12

    expected_wavs = {
        ("sfx", "whoosh.wav"),
        ("sfx", "pop.wav"),
        ("sfx", "cash_register.wav"),
        ("sfx", "riser.wav"),
        ("sfx", "impact.wav"),
        ("bgm", "bgm_neutral.wav"),
        ("bgm", "bgm_electronic.wav"),
    }
    expected_lotties = {
        "sparkle.json",
        "arrow_up.json",
        "check_badge.json",
        "alert_pulse.json",
        "price_tag.json",
    }

    for category, filename in expected_wavs:
        wav_path = assets_dir / category / filename
        assert wav_path.exists()
        with wave.open(str(wav_path), "rb") as wf:
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2
            assert wf.getframerate() == 44100
            assert wf.getnframes() > 0

    for filename in expected_lotties:
        lottie_path = assets_dir / "lottie" / filename
        assert lottie_path.exists()
        data = json.loads(lottie_path.read_text(encoding="utf-8"))
        assert data["v"]
        assert data["fr"] > 0
        assert data["op"] > data["ip"]
        assert data["w"] > 0 and data["h"] > 0
        assert isinstance(data["layers"], list) and len(data["layers"]) >= 1

    assert all(item["is_starter"] is True for item in first)

    # Idempotent second call must not duplicate rows
    second = ensure_starter_pack(assets_dir=assets_dir, db_path=db_path)
    assert len(second) == 12
    all_rows = list_assets(db_path=db_path)
    assert len(all_rows) == 12


def test_import_local_asset_validates_category_extension_and_persists(
    tmp_path: Path,
) -> None:
    assets_dir = tmp_path / "assets"
    db_path = tmp_path / "reelo.db"
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True, exist_ok=True)

    # Valid watermark PNG
    png_src = src_dir / "brand_logo.png"
    png_src.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    imported = import_local_asset(
        src_path=png_src,
        category="watermark",
        assets_dir=assets_dir,
        db_path=db_path,
        name="Brand Logo",
    )
    assert imported["name"] == "Brand Logo"
    assert imported["category"] == "watermark"
    assert imported["is_starter"] is False
    dest_file = Path(imported["file_path"])
    assert dest_file.exists()
    assert dest_file.parent == assets_dir / "watermark"

    # Valid lottie JSON
    lottie_src = src_dir / "custom.json"
    lottie_src.write_text(
        json.dumps({"v": "5.7.4", "fr": 30, "ip": 0, "op": 30, "w": 100, "h": 100, "layers": []}),
        encoding="utf-8",
    )
    import_local_asset(
        src_path=lottie_src,
        category="lottie",
        assets_dir=assets_dir,
        db_path=db_path,
    )

    watermarks = list_assets(db_path=db_path, category="watermark")
    assert len(watermarks) == 1
    assert watermarks[0]["id"] == imported["id"]

    # Invalid category
    with pytest.raises(ValueError, match="category"):
        import_local_asset(
            src_path=png_src,
            category="fonts",
            assets_dir=assets_dir,
            db_path=db_path,
        )

    # Invalid extension for category
    with pytest.raises(ValueError, match="extension"):
        import_local_asset(
            src_path=png_src,
            category="sfx",
            assets_dir=assets_dir,
            db_path=db_path,
        )

    # Invalid JSON for lottie
    bad_json = src_dir / "broken.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError):
        import_local_asset(
            src_path=bad_json,
            category="lottie",
            assets_dir=assets_dir,
            db_path=db_path,
        )


def test_search_stock_broll_pexels_pixabay_and_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValueError):
        search_stock_broll("city", "pexels", "")

    with pytest.raises(ValueError):
        search_stock_broll("city", "unsplash", "key-123")

    calls: list[tuple[str, dict, dict]] = []

    def fake_get(url: str, *, headers=None, params=None, timeout=None):
        calls.append((url, headers or {}, params or {}))
        resp = MagicMock()
        resp.raise_for_status = MagicMock()
        if "pexels.com" in url:
            resp.json.return_value = {
                "videos": [
                    {
                        "id": 901,
                        "url": "https://www.pexels.com/video/neon-city-night-901/",
                        "image": "https://images.pexels.com/videos/901/preview.jpg",
                        "duration": 12,
                        "video_files": [
                            {
                                "id": 1,
                                "quality": "sd",
                                "file_type": "video/mp4",
                                "width": 640,
                                "link": "https://videos.pexels.com/901-sd.mp4",
                            },
                            {
                                "id": 2,
                                "quality": "hd",
                                "file_type": "video/mp4",
                                "width": 1080,
                                "link": "https://videos.pexels.com/901-hd.mp4",
                            },
                        ],
                    }
                ]
            }
        else:
            resp.json.return_value = {
                "hits": [
                    {
                        "id": 404,
                        "tags": "trading, chart, finance",
                        "duration": 18,
                        "videos": {
                            "large": {
                                "url": "https://cdn.pixabay.com/404-large.mp4",
                                "thumbnail": "https://cdn.pixabay.com/404-thumb.jpg",
                            },
                            "medium": {
                                "url": "https://cdn.pixabay.com/404-med.mp4",
                                "thumbnail": "https://cdn.pixabay.com/404-med.jpg",
                            },
                        },
                    }
                ]
            }
        return resp

    monkeypatch.setattr("reelo_engine.assets.httpx.get", fake_get)

    pexels_results = search_stock_broll("neon city", "pexels", "pexels-key-abc")
    assert len(pexels_results) == 1
    assert pexels_results[0] == {
        "id": "901",
        "title": "neon city night",
        "preview_url": "https://images.pexels.com/videos/901/preview.jpg",
        "download_url": "https://videos.pexels.com/901-hd.mp4",
        "duration": 12.0,
        "provider": "pexels",
    }
    assert calls[0][0] == "https://api.pexels.com/videos/search"
    assert calls[0][1]["Authorization"] == "pexels-key-abc"

    pixabay_results = search_stock_broll("trading", "pixabay", "pixabay-key-xyz")
    assert len(pixabay_results) == 1
    assert pixabay_results[0] == {
        "id": "404",
        "title": "trading, chart, finance",
        "preview_url": "https://cdn.pixabay.com/404-thumb.jpg",
        "download_url": "https://cdn.pixabay.com/404-large.mp4",
        "duration": 18.0,
        "provider": "pixabay",
    }
    assert calls[1][0] == "https://pixabay.com/api/videos/"
    assert calls[1][2]["key"] == "pixabay-key-xyz"

    # HTTP error must not leak API key
    secret_key = "SUPER-SECRET-PIXABAY-KEY"

    def failing_get(url: str, *, headers=None, params=None, timeout=None):
        req = httpx.Request("GET", f"{url}?key={secret_key}&q=test")
        resp = httpx.Response(401, request=req)
        return resp

    monkeypatch.setattr("reelo_engine.assets.httpx.get", failing_get)
    with pytest.raises(RuntimeError) as exc_info:
        search_stock_broll("test", "pixabay", secret_key)
    assert secret_key not in str(exc_info.value)


def test_assets_fastapi_endpoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    appdata = tmp_path / "appdata"
    monkeypatch.setenv("REELO_APPDATA_DIR", str(appdata))
    db_path = appdata / "reelo.db"
    app = create_app(db_path=db_path)

    with TestClient(app) as client:
        # Initially empty
        list_res = client.get("/api/assets")
        assert list_res.status_code == 200
        assert list_res.json() == {"assets": []}

        # Initialize starter pack
        sp_res = client.post("/api/assets/starter-pack")
        assert sp_res.status_code == 200
        sp_assets = sp_res.json()["assets"]
        assert len(sp_assets) == 12

        # Filter by category
        sfx_res = client.get("/api/assets", params={"category": "sfx"})
        assert sfx_res.status_code == 200
        sfx_assets = sfx_res.json()["assets"]
        assert len(sfx_assets) == 5
        assert all(a["category"] == "sfx" for a in sfx_assets)

        # Invalid category filter
        bad_cat = client.get("/api/assets", params={"category": "unknown"})
        assert bad_cat.status_code == 400

        # Import local asset via multipart
        imp_res = client.post(
            "/api/assets/import",
            data={"category": "watermark", "name": "Channel Watermark"},
            files={"file": ("logo.png", b"\x89PNG\r\n\x1a\nfakepng", "image/png")},
        )
        assert imp_res.status_code == 200
        created = imp_res.json()
        assert created["name"] == "Channel Watermark"
        assert created["category"] == "watermark"
        assert created["is_starter"] is False
        assert Path(created["file_path"]).exists()

        # Invalid extension on import
        bad_imp = client.post(
            "/api/assets/import",
            data={"category": "sfx"},
            files={"file": ("video.mp4", b"fake-mp4", "video/mp4")},
        )
        assert bad_imp.status_code == 400

        # Stock B-roll missing key returns 400
        missing_key = client.get(
            "/api/assets/stock-broll",
            params={"query": "office", "provider": "pexels"},
        )
        assert missing_key.status_code == 400

        # Configure keys via vault endpoint and search
        client.put(
            "/api/settings/keys",
            json={"provider": "pexels", "api_key": "px-test-key"},
        )
        client.put(
            "/api/settings/keys",
            json={"provider": "pixabay", "api_key": "pb-test-key"},
        )

        with monkeypatch.context() as mp:
            mp.setattr(
                "reelo_engine.main.search_stock_broll",
                lambda query, provider, api_key: [
                    {
                        "id": "1",
                        "title": f"{provider}:{query}",
                        "preview_url": "https://example.com/p.jpg",
                        "download_url": "https://example.com/v.mp4",
                        "duration": 10.0,
                        "provider": provider,
                    }
                ],
            )
            ok_pexels = client.get(
                "/api/assets/stock-broll",
                params={"query": "office", "provider": "pexels"},
            )
            assert ok_pexels.status_code == 200
            assert ok_pexels.json()["results"][0]["provider"] == "pexels"

            ok_pixabay = client.get(
                "/api/assets/stock-broll",
                params={"query": "coffee", "provider": "pixabay"},
            )
            assert ok_pixabay.status_code == 200
            assert ok_pixabay.json()["results"][0]["provider"] == "pixabay"
