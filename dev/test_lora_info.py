"""Offline tests for the LoRA info backend: safetensors metadata, Civitai lookup by hash, saved trigger words, the job.

A local stand-in Civitai server answers by SHA-256, so this runs with no network and no ComfyUI.
"""
import hashlib, json, os, struct, sys, tempfile, threading, types, importlib.util
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

tmp = tempfile.mkdtemp()
loras = os.path.join(tmp, "loras"); user = os.path.join(tmp, "user")
os.makedirs(os.path.join(loras, "style")); os.makedirs(user)

def write_lora(rel, meta, body):
    head = json.dumps({"__metadata__": meta}).encode("utf-8")
    with open(os.path.join(loras, *rel.split("/")), "wb") as fh:
        fh.write(struct.pack("<Q", len(head)) + head + body)

write_lora("verite_realism.safetensors", {"ss_tag_frequency": json.dumps({"d": {"vrt style": 9, "film grain": 4}})}, b"A" * 400)
write_lora("style/detail.safetensors", {"modelspec.title": "Detail Pro"}, b"B" * 300)
write_lora("unknown.safetensors", {}, b"C" * 200)
write_lora("plain.ckpt", {}, b"D" * 100)          # not safetensors: no metadata, must not break anything
NAMES = sorted(["verite_realism.safetensors", "style/detail.safetensors", "unknown.safetensors", "plain.ckpt"])

sha = lambda rel: hashlib.sha256(open(os.path.join(loras, *rel.split("/")), "rb").read()).hexdigest()
MODE = {"fail": None}                              # None = normal, "500" = broken server, "down" = refused

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        prefix = "/api/v1/model-versions/by-hash/"
        if MODE["fail"] == "500":
            self.send_response(500); self.end_headers(); return
        if not self.path.startswith(prefix):
            self.send_response(404); self.end_headers(); return
        digest = self.path[len(prefix):]
        if digest == sha("verite_realism.safetensors"):
            body = {"id": 3441098, "name": "v5", "baseModel": "Krea 2", "trainedWords": ["vrt style, film grain", "portrait"],
                    "model": {"id": 3027606, "name": "Krea 2 NSFW", "type": "LORA"}}
            data = json.dumps(body).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data); return
        self.send_response(404); self.end_headers()

server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
API = f"http://127.0.0.1:{server.server_address[1]}/api/v1"

fp = types.ModuleType("folder_paths")
fp.get_user_directory = lambda: user
fp.get_filename_list = lambda kind: list(NAMES) if kind == "loras" else []
fp.get_full_path = lambda kind, name: os.path.join(loras, *name.split("/")) if kind == "loras" else None
sys.modules["folder_paths"] = fp
sys.modules["server"] = types.ModuleType("server")        # routes are optional

os.environ["APEX_CIVITAI_API"] = API
spec = importlib.util.spec_from_file_location("lora_info", Path(__file__).resolve().parents[1] / "lora_info.py")
li = importlib.util.module_from_spec(spec); spec.loader.exec_module(li)
li.PAUSE_BETWEEN_LOOKUPS = 0.0

# --- what the file itself says ---------------------------------------------------------------------------------
header = li.read_header(os.path.join(loras, "verite_realism.safetensors"))
assert li.meta_title(header) == "" and li.meta_words(header) == ["vrt style", "film grain"], header
assert li.meta_title(li.read_header(os.path.join(loras, "style", "detail.safetensors"))) == "Detail Pro"
assert li.read_header(os.path.join(loras, "plain.ckpt")) == {} and li.read_header("/nope/x.safetensors") == {}

# --- identify: the file name in the stack stays, the label is the real Civitai name ------------------------------
before = sorted(os.listdir(loras))
item = li.identify("verite_realism.safetensors")
assert item["civitai"]["model"] == "Krea 2 NSFW" and item["civitai"]["version"] == "v5", item
pub = li.public(item)
assert pub["label"] == "Krea 2 NSFW · v5" and pub["on_civitai"] is True and pub["base"] == "Krea 2", pub
assert pub["confirmed"] == ["vrt style, film grain", "portrait"] and pub["guessed"] == [], pub
assert pub["file"] == "verite_realism.safetensors" and item["sha256"] == sha("verite_realism.safetensors")
assert sorted(os.listdir(loras)) == before, "identify must never rename or move a file"
assert li.identify("style\\detail.safetensors")["civitai"] == {}          # a backslash name finds the same file
assert li.state()["items"]["style/detail.safetensors"]["label"] == "Detail Pro"    # the file's own title is the fallback
assert li.state()["items"]["style/detail.safetensors"]["guessed"] == []
li.identify("unknown.safetensors")                                         # Civitai does not host it
assert li.state()["items"]["unknown.safetensors"]["label"] == "" and li.state()["installed"] == NAMES
try:
    li.identify("missing.safetensors"); raise SystemExit("a missing file must raise")
