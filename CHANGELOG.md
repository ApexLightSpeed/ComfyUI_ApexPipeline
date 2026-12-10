# Changelog

## 3.0.0

First release of APEX: a new interface for Krea 2 in ComfyUI, built on Lonecatone's nodes. Sixteen nodes, seven workflows, a prompt library and a rating gallery.

This is a new pack, not an update to the earlier four-node Apex Pipeline. Remove the old folder before installing, and start from the workflows in this repo.

- Canvas has a **Save drafts to library** switch (on by default). Every Canvas picture is saved to `output/APEX/drafts`, so the library sees it even when a run is paused before APEX Save. Drafts no longer pile up: only the newest 20 are kept, and any draft you rated, picked, tagged or put in a collection is kept for good. Like a picture with the heart (next to Generate on Canvas, on every library card, or press L in the library): liked pictures are kept for good, and the library has a **♥ Liked** filter.
- APEX Save now hashes models and LoRAs by default so Civitai can link them, and its Metadata section starts open.
- Workflow cards are laid out at their own natural height, with no empty space.
- Fixed cards growing while you drag their corner. Height fitting now stands down during a resize, only grows afterwards, and has a limiter so it can never run away.
- Nodes 2.0: fixed the card running away from the cursor while resizing. The host stretches the card to the node's height, so the "natural height" measurement was reading the stretched height back as content. The measurement now lifts that stretch.
- **Reuse settings** in the Library now loads the LoRAs the image was made with (file and strength), not just the prompt and sampler. It reads the LoRA list that Lonecatone's save node embeds in each PNG, or `<lora:name:strength>` tags in the prompt. Names are matched to your installed LoRAs; one that is not installed is added but left switched off, with a message. An image with no LoRA information leaves your current stack alone. Images saved before this are re-read once automatically.
- New **Photo · gentle** style preset: a lower denoise for Face Fix and Eye Fix, for photographic work where the fix was smoothing skin and lips.
- **Reuse settings** now restores everything an image was made with: prompt, seed, size, sampler, the exact LoRA stack (strengths and on/off), and the Studio card's model, text encoder, VAE and speed profile. Files are matched to what is installed on this machine, and anything missing is reported and left alone. Images saved by APEX Save and Canvas drafts carry the workflow it reads. Older images without one still restore the prompt, seed, sampler and any LoRA tags.
- Canvas drafts now embed the workflow, so they can be reused exactly and carry the Civitai workflow credit.
