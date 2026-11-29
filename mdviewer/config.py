"""Constants, defaults and optional per-user configuration for the viewer."""

from __future__ import annotations

import json
import os
from pathlib import Path, PurePosixPath

MARKDOWN_SUFFIXES = {".md", ".markdown"}
MAX_FILE_BYTES = 2 * 1024 * 1024
DEFAULT_RECENT = 30
DEFAULT_SEARCH = 50

BLOCKED_NAMES = {
    ".git", ".ssh", ".gnupg", ".config", ".local", ".cache", ".npm", ".bun",
    ".ansible", ".zinit", ".vscode-server", "node_modules",
}

# Hidden subtrees the viewer may read. These are ancestors of the default roots.
DEFAULT_HIDDEN_PREFIXES = (
    ".opencode/plan",
    ".local/share/opencode/worktree",
)

DEFAULT_ROOTS = [
    {"id": "opencode-plans", "label": "OpenCode plans", "path": ".opencode/plan"},
    {
        "id": "opencode-worktrees",
        "label": "OpenCode worktrees",
        "path": ".local/share/opencode/worktree",
    },
    {"id": "home", "label": "Home (all markdown)", "path": "."},
]


def default_root() -> Path:
    """Directory to serve: $MDVIEWER_ROOT, else the user's home directory."""
    return Path(os.environ.get("MDVIEWER_ROOT") or Path.home()).expanduser()


def config_path() -> Path:
    """Per-user config file: $MDVIEWER_CONFIG, else ~/.config/md-viewer/config.json."""
    override = os.environ.get("MDVIEWER_CONFIG")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "md-viewer" / "config.json"


def load_local_config(path: Path | None = None) -> dict:
    """Read the optional config file; a missing or malformed file means "no overrides"."""
    target = Path(path) if path is not None else config_path()
    try:
        raw = target.read_text(encoding="utf-8")
    except OSError:
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _safe_rel_path(value: object) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts:
        return None
    return path.as_posix()


def sanitize_roots(roots: object) -> list[dict]:
    """Keep only well-formed, root-relative sidebar entries."""
    if not isinstance(roots, list):
        return []
    cleaned: list[dict] = []
    for entry in roots:
        if not isinstance(entry, dict):
            continue
        rel = _safe_rel_path(entry.get("path"))
        if rel is None:
            continue
        cleaned.append(
            {
                "id": str(entry.get("id") or rel),
                "label": str(entry.get("label") or rel),
                "path": rel,
            }
        )
    return cleaned


def sanitize_prefixes(prefixes: object) -> tuple[str, ...]:
    """Keep only well-formed, root-relative hidden prefixes."""
    if not isinstance(prefixes, list):
        return ()
    cleaned: list[str] = []
    for entry in prefixes:
        rel = _safe_rel_path(entry)
        if rel is not None and rel not in cleaned:
            cleaned.append(rel)
    return tuple(cleaned)


def resolve_roots(config: dict) -> list[dict]:
    """Configured roots replace the defaults; an explicit list (even empty) wins."""
    configured = config.get("roots")
    if isinstance(configured, list):
        return sanitize_roots(configured)
    return list(DEFAULT_ROOTS)


_LOCAL_CONFIG = load_local_config()

HOME = default_root()
PINNED_ROOTS = resolve_roots(_LOCAL_CONFIG)
ALLOWED_HIDDEN_PREFIXES = DEFAULT_HIDDEN_PREFIXES + tuple(
    prefix
    for prefix in sanitize_prefixes(_LOCAL_CONFIG.get("allowed_hidden_prefixes"))
    if prefix not in DEFAULT_HIDDEN_PREFIXES
)
