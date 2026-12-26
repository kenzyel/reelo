from __future__ import annotations

import os
from pathlib import Path


def get_appdata_dir() -> Path:
    """Return the Reelo application data directory path."""
    override = os.environ.get("REELO_APPDATA_DIR")
    if override:
        return Path(override)
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        return Path(local_appdata) / "Reelo"
    return Path.home() / ".reelo"


def get_db_path() -> Path:
    """Return the path to the local SQLite database file."""
    override = os.environ.get("REELO_DB_PATH")
    if override:
        return Path(override)
    return get_appdata_dir() / "reelo.db"


def get_media_dir() -> Path:
    """Return the directory path for ingested media files."""
    return get_appdata_dir() / "media"


def get_exports_dir() -> Path:
    """Return the directory path for rendered export videos."""
    return get_appdata_dir() / "exports"


def get_vault_key_path() -> Path:
    """Return the path to the local Fernet key file for BYOK secrets."""
    return get_appdata_dir() / "vault.key"
