"""panel.py — draws the Stream 200 XLR display from the config: background, and per page the
icons, labels and bar colours of the four knobs and the four action buttons.

The firmware lays everything out and moves the level bars itself; it only takes pictures and
colours. Control frames are verbatim constants from a capture of the Windows app, the picture
formats are decoded (docs/STREAM200.md). Everything is rendered up front, sending a page takes a
few milliseconds.
"""
import os
import struct

import paths
import render
import sm200
from i18n import T

# Verbatim from the capture, in this order around the two background uploads (seq is replaced).
OPEN = "2800000001085e000000000010020000000000000000000000000000000000000000000000030000"
END_1 = "280000000108a1000000000023000000000000000002020000000000000000000a00000000000000"
LIGHT = "200000000106ac00000000000200000000000000000000000000000064000000"
NEXT = "280000000108ad000000000003000000000000000000000000000000000000000000000000000000"
END_2 = "280000000108f0000000000023000000000000000002020000000000000000000c00000000000000"
# Bar colours, op 0x05 type 0x0c. Replaced: seq, position @16, mix @40, colours @44/48/52/56.
BARS = ("480000000105080000000000" "0c000000" "00000000" + "00" * 16 + "04010000" "01010000"
        "20202000" "f8248000" "f8248000" "f8fcf800" + "00" * 12)
CREATOR, AUDIENCE = 1, 2
N = 4
BACKGROUND = "#101018"
MUTED_GREY = 96


class PanelError(Exception):
    """The device did not acknowledge a display frame."""


def _bgr(rgb):
    return bytes((rgb[2], rgb[1], rgb[0], 0))


def backgrounds():
    """{name: path} of the supplied pictures (backgrounds/) and the user's own ones in
    ~/.config/hercules-stream/backgrounds."""
    out = {}
    for folder in (os.path.join(paths.ROOT, "backgrounds"),
                   os.path.join(os.path.dirname(paths.default_config()), "backgrounds")):
        for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
            stem, ext = os.path.splitext(f)
            if ext.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
                out[stem] = os.path.join(folder, f)
    return out


def bar_colours():
    """{picture: {"bars": [4 colours], "background", "marker"}} from bars.toml beside the pictures."""
    from audio import toml
    out = {}
    for folder in (os.path.join(paths.ROOT, "backgrounds"),
                   os.path.join(os.path.dirname(paths.default_config()), "backgrounds")):
        try:
            with open(os.path.join(folder, "bars.toml"), "rb") as fh:
                for name, look in toml.load(fh).items():
                    for c in look["bars"] + [look["background"], look["marker"]]:
                        render.parse_rgb(c)
                    out[name] = look
        except FileNotFoundError:
            pass
        except Exception as e:                   # the user's file: the colours stay as they are
            print("  (bars.toml in %s: %s)" % (folder, e))
    return out


def background_image(rend, spec):
    """`spec` = a colour, the name of a picture (backgrounds()) or a path (scaled to fill, centre kept)."""
    from PIL import Image, ImageOps
    size, spec = (480, 272), spec or BACKGROUND
    path = rend.resolve(spec) if os.path.sep in spec else backgrounds().get(spec)
    try:
        if path:
            return ImageOps.fit(Image.open(path).convert("RGB"), size)
    except Exception as e:                   # one bad picture must not switch the display off
        print("  (background %r not usable: %s)" % (spec, e))
        return Image.new("RGB", size, render.parse_rgb(BACKGROUND))
    try:
        return Image.new("RGB", size, render.parse_rgb(spec))
    except ValueError:
        print("  (background %r not found, using a plain colour)" % spec)
        return Image.new("RGB", size, render.parse_rgb(BACKGROUND))


def background_bytes(im):
    """480x272 RGB image -> 1024-byte BGRA palette + 8-bit indices."""
    q = im.convert("RGB").quantize(256)
    p = (q.getpalette() + [0] * 768)[:768]
    pal = b"".join(bytes((p[i * 3 + 2], p[i * 3 + 1], p[i * 3], 255)) for i in range(256))
    return pal + q.tobytes()


