"""Path policy for the markdown viewer: one root, markdown files only."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

from .config import (
    ALLOWED_HIDDEN_PREFIXES,
    BLOCKED_NAMES,
    DEFAULT_RECENT,
    DEFAULT_SEARCH,
    MARKDOWN_SUFFIXES,
    MAX_FILE_BYTES,
)


class AccessDenied(Exception):
    """The path is outside the viewer's policy."""


class NotFound(Exception):
    """The path is allowed but does not exist."""


class TooLarge(Exception):
    """The file exceeds MAX_FILE_BYTES."""


class PathGuard:
    def __init__(
        self,
        root: Path,
        blocked: set[str] | None = None,
        allowed_hidden: tuple[str, ...] | None = None,
    ):
        self.root = Path(root).resolve()
        self.blocked = set(blocked) if blocked is not None else set(BLOCKED_NAMES)
        self.allowed_hidden = (
            tuple(allowed_hidden)
            if allowed_hidden is not None
            else tuple(ALLOWED_HIDDEN_PREFIXES)
        )


    def _hidden_under_prefix(self, rel_posix: str) -> bool:
        return any(
            rel_posix == prefix or rel_posix.startswith(prefix + "/")
            for prefix in self.allowed_hidden
        )

    def _hidden_prefix_ancestor(self, rel_posix: str) -> bool:
        return any(
            rel_posix == prefix
            or rel_posix.startswith(prefix + "/")
            or prefix.startswith(rel_posix + "/")
            for prefix in self.allowed_hidden
        )

    def _parts_below_prefix(self, rel_posix: str) -> tuple[str, ...] | None:
        """Parts under an allowed hidden prefix: () for the prefix or its ancestors.

        Returns None when the path is not related to any allowed prefix, meaning
        every component must satisfy the blocked-name rule.
        """
        for prefix in self.allowed_hidden:
            if rel_posix == prefix or prefix.startswith(rel_posix + "/"):
                return ()
            if rel_posix.startswith(prefix + "/"):
                return PurePosixPath(rel_posix[len(prefix) + 1 :]).parts
        return None

    def _blocked_candidates(
        self, rel_posix: str, parts: tuple[str, ...]
    ) -> tuple[str, ...]:
        below = self._parts_below_prefix(rel_posix)
        return parts if below is None else below

    def _check_rel_policy(self, rel_posix: str, parts: tuple[str, ...]) -> None:
        # Blocked names are denied everywhere; only the components of an allowed
        # prefix are exempt, and only at their own position.
        if any(part in self.blocked for part in self._blocked_candidates(rel_posix, parts)):
            raise AccessDenied("blocked directory")
        if any(part.startswith(".") for part in parts) and not self._hidden_under_prefix(
            rel_posix
        ):
            raise AccessDenied("hidden path")

    def _check_policy(self, rel: str) -> tuple[PurePosixPath, str]:
        if not isinstance(rel, str) or not rel or "\x00" in rel:
            raise AccessDenied("empty or invalid path")
        path = PurePosixPath(rel)
        if path.is_absolute():
            raise AccessDenied("absolute paths are not allowed")
        parts = path.parts
        if not parts or any(part == ".." for part in parts):
            raise AccessDenied("parent traversal is not allowed")
        rel_posix = path.as_posix()
        self._check_rel_policy(rel_posix, parts)
        return path, rel_posix

    def _jail(self, rel: str) -> tuple[Path, str]:
        path, rel_posix = self._check_policy(rel)
        try:
            candidate = (self.root / Path(*path.parts)).resolve()
        except OSError as exc:
            raise AccessDenied("unresolvable path") from exc
        if not candidate.is_relative_to(self.root):
            raise AccessDenied("path escapes the root")
        resolved_rel = candidate.relative_to(self.root).as_posix()
        if resolved_rel != ".":
            self._check_rel_policy(resolved_rel, PurePosixPath(resolved_rel).parts)
        return candidate, rel_posix

    def _resolve_dir(self, rel: str) -> tuple[Path, str]:
        if rel in ("", "."):
            return self.root, "."
        candidate, rel_posix = self._jail(rel)
        try:
            is_dir = candidate.is_dir()
        except OSError:  # ENAMETOOLONG, EACCES, ELOOP
            raise NotFound(rel) from None
        if not is_dir:
            raise NotFound(rel)
        return candidate, rel_posix

    def resolve(self, rel: str) -> Path:
        candidate, _ = self._jail(rel)
        if candidate.suffix.lower() not in MARKDOWN_SUFFIXES:
            raise AccessDenied("not a markdown file")
        try:
            if not candidate.is_file():
                raise NotFound(rel)
            size = candidate.stat().st_size
        except OSError:
            raise NotFound(rel) from None
        if size > MAX_FILE_BYTES:
            raise TooLarge(rel)
        return candidate

    def read(self, rel: str) -> tuple[str, int]:
        path = self.resolve(rel)
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
            mtime = int(path.stat().st_mtime_ns)
        except OSError:  # vanished, unreadable or replaced between resolve and read
            raise NotFound(rel) from None
        return text, mtime

    def is_dir(self, rel: str) -> bool:
        """True when rel is an allowed, existing directory. Used for sidebar roots."""
        try:
            if rel in ("", "."):
                return self.root.is_dir()
            candidate, _ = self._jail(rel)
            return candidate.is_dir()
        except (AccessDenied, NotFound, OSError):
            return False

    def mtime(self, rel: str) -> int:
        """Modification time in ns, without reading the file body or applying the size cap."""
        candidate, _ = self._jail(rel)
        if candidate.suffix.lower() not in MARKDOWN_SUFFIXES:
            raise AccessDenied("not a markdown file")
        try:
            if not candidate.is_file():
                raise NotFound(rel)
            return int(candidate.stat().st_mtime_ns)
        except OSError:
            raise NotFound(rel) from None

    def list_dir(self, rel: str = ".") -> dict:
        directory, rel_posix = self._resolve_dir(rel)
        dirs: list[dict] = []
        files: list[dict] = []
        try:
            entries = sorted(directory.iterdir(), key=lambda item: item.name.lower())
        except OSError as exc:
            raise NotFound(rel) from exc
        for entry in entries:
            name = entry.name
            if name.startswith(".") or name in self.blocked:
                continue
            child_rel = name if rel_posix == "." else f"{rel_posix}/{name}"
            try:
                resolved = entry.resolve()
                if not resolved.is_relative_to(self.root):
                    continue
                resolved_rel = resolved.relative_to(self.root).as_posix()
                self._check_rel_policy(
                    resolved_rel, PurePosixPath(resolved_rel).parts
                )
                if resolved.is_dir():
                    dirs.append({"name": name, "path": child_rel})
                elif resolved.is_file() and resolved.suffix.lower() in MARKDOWN_SUFFIXES:
                    stat = resolved.stat()
                    files.append(
                        {
                            "name": name,
                            "path": child_rel,
                            "mtime": int(stat.st_mtime),
                            "size": stat.st_size,
                        }
                    )
            except (OSError, AccessDenied):
                continue
        return {"path": rel_posix, "dirs": dirs, "files": files}

    def _dir_allowed_for_walk(self, rel_posix: str) -> bool:
        parts = PurePosixPath(rel_posix).parts
        if any(part in self.blocked for part in self._blocked_candidates(rel_posix, parts)):
            return False
        if any(part.startswith(".") for part in parts):
            return self._hidden_prefix_ancestor(rel_posix)
        return True

    def _iter_markdown(self) -> Iterator[tuple[Path, str]]:
        for dirpath, dirnames, filenames in os.walk(self.root):
            rel_dir = Path(dirpath).relative_to(self.root).as_posix()
            rel_dir = "" if rel_dir == "." else rel_dir
            dirnames[:] = sorted(
                name
                for name in dirnames
                if self._dir_allowed_for_walk(f"{rel_dir}/{name}" if rel_dir else name)
            )
            for name in sorted(filenames):
                if name.startswith(".") or name in self.blocked:
                    continue
                if not name.lower().endswith(tuple(MARKDOWN_SUFFIXES)):
                    continue
                rel = f"{rel_dir}/{name}" if rel_dir else name
                try:
                    path = self.resolve(rel)
                except (AccessDenied, NotFound, TooLarge):
                    continue
                yield path, rel

    def recent(self, limit: int = DEFAULT_RECENT) -> list[dict]:
        items: list[dict] = []
        for path, rel in self._iter_markdown():
            try:
                stat = path.stat()
            except OSError:
                continue
            items.append(
                {
                    "path": rel,
                    "name": path.name,
                    "mtime": int(stat.st_mtime),
                    "size": stat.st_size,
                }
            )
        items.sort(key=lambda item: item["mtime"], reverse=True)
        return items[: max(0, int(limit))]

    def search(self, query: str, limit: int = DEFAULT_SEARCH) -> list[dict]:
        needle = (query or "").strip().lower()
        if not needle:
            return []
        name_hits: list[dict] = []
        content_hits: list[dict] = []
        for path, rel in self._iter_markdown():
            try:
                stat = path.stat()
            except OSError:
                continue
            item = {
                "path": rel,
                "name": path.name,
                "mtime": int(stat.st_mtime),
                "size": stat.st_size,
            }
            if needle in rel.lower():
                name_hits.append({**item, "line": 0, "snippet": ""})
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                if needle in line.lower():
                    content_hits.append(
                        {**item, "line": lineno, "snippet": line.strip()[:200]}
                    )
                    break
        return (name_hits + content_hits)[: max(0, int(limit))]
