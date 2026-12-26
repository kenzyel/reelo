from __future__ import annotations

from pathlib import Path
from typing import Any

STORAGE_CATEGORIES: tuple[str, ...] = (
    "media",
    "exports",
    "assets",
    "voiceovers",
    "generated_videos",
    "other",
)

ALLOWED_CLEANUP_TARGETS: dict[str, tuple[str, ...]] = {
    "media_raw": ("media",),
    "temp": ("temp",),
    "exports_old": ("exports", "renders"),
}

PROTECTED_FILENAMES: frozenset[str] = frozenset(
    {
        "reelo.db",
        "reelo.db-wal",
        "reelo.db-shm",
        "vault.key",
    }
)


def _format_bytes(num_bytes: int) -> str:
    """Format a byte count into a human-readable MB or GB string."""
    size = max(0, int(num_bytes))
    gb = 1024 * 1024 * 1024
    mb = 1024 * 1024
    if size >= gb:
        return f"{size / gb:.2f} GB"
    return f"{size / mb:.2f} MB"


def _dir_size_bytes(directory: Path) -> int:
    if not directory.is_dir():
        return 0
    total = 0
    for item in directory.rglob("*"):
        if item.is_file():
            try:
                total += item.stat().st_size
            except OSError:
                continue
    return total


def get_storage_summary(appdata_dir: Path) -> dict[str, Any]:
    """Compute total disk usage and per-subfolder breakdown inside Reelo AppData."""
    root = Path(appdata_dir).resolve()
    known_dirs = ("media", "exports", "assets", "voiceovers", "generated_videos")
    counts: dict[str, int] = {cat: 0 for cat in STORAGE_CATEGORIES}

    if root.is_dir():
        for name in known_dirs:
            counts[name] = _dir_size_bytes(root / name)

        known_set = set(known_dirs)
        other_bytes = 0
        for entry in root.iterdir():
            if entry.name in known_set:
                continue
            if entry.is_file():
                try:
                    other_bytes += entry.stat().st_size
                except OSError:
                    continue
            elif entry.is_dir():
                other_bytes += _dir_size_bytes(entry)
        counts["other"] = other_bytes

    total_bytes = sum(counts.values())
    return {
        "appdata_dir": str(root),
        "total_bytes": total_bytes,
        "total_human": _format_bytes(total_bytes),
        "breakdown": {
            cat: {
                "bytes": counts[cat],
                "human": _format_bytes(counts[cat]),
            }
            for cat in STORAGE_CATEGORIES
        },
    }


def cleanup_storage(appdata_dir: Path, targets: list[str]) -> dict[str, Any]:
    """Safely delete files inside explicitly requested allowed subfolders.

    Never deletes reelo.db, SQLite WAL/SHM files, or vault.key.
    """
    if not isinstance(targets, list):
        raise ValueError("targets must be a list of cleanup target names.")

    normalized_targets: list[str] = []
    for raw_target in targets:
        cleaned = str(raw_target or "").strip().lower()
        if cleaned not in ALLOWED_CLEANUP_TARGETS:
            allowed = ", ".join(sorted(ALLOWED_CLEANUP_TARGETS))
            raise ValueError(
                f"Unsupported cleanup target '{raw_target}'. Allowed: {allowed}"
            )
        if cleaned not in normalized_targets:
            normalized_targets.append(cleaned)

    root = Path(appdata_dir).resolve()
    freed_bytes = 0
    deleted_files = 0

    for target in normalized_targets:
        for subfolder_name in ALLOWED_CLEANUP_TARGETS[target]:
            subfolder = (root / subfolder_name).resolve()
            if subfolder == root or root not in subfolder.parents:
                continue
            if not subfolder.is_dir():
                continue

            for candidate in sorted(subfolder.rglob("*"), reverse=True):
                try:
                    resolved = candidate.resolve()
                except OSError:
                    continue
                if resolved == root or subfolder not in resolved.parents:
                    continue
                if resolved.name.lower() in PROTECTED_FILENAMES:
                    continue

                if resolved.is_file() or resolved.is_symlink():
                    try:
                        size = resolved.stat().st_size if resolved.is_file() else 0
                        resolved.unlink(missing_ok=True)
                        freed_bytes += size
                        deleted_files += 1
                    except OSError:
                        continue
                elif resolved.is_dir():
                    try:
                        resolved.rmdir()
                    except OSError:
                        pass

    return {
        "freed_bytes": freed_bytes,
        "freed_human": _format_bytes(freed_bytes),
        "deleted_files": deleted_files,
    }
