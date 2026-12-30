# AGENTS.md — MD Viewer (`mdviewer-lite`)

Guidance for AI agents and humans changing this repository: the constraints that are load-bearing, how to verify yourself, and what is deliberate. Every claim is checkable in the named file. Licence: GPL-3.0-or-later (`LICENSE`).

## What this is

A read-only web reader for the markdown files under one directory (default: the invoking user's home). `ThreadingHTTPServer` serves a small JSON API plus a static frontend; no write endpoint, no upload endpoint, no build step, no dependency outside the Python standard library. Files dropped into the browser render client-side and never leave the machine. Markdown edited on disk appears on reload; the open file is re-fetched when its mtime changes.

The server enforces one policy — markdown only, inside the root, hidden and blocked directories denied — and the UI can only render what that policy allows.

## Code map

- `app.py` — entry point; imports `mdviewer.server:main` and nothing else.
- `mdviewer/config.py` — constants (`MARKDOWN_SUFFIXES`, `MAX_FILE_BYTES`, `BLOCKED_NAMES`, `DEFAULT_HIDDEN_PREFIXES`, `DEFAULT_ROOTS`), env lookup (`MDVIEWER_ROOT`, `MDVIEWER_CONFIG`), and the config read that runs once at import: `PINNED_ROOTS` / `ALLOWED_HIDDEN_PREFIXES` are results, not functions, so config changes need a restart.
- `mdviewer/paths.py` — `PathGuard`, the whole policy: `_check_policy` → `_jail` → `resolve` / `read` / `mtime` / `list_dir` / `recent` / `search`; raises `AccessDenied`, `NotFound`, `TooLarge`.
- `mdviewer/server.py` — routing, status mapping (`AccessDenied`→403, `NotFound`→404, `TooLarge`→413, `ValueError`→400, else 500), JSON envelopes, the static-file jail, `CSP` and `SECURITY_HEADERS`.
- `static/app.js` — the whole UI: tree, search, recent, hash routing `#/f/<rel>`, mtime polling, theme, download, local-file mode.
- `planlink.py` — CLI printing a `#/f/<rel>` deep link; imports only `MARKDOWN_SUFFIXES`.
- `tests/` — stdlib `unittest`; `tests/support.py:build_fixture_tree` is the shared fixture.
- `deploy/md-viewer.service` — hardened systemd unit template.

## Invariants — do not weaken

- **Every user-supplied path goes through `PathGuard`.** Handlers call guard methods only; no `open()`, `read_text()`, `stat()` or `walk()` on a request path elsewhere. One sanctioned exception: `_static()` has its own jail under `server.static_dir`. Even the `/api/roots` existence probe goes through `guard.is_dir()`.
  Tests: `test_resolve_rejects_parent_traversal`, `test_resolve_rejects_absolute_path`, `test_file_endpoint_traversal_is_403`.
- **Blocked names stay blocked inside allowed hidden prefixes.** `_parts_below_prefix()` exempts only the components of a prefix, at their own position: `.local` is walkable in `.local/share/opencode/worktree`, while `.ssh`, `.git` and `node_modules` below it stay denied — and the same name elsewhere in the tree is still blocked. Do not turn this into a set of exempted names.
  Tests: `test_blocked_name_inside_allowed_prefix_is_denied`, `test_walk_skips_blocked_dir_inside_allowed_prefix`, `test_prefix_containing_a_blocked_name_does_not_unblock_it_elsewhere`, `test_blocked_name_inside_the_configured_prefix_is_allowed_at_its_position`, `test_symlink_to_blocked_directory_is_denied`.
- **Resolve symlinks, then re-validate the resolved path.** `_jail` resolves, checks `is_relative_to(root)`, then re-runs `_check_rel_policy` on the resolved relative path; `list_dir` and `_iter_markdown` repeat that per entry. Do not collapse it into one pre-resolution check.
  Tests: `test_resolve_rejects_symlink_escape`, `test_directory_symlink_outside_root_is_denied`, `test_symlink_to_hidden_file_is_denied`, `test_symlinked_directory_into_hidden_is_denied`, `test_list_dir_skips_symlinks_into_hidden`, `test_recent_and_search_skip_symlinks_into_hidden`.
- **Markdown only, 2 MiB cap.** `resolve()`/`mtime()` reject other suffixes (case-insensitive); `resolve()` raises `TooLarge` above `MAX_FILE_BYTES`; `mtime()` skips the cap on purpose so `HEAD` still answers for a huge file.
  Tests: `test_resolve_rejects_non_markdown`, `test_file_endpoint_non_markdown_is_403`, `test_list_dir_filters_markdown_and_hidden`, `test_resolve_oversized_file_raises_too_large`, `test_oversized_file_is_413`, `test_head_on_oversized_file_returns_mtime_without_body`.
- **Hidden paths are denied.** Any dot component must sit under an `ALLOWED_HIDDEN_PREFIXES` entry; listings skip dot names outright; `/static/` refuses any dot-*named* component (a lone `.` is normalised away before the check).
  Tests: `test_resolve_rejects_hidden_directory`, `test_file_endpoint_hidden_dir_is_403`, `test_resolve_rejects_other_local_markdown`, `test_list_dir_rejects_local_ancestor`, `test_static_dotfiles_are_denied`, `test_static_traversal_is_403`.
- **Sanitize before injecting.** `renderMarkdown` is the only HTML production site: `DOMPurify.sanitize(marked.parse(text))` then `content.innerHTML`. Never add a second injection point, never feed markdown to `innerHTML` directly, keep the renderer local (no CDN).
  Tests: `test_renderer_sanitizes_before_injection` (a string-order check — a floor, not proof), `test_no_cdn_urls_in_frontend`, `test_local_file_flow_is_client_side`.
- **Headers.** `_send` emits `SECURITY_HEADERS` always and `CSP` (including `frame-ancestors 'none'`) for `text/html` only.
  Tests: `test_security_headers_on_html`.
- **No write path.** Nothing mutates the filesystem, and local files are never uploaded (`file.text()`, no `FormData`).

## Run and test

- `python3 app.py` — serves `http://127.0.0.1:8085`, root defaulting to `~`.
- Env: `MDVIEWER_ROOT`, `MDVIEWER_HOST`, `MDVIEWER_PORT`, `MDVIEWER_CONFIG`, `MDVIEWER_LOG=1`; `PLANLINK_ROOT`, `PLANLINK_BASE_URL` for the CLI.
- `python3 -m unittest discover -s tests -t .` — 97 tests, under a second; run from the repo root so `mdviewer` and `planlink` import.
- `tests/__init__.py` points `MDVIEWER_CONFIG` at `/dev/null`, so the suite always tests the defaults, never the developer's own roots.
- POSIX only: the suite creates real symlinks (one to `/etc/passwd`) and assumes a case-sensitive filesystem.

## Conventions

- Standard library only. No new runtime dependency, no requirements file, no build step, no framework; `http.server` is the server.
- Failing test first, added to the existing `unittest` classes rather than a new framework.
- Python 3.9+ (`Path.is_relative_to` is 3.9); no 3.10-only syntax; every module that has annotations starts with `from __future__ import annotations` (`app.py` has none).
- Frontend stays plain DOM: no bundler, no transpiler, no new globals.

## Config vs code

- Anything personal or deployment-specific — roots, extra hidden prefixes, host, port, base URL — lives in `~/.config/md-viewer/config.json` or the `MDVIEWER_*` / `PLANLINK_*` variables, never in the tree. Roots are relative; `sanitize_roots` drops absolute paths and `..`.
- The public tree must contain no personal paths, hostnames, project names or IPs. Keep `config.py` defaults generic, `tests/support.py` fixture names generic, and treat `deploy/md-viewer.service` as a template (it ships `User=agent`; the README tells readers to change it). Before publishing, grep every commit for your own home path, domain and LAN subnet — not just the working tree.

## Licence hygiene

- Project code is GPL-3.0-or-later; keep `LICENSE` intact, no per-file header.
- Vendored files under `static/vendor/` keep their own licences (MIT, Apache-2.0/MPL-2.0, BSD-3-Clause) and must stay GPLv3-compatible. When re-vendoring, update the version and copyright row in `static/vendor/NOTICES.md` and refresh `static/vendor/licenses/`.

## Looks like a bug, is deliberate

- `HEAD` returns headers and `Content-Length` but no body; `HEAD /api/file` answers 200 even for an oversized file.
- Pinned roots whose directory is missing are hidden from `/api/roots`, not reported as errors.
- Hidden trees are not browsable: `list_dir(".")` never shows `.opencode` even though `.opencode/plan` is allowed — reach it through a pinned root.
- `planlink.py` does not use `PathGuard`: it is a local CLI printing a URL, and does its own root-boundary, suffix and existence checks (it does not apply the blocked/hidden/size policy).
- Unsupported methods return 501 from `BaseHTTPRequestHandler`; there is no `do_POST`, so the server is read-only by construction.
- A file that exists but cannot be read returns `404`, not `500` — `read()` maps `OSError` to `NotFound`.
- `read_text(errors="replace")` is intentional: a mislabelled binary `.md` must not 500. Download also stays disabled for an empty file, because readiness is `Boolean(state.currentText)`.

## After every change: commit AND push

This repository is **published** at `https://github.com/konqiDAM/mdviewer-lite` (public, GPL-3.0).
`origin` is set to the HTTPS URL, `main` tracks it, and the published history is one squashed
commit. A local change that is not pushed does not exist for anyone else — treat "edit, test,
commit, push" as one action, not two.

```bash
python3 -m unittest discover -s tests -t .   # must be green
git add -A
git commit -m "<what changed and why>"
git push                                     # origin main
```

Rules that matter:

- **Never push `local-history`.** That branch holds the pre-publication commits, which still
  contain personal paths, the lab hostname and project names. It exists only as a local
  reference; `git push origin main` only ever sends `main`.
- **Never rewrite published history** (`rebase -i`, `commit --amend`, `push --force`). The
  squash happened once, before the first push; from now on the public history is append-only.
  Amending a commit that was already pushed requires a force-push and breaks every clone.
- **Re-check the tree before pushing** if you touched docs, config defaults or tests:
  `git grep -nIE "/home/[a-z]|\.fyi|192\.168\." -- . ':!static/vendor'` must be empty (the
  only acceptable hit is a deliberate placeholder in an example).
- **Auth:** HTTPS with the `gh` credential helper works. SSH is not authorised for this account
  (`Permission denied (publickey)`), so do not switch the remote to `git@github.com:` unless the
  key has been added to GitHub first.
- **After changing Python code**, restart the local service (`sudo systemctl restart md-viewer`)
  — the unit runs from this working tree. Static-only edits need no restart, just a browser reload.

## Reviews

Before a release, and after any change to `mdviewer/paths.py` or `mdviewer/server.py`, get an
independent review rather than self-certifying. Pick two of these models, in parallel, both
**read-only** (no edits, no `git add/commit/push/checkout`, no service restarts) and both
required to return an APPROVE/BLOCK verdict with `file:line` evidence:

| Model | Angle |
|---|---|
| `opencode-go/deepseek-v4.1-flash#max` | best for review — full review and adversarial probes of the guard and HTTP surface, assumes the code is wrong; takes more time and will pick small things that may be out of scope |
| `opencode-go/muse-ember-1.1#max` | good for fast review |
| `opencode-go/hy4-flash#high` | also good for fast review |

Two lessons already paid for, keep applying them:
- **Review the history, not just `HEAD`.** `git grep` every revision; personal paths and a
  hostname survived in older commits after the working tree was clean.
- **A fix can introduce its own bug.** The positional blocked-name exemption now in
  `_parts_below_prefix()` replaced a first fix that unblocked a name tree-wide; only the second
  review caught it. Re-review security changes even when the tests are green.

## Known weak spots

- `tests/test_static.py`'s sanitizer test compares string positions, so it would still pass if `DOMPurify.sanitize` were called and then ignored. Only a browser test would prove the render path.
- `recent()` and `search()` walk the whole tree per request; there is no index and no cache. Fine for thousands of files, not for a huge home directory.
- `/static/` re-checks the *resolved* path for dot components, so a symlink cannot smuggle `.env` into the served tree; that is deliberate, keep it.
- `HEAD /static/<file>` reads the whole file before discarding the body (`_send` needs the length); it matters only for the 5.3 MB `mermaid.min.js`.
- `static/vendor/mermaid.min.js` has no version banner, so its exact release cannot be stated (see `NOTICES.md`).
- `tests/test_paths.py` uses real symlinks and a case-sensitive filesystem: POSIX only, no Windows CI.
