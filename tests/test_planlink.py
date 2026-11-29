import os
import tempfile
import unittest
from pathlib import Path

from planlink import PlanLinkError, base_url, build_url


class PlanLinkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "notes").mkdir()
        (self.root / "notes" / "plan.md").write_text("# plan\n")
        (self.root / "my plan.md").write_text("# spaced\n")
        (self.root / "plan #1.md").write_text("# hash\n")
        (self.root / "not-markdown.txt").write_text("nope\n")

    def test_builds_encoded_relative_url(self):
        self.assertEqual(
            build_url(self.root / "notes" / "plan.md", self.root),
            base_url() + "notes%2Fplan.md",
        )

    def test_encodes_spaces_and_hashes(self):
        self.assertEqual(
            build_url(self.root / "my plan.md", self.root),
            base_url() + "my%20plan.md",
        )
        self.assertEqual(
            build_url(self.root / "plan #1.md", self.root),
            base_url() + "plan%20%231.md",
        )

    def test_accepts_relative_path_from_cwd(self):
        previous = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, previous)
        self.assertEqual(
            build_url("notes/plan.md", self.root),
            base_url() + "notes%2Fplan.md",
        )

    def test_rejects_path_outside_root(self):
        with self.assertRaises(PlanLinkError):
            build_url("/etc/passwd", self.root)

    def test_rejects_non_markdown(self):
        with self.assertRaises(PlanLinkError):
            build_url(self.root / "not-markdown.txt", self.root)

    def test_rejects_missing_file(self):
        with self.assertRaises(PlanLinkError):
            build_url(self.root / "missing.md", self.root)

    def test_cli_prints_plain_url(self):
        import subprocess
        import sys

        script = Path(__file__).resolve().parents[1] / "planlink.py"
        result = subprocess.run(
            [sys.executable, str(script), str(self.root / "notes" / "plan.md")],
            capture_output=True,
            text=True,
            env={**os.environ, "PLANLINK_ROOT": str(self.root)},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), base_url() + "notes%2Fplan.md")

    def test_cli_markdown_link_and_error_exit(self):
        import subprocess
        import sys

        script = Path(__file__).resolve().parents[1] / "planlink.py"
        env = {**os.environ, "PLANLINK_ROOT": str(self.root)}
        ok = subprocess.run(
            [sys.executable, str(script), "--markdown", str(self.root / "notes" / "plan.md")],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(ok.stdout.strip(), f"[plan.md]({base_url() + 'notes%2Fplan.md'})")

        bad = subprocess.run(
            [sys.executable, str(script), "/etc/passwd"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(bad.returncode, 2)
        self.assertIn("planlink:", bad.stderr)

    def test_base_url_follows_environment(self):
        import planlink

        previous = os.environ.get("PLANLINK_BASE_URL")
        os.environ["PLANLINK_BASE_URL"] = "https://example.test/#/f/"
        self.addCleanup(
            lambda: os.environ.pop("PLANLINK_BASE_URL", None)
            if previous is None
            else os.environ.__setitem__("PLANLINK_BASE_URL", previous)
        )
        self.assertEqual(base_url(), "https://example.test/#/f/")
        self.assertEqual(
            build_url(self.root / "notes" / "plan.md", self.root),
            "https://example.test/#/f/notes%2Fplan.md",
        )
        self.assertEqual(planlink.base_url(), "https://example.test/#/f/")

    def test_cli_accepts_base_url_and_root_flags(self):
        import subprocess
        import sys

        script = Path(__file__).resolve().parents[1] / "planlink.py"
        result = subprocess.run(
            [
                sys.executable,
                str(script),
                "--root",
                str(self.root),
                "--base-url",
                "https://flags.test/#/f/",
                str(self.root / "notes" / "plan.md"),
            ],
            capture_output=True,
            text=True,
            env={k: v for k, v in os.environ.items() if not k.startswith("PLANLINK_")},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "https://flags.test/#/f/notes%2Fplan.md")
