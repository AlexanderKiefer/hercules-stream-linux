"""deviceview.py — the Stream 200 XLR as a picture to click on (config editor, all themes but Retro).

A place on the device is a tuple: ("knob", 0-3), ("button", 0-3) or ("side", name of the control).
"""
import math
import time
import tkinter as tk
from functools import lru_cache
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from i18n import T
from themes import mix

W, H = 672, 552
DISPLAY = (24, 66)                                         # its top left corner, 480 x 272
SPLIT = 202                                                # display: knobs above, buttons below
BODY = (12, 54, 660, 546)
KNOB_Y, KNOB_R = 390, 33
ROW = (444, 482)                                           # the four action buttons
SIDE = {"mute": (516, 66, 648, 126), "link": (516, 132, 579, 192), "page": (585, 132, 648, 192),
        "creator": (516, 198, 648, 338)}                   # ends with the display
DIAL, DIAL_R = (582, 419.5), 62.5                          # as high as the knobs and buttons together

LOCK = (40, 520)                                           # the padlock at the bottom left
BAR_TOP, BAR_H = 78, 120                                   # level bars on the display
RED = "#ff5252"
OFF = "#4a4a54"                                            # what is muted

PIXEL_CHAIN = ("......####.", ".....#....#", "....#.....#", "....#..#..#", "......#..#.", "..##.#.##..",
               ".#..#......", "#..#..#....", "#.....#....", "#....#.....", ".####......")


