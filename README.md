# MD Viewer

A tiny self-hosted reader for the markdown files in one folder tree. Point it at a directory, open `http://127.0.0.1:8085`, and you get a sidebar of folders and files, a search box, a table of contents, syntax highlighting and rendered Mermaid diagrams. It is for the case where notes and plans live as plain `.md` files and you want to read them with formatting, from a browser, without a wiki, a database or a publish step: edit the file in your editor and the open page re-renders when its mtime changes. Deep links (`#/f/<relative-path>`) are stable, so a link to one document keeps working.

- Browse the tree; search filenames and contents (substring, case-insensitive).
- Recent list, table of contents, dark/light theme, download a copy of the open file.
- Drag a `.md` file onto the page to render it locally — it is never uploaded.
- No build step, no npm, no CDN, no database, zero Python dependencies.

**Weight, honestly.** The Python side is small: about 600 lines across four modules, standard library only. The working tree is not: roughly **5.9 MB**, nearly all of it `static/vendor/`, where `mermaid.min.js` alone is 5.3 MB. The frontend libraries are vendored so the page works offline. Do not expect a light clone.

## Security model

- **No authentication, no TLS, no rate limiting, no sessions.** Anyone who can reach the port can read every markdown file under the served root, and use `/api/search` to grep it.
- The blocked-name and hidden-path rules (`.ssh`, `.git`, `node_modules`, hidden directories, symlink re-validation) stop accidental clicks into system folders. They are **not** access control: a reachable port means the whole tree is readable.
- The default bind is `127.0.0.1`, the only safe default. For remote access put something that authenticates in front — an SSH tunnel, a VPN, or a reverse proxy with auth. Do **not** port-forward it to the internet. DOMPurify sanitizing and a strict CSP only limit what a malicious document does in your browser; they are not access control either.
- The server implements `GET` and `HEAD` only; there is no write, upload or delete endpoint.

## Limitations

- One root per process; run a second instance on another port for a second tree.
- POSIX-oriented (path handling, symlink and permission semantics, systemd unit). Not tested on Windows.
- Server-served files are capped at 2 MiB **on disk**; larger files return `413` (`HEAD` still reports their mtime). A file full of invalid UTF-8 grows up to 3× in the response, because each bad byte decodes to a replacement character.
- No subpath reverse proxying: the frontend uses absolute `/static/` asset paths, so host it at `/`.
- Search and the recent list walk the whole tree per request — fine for thousands of files, not for a home directory with hundreds of thousands.

## Quick start

Python 3.9+ is required (`Path.is_relative_to`); nothing else.

```bash
git clone https://github.com/konqiDAM/mdviewer-lite.git ~/md-viewer
cd ~/md-viewer
python3 app.py
# -> md-viewer listening on http://127.0.0.1:8085 (root: your home directory)
```

The default root is `$HOME`, so every markdown file in your home directory becomes readable on that port. Narrow it instead:

```bash
MDVIEWER_ROOT="$HOME/notes" MDVIEWER_PORT=8090 python3 app.py
```

| Variable | Default | Meaning |
|---|---|---|
| `MDVIEWER_ROOT` | `$HOME` | directory served |
| `MDVIEWER_HOST` | `127.0.0.1` | bind address |
| `MDVIEWER_PORT` | `8085` | port |
| `MDVIEWER_LOG` | unset | `1` logs requests to stderr |
| `MDVIEWER_CONFIG` | `~/.config/md-viewer/config.json` | config file path |

## Configuration

Optional JSON, read once at startup (restart after editing it); a missing or malformed file means "no overrides".

```json
{
  "roots": [
    { "id": "notes", "label": "Notes", "path": "notes" },
    { "id": "docs", "label": "Project docs", "path": "projects/alpha" },
    { "id": "home", "label": "Everything", "path": "." }
  ],
  "allowed_hidden_prefixes": ["notes/.drafts"]
}
```

- `roots` are sidebar entries; `path` is **relative to the served root**. Absolute paths and `..` are rejected, and a malformed entry is dropped rather than failing startup.
- Setting `roots` replaces the built-in defaults entirely — including with an empty list, which gives an empty sidebar. Entries whose directory does not exist are hidden; `"."` is always shown.
- `allowed_hidden_prefixes` is *additive* to the built-in allowed hidden prefixes. A root inside a hidden directory (`notes/.drafts`) needs its prefix listed here first, or tree requests for it are refused with `403`.

