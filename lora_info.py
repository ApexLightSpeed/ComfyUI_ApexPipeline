"""APEX LoRA info: the real name of each LoRA file, and its trigger words.

A download is named after nothing you recognise (`verite_realism.safetensors` may really be "Krea 2 NSFW v5" on
Civitai). This module reads what the file itself says (safetensors metadata), then asks Civitai about the file's
SHA-256. The answer is cached beside the library data, so a lookup happens once per file.

VISUAL ONLY. Nothing here renames, moves or rewrites a LoRA file, and nothing here changes a workflow: the LoRA stack
still stores and sends the exact file name ComfyUI lists. The real name is a label the interface shows.

Routes under /apex/loras/*. A missing network, a missing file or an unknown hash is never an error you see: the card
keeps the file name and says why.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import struct
import threading
import time
import urllib.request

try:                        # loaded as part of the package (ComfyUI)
    from .apex_paths import apex_dir
except ImportError:         # loaded as a standalone file by the offline tests
    import importlib.util as _ilu
    _spec = _ilu.spec_from_file_location("apex_paths", os.path.join(os.path.dirname(os.path.abspath(__file__)), "apex_paths.py"))
    _paths = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_paths)
    apex_dir = _paths.apex_dir

log = logging.getLogger("APEX")

CIVITAI_API = (os.environ.get("APEX_CIVITAI_API") or "https://civitai.com/api/v1").rstrip("/")
STORE_VERSION = 1
PAUSE_BETWEEN_LOOKUPS = float(os.environ.get("APEX_LORA_PAUSE", "0.7"))   # Civitai is a free service: be polite
MAX_HASH_BYTES = 4 * 1024 * 1024 * 1024                                    # refuse to hash absurd files
HEADER_LIMIT = 32 * 1024 * 1024
_LOCK = threading.RLock()

JOB = {"running": False, "total": 0, "done": 0, "found": 0, "missing": 0, "errors": 0,
       "current": "", "message": "", "finished": 0, "cancel": False}


# --------------------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------------------
def _apex_dir():
    """The same data folder the library uses, resolved by `apex_paths`."""
    return apex_dir()


def _store_path():
    return os.path.join(_apex_dir(), "loras.json")


def _store_load():
    try:
        with open(_store_path(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        data = {}
    except Exception as error:      # a corrupt file must never break the LoRA stack
        log.warning("could not read the LoRA info store: %s", error)
        data = {}
    if not isinstance(data, dict):
        data = {}
    if not isinstance(data.get("items"), dict):
        data["items"] = {}
    data["version"] = STORE_VERSION
    return data


def _store_save(data):
    path = _store_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def installed():
    """Every LoRA ComfyUI can see, as the exact strings it uses (folder/file.safetensors)."""
    try:
        import folder_paths
        return [str(n) for n in folder_paths.get_filename_list("loras")]
    except Exception:
        return []


def full_path(name):
    try:
        import folder_paths
        return folder_paths.get_full_path("loras", name)
    except Exception:
        return None


def _rel(name):
    return str(name or "").replace("\\", "/").strip().lstrip("/")


def _dedupe(values, limit):
    out = []
    seen = set()
    for value in values or []:
        text = str(value or "").strip()
        key = text.lower()
        if text and key not in seen:
            seen.add(key)
            out.append(text[:120])
        if len(out) >= limit:
            break
    return out


# --------------------------------------------------------------------------------------
# what the file itself says
# --------------------------------------------------------------------------------------
def read_header(path):
    """The safetensors `__metadata__` block: {key: string}. {} if the file is not readable or not safetensors."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read(8)
            if len(raw) < 8:
                return {}
            (size,) = struct.unpack("<Q", raw)
            if size <= 1 or size > HEADER_LIMIT:
                return {}
            head = fh.read(size)
        parsed = json.loads(head.decode("utf-8"))
    except Exception:
        return {}
    meta = parsed.get("__metadata__") if isinstance(parsed, dict) else None
    return meta if isinstance(meta, dict) else {}


_META_TITLE_KEYS = ("modelspec.title", "ss_output_name", "ss_model_name", "modelspec.name", "title")


def meta_title(meta):
    for key in _META_TITLE_KEYS:
        value = (meta or {}).get(key)
        if isinstance(value, str) and value.strip():
            # some trainers write a whole path here; keep the last part
            return value.strip().replace("\\", "/").rsplit("/", 1)[-1][:120]
    return ""


def meta_words(meta):
    """Training tags, most used first. A guess: the real trigger words come from Civitai when it knows the file."""
    meta = meta or {}
    counts = {}
    raw = meta.get("ss_tag_frequency")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raw = None
    if isinstance(raw, dict):
        for bucket in raw.values():
            if not isinstance(bucket, dict):
                continue
            for tag, many in bucket.items():
                try:
                    many = int(many)
                except (TypeError, ValueError):
                    many = 1
                text = str(tag).strip()
                if text:
                    counts[text] = counts.get(text, 0) + many
    ordered = [tag for tag, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))]
    for key in ("modelspec.trigger_phrase", "ss_trigger_words"):
        value = meta.get(key)
        if isinstance(value, str) and value.strip():
            ordered = [part.strip() for part in value.split(",")] + ordered
    return _dedupe(ordered, 24)


