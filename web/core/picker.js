/* Searchable picker overlay: portaled to document.body (escapes node transforms and
   classic DOM clipping), windowed rows for hundreds of entries, full keyboard support. */

import { h, icon, clear } from "./dom.js";

const ROW_H = 34;
const VIEW_H = 306;
/* One open overlay per anchor: re-triggering a picker must not stack a second
   dialog (and a second set of document listeners) on top of the first. */
const openPickers = new WeakMap();

export function normText(s) {
  return String(s || "").replace(/\\/g, "/").toLowerCase().replace(/[_\-.]+/g, " ").replace(/\s+/g, " ").trim();
}

export function filterItems(items, query) {
  const tokens = normText(query).split(" ").filter(Boolean);
  if (!tokens.length) return items;
  return items.filter((it) => {
    const hay = normText(`${it.label} ${it.sub || ""} ${it.search || ""} ${it.folder || ""} ${it.value}`);
    return tokens.every((t) => hay.includes(t));
  });
}

export function openPicker({
  anchor, title = "Select", items = [], current = "", onPick,
  favorites = [], onToggleFavorite = null, emptyText = "No matches",
  placeholder = "Search…", rowAction = null, signal = null,
  browse = "auto", extras = [], extrasLabel = "Show built-in options",
}) {
  if (!anchor?.isConnected || signal?.aborted) return null;
  // A row with a second line (the real name over the file name) needs more room; heights stay fixed so the
  // windowed list can jump to a row without measuring anything.
  const RH = items.some((it) => it.sub) ? 62 : 34;   // 34 = the one-line row height above
  openPickers.get(anchor)?.close();
  const root = h("div", { class: "apx-portal apx-picker-pop", role: "dialog", "aria-label": title });
  const search = h("input", {
    class: "apx-picker-search", type: "text", placeholder,
    "aria-label": `${title} search`, autocomplete: "off", spellcheck: "false",
  });
  const count = h("span", { class: "apx-picker-count" });
  const crumbs = h("div", { class: "apx-picker-crumbs", hidden: true });
  const foot = h("div", { class: "apx-picker-foot" });
  const list = h("div", { class: "apx-picker-list", role: "listbox", tabindex: "-1", dataset: { captureWheel: "true" } });
  const spacer = h("div", { class: "apx-picker-spacer" });
  const windowEl = h("div", { class: "apx-picker-window" });
  list.append(spacer, windowEl);
  root.append(
    h("div", { class: "apx-picker-head" }, h("span", { class: "apx-picker-title" }, title), count),
    h("div", { class: "apx-picker-searchbox" }, icon("search"), search),
    crumbs,
    list,
    foot,
  );
  document.body.append(root);

  let rows = [];
  let active = 0;
  let closed = false;
  let currentEmptyText = emptyText;
  const favSet = new Set(favorites);
  let dir = "";                 // folder being browsed ("" = top)
  let showExtras = false;
  let dirTouched = false;

  const norm = (p) => String(p || "").replace(/\\/g, "/").replace(/^\/+|\/+$/g, "");
  const folderOf = (it) => norm(it.folder);
  const hasFolders = () => browse === true || (browse === "auto" && items.some((it) => folderOf(it)));

  function allItems() { return showExtras ? [...extras, ...items] : items; }

  function renderCrumbs() {
    clear(crumbs);
    const browsing = hasFolders() && !normText(search.value);
    crumbs.hidden = !browsing;
    if (!browsing) return;
    const parts = dir ? dir.split("/") : [];
    const go = (n) => { dir = parts.slice(0, n).join("/"); dirTouched = true; buildRows(); };
    crumbs.append(h("button", { class: "apx-crumb" + (parts.length ? "" : " is-current"), type: "button", onclick: () => go(0) }, icon("folder", 12), "All"));
    parts.forEach((p, i) => {
      crumbs.append(h("span", { class: "apx-crumb-sep" }, "›"),
        h("button", { class: "apx-crumb" + (i === parts.length - 1 ? " is-current" : ""), type: "button", onclick: () => go(i + 1) }, p));
    });
  }

  function buildRows() {
    const q = search.value;
    const pool = allItems();
    const browsing = hasFolders() && !normText(q);
    if (browsing && !dirTouched && dir === "") {
      const cur = pool.find((it) => it.value === current);
      if (cur && folderOf(cur)) dir = folderOf(cur);        // open where the current choice lives
      dirTouched = true;
    }
    let ordered;
    let shown;
    if (browsing) {
      const prefix = dir ? dir + "/" : "";
      const subs = new Map();
      const files = [];
      for (const it of pool) {
        const f = folderOf(it);
        if (f === dir) { files.push(it); continue; }
        if (dir ? f.startsWith(prefix) : f) {
          const next = f.slice(prefix.length).split("/")[0];
          subs.set(next, (subs.get(next) || 0) + 1);
        }
      }
      ordered = [];
      if (dir) ordered.push({ isDir: true, up: true, label: "Back", path: dir.split("/").slice(0, -1).join("/") });
      [...subs.entries()].sort((a, b) => a[0].localeCompare(b[0], undefined, { numeric: true, sensitivity: "base" }))
        .forEach(([name, n]) => ordered.push({ isDir: true, label: name, path: prefix + name, count: n }));
      const favs = !dir && favSet.size ? files.filter((it) => favSet.has(it.value)) : [];
      const rest = favs.length ? files.filter((it) => !favSet.has(it.value)) : files;
      if (favs.length) ordered.push({ header: "Favorites" }, ...favs, ...(rest.length ? [{ header: "All" }] : []));
      ordered.push(...rest);
      shown = files.length;
    } else {
      const filtered = filterItems(pool, q);
      ordered = filtered;
      if (!normText(q) && favSet.size) {
        const favs = filtered.filter((it) => favSet.has(it.value));
        const rest = filtered.filter((it) => !favSet.has(it.value));
        ordered = [...favs, ...(favs.length && rest.length ? [{ header: "All" }] : []), ...rest];
        if (favs.length) ordered = [{ header: "Favorites" }, ...ordered];
      }
      shown = filtered.length;
    }
    rows = ordered;
    count.textContent = `${shown} / ${pool.length}`;
    const selectedIndex = rows.findIndex((r) => !r.header && !r.isDir && r.value === current);
    active = selectedIndex >= 0 ? selectedIndex : rows.findIndex((r) => !r.header);
    if (active < 0) active = 0;
    spacer.style.height = rows.length * RH + "px";
    list.scrollTop = selectedIndex > 4 ? Math.max(0, (selectedIndex - 3) * RH) : 0;
    renderCrumbs();
    renderFoot();
    renderSlice();
  }

  function renderFoot() {
    clear(foot);
    if (extras.length) {
      foot.append(h("button", { class: "apx-picker-extras", type: "button", onclick: () => { showExtras = !showExtras; buildRows(); } },
        showExtras ? "Hide built-in options" : extrasLabel));
    }
    foot.append(h("span", {}, hasFolders() ? "↑↓ move · Enter open/select · Backspace up · Esc" : "↑↓ navigate · Enter select · Esc close"));
  }

  function renderSlice() {
    const start = Math.max(0, Math.floor(list.scrollTop / RH) - 4);
    const end = Math.min(rows.length, start + Math.ceil(VIEW_H / RH) + 10);
    clear(windowEl);
    windowEl.style.transform = `translateY(${start * RH}px)`;
    for (let i = start; i < end; i++) {
      const it = rows[i];
      if (it.header) {
        windowEl.append(h("div", { class: "apx-picker-header", style: { height: RH + "px" } }, it.header));
        continue;
      }
      if (it.isDir) {
        const dirRow = h("div", { class: "apx-picker-row apx-picker-dir" + (i === active ? " is-active" : ""), role: "option",
          "aria-selected": i === active ? "true" : "false", style: { height: RH + "px" }, dataset: { index: String(i) } },
          icon(it.up ? "up" : "folder", 13), h("span", { class: "apx-picker-label" }, it.up ? "Back" : it.label),
          it.count != null ? h("span", { class: "apx-badge" }, `${it.count}`) : null, it.up ? null : icon("caret", 11));
        dirRow.addEventListener("pointerdown", (e) => e.stopPropagation());
        dirRow.addEventListener("click", (e) => { e.stopPropagation(); pick(i); });
        windowEl.append(dirRow);
        continue;
      }
      const isFav = favSet.has(it.value);
      const rowEl = h("div", {
        class: "apx-picker-row" + (i === active ? " is-active" : "") +
          (it.value === current ? " is-current" : "") + (it.missing ? " is-missing" : ""),
        role: "option", "aria-selected": i === active ? "true" : "false",
        style: { height: RH + "px" }, dataset: { index: String(i) },
      },
        onToggleFavorite ? h("button", {
          class: "apx-picker-star" + (isFav ? " is-fav" : ""), type: "button",
          title: isFav ? "Remove favorite" : "Add favorite", "aria-label": "Toggle favorite",
          onclick: (e) => {
            e.stopPropagation();
            if (favSet.has(it.value)) favSet.delete(it.value);
            else favSet.add(it.value);
            onToggleFavorite(it.value);
            renderSlice();
          },
        }, icon("star", 12)) : null,
        it.missing ? icon("warn", 12) : null,
        h("span", { class: "apx-picker-label" + (it.sub ? " has-sub" : ""), title: it.sub ? `${it.label}\n${it.sub}` : it.label },
          it.sub ? h("span", { class: "apx-picker-main" }, it.label) : null,
          it.sub ? h("span", { class: "apx-picker-sub" }, it.sub) : it.label),
        it.folder && !(hasFolders() && !normText(search.value)) ? h("span", { class: "apx-badge", title: it.folder }, it.folder) : null,
        it.badge ? h("span", { class: "apx-badge apx-badge-family" }, it.badge) : null,
        it.value === current ? icon("check", 12) : null,
        rowAction ? h("button", {
          class: "apx-iconbtn apx-iconbtn-danger", type: "button", title: rowAction.title,
          "aria-label": rowAction.title,
          onclick: (e) => { e.stopPropagation(); rowAction.onAction(it.value); },
        }, icon(rowAction.icon || "trash", 12)) : null);
      rowEl.addEventListener("pointerdown", (e) => { e.stopPropagation(); });
      rowEl.addEventListener("click", (e) => { e.stopPropagation(); pick(i); });
      windowEl.append(rowEl);
    }
    if (!rows.length) {
      windowEl.append(h("div", { class: "apx-picker-none" }, currentEmptyText));
    }
  }

  function pick(i) {
    const it = rows[i];
    if (!it || it.header) return;
    if (it.isDir) { dir = it.path; dirTouched = true; search.value = ""; buildRows(); search.focus(); return; }
    close();
    onPick?.(it.raw ?? it.value, it);
  }

  function moveActive(d) {
    if (!rows.length) return;
    let i = active;
    for (let n = 0; n < rows.length; n++) {
      i = (i + d + rows.length) % rows.length;
      if (!rows[i].header) break;
    }
    active = i;
    const top = i * RH;
    if (top < list.scrollTop) list.scrollTop = top;
    else if (top + RH > list.scrollTop + VIEW_H) list.scrollTop = top + RH - VIEW_H;
    renderSlice();
  }

  search.addEventListener("input", buildRows);
  search.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); moveActive(1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); moveActive(-1); }
    else if (e.key === "Enter") { e.preventDefault(); pick(active); }
    else if (e.key === "Escape") { e.preventDefault(); close(); }
    else if (e.key === "Backspace" && !search.value && dir) { e.preventDefault(); dir = dir.split("/").slice(0, -1).join("/"); dirTouched = true; buildRows(); }
  });
  let raf = 0;
  list.addEventListener("scroll", () => {
    if (raf) return;
    raf = requestAnimationFrame(() => { raf = 0; renderSlice(); });
  });

  function position() {
    if (!anchor.isConnected) { close(); return; }
    const rect = anchor.getBoundingClientRect();
    const availableWidth = Math.max(120, window.innerWidth - 16);
    const width = Math.min(480, availableWidth, Math.max(Math.min(300, availableWidth), rect.width));
    const left = Math.max(8, Math.min(rect.left, window.innerWidth - width - 8));
    let top = rect.bottom + 6;
    const height = VIEW_H + 110;
    if (top + height > window.innerHeight - 8) top = Math.max(8, rect.top - height - 6);
    Object.assign(root.style, { left: left + "px", top: top + "px", width: width + "px" });
  }

  const onDocDown = (e) => {
    if (!root.contains(e.target) && !anchor.contains(e.target)) close();
  };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("pointerdown", onDocDown, true);
  document.addEventListener("keydown", onKey, true);
  window.addEventListener("resize", position);
  signal?.addEventListener("abort", close, { once: true });

  function close() {
    if (closed) return;
    closed = true;
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
    signal?.removeEventListener("abort", close);
    openPickers.delete(anchor);
    const hadFocus = root.contains(document.activeElement);
    document.removeEventListener("pointerdown", onDocDown, true);
    document.removeEventListener("keydown", onKey, true);
    window.removeEventListener("resize", position);
    root.remove();
    // Don't leave focus stranded on <body> after a keyboard-driven selection.
    if (hadFocus && anchor.isConnected) anchor.focus({ preventScroll: true });
  }

  if (signal?.aborted) { close(); return null; }
  position();
  buildRows();
  search.focus();
  const handle = {
    root, close, input: search,
    get rows() { return rows; },
    setItems(next) { items = Array.isArray(next) ? next : []; buildRows(); },
    setExtras(next) { extras = Array.isArray(next) ? next : []; buildRows(); },
    setEmptyText(next) { currentEmptyText = String(next || "No matches"); if (!rows.length) renderSlice(); },
  };
  openPickers.set(anchor, handle);
  return handle;
}