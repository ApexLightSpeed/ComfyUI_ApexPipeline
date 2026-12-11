/* Host-event helpers. Both work on ComfyUI's websocket events, so they behave the same in the classic canvas and in
   the newer Vue-node renderer, and do not depend on frontend internals such as node.imgs. */

/* Top-level node id for an event: expanded (ephemeral) nodes report ids like "12.0.3"; their display node is "12". */
export function eventNodeId(detail) {
  const raw = detail?.display_node ?? detail?.node;
  return raw == null ? null : String(raw).split(/[.:]/)[0];
}

/* Second line of defence (the server already renames these, see previews.py): rename image lists on `executed` for APEX
   cards and swallow live sampler previews that belong to them. ComfyUI's websocket handler calls api.dispatchCustomEvent,
   which dispatches through EventTarget directly, so patching dispatchEvent alone never sees those events; patch both. */
const isImageList = (v) => Array.isArray(v) && v.length && v.every((x) => x && typeof x === "object" && "filename" in x);

export function installPreviewFilter(api, isApexNode) {
  // A host without dispatchEvent (a stub, or a frontend that changed) must not stop the whole UI from mounting.
  if (!api || api.__apexPreviewFilter || typeof api.dispatchEvent !== "function") return;
  const DROP = Symbol("drop");
  const filter = (type, detail) => {
    try {
      if (type === "executed") {
        const out = detail?.output;
        if (out && isApexNode(eventNodeId(detail))) {
          const renamed = {};
          let changed = false;
          for (const [k, v] of Object.entries(out)) {
            if (isImageList(v) && !k.startsWith("apex_")) { renamed["apex_" + k] = v; changed = true; } else renamed[k] = v;
          }
          if (changed) detail.output = renamed;
        }
      } else if (type === "b_preview_with_metadata") {
        const id = detail?.displayNodeId ?? detail?.nodeId;
        if (id != null && isApexNode(String(id).split(/[.:]/)[0])) return DROP;
      }
    } catch { /* never block a host event */ }
    return detail;
  };
  const original = api.dispatchEvent;
  api.dispatchEvent = (event) => {
    const result = filter(event?.type, event?.detail);
    return result === DROP ? false : original.call(api, event);
  };
  if (typeof api.dispatchCustomEvent === "function") {
    const originalCustom = api.dispatchCustomEvent;
    api.dispatchCustomEvent = (type, detail) => {
      const result = filter(type, detail);
      return result === DROP ? false : originalCustom.call(api, type, detail);
    };
  }
  api.__apexPreviewFilter = true;
}

/* Live per-card status from the run: waiting, working, cached, done, not run, error. */
export function installStatus(api, cardFor, eachCard) {
  if (!api || api.__apexStatus) return;
  let running = null;
  const set = (id, kind, text) => { const c = cardFor(id); if (c?.setStatus) c.setStatus(kind, text); };
  const done = (id) => { if (id != null) set(id, "done", "done"); };
  api.addEventListener("execution_start", () => { running = null; eachCard((c) => c.setStatus?.("queued", "waiting")); });
  api.addEventListener("execution_cached", (e) => { for (const n of e.detail?.nodes || []) set(String(n).split(/[.:]/)[0], "cached", "unchanged · cached"); });
  api.addEventListener("executing", (e) => {
    const id = eventNodeId(e.detail);
    if (id == null) { done(running); running = null; return; }
    if (running != null && running !== id) done(running);
    running = id; set(id, "running", "working…");
  });
  api.addEventListener("executed", (e) => { const id = eventNodeId(e.detail); if (id != null) { set(id, "done", "done · " + new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })); if (running === id) running = null; } });
  api.addEventListener("execution_success", () => {
    done(running); running = null;
    eachCard((c) => { if (c.statusKind?.() === "queued") c.setStatus?.("skipped", "not run"); });
  });
  api.addEventListener("execution_error", () => { if (running != null) set(running, "error", "error"); running = null; });
  api.addEventListener("execution_interrupted", () => { if (running != null) set(running, "skipped", "stopped"); running = null; });
  api.__apexStatus = true;
}

/* Send each `executed` event straight to the APEX card that owns the node. The compare node runs inside a stage as an
   expanded node ("12.0.1"); this reaches the card even when the host never calls node.onExecuted for it (partial runs).
   handleExecuted ignores a repeat of the same message, so the host path and this one do not double-draw. */
export function installExecutedRouter(api, cardFor) {
  if (!api || api.__apexExecutedRouter || typeof api.addEventListener !== "function") return;
  api.addEventListener("executed", (e) => {
    const id = eventNodeId(e.detail);
    const ctrl = id == null ? null : cardFor(id);
    if (!ctrl) return;
    try { ctrl.handleExecuted?.(e.detail.output); }
    catch (error) { console.error("[Apex] executed routing failed", error); }
  });
  api.__apexExecutedRouter = true;
}
