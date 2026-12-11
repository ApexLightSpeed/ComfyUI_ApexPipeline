"""APEX Library: prompt library, rating/score collector, collections and Elo duels.

Pure-Python storage + HTTP routes under /apex/library/*. Nothing here touches generation, so it cannot
affect the speed or output of Lonecatone's nodes. Everything lives in <ComfyUI user dir>/apex/.

Images are NOT copied or moved: the gallery indexes ComfyUI's output folder in place. Ratings, tags,
collections and Elo scores are stored beside it, keyed by the image's path inside the output folder.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import math
import os
import re
import tempfile
import threading
import time
import uuid

from PIL import Image

try:                        # loaded as part of the package (ComfyUI)
    from .apex_paths import apex_dir
except ImportError:         # loaded as a standalone file by the offline tests
    import importlib.util as _ilu
    _spec = _ilu.spec_from_file_location("apex_paths", os.path.join(os.path.dirname(os.path.abspath(__file__)), "apex_paths.py"))
    _paths = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_paths)
    apex_dir = _paths.apex_dir

log = logging.getLogger("APEX")

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
META_VERSION = 3   # bump when read_image_meta learns something new: older index entries are re-read once
ELO_START, ELO_K = 1000.0, 32.0
SCAN_MIN_INTERVAL = 2.0   # seconds between two walks of the output folder, however many requests arrive
_LOCK = threading.RLock()
_last_scan = [0.0]


# --------------------------------------------------------------------------------------
# locations
# --------------------------------------------------------------------------------------
def _dirs():
    import folder_paths
    base = apex_dir()
    os.makedirs(os.path.join(base, "thumbs"), exist_ok=True)
    return base, folder_paths.get_output_directory()


def _read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default
    except Exception as error:  # a corrupt file must never break the UI: keep a copy and start fresh
        try:
            os.replace(path, path + f".broken-{int(time.time())}")
        except OSError:
            pass
        log.warning("could not read %s: %s", path, error)
        return default


def _write_json(path, data):
    """Write the whole file in one step. A reader never sees half a file, and a failed write leaves the old one alone.
    The temp name is unique, so two writers on one path cannot write into each other's file."""
    folder = os.path.dirname(path) or "."
    handle, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


class Store:
    """JSON-file store with an in-memory copy. One instance per kind (prompts / ratings / index)."""

    def __init__(self, filename, default_factory):
        self.filename, self.default_factory, self.data = filename, default_factory, None

    def _path(self):
        return os.path.join(_dirs()[0], self.filename)

    def load(self):
        with _LOCK:
            if self.data is None:
                self.data = _read_json(self._path(), self.default_factory())
            return self.data

    def save(self):
        with _LOCK:
            _write_json(self._path(), self.data)


PROMPTS = Store("prompts.json", lambda: {"prompts": {}, "folders": []})
RATINGS = Store("ratings.json", lambda: {"images": {}, "collections": {}})
INDEX = Store("index.json", lambda: {"files": {}})


# --------------------------------------------------------------------------------------
# prompt library
# --------------------------------------------------------------------------------------
def _clean_tags(tags):
    out = []
    for t in tags or []:
        t = str(t).strip().lstrip("#")
        if t and t.lower() not in [x.lower() for x in out]:
            out.append(t[:40])
    return out[:30]


def prompt_save(body):
    data = PROMPTS.load()
    with _LOCK:
        pid = str(body.get("id") or uuid.uuid4().hex[:12])
        old = data["prompts"].get(pid, {})
        text = str(body.get("text", old.get("text", "")))
        title = str(body.get("title") or old.get("title") or (text.strip().split("\n")[0][:48] or "Untitled"))
        folder = str(body.get("folder", old.get("folder", "")) or "")
        item = {
            "id": pid, "title": title[:120], "text": text, "negative": str(body.get("negative", old.get("negative", ""))),
            "folder": folder[:60], "tags": _clean_tags(body.get("tags", old.get("tags"))),
            "favorite": bool(body.get("favorite", old.get("favorite", False))),
            "notes": str(body.get("notes", old.get("notes", "")))[:2000],
            "uses": int(old.get("uses", 0)), "last_used": old.get("last_used", 0),
            "created": old.get("created", time.time()), "updated": time.time(),
            "source_image": body.get("source_image", old.get("source_image", "")),
        }
        data["prompts"][pid] = item
        if folder and folder not in data["folders"]:
            data["folders"].append(folder)
        PROMPTS.save()
    return item


def prompt_delete(pid):
    data = PROMPTS.load()
    with _LOCK:
        gone = data["prompts"].pop(pid, None)
        PROMPTS.save()
    return gone is not None


