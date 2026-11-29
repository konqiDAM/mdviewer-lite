import os
import tempfile
import unittest
from pathlib import Path

from mdviewer.config import ALLOWED_HIDDEN_PREFIXES, MAX_FILE_BYTES
from mdviewer.paths import AccessDenied, NotFound, PathGuard, TooLarge
from tests.support import build_fixture_tree


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        build_fixture_tree(self.root)
        self.guard = PathGuard(self.root)


class ResolveTests(GuardTest):
    def test_resolve_accepts_markdown_inside_root(self):
        self.assertEqual(
            self.guard.resolve("notes/plan.md"),
            (self.root / "notes/plan.md").resolve(),
        )

    def test_resolve_rejects_parent_traversal(self):
        with self.assertRaises(AccessDenied):
            self.guard.resolve("../etc/passwd")

    def test_resolve_rejects_absolute_path(self):
        with self.assertRaises(AccessDenied):
            self.guard.resolve("/etc/passwd")

    def test_resolve_rejects_non_markdown(self):
        with self.assertRaises(AccessDenied):
            self.guard.resolve("secret.txt")

    def test_resolve_rejects_hidden_directory(self):
        with self.assertRaises(AccessDenied):
            self.guard.resolve(".ssh/id.md")

    def test_resolve_allows_opencode_plan(self):
        self.assertTrue(self.guard.resolve(".opencode/plan/today.md").is_file())

    def test_resolve_rejects_symlink_escape(self):
        with self.assertRaises(AccessDenied):
            self.guard.resolve("link.md")

    def test_resolve_missing_file_raises_not_found(self):
        with self.assertRaises(NotFound):
            self.guard.resolve("notes/missing.md")

    def test_resolve_oversized_file_raises_too_large(self):
        (self.root / "big.md").write_text("x" * (MAX_FILE_BYTES + 1))
        with self.assertRaises(TooLarge):
            self.guard.resolve("big.md")


class ReadAndListTests(GuardTest):
    def test_read_returns_text_and_mtime(self):
        text, mtime = self.guard.read("notes/plan.md")
        self.assertIn("needle here", text)
        self.assertIsInstance(mtime, int)

    def test_list_dir_filters_markdown_and_hidden(self):
        listing = self.guard.list_dir(".")
        names = [d["name"] for d in listing["dirs"]] + [
            f["name"] for f in listing["files"]
        ]
        self.assertIn("notes", names)
        self.assertIn("README.md", names)
        self.assertNotIn("secret.txt", names)
        self.assertNotIn(".ssh", names)
        self.assertNotIn("node_modules", names)
        self.assertNotIn(".opencode", names)
        self.assertNotIn("link.md", names)


class WorktreePolicyTests(GuardTest):
    def test_resolve_allows_opencode_worktree_markdown(self):
        path = (
            self.root
            / ".local"
            / "share"
            / "opencode"
            / "worktree"
            / "abc"
            / "docs"
            / "sample-plan.md"
        )
        self.assertEqual(self.guard.resolve(str(path.relative_to(self.root))), path)

    def test_resolve_rejects_other_local_markdown(self):
        with self.assertRaises(AccessDenied):
            self.guard.resolve(".local/share/opencode/state/secret.md")

    def test_list_dir_shows_worktree_root(self):
        listing = self.guard.list_dir(".local/share/opencode/worktree")
        self.assertIn("abc", [d["name"] for d in listing["dirs"]])

    def test_list_dir_rejects_local_ancestor(self):
        with self.assertRaises(AccessDenied):
            self.guard.list_dir(".local")

    def test_recent_and_search_include_worktree_plan(self):
        recent_paths = [item["path"] for item in self.guard.recent(50)]
        self.assertIn(
            ".local/share/opencode/worktree/abc/docs/sample-plan.md", recent_paths
        )
        search_paths = [item["path"] for item in self.guard.search("worktree plan")]
        self.assertIn(
            ".local/share/opencode/worktree/abc/docs/sample-plan.md", search_paths
        )


