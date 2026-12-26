from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet

from reelo_engine.config import get_vault_key_path
from reelo_engine.db import get_db, init_db

SUPPORTED_PROVIDERS: tuple[str, ...] = (
    "gemini",
    "groq",
    "deepgram",
    "openai",
    "elevenlabs",
    "fal",
    "pexels",
    "pixabay",
)

DEFAULT_ENGINE_MODES: dict[str, str] = {
    "stt": "local",
    "llm": "local",
    "vision": "local",
    "tts": "local",
}

ALLOWED_ENGINE_MODES: dict[str, frozenset[str]] = {
    "stt": frozenset({"local", "groq", "deepgram"}),
    "llm": frozenset({"local", "gemini", "openai"}),
    "vision": frozenset({"local", "gemini", "openai"}),
    "tts": frozenset({"local", "elevenlabs"}),
}

_ENGINE_MODES_KEY = "engine_modes"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SecretVault:
    """Encrypted SQLite-backed store for BYOK API keys and engine routing modes."""

    def __init__(
        self,
        db_path: Path,
        key_path: Path | None = None,
    ) -> None:
        self.db_path = Path(db_path)
        self.key_path = Path(key_path) if key_path is not None else get_vault_key_path()
        self._lock = threading.Lock()
        self._db_initialized = False

    def _ensure_db(self) -> None:
        if not self._db_initialized:
            init_db(self.db_path)
            self._db_initialized = True

    def _get_fernet(self) -> Fernet:
        with self._lock:
            if self.key_path.exists():
                key = self.key_path.read_bytes().strip()
                return Fernet(key)

            self.key_path.parent.mkdir(parents=True, exist_ok=True)
            key = Fernet.generate_key()
            self.key_path.write_bytes(key)
            try:
                os.chmod(self.key_path, 0o600)
            except OSError:
                pass
            return Fernet(key)

    @staticmethod
    def _validate_provider(provider: str) -> str:
        if provider not in SUPPORTED_PROVIDERS:
            raise ValueError(
                f"Unsupported provider '{provider}'. Allowed: {', '.join(SUPPORTED_PROVIDERS)}"
            )
        return provider

    @staticmethod
    def _secret_key_name(provider: str) -> str:
        return f"api_key.{provider}"

    def set_key(self, provider: str, api_key: str) -> None:
        """Encrypt and store an API key, or delete it when api_key is empty."""
        validated = self._validate_provider(provider)
        setting_key = self._secret_key_name(validated)
        self._ensure_db()

        conn = get_db(self.db_path)
        try:
            if not api_key or not api_key.strip():
                conn.execute("DELETE FROM settings WHERE key = ?", (setting_key,))
                conn.commit()
                return

            token = self._get_fernet().encrypt(api_key.encode("utf-8")).decode("ascii")
            conn.execute(
                """
                INSERT INTO settings (key, value, is_secret, updated_at)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    is_secret = 1,
                    updated_at = excluded.updated_at
                """,
                (setting_key, token, _utc_now()),
            )
            conn.commit()
        finally:
            conn.close()

    def get_key(self, provider: str) -> str | None:
        """Decrypt and return a stored API key, or None if not configured."""
        validated = self._validate_provider(provider)
        setting_key = self._secret_key_name(validated)
        self._ensure_db()

        conn = get_db(self.db_path)
        try:
            row = conn.execute(
                "SELECT value FROM settings WHERE key = ? AND is_secret = 1",
                (setting_key,),
            ).fetchone()
            if row is None or not row["value"]:
                return None
            decrypted = self._get_fernet().decrypt(row["value"].encode("ascii"))
            return decrypted.decode("utf-8")
        finally:
            conn.close()

    def list_configured_providers(self) -> dict[str, bool]:
        """Return boolean configuration status for all supported BYOK providers."""
        self._ensure_db()
        conn = get_db(self.db_path)
        try:
            rows = conn.execute(
                "SELECT key FROM settings WHERE key LIKE 'api_key.%' AND is_secret = 1 AND value != ''"
            ).fetchall()
            present = {row["key"] for row in rows}
            return {
                provider: self._secret_key_name(provider) in present
                for provider in SUPPORTED_PROVIDERS
            }
        finally:
            conn.close()

    def get_engine_modes(self) -> dict[str, str]:
        """Return persisted engine modes merged with local-first defaults."""
        self._ensure_db()
        conn = get_db(self.db_path)
        try:
            row = conn.execute(
                "SELECT value FROM settings WHERE key = ?",
                (_ENGINE_MODES_KEY,),
            ).fetchone()
            modes = dict(DEFAULT_ENGINE_MODES)
            if row is not None and row["value"]:
                stored = json.loads(row["value"])
                if isinstance(stored, dict):
                    for stage, mode in stored.items():
                        if stage in ALLOWED_ENGINE_MODES and mode in ALLOWED_ENGINE_MODES[stage]:
                            modes[stage] = mode
            return modes
        finally:
            conn.close()

    def set_engine_modes(self, modes: dict[str, str]) -> dict[str, str]:
        """Validate, persist, and return updated engine routing modes."""
        if not isinstance(modes, dict):
            raise ValueError("modes must be a mapping")

        for stage, mode in modes.items():
            if stage not in ALLOWED_ENGINE_MODES:
                raise ValueError(
                    f"Unknown engine stage '{stage}'. Allowed: {', '.join(ALLOWED_ENGINE_MODES)}"
                )
            if mode not in ALLOWED_ENGINE_MODES[stage]:
                allowed = ", ".join(sorted(ALLOWED_ENGINE_MODES[stage]))
                raise ValueError(
                    f"Invalid mode '{mode}' for stage '{stage}'. Allowed: {allowed}"
                )

        updated = self.get_engine_modes()
        updated.update(modes)

        conn = get_db(self.db_path)
        try:
            conn.execute(
                """
                INSERT INTO settings (key, value, is_secret, updated_at)
                VALUES (?, ?, 0, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    is_secret = 0,
                    updated_at = excluded.updated_at
                """,
                (_ENGINE_MODES_KEY, json.dumps(updated), _utc_now()),
            )
            conn.commit()
            return updated
        finally:
            conn.close()