def prompt_use(pid):
    data = PROMPTS.load()
    with _LOCK:
        item = data["prompts"].get(pid)
        if item:
            item["uses"] = int(item.get("uses", 0)) + 1
            item["last_used"] = time.time()
            PROMPTS.save()
    return item


def prompt_import(items):
    count = 0
    for raw in items or []:
        if isinstance(raw, dict) and str(raw.get("text", "")).strip():
            raw = dict(raw)
            raw.pop("id", None)   # always a fresh id: importing twice never overwrites
            prompt_save(raw)
            count += 1
    return count


def folder_add(name):
    data = PROMPTS.load()
    name = str(name).strip()[:60]
    with _LOCK:
        if name and name not in data["folders"]:
            data["folders"].append(name)
            PROMPTS.save()
    return data["folders"]


def folder_delete(name):
    data = PROMPTS.load()
    with _LOCK:
        if name in data["folders"]:
            data["folders"].remove(name)
        for p in data["prompts"].values():
            if p.get("folder") == name:
                p["folder"] = ""
        PROMPTS.save()
    return data["folders"]


# --------------------------------------------------------------------------------------
# image metadata (read what Lonecatone's LC Save Image / ComfyUI wrote into the file)
# --------------------------------------------------------------------------------------
_PARAM_KEYS = re.compile(r"(?:^|, )(Steps|Sampler|Scheduler|CFG scale|Seed|Size|Model|Denoising strength|Model hash)\s*:\s*")


def _whole(text):
    return int(float(text))


def _number(value, cast, default=None):
    """`value` read as `cast(number)`, or `default` when it is missing or unreadable. One bad value (a fractional
    step count, a hand-edited field) must never throw the rest of the metadata block away."""
    text = re.sub(r"[^0-9.\-]", "", str(value if value is not None else ""))
    if not re.search(r"\d", text):
        return default
    try:
        return cast(text)
    except (TypeError, ValueError):
        return default


def parse_parameters(text):
    """Civitai/A1111-style block: `prompt\\nNegative prompt: ...\\nSteps: 12, Sampler: euler, ...`."""
    out = {"prompt": "", "negative": "", "seed": None, "steps": None, "cfg": None, "sampler": "", "scheduler": "",
           "size": "", "model": "", "loras": [], "lora_rows": []}
    if not text:
        return out
    text = str(text)
    head, _, tail = text.partition("\nNegative prompt:")
    if not tail:
        m = re.search(r"\n(Steps:\s)", text)
        head, tail = (text[:m.start()], text[m.start():]) if m else (text, "")
        out["prompt"] = head.strip()
        settings = tail
    else:
        out["prompt"] = head.strip()
        neg, _, settings = tail.partition("\nSteps:")
        out["negative"] = neg.strip()
        settings = "Steps:" + settings if settings else ""
    pairs = {}
    pos = [(m.start(), m.end(), m.group(1)) for m in _PARAM_KEYS.finditer(settings)]
    for i, (s, e, key) in enumerate(pos):
        end = pos[i + 1][0] if i + 1 < len(pos) else len(settings)
        pairs[key] = settings[e:end].strip().rstrip(",")
    out["steps"] = _number(pairs.get("Steps"), int)
    out["cfg"] = _number(pairs.get("CFG scale"), float)
    out["seed"] = _number(pairs.get("Seed"), int)
    out["sampler"] = pairs.get("Sampler", "")
    out["scheduler"] = pairs.get("Scheduler", "")
    out["size"] = pairs.get("Size", "")
    out["model"] = pairs.get("Model", "")
    out["loras"] = sorted(set(re.findall(r"<lora:([^:>]+)", out["prompt"])))
    out["lora_rows"] = [{"file": name.strip(), "strength": _strength(strength)}
                        for name, strength in re.findall(r"<lora:([^:>]+)(?::([-+]?[0-9]*\.?[0-9]+))?", out["prompt"])]
    return out


def _strength(value, default=1.0):
    try:
        number = float(value)
        return number if number == number and abs(number) != float("inf") else default
    except (TypeError, ValueError):
        return default


def lora_rows_from_chunk(text):
    """Rows from the `lora_metadata` PNG chunk Lonecatone's LC Save Image writes: the LoRAs that were really applied,
    with the file name and strengths. -> [{"file", "name", "strength", "strength_clip"}]; [] if absent or unreadable."""
    try:
        rows = json.loads(text).get("loras", [])
    except Exception:
        return []
    out = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        file = str(row.get("file") or row.get("name") or "").strip()
        if not file:
            continue
        model = _strength(row.get("strength_model"))
        out.append({"file": file, "name": str(row.get("name") or file), "strength": model,
                    "strength_clip": _strength(row.get("strength_clip"), model)})
    return out


