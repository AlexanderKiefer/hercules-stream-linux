"""Draws the pictures in this folder: python3 make.py (needs numpy and Pillow).

480x272, dark enough for white names, dithered to the 256 colours the display can show.
"""
import os

import numpy as np
from PIL import Image

W, H, S = 480, 272, 3
Y, X = np.mgrid[0:H * S, 0:W * S].astype(np.float32) / S


def c(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], np.float32)


def mix(a, b, t):
    return a + (b - a) * np.clip(t, 0, 1)[..., None]


def ramp(t, *cs):
    a = np.stack([c(x) for x in cs])
    t = np.clip(t, 0, 1) * (len(cs) - 1)
    i = np.minimum(t.astype(int), len(cs) - 2)
    return a[i] + (a[i + 1] - a[i]) * (t - i)[..., None]


def noise(seed, cell, octaves=5):
    r = np.random.default_rng(seed)
    out, amp, tot = np.zeros_like(X), 1, 0
    for o in range(octaves):
        s = cell / 2 ** o
        g = r.random((int(H / s) + 3, int(W / s) + 3)).astype(np.float32)
        x, y = X / s, Y / s
        xi, yi = x.astype(int), y.astype(int)
        fx, fy = x - xi, y - yi
        fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        out += amp * ((g[yi, xi] * (1 - fx) + g[yi, xi + 1] * fx) * (1 - fy)
                      + (g[yi + 1, xi] * (1 - fx) + g[yi + 1, xi + 1] * fx) * fy)
        tot += amp
        amp *= .5
    return out / tot


def stars(im, seed, n, ymax=H, mx=150):
    r = np.random.default_rng(seed)
    for _ in range(n):
        x, y, a, s = r.integers(2, W - 2), r.integers(2, ymax - 2), r.random() ** 3 * mx + 25, r.choice([1, 1, 1, 2])
        im[y * S:(y + s) * S, x * S:(x + s) * S] += a
    return im


def nebula():
    n, m = noise(3, 150), noise(8, 90)
    im = ramp(np.clip((n - .38) * 3.2, 0, 1) * .9, "#0a0818", "#1c1140", "#46207a", "#7a2f86")
    im = mix(im, c("#123a86"), np.clip((m - .5) * 2.6, 0, 1) * .75)
    return stars(im * .8, 1, 120)


def aurora():
    im = ramp(Y / H, "#050b18", "#08182a", "#0a2030")
    n = noise(5, 120, 3)
    for col, y0, ph in (("#1fd6a0", 120, 0), ("#2f9be0", 165, 1.7), ("#8a4be0", 95, 3.1)):
        d = y0 + 28 * np.sin(X / 70 + ph) + 16 * np.sin(X / 31 + ph * 2) + (n - .5) * 70 - Y
        g = np.where(d > 0, np.exp(-np.maximum(d, 0) / 52), np.exp(np.minimum(d, 0) / 7))
        im += c(col) * (g * (.30 + .14 * np.sin(X / 5.5 + n * 22 + ph)))[..., None]
    return stars(im, 2, 70, 120, 110)


def synthwave():
    hz = 150
    im = np.where((Y < hz)[..., None], ramp(Y / hz, "#0b0620", "#260b45", "#641858"),
                  ramp((Y - hz) / (H - hz), "#1a0733", "#0a0418"))
    r = np.hypot(X - 240, Y - 128)
    sun = (r < 62) & (Y < hz) & ~((Y > 104) & (((Y - 104) % 11) < 3.2 + (Y - 104) * .05))
    im = np.where(sun[..., None], ramp((Y - 66) / 84, "#c98a2c", "#c2406a", "#8a2a86"), im)
    im = im + c("#a02c78") * (np.exp(-np.abs(r - 62) / 16) * ((Y < hz) & (r >= 62)) * .3)[..., None]
    d = np.maximum(Y - hz, .01)
    v = np.abs(((X - 240) / d * 22 + 8) % 16 - 8) * d / 22
    h = np.abs(np.log(d + 3) * 7.5 % 1 - .5)
    g = np.maximum(np.clip(1.1 - v, 0, 1), np.clip((h - .40) * 10, 0, 1) * np.clip(d / 16, .2, 1)) * (Y > hz)
    im += c("#c23ad0") * (g * .55)[..., None] + c("#ff66c8") * (np.exp(-np.abs(Y - hz) / 1.4) * .6)[..., None]
    return stars(im, 4, 50, 90, 120)


