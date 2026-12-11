// Host-event helpers. A frontend (or a test stub) without dispatchEvent must not stop the UI from mounting.
import assert from "node:assert/strict";
import { installPreviewFilter, installStatus, installExecutedRouter, eventNodeId } from "../web/core/events.js";

// 1. a minimal api object (fetchApi + addEventListener only) is accepted, not crashed on
{
  const api = { fetchApi: async () => ({}), addEventListener() {} };
  assert.doesNotThrow(() => installPreviewFilter(api, () => true));
  assert.equal(api.__apexPreviewFilter, undefined, "nothing is installed when the host cannot dispatch");
  assert.doesNotThrow(() => installStatus(api, () => null, () => {}));
  assert.equal(api.__apexStatus, true);
}

// 2. a real EventTarget host gets the filter, and APEX image lists are renamed
{
  const api = new EventTarget();
  api.dispatchCustomEvent = (type, detail) => api.dispatchEvent(new CustomEvent(type, { detail }));
  installPreviewFilter(api, (id) => id === "7");
  let seen = null;
  api.addEventListener("executed", (e) => { seen = e.detail.output; });
  api.dispatchCustomEvent("executed", { node: "7", output: { images: [{ filename: "a.png" }], text: ["x"] } });
  assert.deepEqual(Object.keys(seen).sort(), ["apex_images", "text"]);
  api.dispatchCustomEvent("executed", { node: "8", output: { images: [{ filename: "b.png" }] } });
  assert.deepEqual(Object.keys(seen), ["images"], "another node's output is left alone");
}

// 3. expanded node ids map to their display node
assert.equal(eventNodeId({ display_node: "12.0.3" }), "12");
assert.equal(eventNodeId({ node: "4" }), "4");
assert.equal(eventNodeId({}), null);
// 4. a partial run: the compare node's `executed` event (expanded id "2.0.1") reaches the stage card "2" directly
{
  const api = new EventTarget();
  api.dispatchCustomEvent = (type, detail) => api.dispatchEvent(new CustomEvent(type, { detail }));
  let got = null;
  installExecutedRouter(api, (id) => (id === "2" ? { handleExecuted: (m) => { got = m; } } : null));
  api.dispatchCustomEvent("executed", {
    node: "2.0.1", display_node: "2",
    output: { apex_a_images: [{ filename: "after.png" }], apex_b_images: [{ filename: "before.png" }] },
  });
  assert.equal(got.apex_a_images[0].filename, "after.png");
  assert.equal(got.apex_b_images[0].filename, "before.png");
  // an unknown node is ignored, and installing twice routes once
  got = null;
  api.dispatchCustomEvent("executed", { node: "9", output: { apex_a_images: [{ filename: "x.png" }] } });
  assert.equal(got, null);
  installExecutedRouter(api, () => { throw new Error("second install must be a no-op"); });
  api.dispatchCustomEvent("executed", { node: "2", output: { apex_a_images: [{ filename: "y.png" }] } });
  assert.equal(got.apex_a_images[0].filename, "y.png");
}

console.log("events: all tests passed");