def place_at(x, y):
    """The control at a point of the picture, or None."""
    dx, dy = x - DISPLAY[0], y - DISPLAY[1]
    if 0 <= dx < 480 and 0 <= dy < 272:
        return ("knob" if dy < SPLIT else "button"), int(dx // 120)
    if 0 <= dx < 480 and KNOB_Y - KNOB_R - 6 <= y <= KNOB_Y + KNOB_R + 6:
        return "knob", int(dx // 120)
    if 0 <= dx < 480 and ROW[0] <= y <= ROW[1]:
        return "button", int(dx // 120)
    for name, (x0, y0, x1, y1) in SIDE.items():
        if x0 <= x <= x1 and y0 <= y <= y1:
            return "side", name
    if (x - DIAL[0]) ** 2 + (y - DIAL[1]) ** 2 <= (DIAL_R + 6) ** 2:
        return "side", "headset"
    return None


class _Pen:
    """Draws in window pixels: smooth, or in blocks of 3 pixels for the pixel look."""

    def __init__(self, th, size, ground):
        self.block = th.shape == "pixel"
        self.k = 1 / 3 if self.block else 3
        self.im = Image.new("RGB", tuple(round(v * self.k) for v in size), ground)
        self.d = ImageDraw.Draw(self.im)
        self.radius = {"round": 1.0, "pixel": .5}.get(th.shape, 0) * (th.radius / 8 if th.radius else 1)
        self.size = size

    def _box(self, box):
        x0, y0, x1, y1 = (v * self.k for v in box)
        return (round(x0), round(y0), max(round(x0), round(x1) - 1), max(round(y0), round(y1) - 1))

    def box(self, box, r, fill=None, line=None, width=1):
        self.d.rounded_rectangle(self._box(box), r * self.radius * self.k, fill=fill, outline=line,
                                 width=max(1, round(width * self.k)))

    def disc(self, x, y, r, fill=None, line=None, width=1):
        self.d.ellipse(self._box((x - r, y - r, x + r, y + r)), fill=fill, outline=line,
                       width=max(1, round(width * self.k)))

    def line(self, points, colour, width=2):
        self.d.line([(x * self.k, y * self.k) for x, y in points], fill=colour,
                    width=max(1, round(width * self.k)), joint="curve")

    def arc(self, x, y, r, start, end, colour, width):
        self.d.arc(self._box((x - r, y - r, x + r, y + r)), start, end, fill=colour,
                   width=max(1, round(width * self.k)))

    def capsule(self, a, b, width, colour):
        self.line([a, b], colour, width)
        for x, y in (a, b):
            self.disc(x, y, width / 2, colour)

    def done(self):
        return self.im.resize(self.size, Image.NEAREST if self.block else Image.LANCZOS)


def knob(th, percent, muted):
    """A knob that shows its volume, for the locked window: turned line and a ring that fills up."""
    p, ground = _Pen(th, (84, 84), mix(th.device, "#000000", .55)), mix(th.device, "#ffffff", .16)
    colour = OFF if muted else th.accent
    p.arc(42, 42, 40, 135, 405, ground, 4)
    if percent:
        p.arc(42, 42, 40, 135, 135 + 2.7 * percent, colour, 4)
    p.disc(42, 42, KNOB_R, mix(th.device, "#ffffff", .07), ground, 1.5)
    p.disc(42, 42, KNOB_R - 9, mix(th.device, "#ffffff", .12))
    a = math.radians(135 + 2.7 * percent)
    p.line([(42 + r * math.cos(a), 42 + r * math.sin(a)) for r in (KNOB_R - 5, 12)], "#d8d8e0", 3)
    return p.done()


def phones(th):
    """Small headphones on a side button: this mix is the one you hear."""
    p = _Pen(th, (24, 21), mix(th.device, "#ffffff", .07))
    p.arc(12, 11, 7, 180, 0, "#d8d8e0", 2)
    for x in (5.5, 18.5):
        p.line([(x, 11), (x, 17)], "#d8d8e0", 4)
    return p.done()


def body(th, place):
    """The device without the display; the chosen control is marked in the accent colour."""
    p = _Pen(th, (W, H), th.panel)
    p.box((0, 0, W, H), 14, th.window)
    dark, edge, face, ink = th.device, mix(th.device, "#ffffff", .16), mix(th.device, "#ffffff", .07), "#d8d8e0"
    p.box(BODY, 24, dark, mix(th.window, th.text, .22), 1.5)
    p.box((18, 60, 510, 494), 12, mix(th.device, "#000000", .55))

    def lit(kind, what):
        return place == (kind, what)

    for c in range(4):
        x = DISPLAY[0] + 60 + c * 120
        on = lit("knob", c)
        p.disc(x, KNOB_Y, KNOB_R, face, th.accent if on else edge, 3 if on else 1.5)
        p.disc(x, KNOB_Y, KNOB_R - 9, mix(th.device, "#ffffff", .12))
        p.line([(x, KNOB_Y - KNOB_R + 5), (x, KNOB_Y - 12)], th.accent if on else ink, 3)
        on = lit("button", c)
        p.box((x - 51, ROW[0], x + 51, ROW[1]), 9, face, th.accent if on else edge, 3 if on else 1.5)
    for name, area in SIDE.items():
        on = lit("side", name)
        p.box(area, 9, face, th.accent if on else edge, 3 if on else 1.5)
    # own simple symbols: speaker crossed out, chain, pages
    x, y = 582, 96
    p.d.polygon([(a * p.k, b * p.k) for a, b in ((x - 14, y - 5), (x - 7, y - 5), (x + 2, y - 13), (x + 2, y + 13),
                                                  (x - 7, y + 5), (x - 14, y + 5))], fill=ink)
    p.arc(x + 1, y, 12, -50, 50, ink, 2)
    p.line([(x - 16, y + 14), (x + 16, y - 14)], th.accent, 3)
    x, y = 547.5, 162
    if p.block:
        for j, row in enumerate(PIXEL_CHAIN):
            for i, dot in enumerate(row):
                if dot == "#":
                    p.im.putpixel((round(x * p.k) - 5 + i, round(y * p.k) - 5 + j), (216, 216, 224))
    else:
        for a, b in ((-12, -3), (3, 12)):                  # two links, tilted by 45 degrees
            p.capsule((x + a, y - a), (x + b, y - b), 13, ink)
            p.capsule((x + a, y - a), (x + b, y - b), 8, face)
        p.line([(x - 5, y + 5), (x + 5, y - 5)], ink, 2.5)
    p.box((606, 154, 621, 175), 3, None, ink, 2)
    p.box((612, 148, 627, 169), 3, face, ink, 2)               # the front sheet is at the top right
    p.line([(582, 216), (582, 320)], edge, 1.5)

    def person(x, y, size, ground=None):
        p.disc(x, y, 6 * size, ground, ink, 2)
        p.arc(x, y + 20 * size, 11 * size, 180, 0, ink, 2)
        p.line([(x - 11 * size + 1, y + 20 * size), (x + 11 * size - 1, y + 20 * size)], ink, 2)

    person(545, 246, 1.1)                                  # creator: one person and a microphone
    p.box((561, 249, 568, 260), 4, ink)
    p.line([(564.5, 260), (564.5, 268)], ink, 2)
    p.line([(560, 268), (569, 268)], ink, 2)
    person(601, 245, .75)                                  # audience: a group
    person(629, 245, .75)
    p.box((604, 250, 626, 270), 0, face)
    person(615, 247, 1.1, face)
    on = lit("side", "headset")
    p.arc(*DIAL, DIAL_R, 122, 58, th.accent if on else "#c4c4cc", 9)
    p.disc(*DIAL, DIAL_R - 20, face, edge, 1.5)
    x, y = DIAL[0], DIAL[1] + DIAL_R - 8
    p.arc(x, y, 9, 180, 0, ink, 2)
    for a in (-8, 8):
        p.line([(x + a, y), (x + a, y + 7)], ink, 4)
    return p.done()


class DeviceView(tk.Canvas):
    def __init__(self, parent, th, choose, page, add, menu, drop):
        """Called on a click: choose(place), page(index), add() and menu(x, y) for the page shown.
        drop((page, place), (page, place), copy) after dragging a knob or button onto another."""
        super().__init__(parent, width=W, height=H, background=th.panel, highlightthickness=0)
        self.th, self.choose, self.page, self.add, self.menu, self.drop = th, choose, page, add, menu, drop
        self.drag = None                                   # what is held: dict(page, place, x, y, image, ...)
        self.body = lru_cache(maxsize=16)(lambda place: body(th, place))
        self.chips = []                                    # (x0, x1, page, "add", "menu", "back" or "on")
        self.first, self.seen, self.shown = 0, None, None  # first page in the bar, (pages, page) it was made for
        self.locked = None                                 # locked: operate("button", "act1", "press") and so on
        self.toggle = lambda: None                         # a click on the padlock
        self.text = self.over = None                       # shown at the bottom instead of the name
        self.pressed = self.turning = self.wheel = None
        self.now, self.last = [None] * 4, None             # volumes per knob: [creator, audience] or [program]
        self.set = {}                                      # knob -> (the same as turned here, until; None = still held)
        self.mix = self.heard = None                       # the mix the knobs here change, the one the device plays
        self.linked = False                                # the knobs here change both
        self.phones = ImageTk.PhotoImage(phones(th), master=self)
        self.knob = lru_cache(maxsize=256)(lambda *a: ImageTk.PhotoImage(knob(th, *a), master=self))
        for event, step in (("<Button-4>", -1), ("<Button-5>", 1)):
            self.bind(event, lambda e, s=step: self._wheel(e, s))
        self.bind("<Button-1>", self._click)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Motion>", self._move)
        self.bind("<Leave>", lambda e: self._over(None))

    def _move(self, e):
        hit = self._at(e.x, e.y)
        self.configure(cursor="hand2" if hit and (not self.locked or hit != ("side", "headset")) else "")
        self._over(hit)

    def _over(self, hit):
        """Explains the padlock while the pointer is on it."""
        if hit != self.over:
            self.over = hit
            self._line()

    def _line(self):
        text = self.text
        if self.over == ("lock", 0):
            text = T("Back to the settings") if self.locked else T("Streamer mode: use the device from here")
        elif self.locked and self.over == ("side", "creator"):
            text = T("Headphone symbol: the mix you hear")
        self.itemconfigure("line", text=text or "STREAM 200 XLR", fill=self.th.accent if text else "#8a8a96")

    def say(self, text):
        """A short notice at the bottom, None = the name again."""
        self.text = text
        self._line()

    def _wheel(self, e, step):
        if e.y <= 48:
            self._scroll(step)
        elif self.locked:
            hit = self._at(e.x, e.y)
            if hit and hit[0] == "knob":
                c = hit[1]
                levels = self.set[c][0] if c in self.set else self.now[c]
                if levels:
                    self._aim(c, levels, -2 * step)
                    if self.wheel:
                        self.after_cancel(self.wheel[0])
                        if self.wheel[1] != c:
                            self._send(self.wheel[1])
                    self.wheel = self.after(200, lambda: self._send(c)), c     # once, when it rests

    def _mine(self, c):
        """Which of its volumes knob c changes."""
        return range(len(self.now[c])) if self.linked or len(self.now[c]) == 1 else (self.mix,)

    def _aim(self, c, levels, by):
        """Turn knob c in the picture, `by` percent from `levels`. The device follows with _send()."""
        self.set[c] = [max(0, min(100, v + by)) if k in self._mine(c) else v for k, v in enumerate(levels)], None
        self.live(*self.last)

    def _send(self, c):
        self.wheel = None
        if c in self.set and self.now[c] and self.locked:
            levels = self.set[c][0]
            self.set[c] = levels, time.monotonic() + 1.5   # until the device reports it
            self.locked("set", c, [v if k in self._mine(c) else None for k, v in enumerate(levels)])
            self.live(*self.last)

    def _virtual(self, what, x):
        """The device switches these two only by itself. Here they choose what the knobs of the picture change."""
        if self.heard is None:
            return
        if what == "link":
            self.linked = not self.linked
        else:
            self.mix = int(x >= 582)
        self.live(*self.last)

    def release(self):
        """The window is no longer locked."""
        self.set.clear()
        self.mix = self.heard = None
        self.linked = False

    # ---- locked: the picture operates the device

    def _use(self, e):
        hit = self._at(e.x, e.y)
        if not hit:
            return
        kind, what = hit
        if kind == "chip":
            if what in ("back", "on"):
                self._scroll(1 if what == "on" else -1)
            else:
                self.locked("page", what)
        elif kind == "knob":
            self.turning = [what, e.x - e.y, self.now[what], False]     # a click pushes it, dragging turns it
        elif hit != ("side", "headset"):
            self.pressed = "act%d" % (what + 1) if kind == "button" else what
            if what in ("link", "creator"):
                self._virtual(what, e.x)
            self.locked("button", self.pressed, "press")

    def _turn(self, e):
        if self.turning:
            what, start, levels, moved = self.turning
            way = e.x - e.y - start                        # up and right = louder
            if levels and self.now[what] and (moved or abs(way) >= 6):
                self.turning[3] = True
                self._aim(what, levels, round(way / 2))

    def _let_go(self):
        turning, pressed, self.turning, self.pressed = self.turning, self.pressed, None, None
        if turning and turning[3]:
            self._send(turning[0])
        elif turning:
            self.locked("push", turning[0], 3 if self.linked else 1 << (self.mix or 0))
        if pressed:
            self.locked("button", pressed, "release")

    def live(self, state, programs):
        """What the device shows now: bars, volumes, mutes. `state` as sent by livelink.Server or None.
        programs = per knob whether it is a program, with one pair of bars in the middle."""
        self.delete("live")
        self.last = state, programs
        s = state or {"bars": [None] * 4, "vol": [None] * 4, "muted": [0] * 4, "red": 0, "all": False, "mix": None, "head": 0}

        if s["mix"] != self.heard:                         # changed at the device: the picture follows
            self.heard = self.mix = s["mix"]

        def box(x0, y0, x1, y1, colour):
            self.create_rectangle(x0, y0, x1, y1, fill=colour, outline="", width=0, tags="live")
        for c, program in enumerate(programs):
            if program is None:
                continue
            bars, vol = s["bars"][c], s["vol"][c]
            self.now[c] = vol
            mine = 0 if program or not self.mix else 1     # the bars the knob belongs to
            turned, until = self.set.get(c, (None, None))
            if turned and vol and len(turned) == len(vol):
                if until and (time.monotonic() > until or all(abs(a - b) <= 1 for a, b in zip(turned, vol))):
                    del self.set[c]
                else:
                    vol = turned
                    self.create_text(DISPLAY[0] + 60 + 120 * c, KNOB_Y, text=str(vol[mine]), fill="#ffffff",
                                     font=self.th.font(11, "bold"), tags=("live", "value"))
            off = s["muted"][c]
            if vol:
                self.create_image(DISPLAY[0] + 60 + 120 * c, KNOB_Y, tags="live",
                                  image=self.knob(vol[mine], bool(off == 3 or off >> mine & 1)))
            for k, x in enumerate((59,) if program else (44, 73)):
                x, top = DISPLAY[0] + 120 * c + x, DISPLAY[1] + BAR_TOP
                v = bars[k] if bars and k < len(bars) else 0
                y = top + BAR_H - round(v * BAR_H / 100)
                for a, b in ((x - 8, x), (x + 2, x + 10)):
                    if off == 3 or off >> k & 1:
                        box(a, top, b, top + BAR_H, OFF)
                        continue
                    box(a, top, b, y, self.track)          # the bar itself is part of the picture
                    box(a, y - 1, b, y, self.cap)
                if vol and k < len(vol):
                    y = top + BAR_H - round(vol[k] * BAR_H / 100)
                    box(x + 12, y, x + 13, top + BAR_H, "#ffffff")
                    box(x + 10, y, x + 13, y + 1, "#ffffff")
        self.tag_raise("value")
        for c in range(4):
            self.itemconfigure("number%d" % c, fill=RED if s["red"] >> c & 1 else "#d8d8e0")
        if s["all"]:
            x0, y0, x1, y1 = SIDE["mute"]
            self.create_rectangle(x0 + 3, y0 + 3, x1 - 3, y1 - 3, outline=RED, width=2, tags="live")
        for k in (0, 1):
            self.itemconfigure("mix%d" % k, fill=self.th.accent if self.mix is not None and (
                self.linked or self.mix == k) else "#d8d8e0")
        if self.heard is not None:
            self.create_image((549, 615)[self.heard], 317, image=self.phones, tags="live")
        if self.linked:
            x0, y0, x1, y1 = SIDE["link"]
            self.create_rectangle(x0 + 3, y0 + 3, x1 - 3, y1 - 3, outline=self.th.accent, width=2, tags="live")
        if s["head"]:
            r = DIAL_R - 4.5
            self.create_arc(DIAL[0] - r, DIAL[1] - r, DIAL[0] + r, DIAL[1] + r, start=238, style="arc", width=5,
                            extent=-2.96 * s["head"], outline=self.th.accent, tags="live")

    def _at(self, x, y):
        if (x - LOCK[0]) ** 2 + (y - LOCK[1]) ** 2 <= 256:
            return "lock", 0
        if 10 <= y <= 42:
            return next((("chip", n) for x0, x1, n in self.chips if x0 <= x <= x1), None)
        return place_at(x, y)

    def _scroll(self, step):
        """Other pages in the bar, without choosing one."""
        first = max(0, min(self.last_first, self.first + step))
        if first != self.first:
            self.first = first
            self.show(*self.shown)

    def _fit(self, font, text, room=112):
        """The text, shortened to this width, and its width."""
        def width(t):
            item = self.create_text(0, -50, text=t, font=font)
            x0, _, x1, _ = self.bbox(item) or (0, 0, 0, 0)
            self.delete(item)
            return x1 - x0
        if width(text) > room:
            while text and width(text + "…") > room:
                text = text[:-1]
            text = text.rstrip() + "…"
        return text, max(34, width(text) + 26)

    def _bar(self, font, names, current):
        """[(what, text, width)] of the page bar. What does not fit is reached with ‹ and ›."""
        pages = [(i,) + self._fit(font, n) for i, n in enumerate(names)]
        tail = [] if self.locked else [("add",) + self._fit(font, "+"), ("menu",) + self._fit(font, "⋯")]
        self.last_first = 0
        room = W - 44 - sum(t[2] + 8 for t in tail) + 8
        if sum(p[2] + 8 for p in pages) <= room:
            self.first = 0
            return pages + tail
        back, on = ("back",) + self._fit(font, "‹"), ("on",) + self._fit(font, "›")
        room -= back[2] + on[2] + 24

        def fitting(first):
            used, end = 0, first
            while end < len(pages) and used + pages[end][2] <= room:
                used += pages[end][2] + 8
                end += 1
            return end
        while fitting(self.last_first) < len(pages):
            self.last_first += 1
        if self.seen != (len(names), current):             # another page was chosen: bring it into view
            self.first = min(self.first, current)
            while fitting(self.first) <= current:
                self.first += 1
        self.seen = (len(names), current)
        self.first = min(self.first, self.last_first)
        return [back] + pages[self.first:fitting(self.first)] + [on] + tail

    def _click(self, e):
        hit = self._at(e.x, e.y)
        if hit and hit[0] == "lock":
            self.toggle()
        elif self.locked:
            self._use(e)
        elif hit and hit[0] == "chip":
            if hit[1] == "add":
                self.add()
            elif hit[1] in ("back", "on"):
                self._scroll(1 if hit[1] == "on" else -1)
            elif hit[1] == "menu":
                self.menu(e.x_root, e.y_root)
            else:
                self.page(hit[1])
        elif hit:
            if hit[0] != "side":
                self.drag = {"page": self.shown[2], "place": hit, "x": e.x, "y": e.y, "image": None}
            self.choose(hit)

    def _drag(self, e):
        if self.locked:
            self._turn(e)
            return
        d = self.drag
        if not d:
            return
        if d["image"] is None:
            if abs(e.x - d["x"]) + abs(e.y - d["y"]) < 12:  # still a click
                return
            kind, c = d["place"]
            part = self.shown[0].crop((c * 120, 0 if kind == "knob" else SPLIT, c * 120 + 120,
                                       SPLIT if kind == "knob" else 272)).convert("RGB")
            part = part.resize((part.width * 3 // 4, part.height * 3 // 4), Image.LANCZOS)
            d["image"] = ImageTk.PhotoImage(part, master=self)
        d.update(x=e.x, y=e.y, copy=bool(e.state & 4))
        hit = self._at(e.x, e.y)
        if hit and hit[0] == "chip" and isinstance(hit[1], int) and hit[1] != self.shown[2]:
            self.page(hit[1])                              # over the bar: go on in that page
        self._held()

    def _target(self):
        """The knob or button below the pointer that can take what is held."""
        d, hit = self.drag, self._at(self.drag["x"], self.drag["y"])
        ok = hit and hit[0] == d["place"][0] and (self.shown[2], hit) != (d["page"], d["place"])
        return hit if ok else None

    def outline(self, place):
        """Marks where something would be dropped, None = nowhere."""
        self.delete("drop")
        if place:
            x, y = DISPLAY[0] + place[1] * 120 if place[0] != "side" else 0, DISPLAY[1]
            box = (SIDE[place[1]] if place[0] == "side" else
                   (x + 2, y + 3, x + 117, y + SPLIT - 3) if place[0] == "knob" else (x + 2, y + SPLIT + 1, x + 117, y + 269))
            self.create_rectangle(*box, outline=self.th.accent, width=4, tags="drop")

    def _held(self):
        """Draws what is dragged and where it would go."""
        self.delete("drag")
        d, to = self.drag, self._target()
        self.outline(to)
        x, y = d["x"] + 14, d["y"] + 10
        self.create_image(x, y, anchor="nw", image=d["image"], tags="drag")
        w, h = d["image"].width(), d["image"].height()
        self.create_rectangle(x, y, x + w, y + h, outline=self.th.accent, width=2, tags="drag")
        if d["copy"]:
            self.create_oval(x + w - 12, y - 12, x + w + 12, y + 12, fill=self.th.accent, outline="", tags="drag")
            self.create_text(x + w, y, text="+", font=self.th.font(12, "bold"), fill=self.th.accent_text, tags="drag")

    def _release(self, e):
        if self.locked:
            self._let_go()
            return
        d = self.drag
        if d and d["image"]:
            d.update(x=e.x, y=e.y)
            to = self._target()
            self.drag = None
            self.delete("drag", "drop")
            if to:
                self.drop((d["page"], d["place"]), (self.shown[2], to), bool(e.state & 4))
            elif self.shown[2] != d["page"]:
                self.page(d["page"])                       # let go beside everything: back to where it was
        self.drag = None

    def show(self, display, names, current, place):
        """`display` = what the panel shows (480 x 272), `names` of the pages, the chosen `place`."""
        th = self.th
        self.shown = display, names, current, place
        im = self.body(place).copy()
        im.paste(display, DISPLAY)
        if place and place[0] != "side":
            c, d = place[1], ImageDraw.Draw(im)
            y0, y1 = (3, SPLIT - 3) if place[0] == "knob" else (SPLIT + 1, 269)
            box = [DISPLAY[0] + c * 120 + 2, DISPLAY[1] + y0, DISPLAY[0] + c * 120 + 117, DISPLAY[1] + y1]
            d.rounded_rectangle(box, th.radius, outline=th.accent, width=2)
        p = _Pen(th, (32, 32), th.device)
        ink = th.accent if self.locked else "#d8d8e0"
        shift = 0 if self.locked else 6                    # open: the shackle is beside the body
        p.arc(16 + shift, 12, 5.5, 180, 0, ink, 2.2)
        p.line([(10.5 + shift, 12), (10.5 + shift, 16)], ink, 2.2)
        if self.locked:
            p.line([(21.5, 12), (21.5, 16)], ink, 2.2)
        p.box((8, 15, 24, 27), 3, ink)
        im.paste(p.done(), (LOCK[0] - 16, LOCK[1] - 16))
        # pages: one field each, + for a new one, ⋯ to rename or delete
        font = th.font(10, "bold")
        self.delete("all")
        bar = self._bar(font, names, current)
        x = (W - sum(b[2] for b in bar) - 8 * (len(bar) - 1)) / 2
        self.chips = []
        p = _Pen(th, (W, 48), th.window)                   # drawn whole, only the middle is used
        for what, _, w in bar:
            on = what == current
            p.box((x, 10, x + w, 42), 9, th.accent if on else mix(th.window, th.text, .08),
                  th.accent if on else mix(th.window, th.text, .22), 1.5)
            self.chips.append((x, x + w, what))
            x += w + 8
        im.paste(p.done().crop((18, 6, W - 18, 48)), (18, 6))
        self.image = ImageTk.PhotoImage(im, master=self)
        self.create_image(0, 0, anchor="nw", image=self.image)
        ends = {"back": self.first > 0, "on": self.first < self.last_first}
        for (x0, x1, what), (_, text, _) in zip(self.chips, bar):
            self.create_text((x0 + x1) / 2, 26, text=text, font=font, fill=th.accent_text if what == current else
                             th.text if ends.get(what, True) else th.muted)
        for c in range(4):
            self.create_text(DISPLAY[0] + 60 + c * 120, (ROW[0] + ROW[1]) / 2, text=str(c + 1),
                             font=th.font(11, "bold"), fill="#d8d8e0", tags="number%d" % c)
        for k, (x, t) in enumerate(((549, "Creator"), (615, "Audience"))):
            self.create_text(x, 298, text=t, font=th.font(8), fill="#d8d8e0", tags="mix%d" % k)
        self.create_text(W / 2, 520, text="STREAM 200 XLR", font=th.font(11, "bold"), fill="#8a8a96", tags="line")
        self._line()
        if self.drag and self.drag["image"]:
            self._held()


def _follow(widget, var, do):
    """Call do() when `var` changes, as long as the widget exists."""
    name = var.trace_add("write", do)
    widget.bind("<Destroy>", lambda e: var.trace_remove("write", name), add="+")


def _dot(th, cell, colour, ground):
    p = _Pen(th, cell, ground)
    p.box((0, 0) + tuple(cell), 7, colour)
    return p.done()


class Picker(tk.Canvas):
    """A field of pictures or colours; a click puts the value into the variable or calls pick(value)."""

    def __init__(self, parent, th, var, items, cell, cols, ground, names=False, pick=None):
        """items = [(value, picture or colour)]"""
        self.pick = pick or var.set
        self.th, self.var, self.items, self.cols, self.names = th, var, items, cols, names
        self.cw, self.ch = cell[0] + 8, cell[1] + (22 if names else 8)
        self.cell = cell
        self.dots = []
        rows = -(-len(items) // cols)
        super().__init__(parent, width=self.cw * cols, height=self.ch * rows, background=ground,
                         highlightthickness=0, cursor="hand2")
        for i, (value, look) in enumerate(items):
            x, y = i % cols * self.cw + 4, i // cols * self.ch + 4
            if isinstance(look, str):
                self.dots.append(ImageTk.PhotoImage(_dot(th, cell, look, ground), master=self))
                self.create_image(x, y, anchor="nw", image=self.dots[-1])
            elif look is None:                             # no picture
                self.create_line(x + 7, y + cell[1] // 2, x + cell[0] - 7, y + cell[1] // 2, fill="#8a8a96", width=2)
            else:
                self.create_image(x, y, anchor="nw", image=look)
            if names:
                self.create_text(x + cell[0] // 2, y + cell[1] + 9, text=T(value.capitalize()), font=th.font(8),
                                 fill=th.muted)
        self.bind("<Button-1>", self._click)
        _follow(self, var, self.mark)
        self.mark()

    def _click(self, e):
        i = e.y // self.ch * self.cols + e.x // self.cw
        if e.x < self.cw * self.cols and 0 <= i < len(self.items):
            self.pick(self.items[i][0])

    def mark(self, *_):
        self.delete("mark")
        for i, (value, _) in enumerate(self.items):
            if value == self.var.get():
                x, y = i % self.cols * self.cw + 2, i // self.cols * self.ch + 2
                self.create_rectangle(x, y, x + self.cell[0] + 3, y + self.cell[1] + 3, outline=self.th.accent,
                                      width=2, tags="mark")


class Tiles(tk.Canvas):
    """Large fields with a symbol and a name, one of them is chosen."""
    CW, CH, GAP = 64, 56, 5

    def __init__(self, parent, th, items, chosen, pick, drag, cols=5):
        """items = [(value, name, RGBA picture)]; pick(value) on a click. While a field is dragged
        drag(value, x, y, False) gets the place on the screen, with True when it is let go."""
        rows = -(-len(items) // cols)
        super().__init__(parent, width=cols * (self.CW + self.GAP) - self.GAP,
                         height=rows * (self.CH + self.GAP) - self.GAP, background=th.panel,
                         highlightthickness=0, cursor="hand2")
        self.th, self.items, self.chosen, self.pick, self.cols, self.over = th, items, chosen, pick, cols, None
        self.drag, self.held, self.ghost = drag, None, None
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", self._let_go)
        self.bind("<Motion>", lambda e: self._hover(self._at(e)))
        self.bind("<Leave>", lambda e: self._hover(None))
        self.draw()

    def _box(self, i):
        x, y = i % self.cols * (self.CW + self.GAP), i // self.cols * (self.CH + self.GAP)
        return x, y, x + self.CW, y + self.CH

    def _at(self, e):
        return next((i for i in range(len(self.items)) for b in [self._box(i)]
                     if b[0] <= e.x < b[2] and b[1] <= e.y < b[3]), None)

    def _hover(self, i):
        if i != self.over:
            self.over = i
            self.draw()

    def _press(self, e):
        self.held = (self._at(e), e.x, e.y)

    def _move(self, e):
        i, x, y = self.held or (None, 0, 0)
        if i is None or self.ghost is None and abs(e.x - x) + abs(e.y - y) < 12:
            return
        top = self.winfo_toplevel()
        if self.ghost is None:
            self.ghost = tk.Canvas(top, width=self.CW, height=self.CH, highlightthickness=0)
            self.ghost.create_image(0, 0, anchor="nw", image=self.cut[i])
            self.ghost.create_text(self.CW // 2, 43, text=self.items[i][1], font=self.th.font(8), fill=self.th.text)
        self.ghost.place(x=e.x_root - top.winfo_rootx() + 12, y=e.y_root - top.winfo_rooty() + 8)
        tk.Misc.tkraise(self.ghost)
        self.drag(self.items[i][0], e.x_root, e.y_root, False)

    def _let_go(self, e):
        (i, *_), self.held = self.held or (None,), None
        if self.ghost is not None:
            self.ghost.destroy()
            self.ghost = None
            self.drag(self.items[i][0], e.x_root, e.y_root, True)
        elif i is not None and i == self._at(e):
            self.choose(self.items[i][0])
            self.pick(self.chosen)

    def choose(self, value):
        self.chosen = value
        self.draw()

    def draw(self):
        th = self.th
        p = _Pen(th, (int(self["width"]), int(self["height"])), th.panel)
        for i, (value, _, _) in enumerate(self.items):
            on = value == self.chosen
            fill = mix(th.field, th.accent, .3) if on else mix(th.field, th.text, .1) if i == self.over else th.field
            p.box(self._box(i), 9, fill, th.accent if on else th.line, 2.5 if on else 1.2)
        im = p.done()
        for i, (_, _, icon) in enumerate(self.items):
            x, y = self._box(i)[:2]
            im.paste(Image.new("RGB", icon.size, th.text), (x + (self.CW - icon.width) // 2, y + 7), icon.getchannel("A"))
        self.image = ImageTk.PhotoImage(im, master=self)
        self.cut = [ImageTk.PhotoImage(im.crop(self._box(i)), master=self) for i in range(len(self.items))]
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self.image)
        for i, (_, name, _) in enumerate(self.items):
            x, y = self._box(i)[:2]
            self.create_text(x + self.CW // 2, y + 43, text=name, font=th.font(8), fill=th.text)


class Help(tk.Label):
    """A question mark in a bubble; the text comes from the tooltip that is put on it."""

    def __init__(self, parent, th):
        p = _Pen(th, (18, 18), th.panel)
        p.disc(9, 9, 8.5, mix(th.panel, th.text, .2))
        self.image = ImageTk.PhotoImage(p.done(), master=parent)
        super().__init__(parent, image=self.image, text="?", compound="center", font=th.font(8, "bold"),
                         foreground=th.text, background=th.panel, borderwidth=0, cursor="question_arrow")

    def at(self, side):
        self.pack(side=side, padx=(8, 0))
        return self


class Dropdown(ttk.Button):
    """Shows its value as a picture; a click opens a field with the choices."""

    def __init__(self, parent, th, var, look, fill):
        """look() -> picture of the value, fill(popup) puts the choices into the opened field."""
        super().__init__(parent, style="Drop.TButton", command=self._open)
        self.th, self.look, self.fill, self.popup, self.closed = th, look, fill, None, 0
        _follow(self, var, self.paint)
        self.paint()

    def paint(self, *_):
        im = self.look()
        if self.th.shape == "round":                       # soft corners on the field
            mask = Image.new("L", (im.width * 4, im.height * 4), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), 24, fill=255)
            im = Image.composite(im, Image.new("RGB", im.size, self.th.field), mask.resize(im.size, Image.LANCZOS))
        self.image = ImageTk.PhotoImage(im, master=self)
        self.configure(image=self.image)

    def _open(self):
        if time.monotonic() - self.closed > .3:            # this click has just closed it
            self.popup = Popup(self)


class Popup(tk.Toplevel):
    def __init__(self, owner):
        super().__init__(owner, background=owner.th.accent)
        self.owner, self.window = owner, owner.winfo_toplevel()
        self.withdraw()
        self.wm_overrideredirect(True)
        self.inner = ttk.Frame(self, padding=10)
        self.inner.pack(padx=1, pady=1)
        self.inner.take, self.inner.then = self.take, self.then
        owner.fill(self.inner)
        self.update_idletasks()
        x = min(owner.winfo_rootx(), self.winfo_screenwidth() - self.winfo_reqwidth() - 8)
        y = owner.winfo_rooty() + owner.winfo_height() + 3
        if y + self.winfo_reqheight() > self.winfo_screenheight() - 8:
            y = owner.winfo_rooty() - self.winfo_reqheight() - 3
        self.wm_geometry("+%d+%d" % (x, max(0, y)))
        self.deiconify()
        self.lift()
        # any click beside it, Escape, moving or leaving the window closes it
        self.bound = [(e, self.window.bind(e, f, add="+")) for e, f in (
            ("<ButtonPress>", self._press), ("<Escape>", self.close), ("<Configure>", self._moved),
            ("<FocusOut>", self._left), ("<Unmap>", self._moved))]
        self.place = self.window.geometry()

    def _press(self, e):
        if not str(e.widget).startswith(str(self)):
            self.close()

    def _moved(self, e):
        if e.widget is self.window and (self.window.geometry() != self.place or e.type == tk.EventType.Unmap):
            self.close()

    def _left(self, _):
        self.after(50, lambda: self.window.focus_displayof() is None and self.close())

    def take(self, var):
        """For a picker: put the value into `var` and close."""
        return lambda value: self.then(lambda: var.set(value))()

    def then(self, do):
        """Close, then do something."""
        def run():
            self.close()
            do()
        return run

    def close(self, _=None):
        if self.winfo_exists():
            self.owner.closed = time.monotonic()
            for event, name in self.bound:
                _unbind(self.window, event, name)
            self.destroy()


def _unbind(widget, event, name):
    """Remove one binding; tkinter's own unbind(event, id) drops the others too before Python 3.13."""
    script = widget.bind(event)
    widget.tk.call("bind", str(widget), event, "\n".join(
        line for line in script.split("\n") if name not in line))
    widget.deletecommand(name)
