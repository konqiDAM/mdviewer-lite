import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from mdviewer.config import MAX_FILE_BYTES
from mdviewer.paths import PathGuard
from mdviewer.server import build_server
from tests.support import build_fixture_tree

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        build_fixture_tree(cls.root)
        cls.guard = PathGuard(cls.root)
        cls.httpd = build_server(cls.guard, STATIC_DIR, port=0)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.addClassCleanup(cls.httpd.server_close)
        cls.addClassCleanup(cls.tmp.cleanup)

    def request(self, path, method="GET"):
        req = urllib.request.Request(self.base + path, method=method)
        try:
            with urllib.request.urlopen(req) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def test_health_returns_ok(self):
        status, _, body = self.request("/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ok"])

    def test_tree_endpoint(self):
        status, _, body = self.request("/api/tree?path=notes")
        data = json.loads(body)
        self.assertEqual(status, 200)
        self.assertIn("plan.md", [f["name"] for f in data["files"]])

    def test_file_endpoint_returns_markdown_and_mtime(self):
        status, headers, body = self.request("/api/file?path=notes/plan.md")
        self.assertEqual(status, 200)
        self.assertIn("needle here", body.decode())
        self.assertIn("X-MD-Mtime", headers)

    def test_file_endpoint_traversal_is_403(self):
        for path in (
            "/api/file?path=../etc/passwd",
            "/api/file?path=%2e%2e%2fetc%2fpasswd",
        ):
            self.assertEqual(self.request(path)[0], 403, path)

    def test_file_endpoint_non_markdown_is_403(self):
        self.assertEqual(self.request("/api/file?path=secret.txt")[0], 403)

    def test_file_endpoint_hidden_dir_is_403(self):
        self.assertEqual(self.request("/api/file?path=.ssh/id.md")[0], 403)

    def test_missing_file_is_404(self):
        self.assertEqual(self.request("/api/file?path=nope.md")[0], 404)

    def test_oversized_file_is_413(self):
        (self.root / "big.md").write_text("x" * (MAX_FILE_BYTES + 1))
        self.assertEqual(self.request("/api/file?path=big.md")[0], 413)

    def test_search_and_recent_endpoints(self):
        self.assertTrue(json.loads(self.request("/api/search?q=needle")[2])["results"])
        self.assertTrue(json.loads(self.request("/api/recent?limit=2")[2])["files"])

    def test_roots_endpoint(self):
        data = json.loads(self.request("/api/roots")[2])
        ids = [r["id"] for r in data["roots"]]
        self.assertIn("home", ids)
        self.assertTrue(set(ids) <= {"home", "opencode-plans", "opencode-worktrees"})

    def test_roots_only_lists_existing_directories(self):
        data = json.loads(self.request("/api/roots")[2])
        for root in data["roots"]:
            if root["path"] != ".":
                self.assertTrue((self.root / root["path"]).is_dir(), root)

    def test_tree_with_over_long_path_component_is_4xx(self):
        status, _, _ = self.request("/api/tree?path=" + "a" * 300)
        self.assertIn(status, (400, 403, 404))

    @unittest.skipIf(os.geteuid() == 0, "root can read unreadable files")
    def test_unreadable_file_is_404_not_500(self):
        target = self.root / "notes" / "locked.md"
        target.write_text("# locked\n")
        target.chmod(0)
        self.addCleanup(target.chmod, 0o644)
        status, _, _ = self.request("/api/file?path=notes/locked.md")
        self.assertEqual(status, 404)

    def test_malformed_limit_is_400(self):
        status, _, _ = self.request("/api/recent?limit=abc")
        self.assertEqual(status, 400)

    def test_security_headers_on_html(self):
        status, headers, _ = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("frame-ancestors 'none'", headers.get("Content-Security-Policy", ""))
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")

    def test_unsupported_method_is_501(self):
        status, _, _ = self.request("/api/roots", method="POST")
        self.assertEqual(status, 501)

    def test_head_on_oversized_file_returns_mtime_without_body(self):
        big = self.root / "notes" / "big.md"
        big.write_text("x" * (MAX_FILE_BYTES + 1))
        self.addCleanup(big.unlink)
        status, headers, body = self.request("/api/file?path=notes/big.md", method="HEAD")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")
        self.assertIn("X-MD-Mtime", headers)

    def test_worktree_file_and_tree_endpoints(self):
        rel = ".local/share/opencode/worktree/abc/docs/sample-plan.md"
        status, _, body = self.request(f"/api/file?path={rel}")
        self.assertEqual(status, 200)
        self.assertIn("worktree plan", body.decode())

        status, _, body = self.request(
            "/api/tree?path=.local/share/opencode/worktree"
        )
        self.assertEqual(status, 200)
        self.assertIn("abc", [d["name"] for d in json.loads(body)["dirs"]])

    def test_index_and_static_are_served(self):
        self.assertEqual(self.request("/")[0], 200)
        self.assertEqual(self.request("/static/index.html")[0], 200)

    def test_static_traversal_is_403(self):
        self.assertEqual(self.request("/static/../app.py")[0], 403)

    def test_head_file_returns_mtime_without_body(self):
        status, headers, body = self.request(
            "/api/file?path=notes/plan.md", method="HEAD"
        )
        self.assertEqual(status, 200)
        self.assertIn("X-MD-Mtime", headers)
        self.assertEqual(body, b"")

    def test_head_mtime_detects_subsecond_changes(self):
        path = self.root / "notes" / "plan.md"
        os.utime(path, ns=(1_700_000_000_123_456_789, 1_700_000_000_123_456_789))
        first = self.request("/api/file?path=notes/plan.md", method="HEAD")[1][
            "X-MD-Mtime"
        ]
        os.utime(path, ns=(1_700_000_000_123_456_999, 1_700_000_000_123_456_999))
        second = self.request("/api/file?path=notes/plan.md", method="HEAD")[1][
            "X-MD-Mtime"
        ]
        self.assertNotEqual(first, second)


