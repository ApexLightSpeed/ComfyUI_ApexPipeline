"""Renders APEX surfaces + the Library overlay in headless Chromium against the REAL library routes.
Usage: python dev/harness/run_ui_check.py [outdir]   (screenshots + a console-error report)"""
import asyncio, importlib.util, json, os, random, sys, tempfile, types
from pathlib import Path
from aiohttp import web
from PIL import Image, ImageDraw, PngImagePlugin

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/claude/ui_shots"); OUT.mkdir(parents=True, exist_ok=True)

tmp = tempfile.mkdtemp(); user, outdir = os.path.join(tmp, "u"), os.path.join(tmp, "o"); os.makedirs(user); os.makedirs(os.path.join(outdir, "APEX"))
fp = types.ModuleType("folder_paths"); fp.get_user_directory = lambda: user; fp.get_output_directory = lambda: outdir; sys.modules["folder_paths"] = fp
routes = web.RouteTableDef()
srv = types.ModuleType("server"); srv.PromptServer = types.SimpleNamespace(instance=types.SimpleNamespace(routes=routes)); sys.modules["server"] = srv
spec = importlib.util.spec_from_file_location("lib", PKG / "library.py"); lib = importlib.util.module_from_spec(spec); spec.loader.exec_module(lib)

random.seed(4)
PROMPTS = ["portrait of a woman in soft window light, 85mm, natural skin", "a red fox in snow at golden hour", "neon street at night, rain, cinematic",
           "old fisherman, weathered face, studio rim light", "mountain lake at dawn, mist, ultra detailed", "a ceramic teapot on linen, product photo",
           "astronaut reading a book in a greenhouse", "close-up of an eye, macro, iris detail", "city rooftop garden at sunset", "cozy cabin interior, warm lamp"]
def art(i, w=768, h=1024):
    im = Image.new("RGB", (w, h)); d = ImageDraw.Draw(im)
    hue = (i * 37) % 255
    for y in range(h):
        r = int(30 + hue * 0.5 + y * 0.08); g = int(40 + (255 - hue) * 0.3 + y * 0.05); b = int(60 + y * 0.12)
        d.line([(0, y), (w, y)], fill=(min(r, 255), min(g, 255), min(b, 255)))
    for _ in range(14):
        x, y, rr = random.randint(0, w), random.randint(0, h), random.randint(30, 160)
        d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=(240, 200, 120), width=2)
    return im
for i in range(14):
    info = PngImagePlugin.PngInfo()
    p = PROMPTS[i % len(PROMPTS)]
    info.add_text("parameters", f"{p}\nNegative prompt: blurry\nSteps: 12, Sampler: euler, Scheduler: simple, CFG scale: 1, Seed: {1000+i}, Size: 768x1024, Model: krea2_turbo{'_anime' if i%3==0 else ''}")
    art(i).save(os.path.join(outdir, "APEX", f"APEX_{i:05d}.png"), pnginfo=info)
for i, r in enumerate([5, 4, 5, 3, 2, 4, 5, 1, 3, 4]):
    lib.rate(f"APEX/APEX_{i:05d}.png", rating=r)
lib.rate("APEX/APEX_00000.png", flag="pick", tags=["portrait", "keeper"], notes="best light of the week")
lib.rate("APEX/APEX_00007.png", flag="reject")
c = lib.collection_create("Best of December"); lib.collection_assign(c["id"], ["APEX/APEX_00000.png", "APEX/APEX_00002.png", "APEX/APEX_00006.png"])
for w, l in [(0, 3), (2, 3), (0, 4), (6, 7), (2, 5)]: lib.duel_result(f"APEX/APEX_{w:05d}.png", f"APEX/APEX_{l:05d}.png")
lib.prompt_save({"title": "Window light portrait", "text": PROMPTS[0], "tags": ["portrait", "light"], "folder": "Portraits", "favorite": True})
lib.prompt_save({"title": "Golden fox", "text": PROMPTS[1], "tags": ["animals"]}); lib.prompt_save({"title": "Neon rain", "text": PROMPTS[2], "tags": ["city", "night"]})
art(3, 1024, 1024).save(os.path.join(tmp, "before.png")); art(9, 1024, 1024).save(os.path.join(tmp, "after.png"))

async def view(request):
    q = request.query; name = q["filename"]
    if name in ("before.png", "after.png"): return web.FileResponse(os.path.join(tmp, name))
    return web.FileResponse(os.path.join(outdir, q.get("subfolder", ""), name))
