"use strict";

const $ = (id) => document.getElementById(id);

const THEME_KEY = "mdv-theme";
const LAST_KEY = "mdv-last";

const state = {
  roots: [],
  currentPath: null,
  currentMtime: null,
  currentText: null,
  currentName: null,
  localMode: false,
  pollTimer: null,
};

marked.use({ gfm: true, breaks: false });

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("md-theme").href =
    theme === "light" ? "/static/vendor/md-light.css" : "/static/vendor/md-dark.css";
  $("theme-toggle").textContent = theme === "light" ? "☾" : "☀";
  localStorage.setItem(THEME_KEY, theme);
  mermaid.initialize({
    startOnLoad: false,
    securityLevel: "strict",
    theme: theme === "light" ? "default" : "dark",
  });
}

function setStatus(text, isError = false) {
  const status = $("status");
  status.textContent = text;
  status.classList.toggle("error", isError);
}

function showError(error) {
  console.error(error);
  setStatus(String(error && error.message ? error.message : error), true);
}

function updateDownloadButton() {
  const button = $("download");
  const ready = Boolean(state.currentText);
  button.disabled = !ready;
  button.title = ready
    ? `Download ${state.currentName}`
    : "Download this markdown file";
}

function downloadCurrent() {
  if (!state.currentText) {
    return;
  }
  const blob = new Blob([state.currentText], {
    type: "text/markdown;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = state.currentName || "document.md";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function bindDownload() {
  $("download").addEventListener("click", downloadCurrent);
}

function relativeTime(epochSeconds) {
  const seconds = Math.max(0, Math.floor(Date.now() / 1000 - epochSeconds));
  if (seconds < 60) return "now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h`;
  if (seconds < 86400 * 30) return `${Math.floor(seconds / 86400)}d`;
  return new Date(epochSeconds * 1000).toLocaleDateString();
}

async function api(path, params = {}) {
  const url = new URL(path, location.origin);
  for (const [key, value] of Object.entries(params)) {
    url.searchParams.set(key, value);
  }
  const response = await fetch(url);
  let data = {};
  try {
    data = await response.json();
  } catch (error) {
    data = {};
  }
  if (!response.ok || data.ok === false) {
    throw new Error(data.error || `${response.status} ${response.statusText}`);
  }
  return data;
}

function makeButton(className, text) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = className;
  button.textContent = text;
  return button;
}

async function loadRoots() {
  const data = await api("/api/roots");
  state.roots = data.roots;
  renderRoots();
}

function renderRoots() {
  const tree = $("tree");
  tree.replaceChildren();
  for (const root of state.roots) {
    const section = document.createElement("section");
    section.className = "root";
    const button = makeButton("root-button", root.label);
    const list = document.createElement("ul");
    list.className = "tree-list";
    list.hidden = true;
    button.addEventListener("click", async () => {
      list.hidden = !list.hidden;
      button.classList.toggle("open", !list.hidden);
      if (!list.hidden && !list.dataset.loaded) {
        try {
          await renderDir(root.path, list);
          list.dataset.loaded = "1";
        } catch (error) {
          showError(error);
        }
      }
    });
    section.append(button, list);
    tree.append(section);
  }
}

async function renderDir(path, list) {
  const data = await api("/api/tree", { path });
  list.replaceChildren();
  for (const dir of data.dirs) {
    const item = document.createElement("li");
    const button = makeButton("dir-button", dir.name);
    const sublist = document.createElement("ul");
    sublist.className = "tree-list";
    sublist.hidden = true;
    button.addEventListener("click", async () => {
      sublist.hidden = !sublist.hidden;
      button.classList.toggle("open", !sublist.hidden);
      if (!sublist.hidden && !sublist.dataset.loaded) {
        try {
          await renderDir(dir.path, sublist);
          sublist.dataset.loaded = "1";
        } catch (error) {
          showError(error);
        }
      }
    });
    item.append(button, sublist);
    list.append(item);
  }
  for (const file of data.files) {
    const item = document.createElement("li");
    const button = makeButton("file-button", file.name);
    button.title = file.path;
    button.addEventListener("click", () => openFile(file.path));
    item.append(button);
    list.append(item);
  }
  if (!data.dirs.length && !data.files.length) {
    const item = document.createElement("li");
    item.className = "tree-empty";
    item.textContent = "no markdown here";
    list.append(item);
  }
}

async function loadRecent() {
  const data = await api("/api/recent", { limit: 30 });
  const list = $("recent");
  list.replaceChildren();
  for (const file of data.files) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "recent-button";
    button.title = file.path;

    const name = document.createElement("span");
    name.className = "recent-name";
    name.textContent = file.name;

    const time = document.createElement("span");
    time.className = "recent-time";
    time.textContent = relativeTime(file.mtime);

    button.append(name, time);
    button.addEventListener("click", () => openFile(file.path));
    item.append(button);
    list.append(item);
  }
}