def waves():
    im = ramp(Y / H, "#0c1520", "#101f30")
    for i, col in enumerate(("#14304a", "#17405f", "#1a5276", "#1d648c", "#1b5078", "#143a58")):
        f = Y - (62 + i * 36 + 17 * np.sin(X / (78 - i * 5) + i * 1.3) + 8 * np.sin(X / 33 + i * 2.1))
        im = mix(im, c(col) * (.92 - .05 * i), (f > 0) * np.exp(-np.maximum(f, 0) / 95))
        im += c("#4db4ff") * (np.exp(-np.abs(f)) * .32)[..., None]
    return im


def mountains():
    im = stars(ramp(Y / 200, "#081222", "#152c4c", "#3a4a72", "#6b4f6e"), 6, 90, 44)
    r = np.hypot(X - 360, Y - 26)
    im = np.where((r < 13)[..., None], c("#a9b4c8"),
                  im + c("#8fa6cc") * (np.exp(-np.maximum(r - 13, 0) / 9) * .3)[..., None])
    for i, (col, b, a) in enumerate((("#2c3b5e", 128, 62), ("#1c2a48", 158, 60), ("#111d34", 190, 52), ("#0a1322", 226, 40))):
        f = Y - (b - (noise(20 + i, 95 - i * 8, 6)[0] - .5) * a * 2.4)[None, :]
        im = mix(im, c(col), f * 2)
        im += c("#46587c") * ((f > 0) * np.exp(-np.maximum(f, 0) / 26) * .16)[..., None]
    return im


def topo():
    base = noise(12, 150, 3)
    n = base * 17
    gy, gx = np.gradient(n)
    line = np.clip(1.25 - (.5 - np.abs(n % 1 - .5)) / (np.hypot(gx, gy) * S + 1e-3), 0, 1)
    return (ramp(base * 1.6 - .3, "#10201f", "#18302e", "#22423d")
            + c("#4fd0b0") * (line * np.where(np.round(n) % 4 == 0, .42, .22))[..., None])


def hexagon():
    q = np.stack([X / 19, Y / 19], -1)
    r = np.array([1, 1.7320508], np.float32)
    a, b = (q % r) - r / 2, ((q - r / 2) % r) - r / 2
    g = np.where(((a ** 2).sum(-1) < (b ** 2).sum(-1))[..., None], a, b)
    cid = np.round((q - g) * 2)
    e = .5 - np.maximum(np.abs(g[..., 0]), np.abs(g[..., 0]) * .5 + np.abs(g[..., 1]) * .8660254)
    v = np.sin(cid[..., 0] * 12.9898 + cid[..., 1] * 7.233) * 437.585 % 1
    im = mix(np.zeros_like(q[..., :1]) + c("#0d0e13"), c("#1d2029"), v)
    for col, x, y in (("#e23b3b", 400, 40), ("#e2762b", 60, 250)):
        im += c(col) * ((v > .72) * np.exp(-(((X - x) / 190) ** 2 + ((Y - y) / 115) ** 2)) * .42)[..., None]
    return im * np.clip(e * 14, .22, 1)[..., None]


def lines():
    d = (X * .5 + Y) % 136
    e = np.minimum(d, 136 - d)
    im = np.zeros((H * S, W * S, 3), np.float32) + c("#050505")
    im += c("#ffd400") * (np.clip(1.4 - np.abs(e - 4), 0, 1) * .5 + np.clip(1.1 - np.abs(e - 9), 0, 1) * .22)[..., None]
    return mix(im, c("#1b1b1b"), ((X - Y) % 8 < 1) * .7)


def pixel():
    """Night scene in blocks of 4 pixels, few colours, hard steps."""
    p = 4
    x, y = np.floor(X / p), np.floor(Y / p)                                 # 120 x 68 blocks
    sky = np.array([c(k) for k in ("#0d0b2a", "#151238", "#201a4a", "#33235c", "#4c2c68", "#6a3a6c")])
    t = y / 9 + ((x + y) % 2) * .5 * ((y % 9) > 5)                          # checker pattern between the steps
    im = sky[np.clip(t, 0, 5).astype(int)]
    r = np.random.default_rng(9)
    for _ in range(42):
        im = np.where(((x == r.integers(1, 119)) & (y == r.integers(1, 11)))[..., None], c("#8f8fc4"), im)
    im = np.where((np.hypot(x - 89.5, y - 6) < 4.4)[..., None], c("#b9b48c"), im)
    im = np.where((np.hypot(x - 91.5, y - 5) < 3.6)[..., None], c("#201a4a"), im)
    for seed, base, amp, col, edge in ((1, 34, 9, "#2a2456", "#3d3474"), (2, 43, 8, "#1b2a4a", "#2c4468"), (3, 53, 5, "#12303a", "#256050")):
        rr = np.random.default_rng(seed)
        hgt = np.cumsum(rr.integers(-1, 2, 120))
        hgt = (base - np.clip(hgt - hgt.mean(), -amp, amp)).astype(int)[np.clip(x[0].astype(int), 0, 119)][None, :]
        im = np.where((y >= hgt)[..., None], c(col), im)
        im = np.where((y == hgt)[..., None], c(edge), im)
    return im