# The widget values worth restoring from the ComfyUI API graph that APEX Save / Canvas drafts embed in the PNG ("prompt" chunk).
APEX_CANVAS_KEYS = ("prompt", "negative_prompt", "lora_rows", "seed", "width", "height", "steps", "detailer_steps", "cfg",
                    "sampler_name", "scheduler", "speed_boost", "grow_at_step", "flow_shift")
APEX_STUDIO_KEYS = ("base_model", "goal", "model_file", "text_encoder", "vae", "speed_ups", "attention",
                    "fp16_accumulation", "step_cache", "torch_compile", "qwen21_cache", "clip_type", "spectrum")


def apex_settings_from_prompt(raw):
    """Exact APEX Studio + Canvas widget values from the API graph embedded in a PNG: {"canvas": {...}, "studio": {...}}.
    Only plain values are kept (a value that came from another node is a link, not a setting). {} if there is nothing."""
    try:
        graph = json.loads(raw)
    except Exception:
        return {}
    if not isinstance(graph, dict):
        return {}
    wanted = {"ApexCanvas": ("canvas", APEX_CANVAS_KEYS), "ApexStudio": ("studio", APEX_STUDIO_KEYS)}
    found = {}
    for node in graph.values():
        if not isinstance(node, dict) or node.get("class_type") not in wanted:
            continue
        group, keys = wanted[node["class_type"]]
        inputs = node.get("inputs")
        if group in found or not isinstance(inputs, dict):
            continue
        values = {k: inputs[k] for k in keys if k in inputs and isinstance(inputs[k], (str, int, float, bool))}
        if values:
            found[group] = values
    return found


def apex_lora_names(rows_json):
    """Names (no folder, no extension) of the LoRAs switched on in a Canvas lora_rows value, like <lora:name> tags."""
    try:
        rows = json.loads(rows_json) if isinstance(rows_json, str) else []
    except Exception:
        return []
    names = []
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and row.get("on", True) and row.get("lora"):
            names.append(re.sub(r"\.(safetensors|ckpt|pt|pth|bin)$", "", str(row["lora"]).replace("\\", "/").split("/")[-1], flags=re.I))
    return names


def read_image_meta(full_path):
    meta = {"w": 0, "h": 0}
    try:
        with Image.open(full_path) as im:
            meta["w"], meta["h"] = im.size
            text = im.info.get("parameters")
            if not text:  # fall back to the ComfyUI API prompt: pull the positive text of the first sampler
                raw = im.info.get("prompt")
                if raw:
                    try:
                        graph = json.loads(raw)
                        texts = [n["inputs"].get("text") or n["inputs"].get("prompt") or n["inputs"].get("string")
                                 for n in graph.values() if isinstance(n, dict)
                                 and isinstance(n.get("inputs"), dict)]
                        texts = [t for t in texts if isinstance(t, str) and t.strip()]
                        text = max(texts, key=len) if texts else ""
                    except Exception:
                        text = ""
            meta.update(parse_parameters(text))
            chunk = lora_rows_from_chunk(im.info.get("lora_metadata")) if im.info.get("lora_metadata") else []
            if chunk:
                meta["lora_rows"] = chunk
                meta["loras"] = sorted(set(meta.get("loras", [])) | {r["name"] for r in chunk})
            graph_raw = im.info.get("prompt")
            apex = apex_settings_from_prompt(graph_raw) if graph_raw else {}
            if apex:
                meta["apex"] = apex
                meta["loras"] = sorted(set(meta.get("loras", [])) | set(apex_lora_names((apex.get("canvas") or {}).get("lora_rows"))))
    except Exception as error:
        meta["error"] = str(error)[:120]
    return meta


# --------------------------------------------------------------------------------------
# gallery index
# --------------------------------------------------------------------------------------
def safe_rel(rel):
    """Relative path inside the output folder, or None if it would escape it."""
    _, out_dir = _dirs()
    rel = str(rel or "").replace("\\", "/").lstrip("/")
    full = os.path.realpath(os.path.join(out_dir, rel))
    if not full.startswith(os.path.realpath(out_dir) + os.sep):
        return None
    return rel if os.path.isfile(full) else None


