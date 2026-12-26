"""themes.py — how the windows look: themes/*.toml, own ones in ~/.config/hercules-stream/themes.

A theme needs four colours; the others are mixed from them (themes/README.md). The choice belongs to
the user, not to a profile, and is kept in the file `theme` next to `language`.
"""
import os
import sys

try:
    import tomllib as _toml
except ImportError:                                        # <3.11 source installs
    try:
        import tomli as _toml
    except ImportError:                                    # pragma: no cover
        _toml = None

import paths
from render import parse_rgb

DEFAULT = "night"
SHAPES = ("round", "square", "pixel", "classic")
_bad = set()
_count = 0                                                 # every use() makes a new ttk theme


def mix(a, b, t):
    """Colour between `a` (t=0) and `b` (t=1) as #rrggbb."""
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(parse_rgb(a), parse_rgb(b)))


def light(colour):
    r, g, b = parse_rgb(colour)
    return r * .299 + g * .587 + b * .114 > 140


class Theme:
    def __init__(self, key, d):
        self.key, self.name = key, str(d.get("name") or key)
        self.background = str(d.get("background") or "")   # the matching display background
        self.shape = d.get("shape", "round")
        if self.shape not in SHAPES:
            raise ValueError("shape %r (use %s)" % (self.shape, ", ".join(SHAPES)))
        self.classic = self.shape == "classic"
        self.radius = max(0, min(13, int(d.get("radius", 8)))) if self.shape == "round" else 0
        if self.classic:                                   # the plain look, only the text colours are ours
            self.panel, self.text, self.muted = "#dcdad5", "#000000", "#777777"
            self.ok, self.bad, self.warn, self.link = "#1a7f37", "#c0392b", "#8a6d00", "#2a6fdb"
            self.accent, self.device, self.line = "#2a6fdb", "#101014", "#9a9890"
            return
        c = d.get("colors") or {}
        self.window, self.panel, self.text, self.accent = (mix(c[k], c[k], 0)
                                                           for k in ("window", "panel", "text", "accent"))
        dark = not light(self.panel)
        own = {"field": mix(self.panel, self.text, .09), "line": mix(self.panel, self.text, .24),
               "muted": mix(self.panel, self.text, .68), "device": "#101014",
               "accent_text": max(("#ffffff", "#000000"), key=lambda k: contrast(k, self.accent) * (1.6 if k == "#ffffff" else 1)),
               "link": mix(self.accent, self.text, .35),
               "ok": "#4cc38a" if dark else "#1a7f37", "bad": "#ff7b72" if dark else "#b3261e",
               "warn": "#e3b341" if dark else "#7a5d00"}
        for k, v in own.items():
            setattr(self, k, mix(c.get(k, v), c.get(k, v), 0))

    def font(self, size=10, *more):
        return ("TkFixedFont" if self.shape == "pixel" else "TkDefaultFont", size) + more


def folders():
    return [os.path.join(paths.ROOT, "themes"),
            os.path.join(os.path.dirname(paths.default_config()), "themes")]


def available():
    """{key: Theme}, an own theme replaces a supplied one of the same name. Bad files are left out."""
    out = {}
    for folder in folders():
        for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
            if f.endswith(".toml"):
                try:
                    with open(os.path.join(folder, f), "rb") as fh:
                        out[f[:-5]] = Theme(f[:-5], _toml.load(fh))
                except Exception as e:
                    if f in _bad:
                        continue
                    _bad.add(f)                            # say it once
                    print("theme %s: %s: %s" % (f, type(e).__name__, e), file=sys.stderr, flush=True)
    return dict(sorted(out.items(), key=lambda kv: (kv[0] != DEFAULT, kv[1].name.lower())))


def _file():
    return os.path.join(os.path.dirname(paths.default_config()), "theme")


def current():
    found = available()
    try:
        with open(_file(), encoding="utf-8") as fh:
            key = fh.read().strip()
    except (OSError, UnicodeDecodeError):
        key = DEFAULT
    return found.get(key) or found.get(DEFAULT) or Theme("retro", {"name": "Retro", "shape": "classic"})


def choose(key):
    os.makedirs(os.path.dirname(_file()), exist_ok=True)
    with open(_file(), "w", encoding="utf-8") as fh:
        fh.write(key + "\n")


# ---------------------------------------------------------------- drawing


