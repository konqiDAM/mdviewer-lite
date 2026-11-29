"""Shared filesystem fixture for the md-viewer tests."""

from pathlib import Path


def build_fixture_tree(base: Path) -> None:
    (base / "notes" / "sub").mkdir(parents=True)
    (base / ".ssh").mkdir()
    (base / ".opencode" / "plan").mkdir(parents=True)
    (base / "node_modules" / "pkg").mkdir(parents=True)
    (base / ".local" / "share" / "opencode" / "worktree" / "abc" / "docs").mkdir(
        parents=True
    )
    (base / ".local" / "share" / "opencode" / "state").mkdir(parents=True)
    (
        base
        / "sample-project"
        / ".opencode"
        / "skills"
        / "pipeline-skill"
        / "references"
    ).mkdir(parents=True)
    (base / "sample-project" / ".opencode" / "plugins").mkdir(parents=True)

    (base / "README.md").write_text("# Root\n")
    (base / "notes" / "plan.md").write_text("# Plan\nneedle here\n")
    (base / "notes" / "sub" / "deep.md").write_text("# Deep\n")
    (base / "empty.md").write_text("")
    (base / "secret.txt").write_text("secret\n")
    (base / ".ssh" / "id.md").write_text("# private\n")
    (base / ".opencode" / "plan" / "today.md").write_text("# Today\n")
    (base / "node_modules" / "pkg" / "readme.md").write_text("# pkg\n")
    (
        base
        / ".local"
        / "share"
        / "opencode"
        / "worktree"
        / "abc"
        / "docs"
        / "sample-plan.md"
    ).write_text("# worktree plan\n")
    (base / ".local" / "share" / "opencode" / "state" / "secret.md").write_text(
        "# state secret\n"
    )
    (
        base
        / "sample-project"
        / ".opencode"
        / "skills"
        / "pipeline-skill"
        / "SKILL.md"
    ).write_text("# Pipeline skill\n")
    (
        base
        / "sample-project"
        / ".opencode"
        / "skills"
        / "pipeline-skill"
        / "references"
        / "agent-prompts.md"
    ).write_text("# Agent prompts\n")
    (base / "sample-project" / ".opencode" / "plugins" / "private.md").write_text(
        "# private plugin doc\n"
    )

    (base / "link.md").symlink_to("/etc/passwd")
