"""Exercises the real HTTP routes of the APEX library with aiohttp's test client."""
import asyncio, importlib, importlib.util, os, sys, tempfile, types, json
from pathlib import Path
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from PIL import Image, PngImagePlugin

tmp = tempfile.mkdtemp(); user, out = os.path.join(tmp, "u"), os.path.join(tmp, "o"); os.makedirs(user); os.makedirs(out)
fp = types.ModuleType("folder_paths"); fp.get_user_directory = lambda: user; fp.get_output_directory = lambda: out
sys.modules["folder_paths"] = fp
routes = web.RouteTableDef()
srv = types.ModuleType("server"); srv.PromptServer = types.SimpleNamespace(instance=types.SimpleNamespace(routes=routes)); sys.modules["server"] = srv
spec = importlib.util.spec_from_file_location("lib", Path(__file__).resolve().parents[1] / "library.py")
lib = importlib.util.module_from_spec(spec); spec.loader.exec_module(lib)

info = PngImagePlugin.PngInfo(); info.add_text("parameters", "a cat\nSteps: 10, Sampler: euler, CFG scale: 1, Seed: 3, Size: 64x64, Model: m")
Image.new("RGB", (64, 64), "orange").save(os.path.join(out, "x_00001.png"), pnginfo=info)
Image.new("RGB", (64, 64), "teal").save(os.path.join(out, "y_00001.png"))

async def main():
    app = web.Application(); app.add_routes(routes)
    async with TestClient(TestServer(app)) as c:
        P = "/apex/library"
        r = await (await c.get(P + "/images")).json(); assert r["total"] == 2
        r = await (await c.post(P + "/rate", json={"path": "x_00001.png", "rating": 4, "tags": ["cat"]})).json(); assert r["rating"] == 4
        r = await c.post(P + "/rate", json={"path": "../evil.png", "rating": 4}); assert r.status == 400
        r = await (await c.get(P + "/images?min_rating=4")).json(); assert r["total"] == 1 and r["items"][0]["seed"] == 3
        t = await c.get(P + "/thumb?path=x_00001.png&size=128"); assert t.status == 200 and t.content_type == "image/webp"
        assert (await c.get(P + "/thumb?path=../../etc/passwd")).status == 404
        r = await (await c.post(P + "/prompts", json={"title": "Cat", "text": "a cat", "tags": ["pets"]})).json(); pid = r["id"]
        r = await (await c.get(P + "/prompts")).json(); assert len(r["prompts"]) == 1
        assert (await (await c.post(P + f"/prompts/{pid}/use")).json())["uses"] == 1
        r = await (await c.post(P + "/prompts/import", json={"prompts": [{"text": "dog"}]})).json(); assert r["imported"] == 1
        r = await c.post(P + "/prompts/import", json=[{"text": "hello"}]); assert r.status == 200, r.status
        assert (await r.json())["imported"] == 1
        col = await (await c.post(P + "/collections", json={"name": "Best"})).json()
        r = await (await c.post(P + f"/collections/{col['id']}", json={"paths": ["x_00001.png"]})).json(); assert r["changed"] == 1
        r = await (await c.get(P + "/collections")).json(); assert r["collections"][0]["count"] == 1
        r = await (await c.get(P + "/duel")).json(); assert len(r["pair"]) == 2
        a, b = r["pair"][0]["path"], r["pair"][1]["path"]
        r = await (await c.post(P + "/duel", json={"winner": a, "loser": b})).json(); assert r["winner"]["elo"] > r["loser"]["elo"]
        r = await (await c.get(P + "/stats")).json(); assert r["rated"] == 1
        r = await (await c.get(P + "/settings")).json(); assert r["prune_drafts"] is True and r["draft_keep"] == 20
        r = await (await c.post(P + "/settings", json={"prune_drafts": False})).json(); assert r["prune_drafts"] is False
        r = await (await c.get(P + "/settings")).json(); assert r["prune_drafts"] is False
        # Rescan (scan=1) reads the folder even when a walk just ran, so a deleted file is noticed at once
        os.remove(os.path.join(out, "y_00001.png"))
        r = await (await c.get(P + "/images?scan=1")).json(); assert r["total"] == 1, r
        # delete selected images: the file goes, and so do its rating row and index entry; a path outside is refused
        assert (await (await c.post(P + "/rate", json={"path": "x_00001.png", "liked": True})).json())["liked"] is True
        r = await (await c.delete(P + "/images", json={"paths": ["x_00001.png", "../evil.png"]})).json()
        assert r["deleted"] == ["x_00001.png"] and r["failed"] == ["../evil.png"], r
        assert not os.path.exists(os.path.join(out, "x_00001.png"))
        r = await (await c.get(P + "/images?scan=1")).json(); assert r["total"] == 0, r
        assert (await c.delete(P + f"/prompts/{pid}")).status == 200
        assert (await c.delete(P + f"/collections/{col['id']}")).status == 200
    print("routes: all tests passed")
asyncio.run(main())