def tile(th, fill, line, size=28, width=1):
    """Box in the shape of the theme on the panel colour; ttk stretches it between the corners."""
    from PIL import Image, ImageDraw
    if th.shape == "pixel":
        n = size // 2
        im = Image.new("RGB", (n, n), th.panel)
        d = ImageDraw.Draw(im)
        d.rectangle((1, 0, n - 2, n - 1), fill=line)
        d.rectangle((0, 1, n - 1, n - 2), fill=line)
        d.rectangle((1, 1, n - 2, n - 2), fill=fill)
        return im.resize((size, size), Image.NEAREST)
    k = 4
    im = Image.new("RGB", (size * k, size * k), th.panel)
    ImageDraw.Draw(im).rounded_rectangle((0, 0, size * k - 1, size * k - 1), th.radius * k, fill=fill,
                                         outline=line, width=width * k)
    return im.resize((size, size), Image.LANCZOS)


def _arrow(th, colour):
    from PIL import Image, ImageDraw
    k = 1 if th.shape == "pixel" else 4
    im = Image.new("RGB", (9 * k, 6 * k), th.field)
    ImageDraw.Draw(im).polygon([(0, 0), (9 * k - 1, 0), (4.5 * k - .5, 5 * k)], fill=colour)
    big = Image.new("RGB", (20, 8), th.field)
    big.paste(im.resize((9, 6), Image.LANCZOS), (4, 1))
    return big


def use(root):
    """Give the window the chosen theme, before its widgets are made. Returns the Theme."""
    global _count
    import tkinter as tk
    from tkinter import ttk
    th, s = current(), ttk.Style(root)
    listbox = "*TCombobox*Listbox."
    if th.classic:
        if "clam" in s.theme_names():
            s.theme_use("clam")
        if getattr(root, "_theme_images", None):           # back from another theme
            root.tk.call("tk_setPalette", "#d9d9d9")
            for k, v in (("background", "#ffffff"), ("foreground", "#000000"),
                         ("selectBackground", "#4a6984"), ("selectForeground", "#ffffff")):
                root.option_add(listbox + k, v)
        return th

    from PIL import ImageTk
    _count += 1
    name = "hercules%d" % _count
    s.theme_create(name, parent="clam")
    s.theme_use(name)
    images = root._theme_images = []

    def pic(im):
        images.append(ImageTk.PhotoImage(im, master=root))
        return images[-1]

    def box(element, normal, *states):
        edge = max(4, min(13, th.radius + 1))              # a tile is 28 wide: leave a middle to stretch
        s.element_create(element, "image", pic(tile(th, *normal)),
                         *[st[:-1] + (pic(tile(th, *st[-1])),) for st in states],
                         border=edge, sticky="nswe", padding=0)

    hover = mix(th.field, th.text, .12)
    box("Hs.button", (th.field, th.line), ("disabled", (th.panel, mix(th.panel, th.line, .5))),
        ("pressed", (th.accent, th.accent)), ("active", (hover, th.accent)))
    box("HsMain.button", (th.accent, th.accent), ("pressed", (mix(th.accent, th.panel, .3),) * 2),
        ("active", (mix(th.accent, th.text, .18),) * 2))
    box("Hs.field", (th.field, th.line), ("focus", (th.field, th.accent)), ("active", (th.field, th.muted)))
    box("Hs.frame", (th.panel, th.line))
    s.element_create("Hs.arrow", "image", pic(_arrow(th, th.muted)), ("active", pic(_arrow(th, th.text))), sticky="")

    s.configure(".", background=th.panel, foreground=th.text, fieldbackground=th.field, bordercolor=th.line,
                troughcolor=th.field, lightcolor=th.panel, darkcolor=th.panel, insertcolor=th.text,
                selectbackground=th.accent, selectforeground=th.accent_text, font=th.font()[0], focuscolor=th.accent)
    s.map(".", foreground=[("disabled", mix(th.panel, th.text, .4))], background=[])

    def button(style, element, pad, **kw):
        s.layout(style, [(element, {"sticky": "nswe", "children": [
            ("Button.padding", {"sticky": "nswe", "children": [("Button.label", {"sticky": "nswe"})]})]})])
        s.configure(style, padding=pad, anchor="center", **kw)

    button("TButton", "Hs.button", (12, 6))
    s.map("TButton", foreground=[("disabled", mix(th.panel, th.text, .4)), ("pressed", th.accent_text)])
    for style in ("Main.TButton", "On.TButton"):           # as large as the others: nothing moves
        button(style, "HsMain.button", (12, 6), foreground=th.accent_text)
        s.map(style, foreground=[("disabled", th.accent_text)])
    button("Small.TButton", "Hs.button", (4, 6))
    s.layout("Drop.TButton", [("Hs.field", {"sticky": "nswe", "children": [
        ("Hs.arrow", {"side": "right", "sticky": ""}),
        ("Button.padding", {"sticky": "nswe", "children": [("Button.label", {"sticky": "nswe"})]})]})])
    s.configure("Drop.TButton", padding=(6, 5, 2, 5))
    s.layout("TEntry", [("Hs.field", {"sticky": "nswe", "children": [
        ("Entry.padding", {"sticky": "nswe", "children": [("Entry.textarea", {"sticky": "nswe"})]})]})])
    s.configure("TEntry", padding=(8, 5))
    s.layout("TCombobox", [("Hs.field", {"sticky": "nswe", "children": [
        ("Hs.arrow", {"side": "right", "sticky": ""}),
        ("Combobox.padding", {"expand": "1", "sticky": "nswe", "children": [
            ("Combobox.textarea", {"sticky": "nswe"})]})]})])
    s.configure("TCombobox", padding=(8, 5))
    s.map("TCombobox", foreground=[("disabled", mix(th.panel, th.text, .4))],
          selectbackground=[("readonly", th.field)], selectforeground=[("readonly", th.text)])
    s.layout("TLabelframe", [("Hs.frame", {"sticky": "nswe"})])
    s.configure("TLabelframe.Label", foreground=th.muted)
    s.configure("TCheckbutton", indicatorbackground=th.field, indicatorforeground=th.accent_text,
                upperbordercolor=th.line, lowerbordercolor=th.line, indicatorsize=14,
                indicatormargin=(2, 2, 8, 2))
    s.map("TCheckbutton", background=[], indicatorbackground=[("selected", th.accent)])
    s.configure("Horizontal.TProgressbar", background=th.accent, lightcolor=th.accent, darkcolor=th.accent)
    s.configure("TScrollbar", background=th.field, arrowcolor=th.text)
    s.map("TScrollbar", background=[("active", hover)])
    s.layout("Bare.TNotebook", [])                         # pages without tabs, the window has its own switch
    s.layout("Bare.TNotebook.Tab", [])
    s.configure("Bare.TNotebook", padding=0, borderwidth=0)

    for k, v in (("background", th.field), ("foreground", th.text), ("selectBackground", th.accent),
                 ("selectForeground", th.accent_text), ("borderWidth", 0)):
        root.option_add(listbox + k, v)
    root.tk.call("tk_setPalette", "background", th.panel, "foreground", th.text, "activeBackground", hover,
                 "activeForeground", th.text, "selectBackground", th.accent, "selectForeground", th.accent_text,
                 "highlightColor", th.accent, "insertBackground", th.text)
    try:
        root.configure(background=th.panel)
    except tk.TclError:
        pass
    return th