class ExtraHiddenPrefixTests(GuardTest):
    """A per-user hidden prefix works when it is passed to the guard."""

    def setUp(self):
        super().setUp()
        self.guard = PathGuard(
            self.root,
            allowed_hidden=(*ALLOWED_HIDDEN_PREFIXES, "sample-project/.opencode/skills"),
        )

    def test_resolve_allows_extra_prefix_markdown(self):
        path = (
            self.root
            / "sample-project"
            / ".opencode"
            / "skills"
            / "pipeline-skill"
            / "SKILL.md"
        )
        self.assertEqual(self.guard.resolve(str(path.relative_to(self.root))), path)

    def test_resolve_allows_extra_prefix_references(self):
        path = (
            self.root
            / "sample-project"
            / ".opencode"
            / "skills"
            / "pipeline-skill"
            / "references"
            / "agent-prompts.md"
        )
        self.assertEqual(self.guard.resolve(str(path.relative_to(self.root))), path)

    def test_resolve_rejects_sibling_opencode_subtrees(self):
        with self.assertRaises(AccessDenied):
            self.guard.resolve("sample-project/.opencode/plugins/private.md")

    def test_list_dir_shows_extra_prefix_root(self):
        listing = self.guard.list_dir(
            "sample-project/.opencode/skills/pipeline-skill"
        )
        self.assertIn("SKILL.md", [f["name"] for f in listing["files"]])
        self.assertIn("references", [d["name"] for d in listing["dirs"]])

    def test_recent_and_search_include_extra_prefix(self):
        recent_paths = [item["path"] for item in self.guard.recent(100)]
        self.assertIn(
            "sample-project/.opencode/skills/pipeline-skill/SKILL.md",
            recent_paths,
        )
        search_paths = [item["path"] for item in self.guard.search("Pipeline skill")]
        self.assertIn(
            "sample-project/.opencode/skills/pipeline-skill/SKILL.md",
            search_paths,
        )


class SymlinkPolicyTests(GuardTest):
    def setUp(self):
        super().setUp()
        (self.root / "alias-hidden.md").symlink_to(".ssh/id.md")
        (self.root / "alias-node.md").symlink_to("node_modules/pkg/readme.md")
        (self.root / "alias-visible.md").symlink_to("notes/plan.md")
        (self.root / "aliasdir").symlink_to(".ssh")

    def test_symlink_to_hidden_file_is_denied(self):
        with self.assertRaises(AccessDenied):
            self.guard.resolve("alias-hidden.md")

    def test_symlink_to_blocked_directory_is_denied(self):
        with self.assertRaises(AccessDenied):
            self.guard.resolve("alias-node.md")

    def test_symlinked_directory_into_hidden_is_denied(self):
        with self.assertRaises(AccessDenied):
            self.guard.resolve("aliasdir/id.md")

    def test_symlink_to_visible_file_is_allowed(self):
        self.assertEqual(
            self.guard.resolve("alias-visible.md"),
            (self.root / "notes" / "plan.md").resolve(),
        )

    def test_list_dir_skips_symlinks_into_hidden(self):
        listing = self.guard.list_dir(".")
        names = [d["name"] for d in listing["dirs"]] + [
            f["name"] for f in listing["files"]
        ]
        self.assertNotIn("alias-hidden.md", names)
        self.assertNotIn("alias-node.md", names)
        self.assertNotIn("aliasdir", names)
        self.assertIn("alias-visible.md", names)

    def test_recent_and_search_skip_symlinks_into_hidden(self):
        recent_paths = [item["path"] for item in self.guard.recent(50)]
        search_paths = [item["path"] for item in self.guard.search("private")]
        for hidden_alias in ("alias-hidden.md", "alias-node.md", "aliasdir/id.md"):
            self.assertNotIn(hidden_alias, recent_paths)
            self.assertNotIn(hidden_alias, search_paths)