def refresh_index(max_seconds=20.0, min_interval=None, force=False):
    """Incrementally index the output folder. New/changed files are parsed once, removed files dropped.

    The folder is walked and the images are read WITHOUT holding the lock: that takes seconds on a big folder and
    would freeze every other library request. The result is then merged into the stored index under the lock, so two
    refreshes (the gallery auto-refreshes, and a save can trigger one) never write their stale copies over each other.

    A walk is also refused when one just ran (min_interval, in seconds): every open, filter change and page request
    asks for the gallery, and each one must not walk a 10k-image output folder again. The last answer is used instead.
    `force=True` (the Rescan button) skips that guard, so a file deleted a moment ago is noticed at once.
    """
    _, out_dir = _dirs()
    if min_interval is None:
        min_interval = SCAN_MIN_INTERVAL
    with _LOCK:
        if not force and min_interval and time.time() - _last_scan[0] < min_interval:
            return INDEX.load()["files"]      # a walk just ran: its answer is fresh enough
        _last_scan[0] = time.time()
        snapshot = dict(INDEX.load()["files"])
    found, seen, started = {}, set(), time.time()
    for root, dirs, files in os.walk(out_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            if not name.lower().endswith(IMAGE_EXT):
                continue
            full = os.path.join(root, name)
            rel = os.path.relpath(full, out_dir).replace("\\", "/")
            seen.add(rel)
            try:
                st = os.stat(full)
            except OSError:
                continue
            entry = snapshot.get(rel)
            if entry and entry.get("mtime") == st.st_mtime and entry.get("size") == st.st_size \
                    and entry.get("v") == META_VERSION:
                continue
            if time.time() - started > max_seconds:
                continue    # indexed on the next refresh
            found[rel] = {"mtime": st.st_mtime, "size": st.st_size, "v": META_VERSION, "meta": read_image_meta(full)}
    gone = [rel for rel in snapshot if rel not in seen]
    if not found and not gone:
        return snapshot
    with _LOCK:
        idx = INDEX.load()["files"]
        idx.update(found)
        for rel in gone:
            idx.pop(rel, None)
        INDEX.save()
    prune_thumbs(idx)     # a source that changed or went away leaves its old thumbnail behind
    return idx


DRAFT_FOLDER = "APEX/drafts"    # where Canvas saves its drafts (output.py passes the same folder)
DRAFT_KEEP = 20                 # newest drafts kept on disk

# Library settings. A JSON file, not a node widget: turning automatic draft cleanup off must never change a node
# schema or make an existing workflow need an update.
SETTINGS = Store("settings.json", lambda: {"prune_drafts": True})


def settings_get():
    """The library settings the UI shows: automatic draft cleanup and how many drafts it keeps."""
    data = SETTINGS.load()
    return {"prune_drafts": bool(data.get("prune_drafts", True)), "draft_keep": DRAFT_KEEP}


def settings_set(body):
    """Change a library setting. Unknown keys are ignored, so an older UI can never corrupt the file."""
    data = SETTINGS.load()
    with _LOCK:
        if "prune_drafts" in body:
            data["prune_drafts"] = bool(body["prune_drafts"])
        SETTINGS.save()
    return settings_get()


def prune_drafts(keep=DRAFT_KEEP, folder=DRAFT_FOLDER):
    """Keep the drafts folder from growing for ever. Canvas saves a draft of every picture it makes; this is called just
    before a new one is written, so afterwards the folder holds `keep` files at most. Only files inside that one folder are
    ever looked at. A draft you did anything with in the library (liked it, star rating, pick, tags, notes, a collection)
        is never removed. If the ratings cannot be read, nothing is removed. -> how many files were removed.
    """
    if not SETTINGS.load().get("prune_drafts", True):
        return 0            # automatic cleanup is switched off in the library settings
    _, out_dir = _dirs()
    root = os.path.join(out_dir, *folder.split("/"))
    try:
        names = [n for n in os.listdir(root) if n.lower().endswith(IMAGE_EXT) and os.path.isfile(os.path.join(root, n))]
    except OSError:
        return 0
    if len(names) < keep:
        return 0
    path = RATINGS._path()
    marks = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                marks = json.load(fh).get("images", {})
        except Exception:
            return 0            # cannot tell what you rated: remove nothing
    def _mtime(name):
        try:
            return os.path.getmtime(os.path.join(root, name))
        except OSError:
            return 0.0          # gone or unreadable: it sorts last and the remove below just fails quietly

    names.sort(key=_mtime, reverse=True)    # newest first
    removed = 0
    for name in names[max(keep - 1, 0):]:                                            # the new draft takes one place
        mark = marks.get(f"{folder}/{name}") or {}
        if (mark.get("liked") or mark.get("rating") or mark.get("flag") == "pick" or mark.get("tags") or mark.get("notes")
                or mark.get("collections")):
            continue
        try:
            os.remove(os.path.join(root, name))
            removed += 1
        except OSError:
            pass
    return removed


def _rating_of(rel):
    """One stored rating row, always readable: a hand-edited or out-of-range value falls back to the default
    instead of turning every gallery request into an error."""
    r = RATINGS.load()["images"].get(rel, {})
    rating = _number(r.get("rating"), int, 0)
    elo = _number(r.get("elo"), float, ELO_START)
    duels = _number(r.get("duels"), _whole, 0)
    if not math.isfinite(elo):
        elo = ELO_START
    tags = r.get("tags") if isinstance(r.get("tags"), list) else []
    collections = r.get("collections") if isinstance(r.get("collections"), list) else []
    notes = r.get("notes") if isinstance(r.get("notes"), str) else ""
    return {"rating": max(0, min(5, rating)), "flag": r.get("flag", ""), "tags": [str(t) for t in tags],
            "notes": notes, "elo": round(elo, 1), "duels": max(0, duels),
            "collections": collections, "liked": bool(r.get("liked"))}


def list_images(sort="newest", min_rating=0, flag="", q="", collection="", tag="", unrated=False, offset=0, limit=120,
                refresh=True, liked=False, force=False):
    idx = refresh_index(force=force) if refresh else INDEX.load()["files"]
    rows, needle = [], str(q or "").lower().strip()
    for rel, e in idx.items():
        r = _rating_of(rel)
        m = e.get("meta", {})
        if min_rating and r["rating"] < min_rating:
            continue
        if unrated and r["rating"]:
            continue
        if flag and r["flag"] != flag:
            continue
        if liked and not r["liked"]:
            continue
        if collection and collection not in r["collections"]:
            continue
        if tag and tag.lower() not in [t.lower() for t in r["tags"]]:
            continue
        if needle:
            hay = " ".join([rel, m.get("prompt", ""), m.get("model", ""), m.get("sampler", ""), " ".join(r["tags"]),
                            r["notes"], " ".join(m.get("loras", []))]).lower()
            if needle not in hay:
                continue
        rows.append({"path": rel, "name": os.path.basename(rel), "mtime": e.get("mtime", 0),
                     "w": m.get("w", 0), "h": m.get("h", 0), "prompt": m.get("prompt", ""),
                     "negative": m.get("negative", ""), "seed": m.get("seed"), "steps": m.get("steps"),
                     "cfg": m.get("cfg"), "sampler": m.get("sampler", ""), "scheduler": m.get("scheduler", ""),
                     "model": m.get("model", ""), "loras": m.get("loras", []),
                     "lora_rows": m.get("lora_rows", []), "apex": m.get("apex", {}), **r})
    keys = {"newest": lambda x: -x["mtime"], "oldest": lambda x: x["mtime"],
            "rating": lambda x: (-x["rating"], -x["elo"], -x["mtime"]),
            "elo": lambda x: (-x["elo"], -x["mtime"]), "name": lambda x: x["name"].lower()}
    rows.sort(key=keys.get(sort, keys["newest"]))
    total = len(rows)
    return {"total": total, "items": rows[offset: offset + limit]}


def rate(rel, **fields):
    rel = safe_rel(rel)
    if rel is None:
        raise ValueError("unknown image")
    data = RATINGS.load()
    with _LOCK:
        r = data["images"].setdefault(rel, {})
        if "rating" in fields and fields["rating"] is not None:
            r["rating"] = max(0, min(5, int(fields["rating"])))
            r["rated_at"] = time.time()
        if "flag" in fields and fields["flag"] is not None:
            r["flag"] = fields["flag"] if fields["flag"] in ("pick", "reject") else ""
        if "tags" in fields and fields["tags"] is not None:
            r["tags"] = _clean_tags(fields["tags"])
        if "notes" in fields and fields["notes"] is not None:
            r["notes"] = str(fields["notes"])[:2000]
        if "liked" in fields and fields["liked"] is not None:
            r["liked"] = bool(fields["liked"])
        RATINGS.save()
    return {"path": rel, **_rating_of(rel)}


def collection_create(name):
    data = RATINGS.load()
    with _LOCK:
        cid = uuid.uuid4().hex[:10]
        data["collections"][cid] = {"id": cid, "name": str(name).strip()[:60] or "Untitled", "created": time.time()}
        RATINGS.save()
    return data["collections"][cid]


def collection_rename(cid, name):
    data = RATINGS.load()
    with _LOCK:
        if cid in data["collections"]:
            data["collections"][cid]["name"] = str(name).strip()[:60] or "Untitled"
            RATINGS.save()
    return data["collections"].get(cid)


def collection_delete(cid):
    data = RATINGS.load()
    with _LOCK:
        data["collections"].pop(cid, None)
        for r in data["images"].values():
            if cid in r.get("collections", []):
                r["collections"].remove(cid)
        RATINGS.save()
    return True


def collection_assign(cid, paths, add=True):
    data = RATINGS.load()
    if cid not in data["collections"]:
        raise ValueError("unknown collection")
    n = 0
    with _LOCK:
        for rel in paths or []:
            rel = safe_rel(rel)
            if rel is None:
                continue
            cols = data["images"].setdefault(rel, {}).setdefault("collections", [])
            if add and cid not in cols:
                cols.append(cid); n += 1
            if not add and cid in cols:
                cols.remove(cid); n += 1
        RATINGS.save()
    return n


def collections_list():
    data = RATINGS.load()
    counts = {}
    for r in data["images"].values():
        for c in r.get("collections", []):
            counts[c] = counts.get(c, 0) + 1
    return [{**c, "count": counts.get(cid, 0)} for cid, c in data["collections"].items()]


def delete_images(paths):
    """Delete image files from the output folder, and forget their index entry, rating row and cached thumbnail.
    Only files inside the output folder are ever touched. -> {"deleted": [...], "failed": [...]}."""
    _, out_dir = _dirs()
    idx = INDEX.load()["files"]
    data = RATINGS.load()
    deleted, failed = [], []
    with _LOCK:
        for raw in paths or []:
            rel = safe_rel(raw)
            if rel is None:
                failed.append(str(raw))
                continue
            try:
                os.remove(os.path.join(out_dir, rel))
            except OSError:
                failed.append(rel)
                continue
            deleted.append(rel)
            idx.pop(rel, None)
            data["images"].pop(rel, None)
        if deleted:
            INDEX.save()
            RATINGS.save()
    if deleted:
        prune_thumbs()
    return {"deleted": deleted, "failed": failed}


# --------------------------------------------------------------------------------------
# Elo duels: pick the better of two, climb the ladder
# --------------------------------------------------------------------------------------
def duel_pair(collection="", min_rating=0):
    import random
    pool = list_images(sort="newest", collection=collection, min_rating=min_rating, limit=100000)["items"]
    if len(pool) < 2:
        return None
    pool.sort(key=lambda x: (x["duels"], random.random()))
    a = pool[0]
    near = sorted((x for x in pool if x["path"] != a["path"]), key=lambda x: (abs(x["elo"] - a["elo"]), random.random()))
    return [a, near[0]]


def duel_result(winner, loser):
    w, l = safe_rel(winner), safe_rel(loser)
    if not w or not l or w == l:
        raise ValueError("bad duel")
    data = RATINGS.load()
    with _LOCK:
        rw, rl = data["images"].setdefault(w, {}), data["images"].setdefault(l, {})
        # keep the exact pre-duel values: the last duel can be undone without guessing what they were
        before = {"winner": {"elo": _number(rw.get("elo"), float, ELO_START), "duels": _number(rw.get("duels"), _whole, 0)},
                  "loser": {"elo": _number(rl.get("elo"), float, ELO_START), "duels": _number(rl.get("duels"), _whole, 0)}}
        ew, el = _number(rw.get("elo"), float, ELO_START), _number(rl.get("elo"), float, ELO_START)
        exp_w = 1.0 / (1.0 + 10 ** ((el - ew) / 400.0))
        rw["elo"], rl["elo"] = ew + ELO_K * (1 - exp_w), el - ELO_K * (1 - exp_w)
        rw["duels"], rl["duels"] = before["winner"]["duels"] + 1, before["loser"]["duels"] + 1
        data["last_duel"] = {"winner": w, "loser": l, "before": before, "at": time.time()}
        RATINGS.save()
    return {"winner": {"path": w, **_rating_of(w)}, "loser": {"path": l, **_rating_of(l)}}


def can_undo():
    """True when a duel has been recorded and not undone yet. Only the last duel is kept."""
    return isinstance(RATINGS.load().get("last_duel"), dict)


def undo_duel():
    """Put both images back to the rank and duel count they had before the last duel. -> the restored rows.

    One level only: an undone duel is gone, so the button can never walk back through a long history.
    """
    data = RATINGS.load()
    with _LOCK:
        last = data.get("last_duel")
        if not isinstance(last, dict):
            raise ValueError("no duel to undo")
        for role in ("winner", "loser"):
            rel = last.get(role)
            before = (last.get("before") or {}).get(role) or {}
            if not isinstance(rel, str) or rel not in data["images"]:
                continue
            entry = data["images"][rel]
            entry["elo"] = _number(before.get("elo"), float, ELO_START)
            entry["duels"] = _number(before.get("duels"), _whole, 0)
        data.pop("last_duel", None)
        RATINGS.save()
        w, l = str(last.get("winner") or ""), str(last.get("loser") or "")
        return {"winner": {"path": w, **_rating_of(w)}, "loser": {"path": l, **_rating_of(l)}}


# --------------------------------------------------------------------------------------
# stats: which model / sampler / LoRA do YOUR ratings favour?
# --------------------------------------------------------------------------------------
def _rating_value(value):
    """0 when unrated. None when the stored value is not a usable rating (hand-edited, or written by an older version)."""
    try:
        number = int(0 if value in (None, "") else value)
    except (TypeError, ValueError):
        return None
    return number if 0 <= number <= 5 else None


def stats(min_count=2, refresh=True, max_seconds=3.0):
    """Which model / sampler / LoRA your ratings favour. Refreshes the index first, so a picture that was
    saved after the last gallery call still counts. The refresh has a short time budget: on a very large
    output folder the newest files are indexed on the next call, and the panel stays fast."""
    idx = refresh_index(max_seconds=max_seconds) if refresh else INDEX.load()["files"]
    groups = {"model": {}, "sampler": {}, "lora": {}, "size": {}}
    rated, dist = 0, [0] * 6
    for rel, r in RATINGS.load()["images"].items():
        value = _rating_value(r.get("rating", 0))
        if value is None:
            continue                                  # an out-of-range or unreadable rating is left out, never a crash
        dist[value] += 1
        if not value or rel not in idx:
            continue
        rated += 1
        m = idx[rel].get("meta", {})
        for kind, values in (("model", [m.get("model")]), ("sampler", [m.get("sampler")]),
                             ("lora", m.get("loras", [])), ("size", [m.get("size")])):
            for v in values:
                if v:
                    groups[kind].setdefault(v, []).append(value)
    out = {k: sorted(({"name": n, "average": round(sum(v) / len(v), 2), "count": len(v)}
                      for n, v in g.items() if len(v) >= min_count), key=lambda x: (-x["average"], -x["count"]))
           for k, g in groups.items()}
    return {"rated": rated, "distribution": dist, **out}


# --------------------------------------------------------------------------------------
# thumbnails (cached on disk, regenerated if the source changed)
# --------------------------------------------------------------------------------------
def _thumb_name(rel, size, mtime):
    """Cache file name for one thumbnail: source path digest, size and source mtime. -> .webp name."""
    return f"{re.sub(r'[^A-Za-z0-9]+', '_', rel)[-80:]}_{hashlib.md5(rel.encode()).hexdigest()[:10]}_{size}_{int(mtime)}.webp"


def prune_thumbs(index=None):
    """Delete cached thumbnails whose source image changed or is gone. -> how many were removed.

    A thumbnail is live only while an indexed image still has the mtime in its name. Only `.webp` files inside
    `<apex>/thumbs` are ever removed, and a name that does not follow APEX's shape is left alone.
    """
    base, _ = _dirs()
    root = os.path.join(base, "thumbs")
    files = index if index is not None else INDEX.load()["files"]
    live = {hashlib.md5(rel.encode()).hexdigest()[:10]: int(e.get("mtime", 0)) for rel, e in files.items()}
    try:
        names = [n for n in os.listdir(root) if n.lower().endswith(".webp")]
    except OSError:
        return 0
    removed = 0
    for name in names:
        try:
            prefix, _size, stamp = name[:-5].rsplit("_", 2)
            stamp = int(stamp)
        except ValueError:
            continue                # not written by APEX: never touch it
        if live.get(prefix[-10:]) == stamp:
            continue                # the source image is unchanged: keep it
        try:
            os.remove(os.path.join(root, name))
            removed += 1
        except OSError:
            pass
    return removed


def thumb_bytes(rel, size=360):
    rel = safe_rel(rel)
    if rel is None:
        return None
    base, out_dir = _dirs()
    full = os.path.join(out_dir, rel)
    size = max(96, min(1024, int(size)))
    key = _thumb_name(rel, size, os.stat(full).st_mtime)
    cache = os.path.join(base, "thumbs", key)
    if os.path.isfile(cache):
        with open(cache, "rb") as fh:
            return fh.read()
    with Image.open(full) as im:
        im = im.convert("RGB")
        im.thumbnail((size, size))
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=82)
    data = buf.getvalue()
    try:
        with open(cache, "wb") as fh:
            fh.write(data)
    except OSError:
        pass
    return data


