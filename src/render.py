"""Icons and labels as pixels, plus the config's colour names.

Used by panel.py (device display) and the config editor's preview.
"""
import os
import subprocess

from paths import FONTS, ICONS, ROOT

W_ICON, H_ICON = 32, 32
W_LBL, H_LBL = 110, 16
OPQ = 0xF << 16                  # marks a pixel as opaque (0 = transparent)
LBL_FONT = os.path.join(FONTS, "NotoSans-SemiBold.ttf")
LBL_SIZE = 14
LBL_BASE = 12                    # common baseline, leaves room for g, y, Ü
LBL_BOOST = 1.6                  # brighter glyph cores, matched to the vendor's label rendering

# bar colors: per-page `colors = [...]` accepts "#rgb", "#rrggbb", or a generic name below.
NAMED_COLORS = {
    "red": (230, 40, 40),     "orange": (235, 130, 40),  "amber": (255, 190, 0),
    "yellow": (240, 200, 40), "lime": (160, 230, 60),    "green": (60, 200, 80),
    "teal": (40, 160, 150),   "cyan": (60, 200, 220),    "blue": (60, 140, 240),
    "purple": (150, 80, 230), "violet": (150, 80, 230),  "magenta": (230, 60, 200),
    "pink": (240, 100, 180),  "discord": (114, 137, 218),
    "white": (255, 255, 255), "grey": (128, 128, 128),   "gray": (128, 128, 128),
}


def parse_rgb(s):
    """'#rgb' / '#rrggbb' / bare hex / generic name -> (r, g, b)."""
    s = str(s).strip().lower()
    if s in NAMED_COLORS:
        r, g, b = NAMED_COLORS[s]
    else:
        h = s.lstrip("#")
        if len(h) == 3 and all(c in "0123456789abcdef" for c in h):
            r, g, b = (int(c * 2, 16) for c in h)
        elif len(h) == 6 and all(c in "0123456789abcdef" for c in h):
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        else:
            raise ValueError("unknown color %r (use #rgb, #rrggbb or one of: %s)"
                             % (s, ", ".join(sorted(NAMED_COLORS))))
    return r, g, b


def parse_color(s):
    """Same, as RGB565 (config editor)."""
    r, g, b = parse_rgb(s)
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)


class Renderer:
    """icons/ asset -> element pixels (icons/README.md documents the names). All rasterizing
    happens at startup (pre-render); nothing in the hot loop touches PIL/rsvg."""

    def __init__(self):
        from PIL import Image, ImageDraw, ImageFont     # only needed at startup
        self.Image, self.ImageDraw = Image, ImageDraw
        self.font = (ImageFont.truetype(LBL_FONT, LBL_SIZE) if os.path.exists(LBL_FONT)
                     else ImageFont.load_default())
        self.index = {}                                  # lower stem -> path (first hit wins)
        for base, _dirs, files in os.walk(ICONS):
            for f in files:
                stem = os.path.splitext(f)[0].lower()
                self.index.setdefault(stem, os.path.join(base, f))

    def resolve(self, name):
        """Icon reference -> file path. Two forms:
        - explicit FILE PATH (contains a '/'): absolute, ~user, $VAR, or repo-root-relative;
        - bare NAME: looked up in the icons/ stem index (then *_24/*_32 variants)."""
        p = os.path.expanduser(os.path.expandvars(name))
        if os.path.sep in p:
            for cand in (p, os.path.join(ROOT, p)):
                if os.path.isfile(cand):
                    return cand
            return None                      # explicit path: no stem-index fallback
        low = name.lower()
        for cand in (low, os.path.splitext(low)[0], low + "_24", low + "_32"):
            if cand in self.index:
                return self.index[cand]
        return None

    def _rasterize_svg(self, path, w, h):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as t:
            tmp = t.name
        subprocess.run(["rsvg-convert", "-w", str(w), "-h", str(h), path, "-o", tmp],
                       check=True, capture_output=True)
        im = self.Image.open(tmp).convert("RGBA")
        os.unlink(tmp)
        return im

    @staticmethod
    def to_px(im):
        """Opaque RGB (composited on black) -> 20-bit element pixels: pure black -> 0 (RLE
        background run, like captured elements), else opaque-nib | RGB565. Compositing on
        black BEFORE conversion keeps the antialias greys the captured elements have."""
        raw = im.tobytes()                   # RGB byte stream
        out = []
        for i in range(0, len(raw), 3):
            r, g, b = raw[i:i + 3]
            v = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
            out.append((OPQ | v) if v else 0)
        return out

    def _on_black(self, rgba):
        bg = self.Image.new("RGB", rgba.size, (0, 0, 0))
        bg.paste(rgba, (0, 0), rgba)
        return bg

    def icon_rgba(self, name):
        """name/path -> 32x32 RGBA image; '' or unresolvable -> fully transparent (clears the
        slot)."""
        canvas = self.Image.new("RGBA", (W_ICON, H_ICON), (0, 0, 0, 0))
        path = self.resolve(name) if name else None
        if name and path is None:
            print("  (icon %s %r not found — clearing slot)" %
                  ("file" if os.path.sep in name else "name", name))
        if path is None:
            return canvas
        if path.lower().endswith(".svg"):
            im = self._rasterize_svg(path, W_ICON, H_ICON)
        else:
            im = self.Image.open(path).convert("RGBA")
            im.thumbnail((W_ICON, H_ICON))
        canvas.paste(im, ((W_ICON - im.width) // 2, (H_ICON - im.height) // 2), im)
        return canvas

    def icon_px(self, name):
        """The same on black, as element pixels for the config editor."""
        return self.to_px(self._on_black(self.icon_rgba(name)))

    def label_mask(self, text):
        """text -> 110x16 coverage mask (mode L): centred, cut to fit."""
        im = self.Image.new("L", (W_LBL, H_LBL), 0)
        if text:
            dr = self.ImageDraw.Draw(im)
            t = text
            bb = dr.textbbox((0, 0), t, font=self.font)
            while t and bb[2] - bb[0] > W_LBL - 4:
                t = t[:-1]
                bb = dr.textbbox((0, 0), t, font=self.font)
            dr.text((W_LBL / 2, LBL_BASE), t, font=self.font, fill=255, anchor="ms")
            if LBL_BOOST != 1.0:
                im = im.point(lambda v: min(255, int(v * LBL_BOOST)))
        return im

    def label_px(self, text):
        """The same as element pixels for the config editor."""
        return self.to_px(self.label_mask(text).convert("RGB"))


def rgb565(v):
    c = v & 0xffff
    return (((c >> 11) & 0x1f) << 3, ((c >> 5) & 0x3f) << 2, (c & 0x1f) << 3)


def to_image(px, W, H):
    """Element pixels -> PIL RGB image."""
    from PIL import Image
    im = Image.new("RGB", (W, H)); im.putdata([rgb565(v) for v in px]); return im