def contrast(a, b):
    def lum(c):
        v = [x / 255 for x in parse_rgb(c)]
        v = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    x, y = sorted((lum(a), lum(b)))
    return (y + .05) / (x + .05)


def selftest():
    """The supplied themes load, their texts are readable and their background exists."""
    import panel
    from i18n import DE
    bad, found = [], {}
    pictures = panel.backgrounds()
    folder = folders()[0]
    for f in sorted(os.listdir(folder)):
        if f.endswith(".toml"):
            with open(os.path.join(folder, f), "rb") as fh:
                th = found[f] = Theme(f[:-5], _toml.load(fh))
            if th.background not in pictures:
                bad.append("%s: background %r" % (f, th.background))
            if th.name not in DE:
                bad.append("%s: name not translated" % f)
            for k in () if th.classic else ("text", "muted", "ok", "bad", "warn", "link"):
                if contrast(getattr(th, k), th.panel) < 4.5:
                    bad.append("%s: %s on panel %.1f:1" % (f, k, contrast(getattr(th, k), th.panel)))
            if not th.classic and contrast(th.accent_text, th.accent) < 3:
                bad.append("%s: text on accent %.1f:1" % (f, contrast(th.accent_text, th.accent)))
    if DEFAULT + ".toml" not in found or not any(t.classic for t in found.values()):
        bad.append("default or classic theme missing")
    looks = panel.bar_colours()
    for name in pictures:
        if os.path.dirname(pictures[name]) == os.path.join(paths.ROOT, "backgrounds"):
            look = looks.get(name)
            if not look:
                bad.append("%s: no bar colours" % name)
            elif min(contrast(c, look["background"]) for c in look["bars"]) < 3:
                bad.append("%s: a bar is hard to see" % name)
    for b in bad:
        print("  theme " + b)
    print("  themes: %d, backgrounds: %d: %s" % (len(found), len(pictures), "FAIL" if bad else "OK"))
    return not bad