let searchTimer = null;

function bindSearch() {
  const input = $("search");
  input.addEventListener("input", () => {
    clearTimeout(searchTimer);
    const query = input.value.trim();
    if (!query) {
      renderRoots();
      $("recent-wrap").hidden = false;
      return;
    }
    searchTimer = setTimeout(() => runSearch(query), 250);
  });
}

async function runSearch(query) {
  try {
    const data = await api("/api/search", { q: query, limit: 50 });
    const tree = $("tree");
    tree.replaceChildren();
    $("recent-wrap").hidden = true;

    const header = document.createElement("div");
    header.className = "search-header";
    header.textContent = `${data.results.length} result(s) for “${query}”`;
    tree.append(header);

    for (const hit of data.results) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "search-hit";
      button.title = hit.path;

      const name = document.createElement("span");
      name.textContent = hit.name;
      const path = document.createElement("span");
      path.className = "search-path";
      path.textContent = hit.path;
      button.append(name, path);

      if (hit.snippet) {
        const snippet = document.createElement("span");
        snippet.className = "search-snippet";
        snippet.textContent = hit.snippet;
        button.append(snippet);
      }

      button.addEventListener("click", () => openFile(hit.path));
      tree.append(button);
    }
  } catch (error) {
    showError(error);
  }
}

function updateEmptyState() {
  const content = $("content");
  $("dropzone").classList.toggle("visible", !content.textContent.trim());
}

