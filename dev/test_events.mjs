// Host-event helpers. A frontend (or a test stub) without dispatchEvent must not stop the UI from mounting.
import assert from "node:assert/strict";
import { installPreviewFilter, installStatus, eventNodeId } from "../web/core/events.js";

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
console.log("events: all tests passed");
