from __future__ import annotations

import sqlite3
from pathlib import Path

from reelo_engine.config import get_db_path

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS projects (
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

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    is_secret INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL,
    requires_gpu INTEGER NOT NULL DEFAULT 1,
    payload_json TEXT NOT NULL DEFAULT '{}',
    result_json TEXT,
    error TEXT,
    progress REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transcripts (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'id',
    duration REAL NOT NULL DEFAULT 0.0,
    full_text TEXT NOT NULL DEFAULT '',
    words_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS clips (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    title TEXT NOT NULL,
    start_sec REAL NOT NULL,
    end_sec REAL NOT NULL,
    teaser_start_sec REAL,
    teaser_end_sec REAL,
    brief_match_score INTEGER NOT NULL DEFAULT 0,
    viral_score INTEGER NOT NULL DEFAULT 0,
    reasoning TEXT NOT NULL DEFAULT '',
    animation_cues_json TEXT NOT NULL DEFAULT '[]',
    edit_state_json TEXT NOT NULL DEFAULT '{}',
    output_path TEXT,
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS affiliate_items (
    id TEXT PRIMARY KEY,
    project_id TEXT,
    source_url TEXT,
    title TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    price TEXT NOT NULL DEFAULT '',
    reviews_json TEXT NOT NULL DEFAULT '[]',
    photos_json TEXT NOT NULL DEFAULT '[]',
    visual_grounding_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS affiliate_blueprints (
    id TEXT PRIMARY KEY,
    item_id TEXT NOT NULL,
    hooks_json TEXT NOT NULL DEFAULT '[]',
    selected_hook TEXT,
    scenes_json TEXT NOT NULL DEFAULT '[]',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (item_id) REFERENCES affiliate_items (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS character_profiles (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    persona_description TEXT NOT NULL,
    setting_description TEXT NOT NULL,
    lighting_style TEXT NOT NULL DEFAULT '',
    wardrobe_notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS asset_library (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    file_path TEXT NOT NULL,
    is_starter INTEGER NOT NULL DEFAULT 0,
    tags_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS batch_exports (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    status TEXT NOT NULL,
    total_clips INTEGER NOT NULL,
    completed_clips INTEGER NOT NULL DEFAULT 0,
    results_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reframe_plans (
    project_id TEXT PRIMARY KEY,
    plan_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS brief_presets (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    brief_text TEXT NOT NULL,
    clip_count INTEGER NOT NULL DEFAULT 5,
    min_sec INTEGER NOT NULL DEFAULT 30,
    max_sec INTEGER NOT NULL DEFAULT 60,
    hook_style TEXT NOT NULL DEFAULT 'Edukatif/Fakta Mengejutkan',
    allow_hook_reorder INTEGER NOT NULL DEFAULT 1,
    banned_words_json TEXT NOT NULL DEFAULT '[]',
    watermark_path TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS brand_profiles (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    watermark_path TEXT,
    subtitle_preset TEXT NOT NULL DEFAULT 'hormozi',
    default_hashtags TEXT NOT NULL DEFAULT '',
    default_cta TEXT NOT NULL DEFAULT '',
    bgm_path TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs (status);
CREATE INDEX IF NOT EXISTS idx_jobs_created_at ON jobs (created_at);
CREATE INDEX IF NOT EXISTS idx_transcripts_project_id ON transcripts (project_id);
CREATE INDEX IF NOT EXISTS idx_clips_project_id ON clips (project_id);
CREATE INDEX IF NOT EXISTS idx_affiliate_blueprints_item_id ON affiliate_blueprints (item_id);
CREATE INDEX IF NOT EXISTS idx_asset_library_category ON asset_library (category);
CREATE INDEX IF NOT EXISTS idx_batch_exports_project_id ON batch_exports (project_id);
"""


def get_db(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection configured with WAL mode and Row factory."""
    resolved = Path(db_path) if db_path is not None else get_db_path()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


def init_db(db_path: Path | None = None) -> None:
    """Initialize SQLite schema in WAL mode."""
    conn = get_db(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()