def icon_bytes(im):
    """32x32 RGBA image -> 1024-byte BGRA palette (entry 0 = transparent) + 8-bit indices."""
    q = im.quantize(255, method=2)                       # 2 = FASTOCTREE, the one with alpha
    p = (q.getpalette("RGBA") + [0] * 1020)[:1020]
    pal = bytes(4) + b"".join(bytes((p[i + 2], p[i + 1], p[i], p[i + 3]))
                              for i in range(0, 1020, 4))
    alpha = im.getchannel("A").tobytes()
    return pal + bytes(v + 1 if a else 0 for v, a in zip(q.tobytes(), alpha))


def dimmed(im):
    """Muted look of an icon: grey and mostly transparent."""
    from PIL import Image
    grey = im.convert("L").point(lambda v: v * 6 // 10)
    return Image.merge("RGBA", (grey, grey, grey, im.getchannel("A").point(lambda v: v * 6 // 10)))


def label_bytes(mask, grey=255):
    """110x16 coverage mask -> 64-byte palette (one grey, 16 alpha steps) + 4-bit indices."""
    pal = b"".join(bytes((grey, grey, grey, i * 17)) for i in range(16))
    v = [(x + 8) // 17 for x in mask.tobytes()]
    return pal + bytes(v[i] << 4 | v[i + 1] for i in range(0, len(v), 2))


def bar_frame(pos, mix, low, high, track, cap):
    b = bytearray(bytes.fromhex(BARS))
    b[16] = pos
    b[40] = mix
    b[44:60] = _bgr(track) + _bgr(low) + _bgr(high) + _bgr(cap)
    return bytes(b)


def level_frame(pos, value):
    """op 0x05 type 0x20: level 0..100 of a knob whose sound is not a device track. The Windows
    app only ever sends mix 1 and the same value for left and right."""
    return struct.pack("<IBBBB3I20xI16x2I4x", 72, 1, 5, 0, 0, 0, 0x20, pos, CREATOR, value, value)


def mark_frame(pos, percent):
    """op 0x05 type 0x40: volume mark next to the bar of such a knob."""
    return struct.pack("<IBBBB3I20xI24xI", 72, 1, 5, 0, 0, 0, 0x40, pos, CREATOR, percent * 100)


def _four(values, default=""):
    return (list(values or []) + [default] * N)[:N]


class Panel:
    """Renders at construction; `begin` and `show` send through an open Transport."""

    def __init__(self, cfg, log=lambda *a: None):
        self.log = log
        self.ok = True
        self.ui = cfg.get("ui") or {}
        self.rend = render.Renderer()
        im = background_image(self.rend, self.ui.get("background"))
        self.back = background_bytes(im)
        self.pages = [self._page(p) for p in cfg.get("pages") or []]

    def _page(self, pg):
        """-> (elements, bars, lanes): [(payload, mix index)], [(frame, muted frame)], and per
        knob its icon and label as (normal, muted). A muted bar has the colour of its background:
        the device keeps metering, because the mute happens on the PC side."""
        r, el, bars, knobs = self.rend, [], [], []
        lanes = _four(pg.get("lanes"))
        rows = ((_four(pg.get("icons")), _four(pg.get("labels") or lanes), 0),
                (_four(pg.get("button_icons")), _four(pg.get("button_labels")),
                 sm200.MIX_AUDIENCE_BASE))
        for pos in range(N):
            for icons, labels, base in rows:
                el.append((icon_bytes(r.icon_rgba(icons[pos])), base + pos))
                el.append((label_bytes(r.label_mask(labels[pos])), base + pos))
            icon, mask = r.icon_rgba(rows[0][0][pos]), r.label_mask(rows[0][1][pos])
            knobs.append(tuple([(icon_bytes(i), pos), (label_bytes(mask, g), pos)]
                               for i, g in ((icon, 255), (dimmed(icon), MUTED_GREY))))
        track = render.parse_rgb(self.ui.get("vu_bg_color", "#20a820"))
        cap = render.parse_rgb(self.ui.get("vu_cap_color", "#ffffff"))
        for pos, c in enumerate(_four(pg.get("colors"), "blue")):
            stops = c if isinstance(c, list) and c else [c or "blue"]
            low, high = render.parse_rgb(stops[0]), render.parse_rgb(stops[-1])
            for mix in (CREATOR, AUDIENCE):
                bars.append((bar_frame(pos, mix, low, high, track, cap),
                             bar_frame(pos, mix, track, track, track, cap)))
        return el, bars, knobs

    # ---- sending. Every method takes and returns the rolling seq.

    def _send(self, tr, frames):
        for f in frames:
            tr.write(f)
            a = tr.read_in(512)
            if not a or len(a) < 8 or a[5] != f[5] | 0x80 or a[6] != f[6]:
                raise PanelError("op%02x seq%d not acknowledged" % (f[5], f[6]))

    def _guard(self, what, fn, tr, seq):
        """Run `fn`; a display problem switches the display off, never the audio."""
        if not self.ok:
            return seq
        try:
            return fn(tr, seq)
        except PanelError as e:
            self.ok = False
            print(T("Display switched off: %s (sound and knobs keep working)") % e)
            self.log("PANEL off in %s: %s", what, e)
            return sm200.next_seq(seq)

    def begin(self, tr, seq=1):
        """Background upload. Belongs before the audio start-up packets, like the Windows app."""
        self.ok = True
        return self._guard("begin", self._begin, tr, seq)

    def _begin(self, tr, seq):
        for part in (OPEN, self.back, END_1, LIGHT, NEXT, self.back, END_2):
            if isinstance(part, str):
                b = bytearray(bytes.fromhex(part))
                b[6] = seq
                frames, seq = [bytes(b)], sm200.next_seq(seq)
            else:
                frames, seq = sm200.background(part, seq)
            self._send(tr, frames)
        self.log("PANEL background sent")
        return seq

    def show(self, tr, page, seq):
        """Icons, labels and bar colours of one page."""
        if page >= len(self.pages):
            return seq
        return self._guard("show", lambda t, s: self._show(t, page, s), tr, seq)

    def _show(self, tr, page, seq):
        elements, bars, _knobs = self.pages[page]
        seq = self._elements(tr, elements, seq)
        seq = self._bars(tr, [b[0] for b in bars], seq)
        self.log("PANEL page %d sent", page)
        return seq

    def _bars(self, tr, frames, seq):
        for f in frames:
            b = bytearray(f)
            b[6] = seq
            self._send(tr, [bytes(b)])
            seq = sm200.next_seq(seq)
        return seq

    def _elements(self, tr, elements, seq):
        for payload, mix in elements:
            frames, seq = sm200.graphic_element(payload, mix, seq)
            self._send(tr, frames)
        return seq

    def mark(self, tr, page, old, new, seq):
        """Redraw what differs between `old` and `new`. Per knob: 0 = not muted, 1 = creator mix,
        2 = audience mix, 3 = both. Each mix has its own bars; icon and label are dimmed for both."""
        if page >= len(self.pages):
            return seq
        _all, bars, knobs = self.pages[page]
        el = [e for i in range(N) if (old[i] == 3) != (new[i] == 3) for e in knobs[i][new[i] == 3]]
        fr = [bars[2 * i + m][new[i] >> m & 1] for i in range(N) for m in (0, 1)
              if (old[i] ^ new[i]) >> m & 1]
        self.log("PANEL muted %s", ["%d%s" % (i + 1, ("", " creator", " audience", "")[n])
                                    for i, n in enumerate(new) if n])
        return self._guard("mark", lambda t, s: self._bars(t, fr, self._elements(t, el, s)),
                           tr, seq)


class Levels:
    """Level bars and volume marks of the lanes the device does not mix (programs, default output)."""

    def __init__(self, log=lambda *a: None):
        self.log = log
        self.turn = 0
        self.sent = [None] * N           # None = the device may still show an older value
        self.marked = [None] * N
        self.missed = 0

    def reset(self):
        self.sent, self.marked = [None] * N, [None] * N

    def send(self, tr, values, seq, marks=(None,) * N):
        """At most one frame per call, knobs in turn. None = not ours. Returns the next seq."""
        if self.missed >= 3:
            return seq
        i, self.turn = self.turn, (self.turn + 1) % N
        done, v, build = self.marked, marks[i], mark_frame
        if v is None or v == done[i]:
            done, v, build = self.sent, values[i], level_frame
        if v is None or v == done[i]:
            return seq
        b = bytearray(build(i, v))
        b[6] = seq
        tr.write(bytes(b))
        a = tr.read_in(512)
        if a and len(a) >= 7 and a[5] == b[5] | 0x80 and a[6] == seq:
            done[i], self.missed = v, 0
        else:
            self.missed += 1
            self.log("LEVEL knob %d not acknowledged%s", i + 1,
                     ", levels off" if self.missed >= 3 else "")
        return sm200.next_seq(seq)


def selftest(cfg):
    """Offline: sizes, order, transparency, and that a missing ack only stops the display."""
    class Fake:
        def __init__(s, limit=10 ** 6): s.out, s.limit = [], limit
        def write(s, f): s.out.append(f)
        def read_in(s, n):
            f = s.out[-1]
            return (None if len(s.out) > s.limit else
                    struct.pack("<IBBBBI", 12, 1, f[5] | 0x80, f[6], 0, 0))
    p = Panel(cfg)
    t = Fake()
    seq = p.show(t, 0, p.begin(t))
    ops = [f[5] for f in t.out]
    ok = p.ok and ops[:137].count(8) == 136 and ops[137:].count(7) == 24 and ops.count(5) == 8
    ok = ok and all(struct.unpack_from("<I", f)[0] == len(f) for f in t.out)
    ok = ok and [f[16] for f in t.out if f[5] == 5] == [0, 0, 1, 1, 2, 2, 3, 3]
    ok = ok and label_bytes(p.rend.label_mask(""))[64:] == bytes(880)
    ok = ok and icon_bytes(p.rend.icon_rgba(""))[1024:] == bytes(1024)
    broken = background_image(p.rend, os.path.abspath(__file__))     # not a picture
    ok = ok and broken.getpixel((0, 0)) == render.parse_rgb(BACKGROUND)
    ok = ok and all(len(e) in sm200.ELEM_SIZES for pg in p.pages for e, _ in pg[0])
    n = len(t.out)
    p.mark(t, 0, (0,) * N, (3, 0, 0, 0), seq)
    ok = ok and [(f[5], f[12], f[16]) for f in t.out[n:]] == [
        (7, 10, 0), (7, 10, 0), (7, 6, 0), (5, 12, 0), (5, 12, 0)]
    ok = ok and all(f[44:48] == f[48:52] == f[52:56] for f in t.out[n + 3:])
    n = len(t.out)
    p.mark(t, 0, (0, 0, 0, 1), (0, 0, 0, 2), seq)                        # one mix each: bars only
    ok = ok and [(f[5], f[16], f[40], f[44:48] == f[48:52]) for f in t.out[n:]] == [
        (5, 3, CREATOR, False), (5, 3, AUDIENCE, True)]
    ok = ok and level_frame(2, 76).hex() == (
        "480000000105000000000000" "20000000" "02000000" + "00" * 20 + "01000000" + "00" * 16
        + "4c0000004c000000" + "00" * 4)
    ok = ok and len(mark_frame(3, 45)) == 72 and mark_frame(3, 45)[68:].hex() == "94110000"
    t, lv = Fake(), Levels()
    lv.send(t, [5] * N, 1, [70] * N)
    ok = ok and t.out[0][12] == 0x40                                     # the mark goes first
    t, lv = Fake(), Levels()
    for _ in range(12):
        lv.send(t, [None, 50, 0, None], 1)
    ok = ok and [(f[16], f[60]) for f in t.out] == [(1, 50), (2, 0)]      # changes only
    t = Fake(limit=0)
    for k in range(40):
        lv.send(t, [k] * N, 1)
    ok = ok and len(t.out) == 3                                          # gives up, no stall
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        p.begin(Fake(limit=5))
    ok = ok and not p.ok and 1 <= seq <= 255
    print("  panel: background, icons, labels, bars, mute, missing ack: %s" % ("OK" if ok else "FAIL"))
    return ok
