"""Localhost HTTP API and static frontend for the markdown viewer."""

from __future__ import annotations

import json
import mimetypes
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, unquote, urlsplit

from .config import DEFAULT_RECENT, DEFAULT_SEARCH, PINNED_ROOTS, default_root
from .paths import AccessDenied, NotFound, PathGuard, TooLarge

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; connect-src 'self'; font-src 'self'; "
    "worker-src 'self' blob:; frame-ancestors 'none'"
)
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class MDViewerHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address, handler_cls, guard: PathGuard, static_dir: Path):
        self.guard = guard
        self.static_dir = Path(static_dir).resolve()
        super().__init__(server_address, handler_cls)


class MDViewerHandler(BaseHTTPRequestHandler):
    server_version = "md-viewer/1.0"
    sys_version = ""
    timeout = 30  # drop stalled clients instead of pinning a thread forever

    def do_GET(self):
        self._handle(head=False)

    def do_HEAD(self):
        self._handle(head=True)

    def log_message(self, fmt, *args):
        if os.environ.get("MDVIEWER_LOG") == "1":
            super().log_message(fmt, *args)

    def _handle(self, head: bool):
        try:
            status, body, content_type, extra = self._route(head)
        except AccessDenied as exc:
            self._json_error(403, str(exc), head)
            return
        except NotFound as exc:
            self._json_error(404, f"not found: {exc}", head)
            return
        except TooLarge as exc:
            self._json_error(413, f"file too large: {exc}", head)
            return
        except ValueError:
            self._json_error(400, "bad request", head)
            return
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self._json_error(500, "internal server error", head)
            return
        self._send(status, body, content_type, extra, head)

    def _route(self, head: bool) -> tuple[int, bytes, str, dict[str, str]]:
        parsed = urlsplit(self.path)
        path = parsed.path
        params = {
            key: values[-1]
            for key, values in parse_qs(parsed.query, keep_blank_values=True).items()
        }

        if path == "/api/health":
            return self._json({"ok": True})
        if path == "/api/roots":
            roots = [
                root
                for root in PINNED_ROOTS
                if self.server.guard.is_dir(root["path"])
            ]
            return self._json({"roots": roots})
        if path == "/api/tree":
            return self._json(self.server.guard.list_dir(params.get("path", ".")))
        if path == "/api/recent":
            limit = self._limit(params.get("limit"), DEFAULT_RECENT)
            return self._json({"files": self.server.guard.recent(limit)})
        if path == "/api/search":
            query = params.get("q", "")[:200]
            limit = self._limit(params.get("limit"), DEFAULT_SEARCH)
            return self._json({"results": self.server.guard.search(query, limit)})
        if path == "/api/file":
            rel = params.get("path", "")
            if head:
                mtime = self.server.guard.mtime(rel)
                return (
                    200,
                    b"",
                    "text/markdown; charset=utf-8",
                    {"X-MD-Mtime": str(mtime), "Cache-Control": "no-store"},
                )
            text, mtime = self.server.guard.read(rel)
            return (
                200,
                text.encode("utf-8", errors="replace"),
                "text/markdown; charset=utf-8",
                {"X-MD-Mtime": str(mtime), "Cache-Control": "no-store"},
            )
        if path in ("/", "/index.html"):
            return self._static("index.html")
        if path.startswith("/static/"):
            return self._static(unquote(path[len("/static/"):]))

        raise NotFound(path)

    def _limit(self, raw: str | None, default: int) -> int:
        if raw is None or raw == "":
            return default
        value = int(raw)
        return max(1, min(200, value))

    def _static(self, rel: str) -> tuple[int, bytes, str, dict[str, str]]:
        candidate_rel = PurePosixPath(rel)
        if (
            not rel
            or candidate_rel.is_absolute()
            or any(part == ".." for part in candidate_rel.parts)
            or any(part.startswith(".") for part in candidate_rel.parts)
        ):
            raise AccessDenied("bad static path")
        try:
            candidate = (self.server.static_dir / Path(*candidate_rel.parts)).resolve()
        except OSError:  # ENAMETOOLONG, ELOOP, EACCES
            raise NotFound(rel) from None
        if not candidate.is_relative_to(self.server.static_dir):
            raise AccessDenied("static path escapes its root")
        # A symlink may land on a dotfile or inside a dot-directory: re-check the
        # resolved path, exactly like the markdown jail does.
        resolved_rel = candidate.relative_to(self.server.static_dir).as_posix()
        if any(part.startswith(".") for part in PurePosixPath(resolved_rel).parts):
            raise AccessDenied("bad static path")
        try:
            if not candidate.is_file():
                raise NotFound(rel)
            body = candidate.read_bytes()
        except OSError:  # unreadable, vanished, or not a regular file
            raise NotFound(rel) from None
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in (
            "application/javascript",
            "application/json",
        ):
            content_type += "; charset=utf-8"
        return 200, body, content_type, {"Cache-Control": "no-cache"}

    def _json(self, payload) -> tuple[int, bytes, str, dict[str, str]]:
        # ensure_ascii keeps lone surrogates (undecodable filenames) serialisable.
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        return 200, body, "application/json; charset=utf-8", {"Cache-Control": "no-store"}

    def _send(self, status, body: bytes, content_type: str, extra: dict, head: bool):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for key, value in SECURITY_HEADERS.items():
            self.send_header(key, value)
        if content_type.startswith("text/html"):
            self.send_header("Content-Security-Policy", CSP)
        for key, value in extra.items():
            self.send_header(key, value)
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def _json_error(self, status: int, message: str, head: bool):
        body = json.dumps({"ok": False, "error": message}).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", {}, head)


def build_server(
    guard: PathGuard,
    static_dir: Path,
    host: str = "127.0.0.1",
    port: int = 8085,
) -> MDViewerHTTPServer:
    return MDViewerHTTPServer((host, port), MDViewerHandler, guard, static_dir)


def main() -> None:
    root = default_root()
    static_dir = Path(__file__).resolve().parent.parent / "static"
    host = os.environ.get("MDVIEWER_HOST", "127.0.0.1")
    port = int(os.environ.get("MDVIEWER_PORT", "8085"))
    httpd = build_server(PathGuard(root), static_dir, host, port)
    print(f"md-viewer listening on http://{host}:{port} (root {root})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