# --------------------------------------------------------------------------------------
# HTTP routes
# --------------------------------------------------------------------------------------
def _register_routes():
    from aiohttp import web
    from server import PromptServer
    routes = PromptServer.instance.routes
    P = "/apex/library"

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
            except Exception as error:   # never a 500 page in the UI, but always leave the cause in the log
                log.exception("library error in %s (%s %s): %s: %s",
                              fn.__name__, request.method, request.path, type(error).__name__, error)
                return web.json_response({"error": str(error)}, status=500)
        wrapper.__name__ = fn.__name__
        return wrapper

    @routes.get(P + "/prompts")
    @guard
    async def prompts_get(request):
        d = PROMPTS.load()
        return web.json_response({"prompts": sorted(d["prompts"].values(), key=lambda p: -p.get("updated", 0)),
                                  "folders": d["folders"]})

    @routes.post(P + "/prompts")
    @guard
    async def prompts_post(request):
        return web.json_response(prompt_save(await body(request)))

    @routes.delete(P + "/prompts/{pid}")
    @guard
    async def prompts_delete(request):
        return web.json_response({"ok": prompt_delete(request.match_info["pid"])})

    @routes.post(P + "/prompts/{pid}/use")
    @guard
    async def prompts_use(request):
        return web.json_response(prompt_use(request.match_info["pid"]) or {})

    @routes.post(P + "/prompts/import")
    @guard
    async def prompts_import(request):
        data = await body(request)
        return web.json_response({"imported": prompt_import(data if isinstance(data, list) else data.get("prompts", []))})

    @routes.post(P + "/folders")
    @guard
    async def folders_post(request):
        return web.json_response({"folders": folder_add((await body(request)).get("name", ""))})

    @routes.delete(P + "/folders/{name}")
    @guard
    async def folders_delete(request):
        return web.json_response({"folders": folder_delete(request.match_info["name"])})

    @routes.get(P + "/images")
    @guard
    async def images_get(request):
        q = request.query
        import asyncio
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(None, lambda: list_images(
            sort=q.get("sort", "newest"), min_rating=int(q.get("min_rating", 0) or 0), flag=q.get("flag", ""),
            q=q.get("q", ""), collection=q.get("collection", ""), tag=q.get("tag", ""),
            unrated=q.get("unrated") == "1", offset=int(q.get("offset", 0) or 0),
            limit=min(500, int(q.get("limit", 120) or 120)), refresh=q.get("refresh", "1") != "0",
            liked=q.get("liked") == "1", force=q.get("scan") == "1"))
        return web.json_response(result)

    @routes.get(P + "/thumb")
    @guard
    async def thumb_get(request):
        import asyncio
        loop = asyncio.get_running_loop()
        data = await loop.run_in_executor(None, lambda: thumb_bytes(request.query.get("path", ""),
                                                                    request.query.get("size", 360)))
        if data is None:
            return web.Response(status=404)
        return web.Response(body=data, content_type="image/webp", headers={"Cache-Control": "max-age=86400"})

    @routes.post(P + "/rate")
    @guard
    async def rate_post(request):
        b = await body(request)
        return web.json_response(rate(b.get("path"), rating=b.get("rating"), flag=b.get("flag"), tags=b.get("tags"),
                                      notes=b.get("notes"), liked=b.get("liked")))

    @routes.delete(P + "/images")
    @guard
    async def images_delete(request):
        return web.json_response(delete_images((await body(request)).get("paths", [])))

    @routes.get(P + "/collections")
    @guard
    async def cols_get(request):
        return web.json_response({"collections": collections_list()})

    @routes.post(P + "/collections")
    @guard
    async def cols_post(request):
        return web.json_response(collection_create((await body(request)).get("name", "")))

    @routes.post(P + "/collections/{cid}")
    @guard
    async def cols_edit(request):
        b = await body(request)
        cid = request.match_info["cid"]
        if "name" in b:
            return web.json_response(collection_rename(cid, b["name"]) or {})
        return web.json_response({"changed": collection_assign(cid, b.get("paths", []), add=b.get("op", "add") != "remove")})

    @routes.delete(P + "/collections/{cid}")
    @guard
    async def cols_delete(request):
        return web.json_response({"ok": collection_delete(request.match_info["cid"])})

    @routes.get(P + "/duel")
    @guard
    async def duel_get(request):
        import asyncio
        loop = asyncio.get_running_loop()
        pair = await loop.run_in_executor(None, lambda: duel_pair(request.query.get("collection", ""),
                                                                  int(request.query.get("min_rating", 0) or 0)))
        return web.json_response({"pair": pair, "can_undo": can_undo()})

    @routes.post(P + "/duel")
    @guard
    async def duel_post(request):
        b = await body(request)
        return web.json_response(duel_result(b.get("winner"), b.get("loser")))

    @routes.post(P + "/duel/undo")
    @guard
    async def duel_undo(request):
        return web.json_response(undo_duel())

    @routes.get(P + "/settings")
    @guard
    async def settings_get_route(request):
        return web.json_response(settings_get())

    @routes.post(P + "/settings")
    @guard
    async def settings_post(request):
        return web.json_response(settings_set(await body(request)))

    @routes.get(P + "/stats")
    @guard
    async def stats_get(request):
        import asyncio
        loop = asyncio.get_running_loop()
        return web.json_response(await loop.run_in_executor(None, stats))


try:
    _register_routes()
except Exception as _error:  # pragma: no cover - routes are optional, the nodes must still load
    log.warning("library routes unavailable: %s", _error)