## Install as a service

The unit runs as one account, reads `$HOME` through `%h`, and is read-only toward your files. **Change `User=` and `Group=` to your own account** — the shipped file names a specific user, which is almost certainly not yours.

```bash
sudo install -m 644 ~/md-viewer/deploy/md-viewer.service /etc/systemd/system/md-viewer.service
sudo sed -i -e "s/^User=.*/User=$USER/" -e "s/^Group=.*/Group=$(id -gn)/" /etc/systemd/system/md-viewer.service
sudo systemctl daemon-reload
sudo systemctl enable --now md-viewer.service
curl -fsS http://127.0.0.1:8085/api/health   # {"ok": true}
```

The unit assumes the repo is at `%h/md-viewer` (`WorkingDirectory`, `ExecStart`); adjust both if you cloned elsewhere. Hardening: `NoNewPrivileges`, `PrivateTmp`, `ProtectSystem=strict`, `ProtectHome=read-only`, `MemoryMax=256M`. To undo: `sudo systemctl disable --now md-viewer.service`, remove the unit file, then `daemon-reload`.

## Deep links with `planlink`

`planlink.py` turns a file path into a viewer URL after checking that the file is markdown, inside the root, and exists.

```bash
python3 planlink.py ~/notes/today.md
# http://127.0.0.1:8085/#/f/notes%2Ftoday.md

python3 planlink.py ~/notes/today.md --markdown
# [today.md](http://127.0.0.1:8085/#/f/notes%2Ftoday.md)
```

`--root` / `$PLANLINK_ROOT` (default `$HOME`) set the served root; `--base-url` / `$PLANLINK_BASE_URL` (default `http://127.0.0.1:8085/#/f/`) set the link prefix — change it for a tunnel, a proxy hostname or another port. Invalid input exits `2`.

## HTTP API

Read-only JSON, `GET` and `HEAD` only. Errors are JSON `{"ok": false, "error": "..."}` with `403` (outside policy), `404` (missing), `413` (over 2 MiB), `400` (unparsable parameter) or `500`.

| Endpoint | Parameters | Response |
|---|---|---|
| `/api/health` | — | `{"ok": true}` |
| `/api/roots` | — | `{"roots": [{id, label, path}]}`, existing directories only |
| `/api/tree` | `path` (default `.`) | `{path, dirs: [{name, path}], files: [{name, path, mtime, size}]}` |
| `/api/recent` | `limit` (default 30) | `{"files": [...]}`, newest first |
| `/api/search` | `q`, `limit` (default 50) | `{"results": [{path, name, mtime, size, line, snippet}]}`; filename hits first, `line: 0` |
| `/api/file` | `path` | markdown body on `GET`; `HEAD` returns headers only (even above the cap). Both send `X-MD-Mtime` (ns) |

`limit` is clamped to `1..200` and `q` to 200 characters; all paths are relative to the served root. Outside the API, `/` serves `static/index.html` and `/static/*` serves assets.

## Tests

```bash
cd ~/md-viewer
python3 -m unittest discover -s tests -t .
# Ran 97 tests ... OK
```

Standard library `unittest`, nothing to install. Coverage: path policy (traversal, symlinks, blocked and hidden names), config sanitizing, every endpoint, `planlink`, vendored assets.

## Layout

```
app.py                  entry point (python3 app.py)
mdviewer/config.py      constants, defaults, per-user config
mdviewer/paths.py       PathGuard: jail, listing, recent, search
mdviewer/server.py      ThreadingHTTPServer, JSON API, static files
planlink.py             deep-link helper
static/                 index.html, app.js, style.css
static/vendor/          vendored marked, DOMPurify, highlight.js, mermaid, CSS
tests/                  unittest suite
deploy/                 systemd unit
```

## License

GPL-3.0-or-later; see [`LICENSE`](LICENSE). Libraries under `static/vendor/` are redistributed unmodified under their own licenses (MIT, Apache-2.0, BSD-3-Clause); versions, copyright holders, license texts and known gaps are in [`static/vendor/NOTICES.md`](static/vendor/NOTICES.md) and `static/vendor/licenses/`.