def retro():
    """Quiet desktop of the nineties: teal weave, scan lines."""
    im = np.zeros((H * S, W * S, 3), np.float32) + c("#0f4a4c")
    x, y = np.floor(X / 2), np.floor(Y / 2)
    im = mix(im, c("#16595b"), ((x % 8 < 4) ^ (y % 8 < 4)) * .8)
    im = mix(im, c("#0b3a3c"), ((x + y) % 4 == 0) * .8)
    return im * (1 - .22 * (Y % 4 >= 2))[..., None]


def bubbles():
    """Round: soft discs."""
    im = ramp((X / W + Y / H) / 2, "#141432", "#2a1a48", "#4a2050")
    r = np.random.default_rng(14)
    for i in range(26):
        x, y, s = r.uniform(-20, 500), r.uniform(-20, 290), r.uniform(14, 62)
        d = np.hypot(X - x, Y - y)
        col = c(("#5a6cf0", "#a04be0", "#e0508c", "#3aa0d8")[i % 4])
        im += col * (np.clip(s - d, 0, 1) * r.uniform(.07, .17) + np.clip(1.3 - np.abs(d - s), 0, 1) * .16)[..., None]
    return im


def blocks():
    """Square: mosaic of tiles with thin gaps."""
    s = 34
    i, j = np.floor(X / s).astype(int), np.floor(Y / s).astype(int)
    v = np.random.default_rng(5).random((9, 16))[j, i]
    im = mix(ramp((i / 14 + j / 8) / 2, "#0e2036", "#17324a", "#1b4650"), c("#2f86a0"), np.clip(v - .55, 0, 1) * 1.0)
    im = mix(im, c("#d07a2c"), (v > .93) * .5)
    u, w = X % s, Y % s
    im = mix(im, c("#ffffff"), ((u < 1.5) | (w < 1.5)) * .07)
    return im * np.where((u > s - 2) | (w > s - 2), .35, 1)[..., None]


ALL = dict(nebula=nebula, aurora=aurora, synthwave=synthwave, waves=waves, mountains=mountains, topo=topo,
           hexagon=hexagon, lines=lines, pixel=pixel, retro=retro, bubbles=bubbles, blocks=blocks)


def contrast(a):
    """White names against the bright spots behind them (rows 50-66), as in WCAG."""
    v = a[50:66] / 255
    lum = (np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4) * [.2126, .7152, .0722]).sum(-1)
    return 1.05 / (np.percentile(lum, 99) + .05)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    for name, f in ALL.items():
        im = Image.fromarray(np.clip(f(), 0, 255).astype(np.uint8)).resize((W, H), Image.LANCZOS)
        a, k = np.asarray(im, np.float32), 1.0
        while contrast(a * k) < 7:
            k -= .03
        im = Image.fromarray((a * k).astype(np.uint8))
        q = im.quantize(256, method=Image.Quantize.MEDIANCUT)
        p = (list(q.getpalette()) + [0] * 768)[:768]
        p = np.array(p).reshape(-1, 3)                       # the panel has 5/6/5 bits per colour
        for ch, bits in ((0, 5), (1, 6), (2, 5)):
            p[:, ch] = (p[:, ch] >> (8 - bits)) * 255 // (2 ** bits - 1)
        q.putpalette(p.astype(np.uint8).tobytes())
        out = im.quantize(palette=q, dither=Image.Dither.FLOYDSTEINBERG)
        path = os.path.join(here, name + ".png")
        out.save(path, optimize=True)
        rgb = out.convert("RGB")
        print("%-10s brightness x%.2f  contrast %4.1f:1  %3d colours  %3d KB" % (
            name, k, contrast(np.asarray(rgb, np.float32)), len(rgb.getcolors(99999)), os.path.getsize(path) // 1024))
