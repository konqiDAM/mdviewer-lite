import unittest
from pathlib import Path

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


class StaticTests(unittest.TestCase):
    def test_index_html_has_app_shell(self):
        html = (STATIC_DIR / "index.html").read_text()
        for element_id in (
            "sidebar",
            "tree",
            "recent",
            "search",
            "content",
            "toc",
            "status",
            "theme-toggle",
            "file-input",
            "dropzone",
            "live",
        ):
            self.assertIn(f'id="{element_id}"', html)

    def test_vendored_assets_exist(self):
        for name in (
            "marked.umd.js",
            "purify.min.js",
            "highlight.min.js",
            "highlight-dark.css",
            "mermaid.min.js",
            "md-light.css",
            "md-dark.css",
        ):
            self.assertGreater((STATIC_DIR / "vendor" / name).stat().st_size, 1000)

    def test_no_cdn_urls_in_frontend(self):
        for name in ("index.html", "app.js", "style.css"):
            self.assertNotIn("cdn.jsdelivr.net", (STATIC_DIR / name).read_text())

    def test_relative_markdown_links_are_rewritten(self):
        js = (STATIC_DIR / "app.js").read_text()
        self.assertIn("rewriteLinks", js)
        self.assertIn("#/f/", js)

    def test_renderer_sanitizes_before_injection(self):
        js = (STATIC_DIR / "app.js").read_text()
        self.assertIn("DOMPurify.sanitize", js)
        self.assertLess(js.index("DOMPurify.sanitize"), js.index("innerHTML"))

    def test_local_file_flow_is_client_side(self):
        js = (STATIC_DIR / "app.js").read_text()
        self.assertIn("file.text()", js)
        self.assertIn("not uploaded", js)
        self.assertNotIn("FormData", js)

    def test_download_button_present_and_starts_disabled(self):
        html = (STATIC_DIR / "index.html").read_text()
        self.assertRegex(html, r'<button id="download"[^>]*disabled')

    def test_download_saves_the_already_loaded_text(self):
        js = (STATIC_DIR / "app.js").read_text()
        self.assertIn("state.currentText", js)
        self.assertIn("URL.createObjectURL", js)
        self.assertIn("URL.revokeObjectURL", js)
        self.assertIn(".download =", js)
        self.assertIn("currentName", js)

    def test_live_reload_uses_head_poll(self):
        js = (STATIC_DIR / "app.js").read_text()
        self.assertIn('method: "HEAD"', js)
        self.assertIn("setInterval", js)