except LookupError:
    pass

# a 404 is an answer: it is remembered, so the next Identify does not ask again
assert li.state()["items"]["unknown.safetensors"]["checked"] > 0

# --- trigger words you save yourself ---------------------------------------------------------------------------
saved = li.save_words("verite_realism.safetensors", ["my token", "second one", "my token "])
assert saved["mine"] == ["my token", "second one"], saved
assert li.state()["items"]["verite_realism.safetensors"]["mine"] == ["my token", "second one"]
assert li.save_words("unknown.safetensors", [])["mine"] == []

# --- revert Identify: Civitai's answer goes, your own words stay ------------------------------------------------
reverted = li.forget(["verite_realism.safetensors"])
assert reverted["forgotten"] == 1, reverted
item = li.state()["items"]["verite_realism.safetensors"]
assert item["label"] == "" and item["on_civitai"] is False and item["checked"] == 0, item
assert item["mine"] == ["my token", "second one"], item          # your own words are not Identify's to remove
assert li.identify("verite_realism.safetensors")["civitai"]["model"] == "Krea 2 NSFW"   # Identify again works
reverted = li.forget()                                             # no file names = every LoRA
assert reverted["forgotten"] == 3 and all(i["label"] == "" for i in li.state()["items"].values()), reverted

# --- a broken server is not a crash: the error is kept, and the retry works ---------------------------------------
MODE["fail"] = "500"
try:
    li.identify("plain.ckpt"); raise SystemExit("a 500 must raise")
except Exception as error:
    assert "Could not reach Civitai" in li.state()["items"]["plain.ckpt"]["error"], error
MODE["fail"] = None
li.identify("plain.ckpt")
assert li.state()["items"]["plain.ckpt"]["error"] == "" and li.state()["items"]["plain.ckpt"]["on_civitai"] is False

# --- the job: 3 failures in a row stop it, and it says so -------------------------------------------------------
MODE["fail"] = "500"
res = li.start(force=True)
assert res["job"]["running"] is True and res["job"]["total"] == 4, res["job"]
for _ in range(200):
    if not li.JOB["running"]: break
    threading.Event().wait(0.02)
assert li.JOB["done"] == 3 and li.JOB["errors"] == 3, dict(li.JOB)
assert "Stopped after 3 failed lookups" in li.JOB["message"] and li.JOB["total"] == 4, li.JOB

MODE["fail"] = None
li.start(force=True)
for _ in range(400):
    if not li.JOB["running"]: break
    threading.Event().wait(0.02)
assert (li.JOB["found"], li.JOB["missing"], li.JOB["errors"]) == (1, 3, 0), dict(li.JOB)
assert li.JOB["message"] == "Identified 1 of 4 on Civitai, 3 not listed there (they keep their file name).", li.JOB["message"]
assert li.JOB["current"] == "" and li.JOB["finished"] > 0

# nothing left to ask: a normal run does no work at all
res = li.start()
assert res["job"]["total"] == 0 and res["job"]["message"] == "Every LoRA has already been identified.", res["job"]
assert res["job"]["running"] is False

# the state survives a restart
li2 = importlib.util.module_from_spec(spec); spec.loader.exec_module(li2)
assert li2.state()["items"]["verite_realism.safetensors"]["label"] == "Krea 2 NSFW · v5"
assert li2.state()["items"]["verite_realism.safetensors"]["mine"] == ["my token", "second one"]

# a corrupt store never breaks the stack
open(li._store_path(), "w").write("{ not json")
assert li.state()["items"] == {} and li.save_words("verite_realism.safetensors", ["x"])["mine"] == ["x"]

server.shutdown()
print("lora_info: all tests passed")
