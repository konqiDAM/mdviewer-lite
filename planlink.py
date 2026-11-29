#!/usr/bin/env python3
"""Build MD Viewer deep links for markdown files under a root directory."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from urllib.parse import quote

from mdviewer.config import MARKDOWN_SUFFIXES

DEFAULT_BASE_URL = "http://127.0.0.1:8085/#/f/"


class PlanLinkError(Exception):
    """The requested path cannot be linked in the viewer."""


def base_url() -> str:
    """Deep-link base: $PLANLINK_BASE_URL, else the default local viewer."""
    return os.environ.get("PLANLINK_BASE_URL") or DEFAULT_BASE_URL


def viewer_root() -> Path:
    """Root the viewer serves: $PLANLINK_ROOT, else the user's home directory."""
    return Path(os.environ.get("PLANLINK_ROOT") or Path.home()).expanduser()


def build_url(path: str | Path, root: Path | None = None, base: str | None = None) -> str:
    root = Path(root or viewer_root()).expanduser().resolve()
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    candidate = candidate.resolve()
    if not candidate.is_relative_to(root):
        raise PlanLinkError(f"outside {root}: {path}")
    if candidate.suffix.lower() not in MARKDOWN_SUFFIXES:
        raise PlanLinkError(f"not a markdown file: {path}")
    if not candidate.is_file():
        raise PlanLinkError(f"no such file: {path}")
    relative = candidate.relative_to(root).as_posix()
    return (base or base_url()) + quote(relative, safe="")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="planlink",
        description="Print the MD Viewer deep link for a markdown file.",
    )
    parser.add_argument("path", help="markdown file (absolute or relative)")
    parser.add_argument(
        "--markdown",
        action="store_true",
        help="print a markdown link instead of the bare URL",
    )
    parser.add_argument(
        "--root",
        default=None,
        help="directory the viewer serves (default: $PLANLINK_ROOT or ~)",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="deep-link base (default: $PLANLINK_BASE_URL or http://127.0.0.1:8085/#/f/)",
    )
    args = parser.parse_args(argv)

    try:
        url = build_url(args.path, args.root, args.base_url)
    except PlanLinkError as exc:
        print(f"planlink: {exc}", file=sys.stderr)
        return 2

    if args.markdown:
        print(f"[{Path(args.path).name}]({url})")
    else:
        print(url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