function rewriteLinks(container, currentRel, local) {
  container.querySelectorAll("a[href]").forEach((anchor) => {
    const href = anchor.getAttribute("href");
    if (!href || /^(?:[a-z][a-z0-9+.-]*:|\/\/|#)/i.test(href)) {
      return;
    }
    if (!/\.(md|markdown)(?:[?#].*)?$/i.test(href)) {
      return;
    }
    if (local || !currentRel) {
      anchor.removeAttribute("href");
      anchor.addEventListener("click", (event) => {
        event.preventDefault();
        setStatus("links disabled for local files");
      });
      return;
    }
    try {
      const directory = currentRel.split("/").slice(0, -1).join("/");
      const base = `http://x/${directory ? directory + "/" : ""}`;
      const url = new URL(href, base);
      const path = decodeURIComponent(url.pathname.replace(/^\/+/, ""));
      anchor.href = `#/f/${encodeURIComponent(path)}`;
    } catch (error) {
      console.warn("could not rewrite link", href, error);
    }
  });
}

function buildToc(container) {
  const toc = $("toc");
  toc.replaceChildren();
  const headings = [...container.querySelectorAll("h1, h2, h3")];
  if (!headings.length) {
    return;
  }
  const title = document.createElement("div");
  title.className = "toc-title";
  title.textContent = "On this page";
  toc.append(title);

  headings.forEach((heading, index) => {
    if (!heading.id) {
      heading.id = `heading-${index}`;
    }
    const button = makeButton(`toc-item toc-${heading.tagName.toLowerCase()}`, heading.textContent);
    button.addEventListener("click", () => {
      heading.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    toc.append(button);
  });
}

async function renderMermaid(container) {
  const blocks = [...container.querySelectorAll("pre code.language-mermaid")];
  if (!blocks.length) {
    return;
  }
  for (const block of blocks) {
    const diagram = document.createElement("div");
    diagram.className = "mermaid";
    diagram.textContent = block.textContent;
    block.closest("pre").replaceWith(diagram);
  }
  try {
    await mermaid.run({ nodes: [...container.querySelectorAll(".mermaid")] });
  } catch (error) {
    console.warn("mermaid failed", error);
  }
}

async function renderMarkdown(text, { rel = null, local = false } = {}) {
  const html = DOMPurify.sanitize(marked.parse(text), {
    USE_PROFILES: { html: true },
  });
  const content = $("content");
  content.innerHTML = html;

  content.querySelectorAll("pre code").forEach((block) => {
    try {
      hljs.highlightElement(block);
    } catch (error) {
      console.warn("highlight failed", error);
    }
  });

  await renderMermaid(content);
  rewriteLinks(content, rel, local);
  buildToc(content);
  updateEmptyState();
}

async function openFile(rel, { keepScroll = false, updateHash = true } = {}) {
  const scrollY = keepScroll ? window.scrollY : null;
  try {
    const response = await fetch(`/api/file?path=${encodeURIComponent(rel)}`);
    if (!response.ok) {
      let message = `${response.status} ${response.statusText}`;
      try {
        message = (await response.json()).error || message;
      } catch (error) {
        /* keep the status text */
      }
      throw new Error(message);
    }
    const text = await response.text();
    state.currentPath = rel;
    state.currentMtime = response.headers.get("X-MD-Mtime");
    state.currentText = text;
    state.currentName = rel.split("/").pop() || "document.md";
    state.localMode = false;
    localStorage.setItem(LAST_KEY, rel);
    await renderMarkdown(text, { rel });
    updateDownloadButton();
    if (updateHash) {
      history.replaceState(null, "", `#/f/${encodeURIComponent(rel)}`);
    }
    setStatus(rel);
    startPolling();
    if (scrollY !== null) {
      window.scrollTo(0, scrollY);
    }
  } catch (error) {
    showError(error);
  }
}

function stopPolling() {
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

function startPolling() {
  stopPolling();
  if (state.localMode || !state.currentPath) {
    return;
  }
  state.pollTimer = setInterval(refreshIfChanged, 2000);
}

async function refreshIfChanged() {
  if (document.hidden || !$("live").checked || state.localMode || !state.currentPath) {
    return;
  }
  try {
    const response = await fetch(
      `/api/file?path=${encodeURIComponent(state.currentPath)}`,
      { method: "HEAD" }
    );
    if (!response.ok) {
      return;
    }
    const mtime = response.headers.get("X-MD-Mtime");
    if (mtime && mtime !== state.currentMtime) {
      state.currentMtime = mtime;
      await openFile(state.currentPath, { keepScroll: true, updateHash: false });
    }
  } catch (error) {
    /* transient network error: try again next tick */
  }
}

function isMarkdownFile(file) {
  return (
    /\.(md|markdown)$/i.test(file.name) ||
    file.type === "text/markdown" ||
    file.type.startsWith("text/")
  );
}

async function openLocalFile(file) {
  if (!file) {
    return;
  }
  if (!isMarkdownFile(file)) {
    setStatus("not a markdown file", true);
    return;
  }
  try {
    const text = await file.text();
    state.localMode = true;
    state.currentPath = null;
    state.currentMtime = null;
    state.currentText = text;
    state.currentName = file.name;
    stopPolling();
    await renderMarkdown(text, { local: true });
    updateDownloadButton();
    history.replaceState(null, "", "#/local");
    setStatus(`local file: ${file.name} — not uploaded`);
  } catch (error) {
    showError(error);
  }
}

function bindDrop() {
  window.addEventListener("dragover", (event) => {
    event.preventDefault();
    document.body.classList.add("dragging");
  });
  window.addEventListener("dragleave", (event) => {
    if (!event.relatedTarget) {
      document.body.classList.remove("dragging");
    }
  });
  window.addEventListener("drop", (event) => {
    event.preventDefault();
    document.body.classList.remove("dragging");
    const file = event.dataTransfer && event.dataTransfer.files[0];
    if (file) {
      openLocalFile(file);
    }
  });
  $("file-input").addEventListener("change", (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (file) {
      openLocalFile(file);
    }
  });
}

function bindLive() {
  $("live").addEventListener("change", () => {
    if ($("live").checked) {
      startPolling();
    } else {
      stopPolling();
    }
  });
}

async function routeFromHash() {
  const match = location.hash.match(/^#\/f\/(.+)$/);
  if (match) {
    await openFile(decodeURIComponent(match[1]));
    return true;
  }
  if (location.hash === "#/local") {
    setStatus("Drop a markdown file — it never leaves your device.");
    return true;
  }
  return false;
}

async function boot() {
  applyTheme(localStorage.getItem(THEME_KEY) || "dark");

  $("theme-toggle").addEventListener("click", () => {
    const next =
      document.documentElement.dataset.theme === "light" ? "dark" : "light";
    applyTheme(next);
  });

  bindSearch();
  bindDrop();
  bindLive();
  bindDownload();

  try {
    await loadRoots();
    await loadRecent();
  } catch (error) {
    showError(error);
  }

  window.addEventListener("hashchange", () => {
    routeFromHash();
  });

  if (await routeFromHash()) {
    return;
  }

  const last = localStorage.getItem(LAST_KEY);
  if (last) {
    await openFile(last);
  } else {
    setStatus("Pick a file from the sidebar, or drop one from your computer.");
  }
}

document.addEventListener("DOMContentLoaded", boot);