def sha256_file(path):
    digest = hashlib.sha256()
    total = 0
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            total += len(block)
            if total > MAX_HASH_BYTES:
                raise ValueError("file is too large to identify")
            digest.update(block)
    return digest.hexdigest()


# --------------------------------------------------------------------------------------
# Civitai
# --------------------------------------------------------------------------------------
def lookup_hash(sha):
    """-> {found, model, version, base, type, words, url}. Raises on a network problem; {} on 404."""
    if not sha:
        return {}
    request = urllib.request.Request(
        f"{CIVITAI_API}/model-versions/by-hash/{sha}",
        headers={"User-Agent": "APEX-LoRA-info/1.0 (+ComfyUI custom node)", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        body = response.read(2 * 1024 * 1024)
    try:
        data = json.loads(body.decode("utf-8"))
    except Exception:
        return {}
    if not isinstance(data, dict) or not (data.get("model") or data.get("name")):
        return {}
    model = data.get("model") if isinstance(data.get("model"), dict) else {}
    words = _dedupe(data.get("trainedWords") or [], 32)
    model_id, version_id = model.get("id"), data.get("id")
    url = ""
    if model_id:
        url = f"https://civitai.com/models/{model_id}" + (f"?modelVersionId={version_id}" if version_id else "")
    return {"found": True, "model": str(model.get("name") or "")[:160], "version": str(data.get("name") or "")[:80],
            "base": str(data.get("baseModel") or "")[:40], "type": str(model.get("type") or "")[:20],
            "words": words, "url": url}


def _looks_like_404(error):
    return getattr(error, "code", None) == 404


# --------------------------------------------------------------------------------------
# one LoRA
# --------------------------------------------------------------------------------------
def identify(name, force=False):
    """Read the file, hash it, ask Civitai, and remember the answer. Returns the stored item. Raises only when the
    file itself is not there; a failed lookup is stored as an `error` and tried again next time."""
    rel = _rel(name)
    path = full_path(rel)
    if not path or not os.path.isfile(path):
        raise LookupError(f"{rel}: not in your loras folders")
    stat = os.stat(path)
    with _LOCK:
        data = _store_load()
        item = dict(data["items"].get(rel) or {})
    if item.get("size") != stat.st_size or item.get("mtime") != stat.st_mtime:
        item = {"file": rel, "size": stat.st_size, "mtime": stat.st_mtime}      # the file changed: start again
    if not item.get("sha256"):
        item["sha256"] = sha256_file(path)
    if not item.get("meta"):
        header = read_header(path)
        item["meta"] = {"title": meta_title(header), "words": meta_words(header)}
    item.pop("error", None)
    if force or not item.get("checked"):
        try:
            found = lookup_hash(item.get("sha256"))
            item["civitai"] = found
        except Exception as error:
            if _looks_like_404(error):
                item["civitai"] = {}             # Civitai does not host it: a real answer, do not ask again
            else:
                item["error"] = "Could not reach Civitai: " + _short(error)
                _store_put(item)
                raise
        item["checked"] = time.time()
    item.setdefault("words", {})
    _store_put(item)
    return item


def _short(error):
    text = str(error) or error.__class__.__name__
    return text[:160]


def _store_put(item):
    with _LOCK:
        data = _store_load()
        data["items"][_rel(item.get("file"))] = item
        _store_save(data)


def public(item):
    civitai = item.get("civitai") or {}
    meta = item.get("meta") or {}
    label = ""
    if civitai.get("model"):
        label = civitai["model"] + (f" · {civitai['version']}" if civitai.get("version") else "")
    elif meta.get("title"):
        label = meta["title"]
    words = item.get("words")
    mine = (words.get("mine") or []) if isinstance(words, dict) else []
    return {
        "file": item.get("file", ""),
        "label": label,
        "base": civitai.get("base", ""),
        "url": civitai.get("url", ""),
        "kind": civitai.get("type", ""),
        "on_civitai": bool(civitai.get("found")),
        "confirmed": civitai.get("words") or [],
        "guessed": (meta.get("words") or []) if not civitai.get("found") else [],
        "mine": mine,
        "checked": item.get("checked", 0),
        "error": item.get("error", ""),
    }


def state():
    with _LOCK:
        data = _store_load()
        items = {rel: public(item) for rel, item in data["items"].items() if isinstance(item, dict)}
    return {"items": items, "job": dict(JOB), "installed": installed()}


def save_words(name, words):
    """Your own trigger words for a LoRA. Kept with the LoRA, not in the workflow."""
    rel = _rel(name)
    if not rel:
        raise ValueError("unknown LoRA")
    mine = _dedupe(words or [], 40)
    with _LOCK:
        data = _store_load()
        item = dict(data["items"].get(rel) or {"file": rel})
        item.setdefault("words", {})["mine"] = mine
        data["items"][rel] = item
        _store_save(data)
    return public(item)


def forget(files=None):
    """Revert Identify: forget the Civitai answer and what the file header said, for the named files (all when none are
    named). Your own trigger words stay. The file name is shown again, and Identify can be run again at any time."""
    with _LOCK:
        data = _store_load()
        names = [_rel(n) for n in (files or []) if str(n or "").strip()] or list(data["items"])
        forgotten = 0
        for name in names:
            item = data["items"].get(name)
            if not isinstance(item, dict):
                continue
            for key in ("civitai", "meta", "checked", "error"):
                item.pop(key, None)
            words = item.get("words") if isinstance(item.get("words"), dict) else {}
            item["words"] = {"mine": words.get("mine") or []}
            forgotten += 1
        if forgotten:
            _store_save(data)
    return {"forgotten": forgotten, "items": state()["items"]}


# --------------------------------------------------------------------------------------
# the Identify job (one at a time, in a background thread)
# --------------------------------------------------------------------------------------
def start(files=None, force=False):
    with _LOCK:
        if JOB.get("running"):
            return {"job": dict(JOB), "items": state()["items"]}
        names = [_rel(n) for n in (files or []) if str(n or "").strip()]
        if not names:
            names = installed()
        # already asked Civitai once and the file has not changed: skip it, unless forced
        with _LOCK:
            data = _store_load()
        if not force:
            todo = []
            for name in names:
                item = data["items"].get(name) or {}
                path = full_path(name)
                try:
                    stat = os.stat(path) if path else None
                except OSError:
                    stat = None
                current = stat and item.get("size") == stat.st_size and item.get("mtime") == stat.st_mtime
                if current and item.get("checked"):
                    continue
                todo.append(name)
            names = todo
        JOB.update(running=True, total=len(names), done=0, found=0, missing=0, errors=0,
                   current="", message="", finished=0, cancel=False)
    if not names:
        with _LOCK:
            JOB.update(running=False, message="Every LoRA has already been identified.")
        return {"job": dict(JOB), "items": state()["items"]}
    threading.Thread(target=_work, args=(names, bool(force)), daemon=True).start()
    return {"job": dict(JOB), "items": state()["items"]}


def cancel():
    with _LOCK:
        JOB["cancel"] = True
    return dict(JOB)


def _work(names, force):
    failures = 0
    try:
        for name in names:
            if JOB.get("cancel"):
                break
            JOB["current"] = name
            try:
                item = identify(name, force=force)
            except Exception as error:
                failures += 1
                JOB["errors"] += 1
                JOB["message"] = f"{name}: {_short(error)}"
                if failures >= 3:
                    JOB["message"] = ("Stopped after 3 failed lookups in a row (the last one: "
                                      f"{_short(error)}). Check your connection and press Identify again.")
                    break
            else:
                failures = 0
                if (item.get("civitai") or {}).get("found"):
                    JOB["found"] += 1
                else:
                    JOB["missing"] += 1
            finally:
                JOB["done"] += 1
            time.sleep(max(0.0, PAUSE_BETWEEN_LOOKUPS))
    finally:
        with _LOCK:
            JOB["running"] = False
            JOB["current"] = ""
            JOB["finished"] = time.time()
            if not JOB.get("cancel") and not JOB["message"]:
                JOB["message"] = (f"Identified {JOB['found']} of {JOB['total']} on Civitai, "
                                  f"{JOB['missing']} not listed there (they keep their file name).")
            if JOB["errors"] and "Stopped" not in JOB["message"]:
                JOB["message"] += f" {JOB['errors']} could not be looked up."
            JOB["cancel"] = False


# --------------------------------------------------------------------------------------
# HTTP routes
# --------------------------------------------------------------------------------------
def _register_routes():
    from aiohttp import web
    from server import PromptServer
    routes = PromptServer.instance.routes
    P = "/apex/loras"

    async def body(request):
        try:
            return await request.json()
        except Exception:
            return {}

    def guard(fn):
        async def wrapper(request):
            try:
                return await fn(request)
            except ValueError as error:
                return web.json_response({"error": str(error)}, status=400)
            except Exception as error:      # never a 500 page in the UI, but always leave the cause in the log
                log.exception("lora info error in %s (%s %s): %s: %s",
                              fn.__name__, request.method, request.path, type(error).__name__, error)
                return web.json_response({"error": str(error)}, status=500)
        wrapper.__name__ = fn.__name__
        return wrapper

    @routes.get(P + "/info")
    @guard
    async def info_get(request):
        return web.json_response(state())

    @routes.post(P + "/identify")
    @guard
    async def identify_post(request):
        data = await body(request)
        return web.json_response(start(data.get("files"), force=bool(data.get("force"))))

    @routes.post(P + "/identify/cancel")
    @guard
    async def identify_cancel(request):
        return web.json_response({"job": cancel()})

    @routes.post(P + "/words")
    @guard
    async def words_post(request):
        data = await body(request)
        return web.json_response(save_words(data.get("file"), data.get("words") or []))

    @routes.post(P + "/forget")
    @guard
    async def forget_post(request):
        return web.json_response(forget((await body(request)).get("files")))


try:
    _register_routes()
except Exception as _error:     # pragma: no cover - routes are optional, the nodes must still load
    log.warning("LoRA info routes unavailable: %s", _error)
