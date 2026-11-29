import json
import tempfile
import unittest
from pathlib import Path

from mdviewer import config


class SanitizeRootsTests(unittest.TestCase):
    def test_keeps_well_formed_entries(self):
        roots = config.sanitize_roots(
            [{"id": "notes", "label": "Notes", "path": "notes"}]
        )
        self.assertEqual(roots, [{"id": "notes", "label": "Notes", "path": "notes"}])

    def test_drops_absolute_and_parent_paths(self):
        roots = config.sanitize_roots(
            [
                {"id": "a", "label": "A", "path": "/etc"},
                {"id": "b", "label": "B", "path": "../outside"},
                {"id": "c", "label": "C", "path": "notes"},
            ]
        )
        self.assertEqual([root["id"] for root in roots], ["c"])

    def test_drops_malformed_entries(self):
        roots = config.sanitize_roots(["nope", {"id": "x"}, {"path": 42}, None])
        self.assertEqual(roots, [])

    def test_non_list_is_ignored(self):
        self.assertEqual(config.sanitize_roots({"path": "notes"}), [])


class SanitizePrefixesTests(unittest.TestCase):
    def test_drops_invalid_and_dedupes(self):
        prefixes = config.sanitize_prefixes(
            ["notes/.drafts", "notes/.drafts", "/etc", "../x", None]
        )
        self.assertEqual(prefixes, ("notes/.drafts",))

    def test_non_list_is_ignored(self):
        self.assertEqual(config.sanitize_prefixes("notes/.drafts"), ())


class ResolveRootsTests(unittest.TestCase):
    def test_missing_key_uses_defaults(self):
        self.assertEqual(config.resolve_roots({}), config.DEFAULT_ROOTS)

    def test_explicit_empty_list_wins(self):
        self.assertEqual(config.resolve_roots({"roots": []}), [])

    def test_explicit_list_replaces_defaults(self):
        roots = config.resolve_roots({"roots": [{"id": "n", "label": "N", "path": "n"}]})
        self.assertEqual([root["id"] for root in roots], ["n"])


class LoadLocalConfigTests(unittest.TestCase):
    def test_missing_file_means_no_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(config.load_local_config(Path(tmp) / "absent.json"), {})

    def test_malformed_json_means_no_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text("{not json")
            self.assertEqual(config.load_local_config(path), {})

    def test_non_object_json_means_no_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps(["nope"]))
            self.assertEqual(config.load_local_config(path), {})

    def test_reads_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps({"roots": []}))
            self.assertEqual(config.load_local_config(path), {"roots": []})
