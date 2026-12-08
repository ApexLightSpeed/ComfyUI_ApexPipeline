#!/usr/bin/env python3
"""Generates the APEX card-header art: midnight-blue field with fine champagne-gold contour lines.
Matches the blue/gold interface tokens (core/tokens.css). Run: python dev/make_header_art.py"""
import numpy as np
from pathlib import Path
from PIL import Image, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "web" / "art"
W, H, SS = 1400, 360, 2


def field(seed, w, h):
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    x /= w; y /= h
    f = np.zeros((h, w), np.float32)
    for _ in range(7):
        kx, ky = rng.uniform(-3.2, 3.2, 2); ph = rng.uniform(0, 6.283); amp = rng.uniform(0.4, 1.0)
        f += amp * np.sin(kx * 6.283 * x * 1.7 + ky * 6.283 * y * 1.1 + ph)
    f += 0.6 * np.sin(5 * x + 2.5 * np.sin(3 * y + seed))
    return f


def make(name, seed, lines=9, tint=0.0, size=None, dest=None):
    W_, H_ = size or (W, H)
    w, h = W_ * SS, H_ * SS
    f = field(seed, w, h)
    f = (f - f.min()) / (f.max() - f.min())
    d = np.abs(((f * lines) % 1.0) - 0.5)                      # distance to a contour level
    thin = np.clip(1 - d / 0.012, 0, 1) ** 1.5                 # fine bright line
    soft = np.clip(1 - d / 0.07, 0, 1) ** 2                    # faint halo
    # background: deep midnight navy, lighter toward one corner
    y, x = np.mgrid[0:h, 0:w].astype(np.float32); x /= w; y /= h
    glow = np.exp(-(((x - (0.2 + 0.6 * tint)) / 0.45) ** 2 + ((y - 0.4) / 0.9) ** 2))
    bg = np.stack([8 + 10 * glow, 12 + 16 * glow, 24 + 38 * glow], -1)
    gold = np.array([226, 190, 120], np.float32)
    fade = (0.35 + 0.65 * np.sin(f * 9 + seed) ** 2)[..., None]   # lines swell and thin like brush gilding
    img = bg + soft[..., None] * np.array([28, 24, 14]) * 0.5 + thin[..., None] * gold * fade
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    bloom = im.filter(ImageFilter.GaussianBlur(5 * SS))
    im = Image.blend(im, Image.fromarray(np.clip(np.asarray(im, np.float32) + np.asarray(bloom, np.float32) * 0.55, 0, 255).astype(np.uint8)), 0.6)
    im = im.resize((W_, H_), Image.LANCZOS)
    im.save((dest or OUT) / name, quality=90, optimize=True)
    print("wrote", name)


make("apex-flow-matrix.jpg", 11, 9, 0.0)
make("apex-flow-detailer.jpg", 23, 8, 0.5)
make("apex-flow-archive.jpg", 37, 10, 1.0)
make("apex-port-flow.jpg", 51, 8, 0.3, size=(1200, 675))
make("apex-port-flow.jpg", 51, 8, 0.3, size=(1200, 675), dest=OUT.parent)
