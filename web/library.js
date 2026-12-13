/* APEX Library — prompt library, rating gallery, duels and personal stats.
   One overlay (portal on document.body). Talks only to /apex/library/* routes; never touches generation. */

import { api } from "../../scripts/api.js";
import { h, icon, button, iconButton, clear, toggle } from "./core/dom.js";
import { createCompare } from "./core/compare.js";

const BASE = "/apex/library";

async function call(path, { method = "GET", body } = {}) {
  const response = await api.fetchApi(BASE + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data?.error || `Library request failed (${response.status})`);
  return data;
}

export function toast(message) {
  const el = h("div", { class: "apx-portal apx-toast", role: "status" }, message);
  document.body.append(el);
  setTimeout(() => el.remove(), 2200);
}

const viewUrl = (path) => {
  const i = path.lastIndexOf("/");
  const p = new URLSearchParams({ filename: path.slice(i + 1), subfolder: i >= 0 ? path.slice(0, i) : "", type: "output" });
  return "/view?" + p.toString();
};
const thumbUrl = (path, size = 360) => `${BASE}/thumb?size=${size}&path=${encodeURIComponent(path)}`;

/* ---------- stars ---------- */
export function stars(value, onChange, { large = false } = {}) {
  const root = h("span", { class: "apx-stars" + (large ? " apx-stars-lg" : ""), role: "group", "aria-label": "Rating: 0 of 5" });
  const paint = (v) => {
    root.setAttribute("aria-label", `Rating: ${v} of 5`);   // the value is readable, not just the stars
    [...root.children].forEach((b, i) => b.classList.toggle("is-on", i < v));
  };
  for (let n = 1; n <= 5; n++) {
    root.append(h("button", {
      class: "apx-star", type: "button", title: `${n} star${n > 1 ? "s" : ""}`, "aria-label": `${n} stars`,
      onclick: (e) => { e.stopPropagation(); const next = root._v === n ? 0 : n; root._v = next; paint(next); onChange?.(next); },
    }, icon("star", 16)));
  }
  root._v = value || 0;
  root._set = (v) => { root._v = v || 0; paint(root._v); };
  paint(root._v);
  return root;
}

/* How far a duel rank can be trusted, as a label from the number of duels. This is not a statistical interval. */
const eloConfidence = (duels) => (duels >= 15 ? "settled" : duels >= 5 ? "fair" : "provisional");

let active = null;   // singleton overlay