class StaticPolicyTests(unittest.TestCase):
    def test_static_dotfiles_are_denied(self):
        with tempfile.TemporaryDirectory() as root_tmp, tempfile.TemporaryDirectory() as static_tmp:
            root = Path(root_tmp)
            (root / "note.md").write_text("# note\n")
            static = Path(static_tmp)
            (static / "app.js").write_text("// app\n")
            (static / ".env").write_text("SECRET=1\n")
            httpd = build_server(PathGuard(root), static, port=0)
            self.addCleanup(httpd.server_close)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{httpd.server_address[1]}"
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(base + "/static/.env")
            self.assertEqual(ctx.exception.code, 403)


class StaticRobustnessTests(unittest.TestCase):
    """Static-file failures must not surface as 500s or leak dotfiles via links."""

    def setUp(self):
        self.root_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.root_tmp.cleanup)
        self.static_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.static_tmp.cleanup)
        root = Path(self.root_tmp.name)
        (root / "note.md").write_text("# note\n")
        self.static = Path(self.static_tmp.name)
        (self.static / "app.js").write_text("// app\n")
        (self.static / ".env").write_text("SECRET=1\n")
        (self.static / ".private").mkdir()
        (self.static / ".private" / "secret.js").write_text("// secret\n")
        self.httpd = build_server(PathGuard(root), self.static, port=0)
        self.addCleanup(self.httpd.server_close)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def request(self, path):
        try:
            with urllib.request.urlopen(self.base + path) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def test_over_long_static_component_is_not_500(self):
        status, _ = self.request("/static/" + "a" * 300)
        self.assertIn(status, (400, 403, 404))

    @unittest.skipIf(os.geteuid() == 0, "root can read unreadable files")
    def test_unreadable_static_file_is_404(self):
        target = self.static / "locked.js"
        target.write_text("// locked\n")
        target.chmod(0)
        self.addCleanup(target.chmod, 0o644)
        status, _ = self.request("/static/locked.js")
        self.assertEqual(status, 404)

    def test_symlink_to_dotfile_is_denied(self):
        (self.static / "leak.js").symlink_to(".env")
        status, body = self.request("/static/leak.js")
        self.assertEqual(status, 403)
        self.assertNotIn(b"SECRET", body)

    def test_symlink_into_dot_directory_is_denied(self):
        (self.static / "linked").symlink_to(".private")
        status, body = self.request("/static/linked/secret.js")
        self.assertEqual(status, 403)
        self.assertNotIn(b"secret", body)


class NonUtf8FilenameTests(unittest.TestCase):
    def test_tree_survives_an_undecodable_filename(self):
        with tempfile.TemporaryDirectory() as root_tmp, tempfile.TemporaryDirectory() as static_tmp:
            root = Path(root_tmp)
            (root / "notes").mkdir()
            with open(os.path.join(os.fsencode(root), b"notes/bad\xff.md"), "wb") as handle:
                handle.write(b"# bad name\n")
            httpd = build_server(PathGuard(root), Path(static_tmp), port=0)
            self.addCleanup(httpd.server_close)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{httpd.server_address[1]}"
            with urllib.request.urlopen(base + "/api/tree?path=notes") as response:
                self.assertEqual(response.status, 200)
                self.assertIn("files", json.loads(response.read()))
