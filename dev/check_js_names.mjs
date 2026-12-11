// Finds names that are used but never declared or imported (a typo or a missing import passes `node --check` and then crashes in the browser).
// Usage: node dev/check_js_names.mjs web/*.js web/core/*.js
// Needs acorn + acorn-walk. They are found in <repo>/node_modules (npm install --no-save acorn acorn-walk); set ACORN /
// ACORN_WALK to the two .mjs files to use another copy. If they are missing this exits with an error: it never skips.
import fs from "fs";
import path from "path";
import { pathToFileURL, fileURLToPath } from "url";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
async function load(label, envName, relative) {
  const file = process.env[envName] ? path.resolve(process.env[envName]) : path.join(repoRoot, "node_modules", ...relative);
  if (!fs.existsSync(file)) {
    console.error(`check_js_names: cannot find ${label} at ${file}\n` +
      `Run: npm install --no-save acorn acorn-walk   (or set ${envName} to the file)`);
    process.exit(2);
  }
  return import(pathToFileURL(file).href);   // a URL, so a Windows path like C:\\... works too
}
const acorn = await load("acorn", "ACORN", ["acorn", "dist", "acorn.mjs"]);
const walk = await load("acorn-walk", "ACORN_WALK", ["acorn-walk", "dist", "walk.mjs"]);

const GLOBALS = new Set(["window","document","console","Math","JSON","Object","Array","String","Number","Boolean","Promise","Map","Set","WeakMap","WeakSet","Symbol","Date","Error","TypeError","RegExp","URL","Blob","Image","FileReader","FormData","AbortController","ResizeObserver","MutationObserver","IntersectionObserver","requestAnimationFrame","cancelAnimationFrame","setTimeout","clearTimeout","setInterval","clearInterval","navigator","location","localStorage","sessionStorage","fetch","Infinity","NaN","undefined","parseInt","parseFloat","isNaN","isFinite","encodeURIComponent","decodeURIComponent","CustomEvent","Event","KeyboardEvent","getComputedStyle","performance","queueMicrotask","globalThis","structuredClone","DOMParser","Uint8Array","ArrayBuffer","TextDecoder","TextEncoder","atob","btoa","CSS","HTMLElement","Node","arguments","self","alert","confirm","prompt","Intl","Proxy","Reflect","BigInt","createImageBitmap","OffscreenCanvas","DOMRect","PointerEvent","MouseEvent","File","Response","Request","Headers","XMLHttpRequest","EventTarget","WebSocket","matchMedia","screen","history","crypto","DataTransfer","ClipboardItem","Worker","URLSearchParams","Element","WheelEvent"]);
const files = process.argv.slice(2);
let bad = 0;
for (const f of files) {
  const src = fs.readFileSync(f, "utf8");
  let ast;
  try { ast = acorn.parse(src, { ecmaVersion: "latest", sourceType: "module", locations: true }); }
  catch (e) { console.log(`${f}: PARSE ERROR ${e.message}`); bad++; continue; }
  const declared = new Set();
  const addPattern = (p) => {
    if (!p) return;
    if (p.type === "Identifier") declared.add(p.name);
    else if (p.type === "ObjectPattern") p.properties.forEach((q) => addPattern(q.type === "RestElement" ? q.argument : q.value));
    else if (p.type === "ArrayPattern") p.elements.forEach(addPattern);
    else if (p.type === "AssignmentPattern") addPattern(p.left);
    else if (p.type === "RestElement") addPattern(p.argument);
  };
  walk.full(ast, (n) => {
    if (n.type === "ImportSpecifier" || n.type === "ImportDefaultSpecifier" || n.type === "ImportNamespaceSpecifier") declared.add(n.local.name);
    if (n.type === "FunctionDeclaration" || n.type === "ClassDeclaration") { if (n.id) declared.add(n.id.name); }
    if (n.type === "FunctionDeclaration" || n.type === "FunctionExpression" || n.type === "ArrowFunctionExpression") { n.params.forEach(addPattern); if (n.type === "FunctionExpression" && n.id) declared.add(n.id.name); }
    if (n.type === "VariableDeclarator") addPattern(n.id);
    if (n.type === "CatchClause") addPattern(n.param);
    if (n.type === "ClassExpression" && n.id) declared.add(n.id.name);
  });
  const missing = new Map();
  walk.ancestor(ast, {
    Identifier(node, _s, anc) {
      const parent = anc[anc.length - 2];
      if (!parent) return;
      if (parent.type === "MemberExpression" && parent.property === node && !parent.computed) return;
      if ((parent.type === "Property" || parent.type === "PropertyDefinition" || parent.type === "MethodDefinition") && parent.key === node && !parent.computed) { if (!(parent.type === "Property" && parent.shorthand && parent.value === node)) return; }
      if (parent.type === "LabeledStatement" || parent.type === "BreakStatement" || parent.type === "ContinueStatement") return;
      if (parent.type === "ExportSpecifier" || parent.type === "ImportSpecifier" ) return;
      if (declared.has(node.name) || GLOBALS.has(node.name)) return;
      if (!missing.has(node.name)) missing.set(node.name, node.loc.start.line);
    },
  });
  if (missing.size) { bad++; console.log(`${f}: UNDEFINED -> ${[...missing].map(([k, v]) => `${k} (line ${v})`).join(", ")}`); }
  else console.log(`${f}: ok`);
}
process.exit(bad ? 1 : 0);