class RecentAndSearchTests(GuardTest):
    def test_recent_sorts_newest_first_and_skips_blocked(self):
        os.utime(self.root / "README.md", (1000, 1000))
        os.utime(self.root / "notes" / "plan.md", (2000, 2000))
        os.utime(self.root / "notes" / "sub" / "deep.md", (3000, 3000))
        os.utime(self.root / ".opencode" / "plan" / "today.md", (500, 500))
        os.utime(self.root / "empty.md", (100, 100))
        os.utime(
            self.root
            / ".local"
            / "share"
            / "opencode"
            / "worktree"
            / "abc"
            / "docs"
            / "sample-plan.md",
            (50, 50),
        )
        os.utime(
            self.root
            / "sample-project"
            / ".opencode"
            / "skills"
            / "pipeline-skill"
            / "SKILL.md",
            (60, 60),
        )
        os.utime(
            self.root
            / "sample-project"
            / ".opencode"
            / "skills"
            / "pipeline-skill"
            / "references"
            / "agent-prompts.md",
            (70, 70),
        )
        paths = [f["path"] for f in self.guard.recent(10)]
        self.assertEqual(paths[:3], ["notes/sub/deep.md", "notes/plan.md", "README.md"])
        self.assertNotIn(".ssh/id.md", paths)
        self.assertNotIn("node_modules/pkg/readme.md", paths)

    def test_recent_respects_limit(self):
        self.assertEqual(len(self.guard.recent(1)), 1)

    def test_recent_includes_opencode_plan(self):
        paths = [f["path"] for f in self.guard.recent(20)]
        self.assertIn(".opencode/plan/today.md", paths)

    def test_search_matches_content_with_snippet(self):
        results = self.guard.search("needle")
        hit = next(r for r in results if r["path"] == "notes/plan.md")
        self.assertEqual(hit["line"], 2)
        self.assertIn("needle", hit["snippet"])

    def test_search_matches_filename(self):
        results = self.guard.search("PLAN")
        self.assertIn("notes/plan.md", [r["path"] for r in results])

    def test_search_is_case_insensitive(self):
        self.assertEqual(self.guard.search("NEEDLE"), self.guard.search("needle"))

    def test_search_respects_limit(self):
        self.assertLessEqual(len(self.guard.search("needle", limit=1)), 1)

    def test_search_ignores_hidden_tree(self):
        results = self.guard.search("ssh")
        self.assertNotIn(".ssh/id.md", [r["path"] for r in results])


class AllowedPrefixPolicyTests(GuardTest):
    """Blocked names must stay blocked even inside an allowed hidden prefix."""

    def setUp(self):
        super().setUp()
        worktree = self.root / ".local" / "share" / "opencode" / "worktree" / "w1"
        (worktree / ".ssh").mkdir(parents=True)
        (worktree / ".ssh" / "id.md").write_text("# private notes\n")
        (worktree / "docs").mkdir()
        (worktree / "docs" / "ok.md").write_text("# ok\n")

    def test_blocked_name_inside_allowed_prefix_is_denied(self):
        with self.assertRaises(AccessDenied):
            self.guard.resolve(".local/share/opencode/worktree/w1/.ssh/id.md")

    def test_allowed_prefix_still_serves_normal_files(self):
        self.assertTrue(
            self.guard.resolve(".local/share/opencode/worktree/w1/docs/ok.md")
        )

    def test_walk_skips_blocked_dir_inside_allowed_prefix(self):
        paths = [item["path"] for item in self.guard.recent(100)]
        self.assertNotIn(".local/share/opencode/worktree/w1/.ssh/id.md", paths)
        self.assertIn(".local/share/opencode/worktree/w1/docs/ok.md", paths)


class RobustnessTests(GuardTest):
    def test_over_long_component_is_not_a_server_error(self):
        with self.assertRaises((NotFound, AccessDenied)):
            self.guard.list_dir("a" * 300)

    def test_directory_symlink_outside_root_is_denied(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        Path(outside.name, "leak.md").write_text("# leak\n")
        (self.root / "escape").symlink_to(outside.name)
        with self.assertRaises(AccessDenied):
            self.guard.resolve("escape/leak.md")

    def test_prefix_containing_a_blocked_name_does_not_unblock_it_elsewhere(self):
        (self.root / "elsewhere" / "node_modules").mkdir(parents=True)
        (self.root / "elsewhere" / "node_modules" / "x.md").write_text("# x\n")
        guard = PathGuard(self.root, allowed_hidden=("node_modules/pkg",))
        with self.assertRaises(AccessDenied):
            guard.resolve("elsewhere/node_modules/x.md")

    def test_blocked_name_inside_the_configured_prefix_is_allowed_at_its_position(self):
        guard = PathGuard(self.root, allowed_hidden=("node_modules/pkg",))
        self.assertTrue(guard.resolve("node_modules/pkg/readme.md"))