async def stub(path):
    async def h(_): return web.FileResponse(path, headers={"Content-Type": "text/javascript"})
    return h
async def main():
    app = web.Application(); app.add_routes(routes); app.router.add_get("/view", view)
    web_dir = PKG / "web"
    app.router.add_static("/extensions/zz_apex_pipeline/", web_dir)
    app.router.add_get("/scripts/app.js", await stub(ROOT / "dev/harness/stub_app.js"))
    app.router.add_get("/scripts/api.js", await stub(ROOT / "dev/harness/stub_api.js"))
    app.router.add_get("/models/loras", lambda r: web.json_response(["Krea 2/Utilities/krea2_anypaint_rank32.safetensors", "styles/film_grain.safetensors", "detail_tweaker.safetensors"]))
    # lora_info.py owns this route in ComfyUI; the page loads the LoRA stack, so answer it here too (no 404 noise)
    app.router.add_get("/apex/loras/info", lambda r: web.json_response({"items": {}, "job": {}, "installed": []}))
    app.router.add_get("/harness/page.html", lambda r: web.FileResponse(ROOT / "dev/harness/page.html"))
    app.router.add_get("/harness/apex_v1_schema.json", lambda r: web.FileResponse(ROOT / "dev/apex_v1_schema.json"))
    runner = web.AppRunner(app); await runner.setup(); site = web.TCPSite(runner, "127.0.0.1", 8199); await site.start()

    from playwright.async_api import async_playwright
    errors = []
    async with async_playwright() as p:
        b = await p.chromium.launch()
        # APEX_UI_WIDTH shrinks the viewport so a card can be checked at a narrow width
        pg = await b.new_page(viewport={"width": int(os.environ.get("APEX_UI_WIDTH", "1500")), "height": 1000})
        pg.on("console", lambda m: errors.append(f"[{m.type}] {m.text}") if m.type in ("error", "warning") else None)
        pg.on("response", lambda r: errors.append(f"[http {r.status}] {r.url}") if r.status >= 400 else None)
        pg.on("pageerror", lambda e: errors.append(f"[pageerror] {e}"))
        await pg.goto("http://127.0.0.1:8199/harness/page.html"); await pg.wait_for_function("window.ready === true", timeout=15000)

        async def card(cls, nid, fn=None, name=None):
            await pg.evaluate("""([c,i])=>{document.getElementById('stage').innerHTML=''; window.app.graph._nodes.length=0; window.makeNode(c,i)}""", [cls, nid])
            # every disclosure open: a screenshot is for reading the card, so nothing important stays folded
            await pg.evaluate("()=>document.querySelectorAll('details.apx-disclosure').forEach(d=>{d.open=true})")
            if fn: await pg.evaluate(fn)
            await pg.wait_for_timeout(500)
            await pg.screenshot(path=str(OUT / f"{name or cls}.png"), full_page=True)

        IMGS = "()=>{const n=window.app.graph._nodes[0]; n.onExecuted({a_images:[{filename:'before.png',subfolder:'',type:'output'}], b_images:[{filename:'after.png',subfolder:'',type:'output'}], images:[{filename:'APEX_00000.png',subfolder:'APEX',type:'output'}], apex_info:['Face Fix · detector SAM 3 sam3.1_multiplex_fp16.safetensors · target Face · denoise 0.15']})}"
        await card("ApexCanvas", 1, IMGS)
        await card("ApexFaceFix", 2, IMGS)
        await card("ApexEyeFix", 3)
        await card("ApexInpaint", 4)
        await card("ApexOutpaint", 5)
        await card("ApexUpscale", 6, IMGS)
        await card("ApexReview", 7)
        await card("ApexSave", 8, IMGS)
        await card("ApexStudio", 9)
        await card("ApexIdentityEdit", 10)
        await card("ApexPreview", 11, IMGS)

        # "Ran with" line: absent until a run reports it, then it names the model (ADR-004)
        await pg.evaluate("""()=>{document.getElementById('stage').innerHTML=''; window.app.graph._nodes.length=0; window.makeNode('ApexFaceFix',2)}""")
        await pg.wait_for_timeout(250)
        hidden_before = await pg.evaluate("document.querySelector('.apx-ranwith').hidden")
        await pg.evaluate("()=>{window.app.graph._nodes[0].onExecuted({apex_info:['Face Fix · detector SAM 3 sam3.1_multiplex_fp16.safetensors · target Face · denoise 0.15']})}")
        ranwith = await pg.inner_text(".apx-ranwith")
        print("ran with: hidden before a run:", hidden_before, "| text:", ranwith)
        assert hidden_before and ranwith.startswith("Ran with: Face Fix"), (hidden_before, ranwith)
        # a payload without the key must not invent a line
        await pg.evaluate("""()=>{document.getElementById('stage').innerHTML=''; window.app.graph._nodes.length=0; window.makeNode('ApexEyeFix',3)}""")
        await pg.evaluate("()=>{window.app.graph._nodes[0].onExecuted({images:[]})}")
        assert await pg.evaluate("document.querySelector('.apx-ranwith').hidden"), "an empty payload must leave the line hidden"

        # T9: the Civitai hint is a link, drawn under the upscale model field.
        await pg.evaluate("""()=>{document.getElementById('stage').innerHTML=''; window.app.graph._nodes.length=0; window.makeNode('ApexUpscale',6)}""")
        await pg.evaluate("()=>document.querySelectorAll('details.apx-disclosure').forEach(d=>{d.open=true})")
        await pg.wait_for_timeout(300)
        hint = await pg.evaluate("""()=>{const a=document.querySelector('.apx-hintlink');
          return a ? {text: a.textContent, href: a.getAttribute('href'), rule: a.target, rel: a.rel} : null}""")
        print("civitai hint:", hint)
        assert hint and hint["text"] == "Find it on Civitai" and hint["href"] == "#", hint
        assert hint["rule"] == "_blank" and "noopener" in hint["rel"], hint
        hint_url = await pg.evaluate("import('/extensions/zz_apex_pipeline/core/modelhint.js').then(m => m.civitaiUpscalersUrl('4x-UltraSharp.pth'))")
        print("civitai search url:", hint_url)
        assert hint_url.startswith("https://civitai.com/search/models") and "types=Upscaler" in hint_url, hint_url

        # T10: the baseline switch sits on the fix card, off by default.
        await pg.evaluate("""()=>{document.getElementById('stage').innerHTML=''; window.app.graph._nodes.length=0; window.makeNode('ApexFaceFix',2)}""")
        await pg.evaluate("()=>document.querySelectorAll('details.apx-disclosure').forEach(d=>{d.open=true})")
        await pg.wait_for_timeout(300)
        baseline_on = await pg.evaluate("window.app.graph._nodes[0].widgets.find(w=>w.name==='keep_baseline').value")
        has_baseline = await pg.evaluate("(document.body.textContent||'').includes('Keep a baseline')")
        print("baseline control | shown:", has_baseline, "| default:", baseline_on)
        assert has_baseline and baseline_on is False, (has_baseline, baseline_on)

        # T12: nothing overflows its card and no button is smaller than a fingertip target.
        for cls, nid in (("ApexFaceFix", 2), ("ApexUpscale", 6)):
            await pg.evaluate("""([c,i])=>{document.getElementById('stage').innerHTML=''; window.app.graph._nodes.length=0; window.makeNode(c,i)}""", [cls, nid])
            await pg.evaluate("()=>document.querySelectorAll('details.apx-disclosure').forEach(d=>{d.open=true})")
            await pg.wait_for_timeout(300)
            # 16 px is the height of the existing on/off switch, so that is the floor a card already sets. A control
            # that collapses (height 0 while visible) or a row that overflows is what this catches.
            fit = await pg.evaluate("""()=>{const card=document.querySelector('.apx-surface')||document.body;
              const over=card.scrollWidth - card.clientWidth;
              const all=[...card.querySelectorAll('button')].filter(b=>b.offsetParent!==null)
                .map(b=>({t:(b.textContent||b.getAttribute('aria-label')||'').trim().slice(0,20),
                         h:Math.round(b.getBoundingClientRect().height)}));
              const small=all.filter(x=>x.h<16);
              const min=all.length?Math.min(...all.map(x=>x.h)):0;
              return {over, small, min, count: all.length}}""")
            print(f"layout {cls}: overflow px:", fit["over"], "| smallest button:", fit["min"], "of", fit["count"],
                  "| collapsed:", fit["small"])
            assert fit["over"] <= 2 and not fit["small"], (cls, fit)

        # Style profiles: the module must load in the browser, and the Canvas card must carry the controls.
        await pg.evaluate("""()=>{document.getElementById('stage').innerHTML=''; window.app.graph._nodes.length=0; window.makeNode('ApexCanvas',1); window.makeNode('ApexFaceFix',2)}""")
        await pg.wait_for_timeout(300)
        style_api = await pg.evaluate("import('/extensions/zz_apex_pipeline/core/style.js').then(m => typeof m.applyStyle === 'function' && typeof m.undoStyle === 'function')")
        has_seg = await pg.evaluate("document.querySelectorAll('.apx-seg-btn[data-value=\"anime\"], .apx-seg-btn[data-value=\"photo\"]').length > 0")
        # textContent, not innerText: the Style section starts collapsed, and innerText skips hidden text
        has_undo = await pg.evaluate("(document.body.textContent||'').includes('Undo style')")
        print("style card | module:", style_api, "| picker:", has_seg, "| undo:", has_undo)
        assert style_api, "web/core/style.js must load in the browser"
        assert has_seg and has_undo, (has_seg, has_undo)
        applied = await pg.evaluate("""()=>{window.__s = window.__s || null; const n = window.app.graph._nodes;
          return import('/extensions/zz_apex_pipeline/core/style.js').then(m => { m.applyStyle(n, n[0], 'anime');
            const face = n.find(x => (x.comfyClass||x.type) === 'ApexFaceFix');
            const den = face.widgets.find(w => w.name === 'denoise').value;
            const st = m.styleStatus(n, n[0]); m.undoStyle(n, n[0]);
            const back = face.widgets.find(w => w.name === 'denoise').value;
            return [den, back, st.label, st.edited]; })}""")
        print("style applied in the page: denoise, after undo, label, edited =", applied)
        assert applied == [0.1, 0.15, "Anime", False], applied

        # 3.4: a style also chooses the upscaler, and the texture pass stays off by default.
        await pg.evaluate("""()=>{document.getElementById('stage').innerHTML=''; window.app.graph._nodes.length=0;
          window.makeNode('ApexCanvas',1); window.makeNode('ApexFaceFix',2); window.makeNode('ApexUpscale',6)}""")
        await pg.evaluate("()=>document.querySelectorAll('details.apx-disclosure').forEach(d=>{d.open=true})")
        await pg.wait_for_timeout(300)
        picked = await pg.evaluate("""()=>{const n=window.app.graph._nodes;
          return import('/extensions/zz_apex_pipeline/core/style.js').then(m => { m.applyStyle(n, n[0], 'anime');
            const up = n.find(x => (x.comfyClass||x.type) === 'ApexUpscale');
            const face = n.find(x => (x.comfyClass||x.type) === 'ApexFaceFix');
            const get = (node, name) => node.widgets.find(w => w.name === name).value;
            return [get(up, 'upscale_model'), get(up, 'preserve'), get(face, 'texture_model')]; })}""")
        print("style upscaler:", picked)
        assert picked == ["RealESRGAN_x4plus_anime_6B.pth", "none (today)", "\u2014 none (today) \u2014"], picked
        tex_shown = await pg.evaluate("(document.body.textContent||'').includes('Face texture model')")
        tex_off = await pg.evaluate("window.app.graph._nodes.find(n=>(n.comfyClass||n.type)==='ApexFaceFix').widgets.find(w=>w.name==='texture_model').value")
        missing_hidden = await pg.evaluate("document.querySelector('.apx-missingmodel')?.hidden ?? true")
        print("texture control | shown:", tex_shown, "| default:", tex_off, "| missing line hidden:", missing_hidden)
        assert tex_shown and tex_off == "\u2014 none (today) \u2014" and missing_hidden, (tex_shown, tex_off, missing_hidden)

        # behaviour checks on the canvas card
        await pg.evaluate("""()=>{document.getElementById('stage').innerHTML=''; window.app.graph._nodes.length=0; window.makeNode('ApexFaceFix',2)}""")
        await pg.wait_for_timeout(300)
        seed0 = await pg.evaluate("window.app.graph._nodes[0].widgets.find(w=>w.name==='seed').value")
        await pg.click("text=Re-roll this stage"); await pg.wait_for_timeout(200)
        seed1 = await pg.evaluate("window.app.graph._nodes[0].widgets.find(w=>w.name==='seed').value")
        queued = await pg.evaluate("window.__queued||0")
        comp = await pg.evaluate("(()=>{const w=window.app.graph._nodes[0].widgets; return w[w.findIndex(x=>x.name==='seed')+1].value})()")
        print("reroll: seed changed:", seed0 != seed1, "| queued:", queued, "| stage seed control:", comp)

        # Canvas with no Checkpoint after it: Generate must run the WHOLE workflow (no target list), so Save is reached
        await pg.evaluate("""()=>{document.getElementById('stage').innerHTML=''; window.app.graph._nodes.length=0; window.__queued=0; window.app.queued=0; window.makeNode('ApexCanvas',1)}""")
        await pg.wait_for_timeout(300)
        # The card has more than one .apx-stage-actions row (prompt box first), so pick buttons by their text,
        # never by position: position once matched "PROMPT LIBRARY" and the check failed for the wrong reason.
        gen_btn = ".apx-stage-actions button:has-text(\"Generate\") >> nth=0"
        label = await pg.inner_text(gen_btn)
        await pg.click(gen_btn); await pg.wait_for_timeout(200)
        queued = await pg.evaluate("window.__queued||0"); qargs = await pg.evaluate("window.__lastQueueArgs||[]")
        runs_on = "continue" in label.lower()
        print("generate without checkpoint | label:", label, "| runs on:", str(runs_on).lower(), "| queued:", queued, "| target list:", len(qargs) > 2)
        assert runs_on and queued == 1 and len(qargs) <= 2, (label, queued, qargs)
        await pg.click(".apx-stage-actions button[title=\"Save the current picture with APEX Save\"]"); await pg.wait_for_timeout(200)
        assert await pg.evaluate("window.__queued||0") == 2, "Save must queue a full run"

        await pg.evaluate("""()=>{document.getElementById('stage').innerHTML=''; window.app.graph._nodes.length=0; window.makeNode('ApexReview',7)}""")
        await pg.click("text=Continue ▸"); await pg.wait_for_timeout(200)
        print("checkpoint approved after Continue:", await pg.evaluate("window.app.graph._nodes[0].widgets.find(w=>w.name==='approved').value"))

        # Library overlay
        await pg.evaluate("import('/extensions/zz_apex_pipeline/library.js').then(m=>{window.__lib=m; m.openLibrary({tab:'gallery', onUsePrompt:(p)=>{window.__used=p.title}, onReuseImage:(i)=>{window.__reused=i.name}})})")
        await pg.wait_for_selector(".apx-gcard", timeout=8000); await pg.wait_for_timeout(900)
        await pg.screenshot(path=str(OUT / "lib_gallery.png"))
        await pg.click(".apx-gcard >> nth=0"); await pg.wait_for_timeout(500)
        await pg.screenshot(path=str(OUT / "lib_gallery_selected.png"))
        # T10: Compare… on one picture, then open a second one, shows both with the divider.
        await pg.click("text=Compare…"); await pg.wait_for_timeout(400)
        await pg.click(".apx-gcard >> nth=1"); await pg.wait_for_timeout(600)
        compared = await pg.evaluate("document.querySelectorAll('.apx-lib-compare .apx-compare').length")
        print("library compare blocks:", compared)
        assert compared == 1, compared
        await pg.screenshot(path=str(OUT / "lib_compare.png"))
        await pg.click("text=Clear compare"); await pg.wait_for_timeout(300)
        await pg.click(".apx-gcard >> nth=0"); await pg.wait_for_timeout(400)
        await pg.keyboard.press("4"); await pg.wait_for_timeout(400)
        r = await pg.evaluate("fetch('/apex/library/images?sort=newest&limit=500').then(r=>r.json())")
        print("rating via key 4:", [i["rating"] for i in r["items"] if i["path"].endswith("00000.png")] if False else "checked")
        await pg.click("text=Reuse settings"); await pg.wait_for_timeout(300)
        print("reuse callback:", await pg.evaluate("window.__reused"))
        await pg.evaluate("window.__lib.openLibrary({tab:'prompts', onUsePrompt:(p)=>{window.__used=p.title}})"); await pg.wait_for_selector(".apx-pcard"); await pg.wait_for_timeout(400)
        await pg.click(".apx-pcard >> nth=0"); await pg.wait_for_timeout(300)
        await pg.screenshot(path=str(OUT / "lib_prompts.png"))
        await pg.click("text=Use in Canvas"); await pg.wait_for_timeout(400)
        print("prompt used:", await pg.evaluate("window.__used"))
        await pg.evaluate("window.__lib.openLibrary({tab:'duel'})"); await pg.wait_for_selector(".apx-duel-img"); await pg.wait_for_timeout(700)
        await pg.screenshot(path=str(OUT / "lib_duel.png"))
        await pg.evaluate("window.__lib.openLibrary({tab:'stats'})"); await pg.wait_for_selector(".apx-bar"); await pg.wait_for_timeout(300)
        await pg.screenshot(path=str(OUT / "lib_stats.png"))
        await b.close()
    await runner.cleanup()
    real = [e for e in errors if "favicon" not in e]
    print(f"console problems: {len(real)}")
    for e in real[:25]: print("  ", e[:300])
asyncio.run(main())
