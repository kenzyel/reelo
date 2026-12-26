from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from reelo_engine.db import init_db
from reelo_engine.health import check_environment, pull_ollama_model
from reelo_engine.main import create_app
from reelo_engine.vault import SecretVault


def test_vault_encrypts_api_keys_at_rest_and_persists_modes(tmp_path: Path) -> None:
    db_path = tmp_path / "reelo.db"
    key_path = tmp_path / "vault.key"
    init_db(db_path)

    vault = SecretVault(db_path=db_path, key_path=key_path)
    secret = "AIzaSy-secret-test-key"
    vault.set_key("gemini", secret)

    raw_db_bytes = db_path.read_bytes()
    assert b"AIzaSy-secret-test-key" not in raw_db_bytes

    assert vault.get_key("gemini") == secret
    configured = vault.list_configured_providers()
    assert configured["gemini"] is True
    assert configured["groq"] is False
    assert set(configured.keys()) == {
        "gemini",
        "groq",
        "deepgram",
        "openai",
        "elevenlabs",
        "fal",
        "pexels",
        "pixabay",
    }

    # Empty string deletes key
    vault.set_key("gemini", "")
    assert vault.get_key("gemini") is None
    assert vault.list_configured_providers()["gemini"] is False

    # Default modes and persistence
    assert vault.get_engine_modes() == {
        "stt": "local",
        "llm": "local",
        "vision": "local",
        "tts": "local",
    }
    updated = vault.set_engine_modes(
        {"stt": "groq", "llm": "gemini", "vision": "openai", "tts": "elevenlabs"}
    )
    assert updated == {
        "stt": "groq",
        "llm": "gemini",
        "vision": "openai",
        "tts": "elevenlabs",
    }

    # Re-instantiate to verify persistence in SQLite
    vault_reloaded = SecretVault(db_path=db_path, key_path=key_path)
    assert vault_reloaded.get_engine_modes() == {
        "stt": "groq",
        "llm": "gemini",
        "vision": "openai",
        "tts": "elevenlabs",
    }

    with pytest.raises(ValueError):
        vault.set_engine_modes({"stt": "invalid-provider"})

    with pytest.raises(ValueError):
        vault.set_engine_modes({"unknown_stage": "local"})

    with pytest.raises(ValueError):
        vault.set_key("unknown_provider", "some-key")


def test_health_check_reports_expected_keys() -> None:
    report = check_environment()
    expected_keys = {
        "ffmpeg",
        "nvenc",
        "ollama_running",
        "ollama_models",
        "required_models_ready",
        "yt_dlp",
        "faster_whisper",
        "cuda_available",
    }
    assert expected_keys.issubset(set(report.keys()))
    assert isinstance(report["ffmpeg"], bool)
    assert isinstance(report["nvenc"], bool)
    assert isinstance(report["ollama_running"], bool)
    assert isinstance(report["ollama_models"], list)
    assert isinstance(report["required_models_ready"], dict)
    assert set(report["required_models_ready"].keys()) == {"qwen2.5:7b", "qwen2.5vl:7b"}
    assert isinstance(report["yt_dlp"], bool)
    assert isinstance(report["faster_whisper"], bool)
    assert isinstance(report["cuda_available"], bool)


def test_settings_endpoints_never_leak_plaintext_keys(tmp_path: Path) -> None:
    db_path = tmp_path / "api.db"
    app = create_app(db_path=db_path)
    secret = "AIzaSy-secret-test-key"

    with TestClient(app) as client:
        put_res = client.put(
            "/api/settings/keys",
            json={"provider": "gemini", "api_key": secret},
        )
        assert put_res.status_code == 200
        assert secret not in put_res.text
        assert put_res.json()["configured_providers"]["gemini"] is True

        get_res = client.get("/api/settings")
        assert get_res.status_code == 200
        assert secret not in get_res.text
        body = get_res.json()
        assert body["configured_providers"]["gemini"] is True
        assert body["modes"] == {
            "stt": "local",
            "llm": "local",
            "vision": "local",
            "tts": "local",
        }

        modes_res = client.put(
            "/api/settings/modes",
            json={"llm": "gemini"},
        )
        assert modes_res.status_code == 200
        assert modes_res.json()["modes"] == {
            "stt": "local",
            "llm": "gemini",
            "vision": "local",
            "tts": "local",
        }

        bad_modes = client.put(
            "/api/settings/modes",
            json={"vision": "deepgram"},
        )
        assert bad_modes.status_code == 400

        bad_provider = client.put(
            "/api/settings/keys",
            json={"provider": "not-a-provider", "api_key": "abc"},
        )
        assert bad_provider.status_code == 400


def test_health_endpoints_and_ollama_pull_validation(tmp_path: Path) -> None:
    db_path = tmp_path / "health.db"
    app = create_app(db_path=db_path)

    with pytest.raises(ValueError):
        pull_ollama_model("llama3:8b")

    with TestClient(app) as client:
        env_res = client.get("/api/health/environment")
        assert env_res.status_code == 200
        env_json = env_res.json()
        assert "ffmpeg" in env_json
        assert "ollama_running" in env_json

        bad_pull = client.post(
            "/api/health/ollama/pull",
            json={"model": "unapproved-model:latest"},
        )
        assert bad_pull.status_code == 400

        with patch(
            "reelo_engine.main.pull_ollama_model",
            return_value={"model": "qwen2.5:7b", "status": "success", "ok": True},
        ) as mock_pull:
            ok_pull = client.post(
                "/api/health/ollama/pull",
                json={"model": "qwen2.5:7b"},
            )
            assert ok_pull.status_code == 200
            assert ok_pull.json()["ok"] is True
            mock_pull.assert_called_once_with("qwen2.5:7b")
