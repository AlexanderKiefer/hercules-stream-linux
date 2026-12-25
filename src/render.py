"""Icons and labels as pixels, plus the config's colour names.

Used by panel.py (device display) and the config editor's preview.
"""
import os
import subprocess

from paths import FONTS, ICONS, ROOT

W_ICON, H_ICON = 32, 32
W_LBL, H_LBL = 110, 16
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

    def __init__(self, scale=1):
        """`scale` > 1 = the same pictures in a higher resolution, for the editor's preview."""
        from PIL import Image, ImageDraw, ImageFont     # only needed at startup
        self.Image, self.ImageDraw = Image, ImageDraw
        self.scale = scale
        self.icon_size = (W_ICON * scale, H_ICON * scale)
        self.font = (ImageFont.truetype(LBL_FONT, LBL_SIZE * scale) if os.path.exists(LBL_FONT)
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
        try:
            subprocess.run(["rsvg-convert", "-w", str(w), "-h", str(h), path, "-o", tmp],
                           check=True, capture_output=True)
            return self.Image.open(tmp).convert("RGBA")
        finally:
            os.unlink(tmp)

    def icon_rgba(self, name):
        """name/path -> 32x32 RGBA image (times scale); '' or unresolvable -> fully transparent (clears the
        slot)."""
        canvas = self.Image.new("RGBA", self.icon_size, (0, 0, 0, 0))
        path = self.resolve(name) if name else None
        if name and path is None:
            print("  (icon %s %r not found — clearing slot)" %
                  ("file" if os.path.sep in name else "name", name))
        if path is None:
            return canvas
        try:
            if path.lower().endswith(".svg"):
                im = self._rasterize_svg(path, *self.icon_size)
            else:
                im = self.Image.open(path).convert("RGBA")
        except Exception as e:               # one bad picture must not switch the display off
            print("  (icon %r not usable: %s)" % (name, e))
            return canvas
        if not path.lower().endswith(".svg"):
            im.thumbnail(self.icon_size)
            grow = min(self.scale, self.icon_size[0] / im.width, self.icon_size[1] / im.height)
            if grow > 1:                     # small pictures keep their size on the panel
                im = im.resize((round(im.width * grow), round(im.height * grow)), self.Image.LANCZOS)
        canvas.paste(im, ((canvas.width - im.width) // 2, (canvas.height - im.height) // 2), im)
        return canvas

    def label_mask(self, text):
        """text -> 110x16 coverage mask (mode L, times scale): centred, cut to fit."""
        im = self.Image.new("L", (W_LBL * self.scale, H_LBL * self.scale), 0)
        if text:
            dr = self.ImageDraw.Draw(im)
            t = text
            bb = dr.textbbox((0, 0), t, font=self.font)
            while t and bb[2] - bb[0] > (W_LBL - 4) * self.scale:
                t = t[:-1]
                bb = dr.textbbox((0, 0), t, font=self.font)
            dr.text((W_LBL * self.scale / 2, LBL_BASE * self.scale), t, font=self.font, fill=255, anchor="ms")
            if LBL_BOOST != 1.0:
                im = im.point(lambda v: min(255, int(v * LBL_BOOST)))
        return im
