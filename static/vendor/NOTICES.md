# Third-party notices — `static/vendor/`

The viewer itself is licensed **GPL-3.0-or-later** (see `../../LICENSE`). The frontend
libraries below are redistributed unmodified; each keeps its own license, and all of them are
compatible with GPLv3. Full license texts are in `licenses/`.

| File | Project | Version | License | Copyright |
|---|---|---|---|---|
| `marked.umd.js` | [marked](https://github.com/markedjs/marked) | 18.1.3 | MIT | © 2018-2026 MarkedJS, © 2011-2018 Christopher Jeffrey |
| `purify.min.js` | [DOMPurify](https://github.com/cure53/DOMPurify) | 3.4.17 | Apache-2.0 **or** MPL-2.0 (used here under Apache-2.0) | © Cure53 and contributors |
| `highlight.min.js` | [highlight.js](https://github.com/highlightjs/highlight.js) | 11.12.0 | BSD-3-Clause | © 2006 Ivan Sagalaev and contributors |
| `highlight-dark.css` | highlight.js "GitHub Dark" theme | — | BSD-3-Clause | © 2006 Ivan Sagalaev and contributors |
| `mermaid.min.js` | [mermaid](https://github.com/mermaid-js/mermaid) | unversioned snapshot (bundled 2026-11-08) | MIT | © 2014-2022 Knut Sveidqvist |
| `md-dark.css`, `md-light.css` | derived from [github-markdown-css](https://github.com/sindresorhus/github-markdown-css) | — | MIT | © Sindre Sorhus |

## `mermaid.min.js` and its embedded dependencies

`mermaid.min.js` is a single esbuild bundle, not a set of separable files. Besides mermaid
itself (MIT, text in `licenses/mermaid.txt`) it embeds:

| Embedded work | License | Copyright |
|---|---|---|
| d3 | ISC (`licenses/ISC.txt`) | © Mike Bostock |
| dagre | MIT | © Chris Pettitt and contributors |
| cytoscape | MIT | © The Cytoscape Consortium |
| roughjs | MIT | © Preet Shihn |
| KaTeX | MIT | © Khan Academy |
| DOMPurify | Apache-2.0 / MPL-2.0 | © Cure53 |

The bundle does **not** carry those notices itself, and because it has no version banner the
exact upstream release (and therefore the exact dependency set) cannot be stated. The license
texts for each family are included and every embedded project is MIT/ISC/Apache-2.0, i.e.
GPLv3-compatible. To close this properly: re-vendor a **pinned** mermaid release and record
its version and dependency list here.

## Known gaps

- `mermaid.min.js` is unversioned (above).
- `md-dark.css` / `md-light.css` are colour-swapped derivatives of github-markdown-css with no
  header comment; the attribution above is the record.

## Re-vendoring

When updating any file here, also update the version and copyright in this table and, if the
license changed, the text under `licenses/`. `tests/test_static.py` asserts the vendored files
exist and are non-trivial; nothing verifies their contents.
