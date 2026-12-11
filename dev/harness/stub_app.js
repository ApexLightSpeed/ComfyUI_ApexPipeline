/* Minimal stand-ins for ComfyUI's scripts/app.js + api.js, enough to mount APEX surfaces in a plain browser. */
export const app = {
  extensions: [],
  registerExtension(e) { this.extensions.push(e); window.__ext = e; },
  graph: { _nodes: [] },
  canvas: { setDirty() {}, canvas: document.body },
  queued: 0,
  queuePrompt(...args) { this.queued++; window.__queued = this.queued; window.__lastQueueArgs = args; return Promise.resolve(); },
  extensionManager: { registerSidebarTab(t) { window.__tab = t; } },
};
window.app = app;