export function openLibrary({ tab = "gallery", onUsePrompt = null, onReuseImage = null } = {}) {
  if (active) { active.setCallbacks({ onUsePrompt, onReuseImage }); active.show(tab); return active; }

  let cb = { onUsePrompt, onReuseImage };
  const abort = new AbortController();
  const signal = abort.signal;
  const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;   // focus goes back here on close

  const veil = h("div", { class: "apx-portal apx-lib-veil", role: "dialog", "aria-modal": "true", "aria-label": "APEX Library" });
  const win = h("div", { class: "apx-lib" });
  const tabs = h("div", { class: "apx-tabs", role: "tablist" });
  const closeBtn = iconButton("x", () => close(), { title: "Close (Esc)" });
  closeBtn.classList.add("apx-lib-close");
  const body = h("div", { class: "apx-lib-body" });
  win.append(h("div", { class: "apx-lib-head" }, h("div", { class: "apx-lib-title" }, icon("archive", 16), "APEX Library"), tabs, closeBtn), body);
  veil.append(win);
  document.body.append(veil);
  veil.addEventListener("pointerdown", (e) => { if (e.target === veil) close(); }, { signal });

  const TABS = [["gallery", "Gallery", "image"], ["prompts", "Prompts", "copy"], ["duel", "Duel", "swap"], ["stats", "Insights", "sliders"]];
  const views = { gallery: galleryView, prompts: promptsView, duel: duelView, stats: statsView };
  let current = null, teardown = null;

  function show(name) {
    if (!views[name]) name = "gallery";
    current = name;
    clear(tabs);
    for (const [id, label, ic] of TABS) {
      tabs.append(h("button", {
        class: "apx-tab" + (id === name ? " is-active" : ""), type: "button", role: "tab", "aria-selected": String(id === name),
        onclick: () => show(id),
      }, icon(ic, 13), label));
    }
    teardown?.(); teardown = null;
    clear(body);
    teardown = views[name](body) || null;
  }

  function close() {
    teardown?.();
    abort.abort();
    veil.remove();
    active = null;
    if (opener?.isConnected) opener.focus?.();
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.stopPropagation(); close(); }
  }, { signal, capture: true });
  // Tab stays inside the dialog: the page behind it is not reachable while it is open.
  veil.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const list = [...veil.querySelectorAll("button, input, select, textarea, a[href], [tabindex]:not([tabindex='-1'])")]
      .filter((el) => !el.disabled && el.getClientRects().length > 0);
    if (!list.length) return;
    const first = list[0], last = list[list.length - 1];
    const inside = veil.contains(document.activeElement);
    if (e.shiftKey && (!inside || document.activeElement === first)) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && (!inside || document.activeElement === last)) { e.preventDefault(); first.focus(); }
  }, { signal });

  /* ===================== GALLERY ===================== */
  function galleryView(root) {
    const st = { sort: "newest", q: "", minRating: 0, flag: "", unrated: false, collection: "", tag: "", liked: false, items: [], total: 0,
      pinned: null,   // first picture of a two-picture compare
      selected: null, limit: 60, loading: false, again: null, collections: [], settings: { prune_drafts: true, draft_keep: 20 } };
    const chosen = new Set();   // images ticked for a bulk action (Ctrl/Shift+click)
    const side = h("div", { class: "apx-lib-side" });
    const grid = h("div", { class: "apx-grid" });
    const scroll = h("div", { class: "apx-lib-scroll" }, grid);
    const detail = h("div", { class: "apx-lib-detail" });
    const count = h("span", { class: "apx-lib-count" }, "—");
    const search = h("input", { class: "apx-text apx-grow", type: "search", placeholder: "Search prompt, model, tag, note…", "aria-label": "Search images" });
    const sort = h("select", { class: "apx-text apx-select", "aria-label": "Sort" },
      ...[["newest", "Newest"], ["rating", "Best rated"], ["elo", "Duel rank"], ["oldest", "Oldest"], ["name", "Name"]].map(([v, l]) => h("option", { value: v }, l)));
    const refresh = iconButton("history", () => load(true, true), { title: "Rescan output folder" });
    const delBtn = button("Delete", () => deleteChosen(), { kind: "danger", iconName: "trash",
      title: "Delete the selected images from the output folder. This cannot be undone." });
    delBtn.disabled = true;
    const paintChosen = () => {
      delBtn.disabled = !chosen.size;
      const label = delBtn.querySelector("span");
      if (label) label.textContent = chosen.size ? `Delete ${chosen.size}` : "Delete";
    };
    let debounce = 0;
    search.addEventListener("input", () => { clearTimeout(debounce); debounce = setTimeout(() => { st.q = search.value; load(true); }, 220); }, { signal });
    sort.addEventListener("change", () => { st.sort = sort.value; load(true); }, { signal });
    root.append(side, h("div", { class: "apx-lib-main" },
      h("div", { class: "apx-lib-bar" }, search, sort, delBtn, refresh, count),
      h("div", { class: "apx-lib-split" }, scroll, detail)));

    const SMART = [["", "All images", () => { st.minRating = 0; st.flag = ""; st.unrated = false; }],
      ["liked", "♥ Liked", () => { st.minRating = 0; st.flag = ""; st.unrated = false; st.liked = true; }],
      ["unrated", "Unrated", () => { st.minRating = 0; st.flag = ""; st.unrated = true; }],
      ["r4", "4★ and up", () => { st.minRating = 4; st.flag = ""; st.unrated = false; }],
      ["r5", "5★ only", () => { st.minRating = 5; st.flag = ""; st.unrated = false; }],
      ["pick", "Picks", () => { st.minRating = 0; st.flag = "pick"; st.unrated = false; }],
      ["reject", "Rejected", () => { st.minRating = 0; st.flag = "reject"; st.unrated = false; }]];
    let smart = "";

    function paintSide() {
      clear(side);
      const sm = h("div", { class: "apx-chiprow" });
      for (const [id, label, apply] of SMART) {
        sm.append(h("button", { class: "apx-chip2" + (smart === id ? " is-active" : ""), type: "button", onclick: () => { smart = id; st.liked = false; apply(); st.collection = ""; load(true); paintSide(); } }, label));
      }
      side.append(h("div", {}, h("h4", { class: "apx-lib-h" }, "Smart filters"), sm));
      const cols = h("div", { class: "apx-chiprow" });
      for (const c of st.collections) {
        cols.append(h("button", { class: "apx-chip2" + (st.collection === c.id ? " is-active" : ""), type: "button",
          onclick: () => { st.collection = st.collection === c.id ? "" : c.id; load(true); paintSide(); },
          oncontextmenu: async (e) => {
            e.preventDefault();
            const name = window.prompt("Rename collection (empty = delete):", c.name);
            if (name === null) return;
            if (!name.trim()) { if (window.confirm(`Delete “${c.name}”? Images are not deleted.`)) { await call(`/collections/${c.id}`, { method: "DELETE" }); if (st.collection === c.id) st.collection = ""; await loadCollections(); load(true); } }
            else { await call(`/collections/${c.id}`, { method: "POST", body: { name } }); await loadCollections(); }
          } }, c.name, h("em", {}, String(c.count))));
      }
      const add = button("New collection", async () => {
        const name = window.prompt("Name your collection (e.g. “Best of December”):");
        if (name && name.trim()) { await call("/collections", { method: "POST", body: { name } }); await loadCollections(); }
      }, { kind: "quiet", iconName: "plus" });
      side.append(h("div", {}, h("h4", { class: "apx-lib-h" }, "My collections"), st.collections.length ? cols : h("div", { class: "apx-modehint" }, "Group your favourites into albums. Right-click a collection to rename or delete it."), add));
      const prune = toggle(st.settings.prune_drafts !== false, async (on) => {
        try {
          st.settings = await call("/settings", { method: "POST", body: { prune_drafts: on } });
          toast(on ? "Old drafts are removed automatically" : "Old drafts are kept: nothing is removed automatically");
        } catch (error) { toast(error.message); }
        paintSide();
      }, { label: "Remove old drafts automatically", title: "Keep the drafts folder small. Liked, rated, tagged, picked and collected drafts are never removed." });
      side.append(h("div", {}, h("h4", { class: "apx-lib-h" }, "Library settings"),
        h("div", { class: "apx-lib-setting" }, prune, h("span", {}, "Remove old drafts automatically")),
        h("div", { class: "apx-modehint" }, `Keeps the newest ${st.settings.draft_keep || 20} drafts. Liked, rated, tagged, picked and collected drafts are always kept.`)));
      side.append(h("div", { class: "apx-modehint" }, "Keys: 1–5 rate · 0 clear · P pick · X reject · L like · ←/→ move · Ctrl/Shift+click select · Del delete"));
    }
    async function loadSettings() {
      try { st.settings = await call("/settings"); } catch { /* defaults stay */ }
      paintSide();
    }
    async function loadCollections() {
      try { st.collections = (await call("/collections")).collections; } catch { st.collections = []; }
      paintSide(); paintDetail();
    }

    async function load(reset, scan = false) {
      if (st.loading) { st.again = { reset, scan }; return; }   // one queued reload, so a filter change is never dropped
      st.loading = true;
      count.textContent = scan ? "Scanning…" : "Loading…";
      try {
        const q = new URLSearchParams({ sort: st.sort, q: st.q, min_rating: st.minRating, flag: st.flag, collection: st.collection, tag: st.tag,
          unrated: st.unrated ? "1" : "0", liked: st.liked ? "1" : "0", offset: reset ? 0 : st.items.length, limit: st.limit,
          refresh: "1", scan: scan ? "1" : "0" });   // scan=1 (Rescan) walks the folder even inside the 2 s cache
        const data = await call("/images?" + q.toString());
        st.items = reset ? data.items : st.items.concat(data.items);
        st.total = data.total;
        if (st.selected) st.selected = st.items.find((i) => i.path === st.selected.path) || st.selected;
        const alive = new Set(st.items.map((i) => i.path));
        for (const path of [...chosen]) if (!alive.has(path)) chosen.delete(path);
        paintGrid();
        paintChosen();
        count.textContent = `${st.items.length} / ${st.total} images`;
      } catch (error) {
        clear(grid); grid.append(emptyBlock("Library unavailable", error.message));
        count.textContent = "error";
      } finally {
        st.loading = false;
        const again = st.again; st.again = null;
        if (again) load(again.reset, again.scan);
      }
    }

    function emptyBlock(title, text) { return h("div", { class: "apx-lib-empty", style: { gridColumn: "1 / -1" } }, icon("image", 28), h("strong", {}, title), h("span", {}, text)); }

    function paintGrid() {
      clear(grid);
      if (!st.items.length) {
        grid.append(emptyBlock(smart || st.q || st.collection ? "No matching images" : "Nothing here yet",
          smart || st.q || st.collection ? "Try another filter." : "Generate and save an image with APEX Save — it appears here automatically, ready to rate."));
        return;
      }
      for (const item of st.items) grid.append(card(item));
      if (st.items.length < st.total) {
        grid.append(h("div", { style: { gridColumn: "1 / -1", textAlign: "center" } }, button("Load more", () => load(false), { kind: "quiet" })));
      }
    }
    function card(item) {
      const el = h("div", { class: "apx-gcard" + (chosen.has(item.path) ? " is-selected" : ""), tabindex: "0", role: "button", "aria-label": item.name,
        onclick: (e) => pick(item, e), ondblclick: () => window.open(viewUrl(item.path), "_blank") },
        h("img", { src: thumbUrl(item.path), loading: "lazy", alt: item.name, draggable: false }),
        h("button", { class: "apx-gcard-heart" + (item.liked ? " is-liked" : ""), type: "button", "aria-label": "Like", "aria-pressed": item.liked ? "true" : "false",
          title: item.liked ? "Liked: kept for good. Click to unlike" : "Like: keep this picture for good",
          onclick: (e) => { e.stopPropagation(); patch(item, { liked: !item.liked }); } }, icon("heart", 14)),
        item.flag ? h("span", { class: "apx-gcard-flag" + (item.flag === "reject" ? " is-reject" : "") }, item.flag.toUpperCase()) : null,
        h("div", { class: "apx-gcard-foot" }, stars(item.rating, null), item.duels ? h("span", { class: "apx-gcard-elo" }, String(Math.round(item.elo))) : null));
      el._path = item.path;
      el.addEventListener("keydown", (e) => { if (e.key === "Enter") select(item); }, { signal });
      return el;
    }
    function select(item) {
      st.selected = item;
      for (const el of grid.children) el.classList?.toggle("is-selected", chosen.has(el._path));
      paintDetail();
      paintChosen();
    }
    /* Plain click picks one; Ctrl/Cmd+click adds or removes one; Shift+click takes the range. */
    function pick(item, e) {
      if (e.ctrlKey || e.metaKey) {
        if (chosen.has(item.path)) chosen.delete(item.path); else chosen.add(item.path);
      } else if (e.shiftKey && st.selected) {
        const order = st.items.map((i) => i.path);
        const a = order.indexOf(st.selected.path), b = order.indexOf(item.path);
        if (a >= 0 && b >= 0) { chosen.clear(); for (let i = Math.min(a, b); i <= Math.max(a, b); i++) chosen.add(order[i]); }
      } else {
        chosen.clear(); chosen.add(item.path);
      }
      select(item);
    }
    async function deleteChosen() {
      const paths = [...chosen];
      if (!paths.length) return;
      const liked = st.items.filter((i) => chosen.has(i.path) && i.liked).length;
      const what = `${paths.length} image${paths.length === 1 ? "" : "s"}`;
      if (!window.confirm(`Delete ${what} from the output folder? This cannot be undone.${liked ? ` ${liked} of them liked.` : ""}`)) return;
      let done = [];
      try {
        const result = await call("/images", { method: "DELETE", body: { paths } });
        done = result.deleted || [];
        if ((result.failed || []).length) toast(`Deleted ${done.length}. ${result.failed.length} could not be removed.`);
      } catch (error) { toast(error.message); return; }
      if (!done.length) return;
      const gone = new Set(done);
      chosen.clear();
      st.items = st.items.filter((i) => !gone.has(i.path));
      st.total = Math.max(0, st.total - done.length);
      if (st.selected && gone.has(st.selected.path)) st.selected = null;
      paintGrid(); paintDetail(); paintChosen();
      count.textContent = `${st.items.length} / ${st.total} images`;
      toast(`Deleted ${done.length} image${done.length === 1 ? "" : "s"}`);
      loadCollectionsQuiet();
    }
    async function patch(item, fields) {
      try {
        const result = await call("/rate", { method: "POST", body: { path: item.path, ...fields } });
        Object.assign(item, result);
      } catch (error) { toast(error.message); return; }   // keys and stars keep the old value
      const el = [...grid.children].find((c) => c._path === item.path);
      if (el) el.replaceWith(card(item));
      if (st.selected?.path === item.path) paintDetail();
      loadCollectionsQuiet();
    }
    let cq = 0;
    function loadCollectionsQuiet() { clearTimeout(cq); cq = setTimeout(async () => { try { st.collections = (await call("/collections")).collections; paintSide(); } catch { /* ignore */ } }, 400); }

    function paintDetail() {
      clear(detail);
      const item = st.selected;
      if (!item) { detail.append(h("div", { class: "apx-lib-empty" }, icon("star", 24), h("strong", {}, "Rate your work"), h("span", {}, "Select an image to rate it, tag it, add it to a collection and reuse its exact settings."))); return; }
      const rating = stars(item.rating, (v) => patch(item, { rating: v }), { large: true });
      const flagRow = h("div", { class: "apx-btnrow" },
        button("Pick", () => patch(item, { flag: item.flag === "pick" ? "" : "pick" }), { kind: item.flag === "pick" ? "primary" : "ghost" }),
        button("Reject", () => patch(item, { flag: item.flag === "reject" ? "" : "reject" }), { kind: item.flag === "reject" ? "danger" : "ghost" }),
        button(item.liked ? "Liked" : "Like", () => patch(item, { liked: !item.liked }), { kind: item.liked ? "primary" : "ghost", iconName: "heart",
          title: "Keep this picture for good and find it under Liked" }),
        button(st.pinned && st.pinned.path === item.path ? "Comparing" : "Compare…", () => {
          st.pinned = st.pinned && st.pinned.path === item.path ? null : item;
          paintDetail();
          toast(st.pinned ? "Now open the second picture." : "Compare cleared.");
        }, { kind: st.pinned && st.pinned.path === item.path ? "primary" : "ghost", iconName: "swap",
          title: "Pick this picture, then open another one to see the two side by side" }));
      const tags = h("input", { class: "apx-text", value: (item.tags || []).join(", "), placeholder: "portrait, golden hour, keeper…", "aria-label": "Tags" });
      tags.addEventListener("change", () => patch(item, { tags: tags.value.split(",").map((t) => t.trim()).filter(Boolean) }), { signal });
      const notes = h("textarea", { class: "apx-textarea", rows: 3, placeholder: "What worked? What would you change?", spellcheck: "false" });
      notes.value = item.notes || "";
      notes.addEventListener("change", () => patch(item, { notes: notes.value }), { signal });
      const cols = h("div", { class: "apx-chiprow" });
      for (const c of st.collections) {
        const on = (item.collections || []).includes(c.id);
        cols.append(h("button", { class: "apx-chip2" + (on ? " is-active" : ""), type: "button", onclick: async () => {
          await call(`/collections/${c.id}`, { method: "POST", body: { paths: [item.path], op: on ? "remove" : "add" } });
          item.collections = on ? item.collections.filter((x) => x !== c.id) : [...(item.collections || []), c.id];
          paintDetail(); loadCollectionsQuiet();
        } }, on ? icon("check", 11) : null, c.name));
      }
      const kv = h("dl", { class: "apx-kv" });
      for (const [k, v] of [["File", item.name], ["Size", item.w ? `${item.w} × ${item.h}` : "—"], ["Seed", item.seed ?? "—"], ["Steps / CFG", item.steps ? `${item.steps} / ${item.cfg ?? "—"}` : "—"],
        ["Sampler", [item.sampler, item.scheduler].filter(Boolean).join(" · ") || "—"], ["Model", item.model || "—"], ["LoRAs", (item.loras || []).join(", ") || "—"],
        ["Duel rank", item.duels ? `${Math.round(item.elo)} · ${eloConfidence(item.duels)} (${item.duels} duels)` : "not ranked yet"], ["Saved", new Date(item.mtime * 1000).toLocaleString()]]) kv.append(h("dt", {}, k), h("dd", {}, String(v)));
      // Compare two pictures with the same divider the stage cards use. Links only, nothing is copied.
      let shot;
      if (st.pinned && st.pinned.path !== item.path) {
        const cmp = createCompare({ signal });
        cmp.setImages(thumbUrl(st.pinned.path, 1024), thumbUrl(item.path, 1024));
        shot = h("div", { class: "apx-lib-compare" }, cmp.root,
          h("div", { class: "apx-btnrow" },
            h("span", { class: "apx-modehint" }, `Comparing with ${st.pinned.name}`),
            button("Clear compare", () => { st.pinned = null; paintDetail(); }, { kind: "ghost" })));
      } else {
        shot = h("img", { class: "apx-detail-img", src: thumbUrl(item.path, 1024), alt: item.name, onclick: () => window.open(viewUrl(item.path), "_blank"), style: { cursor: "zoom-in" } });
      }
      detail.append(
        shot,
        h("div", {}, rating), flagRow,
        h("div", {}, h("h4", { class: "apx-lib-h" }, "Tags"), tags),
        h("div", {}, h("h4", { class: "apx-lib-h" }, "Notes"), notes),
        st.collections.length ? h("div", {}, h("h4", { class: "apx-lib-h" }, "Collections"), cols) : null,
        item.prompt ? h("div", {}, h("h4", { class: "apx-lib-h" }, "Prompt"), h("div", { class: "apx-promptbox" }, item.prompt)) : null,
        h("div", { class: "apx-btnrow" },
          cb.onReuseImage ? button("Reuse settings", () => { cb.onReuseImage(item); close(); }, { kind: "primary", iconName: "play" }) : null,
          item.prompt ? button("Save prompt", async () => { await call("/prompts", { method: "POST", body: { title: item.name.replace(/\.[a-z]+$/i, ""), text: item.prompt, negative: item.negative, source_image: item.path, tags: item.tags } }); toast("Saved to Prompts"); }, { kind: "ghost", iconName: "save" }) : null,
          item.prompt ? button("Copy prompt", async () => { await navigator.clipboard?.writeText(item.prompt); toast("Prompt copied"); }, { kind: "ghost", iconName: "copy" }) : null),
        kv);
    }

    document.addEventListener("keydown", (e) => {
      if (current !== "gallery" || !st.selected) return;
      const t = e.target;
      if (t instanceof Element && t.closest("input, textarea, select")) return;
      const key = e.key.toLowerCase();
      if (/^[0-5]$/.test(key)) { e.preventDefault(); patch(st.selected, { rating: Number(key) }); }
      else if (key === "p") patch(st.selected, { flag: st.selected.flag === "pick" ? "" : "pick" });
      else if (key === "x") patch(st.selected, { flag: st.selected.flag === "reject" ? "" : "reject" });
      else if (key === "l") patch(st.selected, { liked: !st.selected.liked });
      else if (key === "delete" && chosen.size) { e.preventDefault(); deleteChosen(); }
      else if (key === "arrowright" || key === "arrowleft") {
        e.preventDefault();
        const i = st.items.findIndex((x) => x.path === st.selected.path);
        const n = st.items[i + (key === "arrowright" ? 1 : -1)];
        if (n) {
          chosen.clear(); chosen.add(n.path);
          select(n);
          [...grid.children].find((c) => c._path === n.path)?.scrollIntoView({ block: "nearest" });
        }
      }
    }, { signal });

    paintSide(); paintDetail(); loadCollections(); loadSettings(); load(true);
  }

  /* ===================== PROMPTS ===================== */
  function promptsView(root) {
    const st = { prompts: [], folders: [], folder: "__all", q: "", tag: "", selected: null, draft: null };
    const side = h("div", { class: "apx-lib-side" });
    const list = h("div", { class: "apx-pcards" });
    const scroll = h("div", { class: "apx-lib-scroll" }, list);
    const editor = h("div", { class: "apx-lib-detail" });
    const search = h("input", { class: "apx-text apx-grow", type: "search", placeholder: "Search prompts, tags…", "aria-label": "Search prompts" });
    const count = h("span", { class: "apx-lib-count" }, "—");
    const file = h("input", { type: "file", accept: "application/json", hidden: true });
    search.addEventListener("input", () => { st.q = search.value; paintList(); }, { signal });
    file.addEventListener("change", async () => {
      try { const data = JSON.parse(await file.files[0].text()); const r = await call("/prompts/import", { method: "POST", body: data }); toast(`Imported ${r.imported} prompt${r.imported === 1 ? "" : "s"}`); await load(); } catch (e) { toast("Import failed: " + e.message); }
      file.value = "";
    }, { signal });
    const exportBtn = button("Export", () => {
      const blob = new Blob([JSON.stringify({ prompts: st.prompts }, null, 1)], { type: "application/json" });
      const a = h("a", { href: URL.createObjectURL(blob), download: "apex-prompts.json" }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    }, { kind: "ghost", iconName: "download" });
    root.append(side, h("div", { class: "apx-lib-main" },
      h("div", { class: "apx-lib-bar" }, search, button("New prompt", () => edit(null), { kind: "primary", iconName: "plus" }), button("Import", () => file.click(), { kind: "ghost", iconName: "upload" }), exportBtn, file, count),
      h("div", { class: "apx-lib-split" }, scroll, editor)));

    async function load() {
      try { const d = await call("/prompts"); st.prompts = d.prompts; st.folders = d.folders; } catch (e) { toast(e.message); }
      if (st.selected) st.selected = st.prompts.find((p) => p.id === st.selected.id) || null;
      paintSide(); paintList(); paintEditor();
    }
    const allTags = () => [...new Set(st.prompts.flatMap((p) => p.tags || []))].sort((a, b) => a.localeCompare(b));
    function paintSide() {
      clear(side);
      const f = h("div", { class: "apx-chiprow" });
      const chip = (id, label, n) => h("button", { class: "apx-chip2" + (st.folder === id ? " is-active" : ""), type: "button", onclick: () => { st.folder = id; paintSide(); paintList(); },
        oncontextmenu: (e) => { if (id.startsWith("__")) return; e.preventDefault(); if (window.confirm(`Delete folder “${id}”? Prompts are kept.`)) call(`/folders/${encodeURIComponent(id)}`, { method: "DELETE" }).then(load); } }, label, h("em", {}, String(n)));
      f.append(chip("__all", "All", st.prompts.length), chip("__fav", "★ Favorites", st.prompts.filter((p) => p.favorite).length), chip("__recent", "Recently used", st.prompts.filter((p) => p.uses).length));
      for (const name of st.folders) f.append(chip(name, name, st.prompts.filter((p) => p.folder === name).length));
      const tg = h("div", { class: "apx-chiprow" });
      for (const t of allTags()) tg.append(h("button", { class: "apx-chip2" + (st.tag === t ? " is-active" : ""), type: "button", onclick: () => { st.tag = st.tag === t ? "" : t; paintSide(); paintList(); } }, "#" + t));
      side.append(h("div", {}, h("h4", { class: "apx-lib-h" }, "Folders"), f,
        button("New folder", async () => { const n = window.prompt("Folder name:"); if (n && n.trim()) { await call("/folders", { method: "POST", body: { name: n } }); load(); } }, { kind: "quiet", iconName: "folder" })),
        allTags().length ? h("div", {}, h("h4", { class: "apx-lib-h" }, "Tags"), tg) : null);
    }
    function visible() {
      const needle = st.q.toLowerCase().trim();
      let rows = st.prompts.filter((p) =>
        (st.folder === "__all" || (st.folder === "__fav" && p.favorite) || (st.folder === "__recent" && p.uses) || p.folder === st.folder) &&
        (!st.tag || (p.tags || []).includes(st.tag)) &&
        (!needle || `${p.title} ${p.text} ${(p.tags || []).join(" ")} ${p.notes}`.toLowerCase().includes(needle)));
      if (st.folder === "__recent") rows = rows.sort((a, b) => b.last_used - a.last_used);
      return rows;
    }
    function paintList() {
      clear(list);
      const rows = visible();
      count.textContent = `${rows.length} prompt${rows.length === 1 ? "" : "s"}`;
      if (!rows.length) { list.append(h("div", { class: "apx-lib-empty" }, icon("copy", 26), h("strong", {}, st.prompts.length ? "No matches" : "Your prompt library is empty"), h("span", {}, st.prompts.length ? "Try another folder or search." : "Click “New prompt”, or save a prompt straight from any image in the Gallery."))); return; }
      for (const p of rows) {
        const fav = h("button", { class: "apx-fav" + (p.favorite ? " is-on" : ""), type: "button", title: "Favorite", "aria-label": "Favorite", onclick: async (e) => { e.stopPropagation(); const r = await call("/prompts", { method: "POST", body: { id: p.id, favorite: !p.favorite } }); Object.assign(p, r); paintSide(); paintList(); } }, icon("star", 15));
        list.append(h("div", { class: "apx-pcard" + (st.selected?.id === p.id ? " is-selected" : ""), tabindex: "0", role: "button", onclick: () => edit(p), ondblclick: () => use(p) },
          h("div", { class: "apx-pcard-top" }, h("div", { class: "apx-pcard-title" }, p.title), p.uses ? h("span", { class: "apx-stage-meta" }, `used ${p.uses}×`) : null, fav),
          h("div", { class: "apx-pcard-text" }, p.text),
          (p.tags || []).length ? h("div", { class: "apx-pcard-tags" }, ...p.tags.map((t) => h("span", {}, "#" + t))) : null));
      }
    }
    function edit(p) { st.selected = p; st.draft = p ? { ...p } : { title: "", text: "", negative: "", folder: st.folder.startsWith("__") ? "" : st.folder, tags: [], notes: "" }; paintList(); paintEditor(); }
    async function use(p) {
      if (!cb.onUsePrompt) { await navigator.clipboard?.writeText(p.text); toast("Prompt copied — no Canvas node to fill"); return; }
      await call(`/prompts/${p.id}/use`, { method: "POST" });
      cb.onUsePrompt(p); toast("Prompt sent to Canvas"); close();
    }
    function paintEditor() {
      clear(editor);
      const d = st.draft;
      if (!d) { editor.append(h("div", { class: "apx-lib-empty" }, icon("copy", 24), h("strong", {}, "Pick or create a prompt"), h("span", {}, "Double-click a prompt to send it straight to your Canvas."))); return; }
      const title = h("input", { class: "apx-text", value: d.title || "", placeholder: "Title" });
      const text = h("textarea", { class: "apx-textarea", rows: 8, placeholder: "Prompt text…", spellcheck: "false" }); text.value = d.text || "";
      const neg = h("textarea", { class: "apx-textarea", rows: 2, placeholder: "Negative prompt (optional)", spellcheck: "false" }); neg.value = d.negative || "";
      const folder = h("select", { class: "apx-text apx-select" }, h("option", { value: "" }, "No folder"), ...st.folders.map((f) => h("option", { value: f }, f))); folder.value = d.folder || "";
      const tags = h("input", { class: "apx-text", value: (d.tags || []).join(", "), placeholder: "tags, comma separated" });
      const notes = h("textarea", { class: "apx-textarea", rows: 2, placeholder: "Notes: what this prompt is good for", spellcheck: "false" }); notes.value = d.notes || "";
      const save = async () => {
        const body = { id: st.selected?.id, title: title.value, text: text.value, negative: neg.value, folder: folder.value, notes: notes.value, tags: tags.value.split(",").map((t) => t.trim()).filter(Boolean) };
        if (!body.text.trim()) { toast("Write a prompt first"); return null; }
        const saved = await call("/prompts", { method: "POST", body });
        st.selected = saved; st.draft = { ...saved }; await load(); toast("Saved"); return saved;
      };
      editor.append(h("div", { class: "apx-editor" },
        h("h4", { class: "apx-lib-h" }, st.selected ? "Edit prompt" : "New prompt"), title, text, neg,
        h("div", { class: "apx-btnrow" }, folder, tags), notes,
        h("div", { class: "apx-btnrow" },
          button(cb.onUsePrompt ? "Use in Canvas" : "Copy", async () => { const s = (await save()) || st.selected; if (s) use(s); }, { kind: "primary", iconName: "play" }),
          button("Save", save, { kind: "ghost", iconName: "save" }),
          st.selected ? button("Duplicate", async () => { const { id, ...rest } = st.selected; const c = await call("/prompts", { method: "POST", body: { ...rest, title: rest.title + " copy" } }); st.selected = c; st.draft = { ...c }; await load(); }, { kind: "ghost", iconName: "copy" }) : null,
          st.selected ? button("Delete", async () => { if (window.confirm(`Delete “${st.selected.title}”?`)) { await call(`/prompts/${st.selected.id}`, { method: "DELETE" }); st.selected = st.draft = null; load(); } }, { kind: "danger", iconName: "trash" }) : null)));
    }
    load();
  }

  /* ===================== DUEL ===================== */
  function duelView(root) {
    const st = { pair: null, minRating: 0, collection: "", collections: [], busy: false, canUndo: false };
    const stage = h("div", { class: "apx-duel" });
    const minSel = h("select", { class: "apx-text apx-select", "aria-label": "Minimum rating" }, ...[[0, "All images"], [3, "3★ and up"], [4, "4★ and up"], [5, "5★ only"]].map(([v, l]) => h("option", { value: v }, l)));
    const colSel = h("select", { class: "apx-text apx-select", "aria-label": "Collection" }, h("option", { value: "" }, "Any collection"));
    const note = h("span", { class: "apx-lib-count" }, "Pick the better image. Your choices build a personal ranking.");
    minSel.addEventListener("change", () => { st.minRating = Number(minSel.value); next(); }, { signal });
    colSel.addEventListener("change", () => { st.collection = colSel.value; next(); }, { signal });
    const undo = button("Undo last duel", async () => {
      try { await call("/duel/undo", { method: "POST" }); toast("Undid the last duel. Both scores are back."); }
      catch (error) { toast(error.message); }
      await next();
    }, { kind: "ghost", iconName: "history", title: "Put both images back to the rank they had before your last choice" });
    undo.disabled = true;
    root.append(h("div", { class: "apx-lib-main" }, h("div", { class: "apx-lib-bar" }, minSel, colSel, button("Skip", () => next(), { kind: "ghost" }), undo, note), stage));
    call("/collections").then((d) => { for (const c of d.collections) colSel.append(h("option", { value: c.id }, c.name)); }).catch(() => {});

    async function next() {
      try {
        const data = await call(`/duel?min_rating=${st.minRating}&collection=${st.collection}`);
        st.pair = data.pair;
        st.canUndo = !!data.can_undo;
        undo.disabled = !st.canUndo;
      } catch (e) { toast(e.message); }
      paint();
    }
    async function choose(w, l, el) {
      if (st.busy) return; st.busy = true;
      el?.classList.add("is-won");
      try { const r = await call("/duel", { method: "POST", body: { winner: w.path, loser: l.path } }); note.textContent = `Winner now ${Math.round(r.winner.elo)} · loser ${Math.round(r.loser.elo)}`; } catch (e) { toast(e.message); }
      setTimeout(async () => { st.busy = false; await next(); }, 260);
    }
    function side(item, other) {
      const img = h("div", { class: "apx-duel-img", style: { backgroundImage: `url("${thumbUrl(item.path, 1024)}")` }, tabindex: "0", role: "button", "aria-label": "Choose this image", onclick: () => choose(item, other, img) });
      img.addEventListener("keydown", (e) => { if (e.key === "Enter") choose(item, other, img); }, { signal });
      return h("div", { class: "apx-duel-side" }, img, h("div", { class: "apx-duel-meta" }, h("span", {}, item.name),
        h("span", { title: `${item.duels || 0} duels: the label says how settled this rank is` }, item.duels ? `rank ${Math.round(item.elo)} · ${eloConfidence(item.duels)}` : "new"), stars(item.rating, null)));
    }
    function paint() {
      clear(stage);
      if (!st.pair) { stage.style.gridTemplateColumns = "1fr"; stage.append(h("div", { class: "apx-lib-empty" }, icon("swap", 28), h("strong", {}, "Need at least two images"), h("span", {}, "Save a few images, then come back to rank them head-to-head."))); return; }
      stage.style.gridTemplateColumns = "1fr 1fr";
      stage.append(side(st.pair[0], st.pair[1]), side(st.pair[1], st.pair[0]));
    }
    document.addEventListener("keydown", (e) => {
      if (current !== "duel" || !st.pair || st.busy) return;
      if (e.key === "ArrowLeft") choose(st.pair[0], st.pair[1], stage.children[0]?.firstChild);
      if (e.key === "ArrowRight") choose(st.pair[1], st.pair[0], stage.children[1]?.firstChild);
    }, { signal });
    next();
  }

  /* ===================== INSIGHTS ===================== */
  function statsView(root) {
    const scroll = h("div", { class: "apx-lib-scroll" });
    root.append(h("div", { class: "apx-lib-main" }, scroll));
    call("/stats").then((s) => {
      clear(scroll);
      if (!s.rated) { scroll.append(h("div", { class: "apx-lib-empty" }, icon("sliders", 28), h("strong", {}, "No ratings yet"), h("span", {}, "Rate a few images in the Gallery and APEX will show which model, sampler and LoRAs earn your best scores."))); return; }
      const max = Math.max(1, ...s.distribution.slice(1));
      const dist = h("div", { class: "apx-dist" });
      for (let n = 1; n <= 5; n++) dist.append(h("div", {}, h("span", {}, String(s.distribution[n])), h("i", { style: { height: `${Math.round((s.distribution[n] / max) * 70)}px` } }), h("span", {}, `${n}★`)));
      const bars = (title, rows) => rows.length ? h("div", {}, h("h4", { class: "apx-lib-h" }, title), h("div", { class: "apx-bars" }, ...rows.slice(0, 8).map((r) =>
        h("div", { class: "apx-bar" }, h("span", { class: "apx-bar-name", title: r.name }, r.name), h("div", { class: "apx-bar-track" }, h("div", { class: "apx-bar-fill", style: { width: `${(r.average / 5) * 100}%` } })), h("span", { class: "apx-bar-val" }, `${r.average.toFixed(2)} · ${r.count}`))))) : null;
      const fame = h("div", {});
      scroll.append(fame);
      call("/images?sort=rating&min_rating=4&limit=8&refresh=0").then((d) => {
        if (!d.items.length) return;
        fame.append(h("h4", { class: "apx-lib-h" }, "Your best work"), h("div", { class: "apx-grid", style: { gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))", marginBottom: "22px" } },
          ...d.items.map((it) => h("div", { class: "apx-gcard", onclick: () => window.open(viewUrl(it.path), "_blank"), title: it.name },
            h("img", { src: thumbUrl(it.path, 300), alt: it.name, loading: "lazy" }), h("div", { class: "apx-gcard-foot" }, stars(it.rating, null), it.duels ? h("span", { class: "apx-gcard-elo" }, String(Math.round(it.elo))) : null)))));
      }).catch(() => {});
      scroll.append(h("div", { class: "apx-statgrid" },
        h("div", {}, h("h4", { class: "apx-lib-h" }, `${s.rated} rated images`), dist),
        bars("Best models by your ratings", s.model), bars("Best samplers", s.sampler), bars("Best LoRAs", s.lora), bars("Best sizes", s.size)),
        h("div", { class: "apx-modehint", style: { marginTop: "18px" } }, "Averages need at least two rated images per setting. Rate more images to sharpen the picture."));
    }).catch((e) => { clear(scroll); scroll.append(h("div", { class: "apx-lib-empty" }, h("strong", {}, "Insights unavailable"), h("span", {}, e.message))); });
  }

  active = { show, close, setCallbacks(next) { cb = next; } };
  show(tab);
  // Start on the search box (or the first field of the tab), so typing works at once.
  const firstField = veil.querySelector(".apx-lib-bar input, .apx-lib-bar select")
    || veil.querySelector(".apx-lib-body input, .apx-lib-body button") || closeBtn;
  firstField.focus?.();
  return active;
}
