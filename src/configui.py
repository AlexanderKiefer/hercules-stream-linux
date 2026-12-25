#!/usr/bin/env python3
"""Tkinter config editor — PROTOTYPE / look-and-feel pass.

Standalone GUI for editing config.toml: per-page lanes (match / icon / label / VU
colour) and action buttons, plus the [ui] display knobs, with a LIVE 480x272 panel
preview on the right. The preview reuses the daemon's own render path — real icon &
label bitmaps (render.Renderer) and the real named-colour palette
(render.parse_color) — so icons/labels/colours match the device exactly.

Caveat: there are NO host-side screen-position constants (the firmware hardcodes where
each element lands on the 480x272 panel), so the *arrangement* below is an approximation
of the device layout, not pixel-exact. Icons, labels and colours are exact. Level bars are
drawn at sample levels.

Run:  .venv/bin/python src/configui.py [--config PATH]
This prototype does not touch the running daemon — it only reads/writes the TOML.
Saving rewrites the file from values (drops comments). Profiles: see profiles.py.
"""
import argparse
import os
import subprocess
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser, simpledialog

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import tomllib as _toml
except ImportError:                                        # <3.11 source installs
    try:
        import tomli as _toml
    except ImportError:                                    # pragma: no cover
        _toml = None

from PIL import Image, ImageDraw, ImageTk                  # noqa: E402
import daemonctl                                            # noqa: E402
import updates
import i18n                                                 # noqa: E402
from i18n import T                                          # noqa: E402
from render import Renderer, parse_rgb                       # noqa: E402
import panel                                                # noqa: E402
import profiles                                             # noqa: E402
from firstrun import TEMPLATE                               # noqa: E402
from paths import ROOT                                      # noqa: E402
from paths import config_path                               # noqa: E402

PANEL_W, PANEL_H = 480, 272
DRAW = 4                                                   # drawn larger, then reduced smoothly
SCALE = 1.3                                                # preview zoom
COLW = PANEL_W // 4
PROJECT_URL = "https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux"
ORIGINAL_URL = "https://github.com/cont1nuity/hercules-stream-linux"

COLOR_NAMES = ["red", "orange", "amber", "yellow", "lime", "green", "teal", "cyan",
               "blue", "purple", "violet", "magenta", "pink", "discord", "white", "grey"]
SPECIAL_MATCHES = ["hw:mic", "hw:system", "hw:chat", "hw:game", "hw:music", "hw:aux", "hw:linein", "hw:optical",
                   "default", "master", "mic", "browser", "game"]
PAGE_ARGS = ["next", "prev", "1", "2", "3", "4"]
ACTION_SCHEMES = ["mute", "cmd", "page", "none"]

# The 200 XLR's MAIN area (4 dials + 4 action buttons) is configured per page in the page tabs,
# like the panel shows them. Only the RIGHT-SIDE additions are configured here: 5 buttons + the
# headphone dial. They are fixed, labelled controls, so the editor shows them by name and you set
# only what each DOES (a button -> an action, the headset -> an audio lane). The telemetry
# byte/bit/offset is a hardware fact baked into src/stream200.py (BUTTON_BITS/DIAL_FIELDS), never
# edited here. (Layout confirmed by the maintainer, 2026-06-18. The buttons + headphone ring have
# status LEDs; driving those is future work — the op-0x08 LED output format is still undecoded.)
S200_BUTTONS = [("mute", "Mute"), ("link", "Link"), ("page", "Next page"),
                ("creator", "Creator / Audience")]
S200_DIALS = [("headset", "Headset")]
# preview: sample (level, volume) per knob
DEMO = [(0.55, 0.80), (0.70, 1.00), (0.35, 0.60), (0.45, 0.75)]

HEADER_TIPS = {
    "Match (app / token)": "Which audio this encoder controls: an app-name substring "
        "(case-insensitive), or a special token — default / master (the output sink), "
        "mic (the input source), browser, game — or a|b for alternatives.",
    "Icon": "Icon shown above the lane: pick a built-in name from the list, or click … "
        "to browse for a custom image (PNG/SVG/…).",
    "Label": "Text shown under the icon. Defaults to the match string if left blank.",
    "Colour / gradient": "Colour of the level bars. A name, #rrggbb, or two colours like "
        "'green, yellow' for a gradient. Click the swatch to pick from a colour wheel.",
    "Action": "Left dropdown = what the button does; right = its target. "
        "mute toggles a lane's mute (target = a match/token), cmd runs a shell command "
        "(target = the command), page switches page (target = next/prev/number). "
        "none (or a blank target) = does nothing.",
}
UI_TIPS = {
    "check_updates": "AppImage only: on startup, check GitHub for a newer release and notify "
                     "(the tray's 'Check for updates automatically' toggles this too).",
    "background": "A colour, or the path of a picture (480x272).",
    "vu_cap_color": "Colour of the marker on the bar.",
    "vu_bg_color": "Colour of the bar behind the current level.",
}


# ---------------------------------------------------------------- small widgets


def guide_url():
    return PROJECT_URL + "/blob/master/docs/" + T("GUIDE.md")


class Tooltip:
    """Hover tooltip — pure Tk, no dependency."""

    def __init__(self, widget, text, delay=450):
        self.w, self.text, self.delay = widget, text, delay
        self.tip = self.after_id = None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    def _enter(self, _=None):
        self._cancel()
        self.after_id = self.w.after(self.delay, self._show)

    def _show(self):
        if self.tip or not self.text:
            return
        x = self.w.winfo_rootx() + 18
        y = self.w.winfo_rooty() + self.w.winfo_height() + 4
        self.tip = tk.Toplevel(self.w)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry("+%d+%d" % (x, y))
        tk.Label(self.tip, text=self.text, justify="left", background="#ffffe0",
                 relief="solid", borderwidth=1, wraplength=320, padx=6, pady=4,
                 font=("TkDefaultFont", 9)).pack()

    def _leave(self, _=None):
        self._cancel()
        if self.tip:
            self.tip.destroy()
            self.tip = None

    def _cancel(self):
        if self.after_id:
            self.w.after_cancel(self.after_id)
            self.after_id = None


def tip(widget, text):
    if text:
        Tooltip(widget, text)


# ---------------------------------------------------------------- discovery


def scan_icons():
    out, seen = [], set()
    try:
        for f in sorted(os.listdir(os.path.join(ROOT, "icons"))):
            stem, ext = os.path.splitext(f)
            if ext.lower() in (".svg", ".png", ".jpg", ".jpeg", ".gif", ".bmp") and stem not in seen:
                seen.add(stem)
                out.append(stem)
    except Exception:
        pass
    return out


def match_candidates():
    vals = list(SPECIAL_MATCHES)
    low = {v for v in vals}
    try:
        import audio
        for si in audio.sink_inputs():
            for k in ("app", "binary"):
                v = (si.get(k) or "").strip()
                if v and v.lower() not in low:
                    low.add(v.lower())
                    vals.append(v)
    except Exception:
        pass
    return vals


# ---------------------------------------------------------------- render helpers


def rgb_of(spec):
    try:
        return parse_rgb(spec)
    except Exception:
        return parse_rgb("grey")


def hex_of(spec):
    return "#%02x%02x%02x" % rgb_of(spec)


def lerp_stops(stops, t):
    if t <= 0 or len(stops) == 1:
        return stops[0]
    if t >= 1:
        return stops[-1]
    seg = t * (len(stops) - 1)
    i = int(seg)
    f = seg - i
    a, b = stops[i], stops[min(i + 1, len(stops) - 1)]
    return tuple(int(a[k] + (b[k] - a[k]) * f) for k in range(3))


def spec_from_text(text):
    parts = [p.strip() for p in str(text).split(",") if p.strip()]
    if len(parts) <= 1:
        return parts[0] if parts else "grey"
    return parts


def text_from_spec(spec):
    return ", ".join(spec) if isinstance(spec, list) else str(spec or "")


def first_stop(spec):
    s = spec_from_text(spec)
    return s[0] if isinstance(s, list) else s


def is_noop(action):
    return (action or "").strip().lower() in ("", "none")


def parse_action(s):
    """'scheme:arg' / 'none' / '' -> (scheme, arg)."""
    s = (s or "").strip()
    if ":" in s:
        sch, arg = s.split(":", 1)
        sch = sch.strip().lower()
        if sch in ("mute", "cmd", "page"):
            return sch, arg.strip()
    return "none", ""


def compose_action(scheme, arg):
    scheme = (scheme or "none").strip().lower()
    arg = (arg or "").strip()
    if scheme in ("", "none") or not arg:     # incomplete ≡ none
        return "none"
    return "%s:%s" % (scheme, arg)


# ---------------------------------------------------------------- TOML writer


def _fmt(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, str):
        return '"%s"' % v.replace("\\", "\\\\").replace('"', '\\"')
    if isinstance(v, list):
        return "[" + ", ".join(_fmt(x) for x in v) + "]"
    raise TypeError("unserialisable: %r" % (v,))


def _is_aot(v):
    return isinstance(v, list) and bool(v) and isinstance(v[0], dict)


def _scalar_items(d):
    """(key, value) pairs that are scalars or scalar-lists — not nested tables/array-of-tables."""
    return [(k, v) for k, v in d.items() if not isinstance(v, dict) and not _is_aot(v)]


def _aot_items(d):
    """(key, value) pairs whose value is an array-of-tables (e.g. stream200 -> buttons/dials)."""
    return [(k, v) for k, v in d.items() if _is_aot(v)]


def _emit_aot_item(name, item):
    """A single [[name]] block (scalar keys only)."""
    return ["", "[[%s]]" % name] + ["%s = %s" % (k, _fmt(v)) for k, v in _scalar_items(item)]


def toml_dump(d):
    """Serialise the whole dict from scratch (drops comments). Used for a brand-new file,
    and as the guaranteed value-correct fallback when a comment-preserving merge can't be
    verified. Handles nested array-of-tables, e.g. [stream200] with [[stream200.buttons]]."""
    lines = ["%s = %s" % (k, _fmt(v)) for k, v in _scalar_items(d)]
    for k, v in d.items():
        if isinstance(v, dict):
            lines += _emit_table(k, v)
        elif _is_aot(v):
            for item in v:
                lines += _emit_aot_item(k, item)
    return "\n".join(lines).lstrip("\n") + "\n"


def _emit_table(name, d, aot=False):
    """A [name] table (scalar keys) followed by its nested [[name.key]] AOT blocks. aot=True
    emits a single [[name]] item instead (the pages-append path)."""
    if aot:
        return _emit_aot_item(name, d)
    out = ["", "[%s]" % name] + ["%s = %s" % (k, _fmt(v)) for k, v in _scalar_items(d)]
    for k, v in _aot_items(d):
        for item in v:
            out += _emit_aot_item("%s.%s" % (name, k), item)
    for k, v in d.items():                   # nested tables, e.g. [stream200.routes]
        if isinstance(v, dict):
            out += _emit_table("%s.%s" % (name, k), v)
    return out


# ---------------------------------------------------------------- config load


def load_cfg(path):
    with open(path, "rb") as f:
        return _toml.load(f)


def L4(seq, fill=""):
    seq = list(seq or [])
    return (seq + [fill] * 4)[:4]


def blank_page(n):
    return {"name": "Page %d" % n,
            "lanes": ["default", "", "", ""], "buttons": ["none"] * 4,
            "icons": ["volume", "", "", ""], "labels": ["Master", "", "", ""],
            "colors": ["blue", "grey", "grey", "grey"],
            "button_icons": [""] * 4, "button_labels": [""] * 4}


# ---------------------------------------------------------------- the app


def app_icon(size):
    """icons/hercules.svg on a dark tile, drawn at any size (the AppImage only has it in 32 px)."""
    from PIL import Image, ImageDraw
    n = size * 4
    k = n / 32                                   # the drawing is 24 units wide, plus a margin of 4
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, n - 1, n - 1), radius=6 * k, fill="#1d2230")
    for x0, y0, x1, y1 in ((9.2, 3, 9.2, 10), (14.8, 3, 14.8, 10), (9.2, 6.5, 14.8, 6.5)):
        d.rounded_rectangle(((x0 + 2.9) * k, (y0 + 2.9) * k, (x1 + 5.1) * k, (y1 + 5.1) * k),
                            radius=1.1 * k, fill="#ffffff")
    for x in (3, 8.5, 14):
        d.polygon([((x + 4) * k, 24.5 * k), ((x + 11) * k, 24.5 * k), ((x + 7.5) * k, 17 * k)],
                  fill="#ffffff")
    return im.resize((size, size), Image.LANCZOS)


class ConfigUI:
    def __init__(self, root, cfg, path):
        self.root = root
        self.cfg = cfg
        self.path = path
        self.cfg.setdefault("ui", {})
        self.cfg.setdefault("pages", [])
        self._rend = None
        self._icons = {}                         # name -> drawn icon
        self._pending = None
        self._live_job = None
        self._preview_imgtk = None
        self.lock = None                         # see daemonctl.only_window()
        self._program, self._stay = os.readlink("/proc/self/exe"), None
        self.last_page = 0                       # the page the preview tracks (sticky on Display)
        self.icon_values = scan_icons()
        self.match_values = match_candidates()

        root.title("Hercules Stream 200 XLR")
        try:
            from PIL import ImageTk
            self._app_icons = [ImageTk.PhotoImage(app_icon(n)) for n in (64, 32, 16)]
            root.iconphoto(True, *self._app_icons)
        except Exception:                        # a missing picture must not keep the editor closed
            self._app_icons = []
        root.geometry("1340x800")

        main = ttk.Frame(root, padding=8)
        main.pack(fill="both", expand=True)

        right = ttk.Frame(main)
        right.pack(side="right", fill="y", padx=(10, 0))
        left = ttk.Frame(main)
        left.pack(side="left", fill="both", expand=True)

        self._build_profile_bar(left)
        self.nb = ttk.Notebook(left)
        self.nb.pack(fill="both", expand=True)

        bar = ttk.Frame(left)
        bar.pack(fill="x", pady=(6, 0))
        self.btn_add = ttk.Button(bar, text=T("+  Add page"), command=self.add_page)
        self.btn_add.pack(side="left")
        self.btn_del = ttk.Button(bar, text=T("–  Delete page"), command=self.delete_page)
        self.btn_del.pack(side="left", padx=6)
        lang = ttk.Combobox(bar, values=list(i18n.LANGUAGES.values()), state="readonly", width=9)
        lang.set(i18n.LANGUAGES[i18n.language()])
        lang.bind("<<ComboboxSelected>>", lambda e: self.root.after_idle(self.set_language, lang.current()))
        lang.pack(side="right")
        ttk.Label(bar, text=T("Language")).pack(side="right", padx=6)

        self.page_vars = []
        for pg in self.cfg["pages"]:
            self._build_page_tab(pg)
        self._build_display_tab()
        self._build_stream200_tab()
        self._build_about_tab()
        self._build_preview(right)

        self.nb.bind("<<NotebookTabChanged>>", self._on_tab)   # bind AFTER build
        self.nb.select(0)
        self._update_page_buttons()
        self.refresh_preview()
        self._loaded()
        self._sent = getattr(self, "_sent", None) or self._clean     # what the device shows
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.update_idletasks()                  # nothing scrolls: never smaller than the content
        root.minsize(max(1190, root.winfo_reqwidth()), max(620, root.winfo_reqheight()))

    @property
    def rend(self):
        if self._rend is None:
            self._rend = Renderer(DRAW)
        return self._rend

    # ------------------------------------------------------------ field widgets

    def _entry(self, parent, var, width=14):
        e = ttk.Entry(parent, textvariable=var, width=width)
        var.trace_add("write", self.schedule)
        return e

    def _combo(self, parent, var, values, width):
        cb = ttk.Combobox(parent, textvariable=var, values=values, width=width)
        var.trace_add("write", self.schedule)
        return cb

    def _icon_field(self, parent, var):
        fr = ttk.Frame(parent)
        ttk.Combobox(fr, textvariable=var, values=[""] + self.icon_values,
                     width=10).pack(side="left")
        ttk.Button(fr, text="…", width=2,
                   command=lambda v=var: self._browse_icon(v)).pack(side="left", padx=(2, 0))
        var.trace_add("write", self.schedule)
        return fr

    def _browse_icon(self, var):
        p = filedialog.askopenfilename(
            title=T("Choose a custom icon image"),
            filetypes=[("Images", "*.png *.svg *.jpg *.jpeg *.gif *.bmp"), ("All files", "*.*")])
        if p:
            var.set(p)

    def _browse_background(self, var):
        import subprocess
        start = os.path.dirname(os.path.expanduser(var.get()))       # next to the current picture
        if not start or not os.path.isdir(start):
            try:
                start = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True, text=True,
                                       timeout=2).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                start = ""
        p = filedialog.askopenfilename(
            initialdir=start if os.path.isdir(start) else os.path.expanduser("~"),
            title=T("Choose a background picture"),
            filetypes=[("Images", "*.png *.jpg *.jpeg *.gif *.bmp *.webp"), ("All files", "*.*")])
        if p:
            var.set(p)

    def _color_field(self, parent, var, width=9):
        """Named-colour dropdown + a live swatch that opens a colour-wheel picker."""
        fr = ttk.Frame(parent)
        ttk.Combobox(fr, textvariable=var, values=COLOR_NAMES, width=width).pack(side="left")
        sw = tk.Canvas(fr, width=20, height=18, highlightthickness=1,
                       highlightbackground="#888", cursor="hand2")
        sw.pack(side="left", padx=(3, 0))

        def paint(*_):
            try:
                sw.configure(background=hex_of(first_stop(var.get())))
            except Exception:
                sw.configure(background="#000000")

        def pick(_=None):
            try:
                init = hex_of(first_stop(var.get()))
            except Exception:
                init = None
            c = colorchooser.askcolor(color=init, title=T("Pick a colour"))
            if c and c[1]:
                var.set(c[1])

        sw.bind("<Button-1>", pick)
        var.trace_add("write", self.schedule)
        var.trace_add("write", paint)
        paint()
        return fr

    def _action_field(self, parent, var):
        """Two dropdowns: main scheme (mute/cmd/page/none) + a dependent sub-arg. The
        canonical 'scheme:arg' string is kept in `var` so save/preview are unchanged."""
        fr = ttk.Frame(parent)
        scheme, arg = parse_action(var.get())
        main = tk.StringVar(value=scheme)
        sub = tk.StringVar(value=arg)
        ttk.Combobox(fr, textvariable=main, values=ACTION_SCHEMES, width=6,
                     state="readonly").pack(side="left")
        sub_cb = ttk.Combobox(fr, textvariable=sub, width=15)
        sub_cb.pack(side="left", padx=(3, 0))

        def refresh_sub():
            s = main.get()
            if s == "mute":
                base = ["default", "master", "mic"]
                extra = [m for m in self.match_values if m.lower() not in base]
                sub_cb.configure(values=base + extra, state="normal")
            elif s == "page":
                sub_cb.configure(values=PAGE_ARGS, state="normal")
            elif s == "cmd":
                sub_cb.configure(values=[], state="normal")
            else:                                # none
                sub.set("")
                sub_cb.configure(values=[], state="disabled")

        def recompose(*_):
            var.set(compose_action(main.get(), sub.get()))

        def on_main(*_):
            refresh_sub()
            recompose()

        main.trace_add("write", on_main)
        sub.trace_add("write", recompose)
        var.trace_add("write", self.schedule)
        refresh_sub()                            # init sub state without clobbering var
        return fr

    # ------------------------------------------------------------ tab builders

    def _build_page_tab(self, pg):
        v = {
            "name": tk.StringVar(value=pg.get("name", "Page")),
            "lanes": [tk.StringVar(value=x) for x in L4(pg.get("lanes"))],
            "icons": [tk.StringVar(value=x) for x in L4(pg.get("icons"))],
            "labels": [tk.StringVar(value=x) for x in L4(pg.get("labels"))],
            "colors": [tk.StringVar(value=text_from_spec(x)) for x in L4(pg.get("colors", []))],
            "buttons": [tk.StringVar(value=x) for x in L4(pg.get("buttons"))],
            "button_icons": [tk.StringVar(value=x) for x in L4(pg.get("button_icons"))],
            "button_labels": [tk.StringVar(value=x) for x in L4(pg.get("button_labels"))],
        }
        self.page_vars.append(v)

        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text=pg.get("name", "Page"))

        top = ttk.Frame(f)
        top.pack(fill="x")
        ttk.Label(top, text=T("Page name")).pack(side="left")
        self._entry(top, v["name"], width=20).pack(side="left", padx=6)

        lf = ttk.Labelframe(f, text=T("Lanes  (encoder 1 → 4)"), padding=6)
        lf.pack(fill="x", pady=(8, 4))
        for c, h in enumerate(["#", "Match (app / token)", "Icon", "Label", "Colour / gradient"]):
            lab = ttk.Label(lf, text=T(h), font=("TkDefaultFont", 9, "bold"))
            lab.grid(row=0, column=c, padx=3, pady=2, sticky="w")
            tip(lab, T(HEADER_TIPS.get(h)))
        for r in range(4):
            ttk.Label(lf, text=str(r + 1)).grid(row=r + 1, column=0, padx=3)
            self._combo(lf, v["lanes"][r], self.match_values, 16).grid(row=r + 1, column=1, padx=3, pady=1)
            self._icon_field(lf, v["icons"][r]).grid(row=r + 1, column=2, padx=3)
            self._entry(lf, v["labels"][r], 11).grid(row=r + 1, column=3, padx=3)
            self._color_field(lf, v["colors"][r]).grid(row=r + 1, column=4, padx=3)

        bf = ttk.Labelframe(f, text=T("Action buttons  (1 → 4)"), padding=6)
        bf.pack(fill="x", pady=4)
        for c, h in enumerate(["#", "Action", "Icon", "Label"]):
            lab = ttk.Label(bf, text=T(h), font=("TkDefaultFont", 9, "bold"))
            lab.grid(row=0, column=c, padx=3, pady=2, sticky="w")
            tip(lab, T(HEADER_TIPS.get(h)))
        for r in range(4):
            ttk.Label(bf, text=str(r + 1)).grid(row=r + 1, column=0, padx=3)
            self._action_field(bf, v["buttons"][r]).grid(row=r + 1, column=1, padx=3, pady=1)
            self._icon_field(bf, v["button_icons"][r]).grid(row=r + 1, column=2, padx=3)
            self._entry(bf, v["button_labels"][r], 11).grid(row=r + 1, column=3, padx=3)

        ttk.Label(f, text=T("Hover any column header for help. Empty action ≡ none."),
                  foreground="#777").pack(anchor="w", pady=(6, 0))

    def _build_display_tab(self):
        ui = self.cfg["ui"]
        self.ui_vars = {}
        f = ttk.Frame(self.nb, padding=10)
        self.nb.add(f, text=T("Display"))

        tg = ttk.Frame(f)
        tg.pack(fill="x", pady=6)
        # [ui] tray is honored by the daemon and kept in config.toml, but intentionally NOT
        # exposed here — _sync_all merges into cfg["ui"], so the on-disk value round-trips
        # untouched. Edit the file to toggle the tray icon.
        for key, lbl, dflt in [("check_updates", "Check for updates on startup", True)]:
            var = tk.BooleanVar(value=bool(ui.get(key, dflt)))
            self.ui_vars[key] = var
            var.trace_add("write", self.schedule)
            cbx = ttk.Checkbutton(tg, text=T(lbl), variable=var)
            cbx.pack(side="left", padx=(0, 14))
            tip(cbx, T(UI_TIPS.get(key)))

        grid = ttk.Labelframe(f, text=T("Colours"), padding=8)
        grid.pack(fill="x", pady=8)
        fields = [("background", "Background", "#101018"),
                  ("vu_bg_color", "Bar background", "#20a820"),
                  ("vu_cap_color", "Bar marker", "#ffffff")]
        for r, (key, lbl, dflt) in enumerate(fields):
            lab = ttk.Label(grid, text=T(lbl), width=24)
            lab.grid(row=r, column=0, sticky="w", pady=1)
            tip(lab, T(UI_TIPS.get(key)))
            var = tk.StringVar(value=str(ui.get(key, dflt)))
            self.ui_vars[key] = var
            if key.endswith("_color") or key == "background":
                self._color_field(grid, var, width=11).grid(row=r, column=1, sticky="w")
            if key == "background":
                ttk.Button(grid, text=T("Picture…"),
                           command=lambda v=var: self._browse_background(v)).grid(row=r, column=2, padx=6)

        ttk.Label(f, text=T("Background picture: 480 x 272 pixels fits exactly. Other sizes are scaled to fill "
                            "the display and cut at the edges. PNG, JPG, WebP, BMP or GIF (no animation). "
                            "It is shown with 256 colours, so soft gradients can show steps. Dark, calm "
                            "pictures keep names and icons readable; the buttons cover the bottom."),
                  foreground="#777", wraplength=490, justify="left").pack(anchor="w", pady=(6, 0))
        ttk.Label(f, text=T("Brightness is set with the button on the back of the device."),
                  foreground="#777", wraplength=490, justify="left").pack(anchor="w", pady=(10, 0))

    def _build_stream200_tab(self):
        """The Stream 200 XLR tab — only the RIGHT-SIDE additions live here: the 5 fixed buttons (set an
        action each) and the headphone dial (set an audio lane). The 4 main dials + 4 action
        buttons are configured per page in the page tabs. The
        telemetry byte/bit/offset is a hardware fact in src/stream200.py, not edited here."""
        s = self.cfg.get("stream200") or {}
        by_b = {b.get("name"): b for b in (s.get("buttons") or []) if isinstance(b, dict)}
        by_d = {d.get("name"): d for d in (s.get("dials") or []) if isinstance(d, dict)}
        self.s200_vars = {"poll_hz": tk.StringVar(value=str(s.get("poll_hz", 50))),
                          "buttons": [], "dials": []}
        f = ttk.Frame(self.nb, padding=10)
        self.nb.add(f, text="200 XLR")

        ttk.Label(f, text=T("Hercules Stream 200 XLR — extra controls"),
                  font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        note = T("These are the right-side additions only. The 4 main dials and action buttons "
                "are set per page in the page tabs. Set what each button does and which audio "
                "lane the headphone dial controls. mute:all switches every track in "
                "the device; link and creator/audience also keep their built-in function.")
        ttk.Label(f, text=note, foreground="#777", justify="left",
                  wraplength=490).pack(anchor="w", pady=(2, 8))

        top = ttk.Frame(f)
        top.pack(fill="x", pady=(0, 6))
        ttk.Label(top, text=T("Poll rate (Hz)")).pack(side="left")
        ttk.Entry(top, textvariable=self.s200_vars["poll_hz"], width=6).pack(side="left",
                                                                             padx=(4, 16))

        bf = ttk.Labelframe(f, text=T("Right-side buttons  (set what a press does)"), padding=6)
        bf.pack(fill="x", pady=6)
        for c, h in enumerate(["Button", "Action"]):
            ttk.Label(bf, text=T(h), font=("TkDefaultFont", 9, "bold")).grid(
                row=0, column=c, padx=3, pady=2, sticky="w")
        for r, (name, label) in enumerate(S200_BUTTONS):
            b = by_b.get(name, {})
            default = {"page": "page:next", "mute": "mute:all"}.get(name, "none")
            rv = {"name": name,                          # fixed — the hardware label, not editable
                  "action": tk.StringVar(value=b.get("action", default))}
            self.s200_vars["buttons"].append(rv)
            ttk.Label(bf, text=T(label), width=18).grid(row=r + 1, column=0, padx=3, pady=1,
                                                     sticky="w")
            self._action_field(bf, rv["action"]).grid(row=r + 1, column=1, padx=3, sticky="w")

        df = ttk.Labelframe(f, text=T("Headphone dial  (set which audio lane it controls)"),
                            padding=6)
        df.pack(fill="x", pady=6)
        for c, h in enumerate(["Dial", "Lane (audio match)", "Invert"]):
            ttk.Label(df, text=T(h), font=("TkDefaultFont", 9, "bold")).grid(
                row=0, column=c, padx=3, pady=2, sticky="w")
        for r, (name, label) in enumerate(S200_DIALS):
            d = by_d.get(name, {})
            rv = {"name": name,                          # fixed physical dial, not editable
                  "lane": tk.StringVar(value=d.get("lane", "")),
                  "invert": tk.BooleanVar(value=bool(d.get("invert", False)))}
            self.s200_vars["dials"].append(rv)
            ttk.Label(df, text=T(label), width=18).grid(row=r + 1, column=0, padx=3, pady=1,
                                                     sticky="w")
            ttk.Combobox(df, textvariable=rv["lane"], values=self.match_values,
                         width=16).grid(row=r + 1, column=1, padx=3)
            ttk.Checkbutton(df, variable=rv["invert"]).grid(row=r + 1, column=2, padx=3)

        ttk.Label(f, text=T("Action = what a button press does (mute a lane / run a command / "
                  "switch page / none). The headphone dial drives its lane's volume."),
                  foreground="#777", wraplength=490, justify="left").pack(anchor="w",
                                                                          pady=(6, 0))

    def _build_about_tab(self):
        from ui import VERSION
        f = ttk.Frame(self.nb, padding=16)
        self.nb.add(f, text=T("About"))

        def line(text, pady=(0, 4), **kw):
            ttk.Label(f, text=text, wraplength=490, justify="left", **kw).pack(anchor="w", pady=pady)

        def link(text, url):
            lab = ttk.Label(f, text=text, foreground="#2a6fdb", cursor="hand2",
                            font=("TkDefaultFont", 10, "underline"))
            lab.bind("<Button-1>", lambda e: self._open_url(url))
            lab.pack(anchor="w", pady=2)
            tip(lab, url)

        if self._app_icons:
            ttk.Label(f, image=self._app_icons[0]).pack(anchor="w", pady=(0, 8))
        line("Hercules Stream 200 XLR Linux Integration", font=("TkDefaultFont", 13, "bold"))
        line(T("Version %s") % VERSION, pady=(0, 4))
        ttk.Button(f, text=T("Check for updates…"), command=self.open_update).pack(anchor="w", pady=(0, 12))
        line(T("Linux software for the Hercules Stream 200 XLR. Unofficial project, not affiliated "
               "with Hercules or Guillemot."), pady=(0, 10))
        link(T("Quick guide"), guide_url())
        link(T("Project page on GitHub"), PROJECT_URL)
        link(T("Report a problem"), PROJECT_URL + "/issues")
        line(T("Based on hercules-stream-linux by cont1nuity, made for the Hercules Stream 100."),
             pady=(14, 2))
        link(T("Original project"), ORIGINAL_URL)
        line(T("Free software under the GNU General Public License, version 3 or later. "
               "Font: Noto Sans (SIL Open Font License 1.1)."), pady=(14, 0), foreground="#777")

    def _open_url(self, url):
        import subprocess
        try:
            subprocess.Popen(["xdg-open", url], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            self.status.config(text=url, foreground="#777")      # to copy by hand

    def set_language(self, index):
        """Rebuild the window in the other language; edits that are not saved yet are kept."""
        code = list(i18n.LANGUAGES)[index]
        if code == i18n.language():
            return
        try:
            i18n.set_language(code)
        except OSError as e:
            messagebox.showerror(T("Language"), str(e))
            return
        self._sync_all()
        clean, size, tab = self._clean, self.root.geometry(), self._raw_tab_index()
        if self._pending:
            self.root.after_cancel(self._pending)
        self.root.after_cancel(self._device_job)
        if self._live_job:
            self.root.after_cancel(self._live_job)
        for w in self.root.winfo_children():
            w.destroy()
        self.__init__(self.root, self.cfg, self.path)
        self._clean = clean
        self.root.geometry(size)
        self.nb.select(tab)
        if daemonctl.restart_daemon():           # for the tray menu and the terminal
            self._sent = self._clean             # it starts with what is saved
            self._live_soon(4000)

    def _build_preview(self, parent):
        head = ttk.Frame(parent)
        head.pack(fill="x")
        ttk.Label(head, text=T("Live panel preview"),
                  font=("TkDefaultFont", 10, "bold")).pack(side="left")
        self.device_label = ttk.Label(head, font=("TkDefaultFont", 10, "bold"))
        self.device_label.pack(side="right")
        self.update_button = ttk.Button(head, command=self.open_update)
        self._update_win = None
        self._show_device()
        self.canvas = tk.Canvas(parent, width=int(PANEL_W * SCALE),
                                height=int(PANEL_H * SCALE), bg="#000000",
                                highlightthickness=1, highlightbackground="#444")
        self.canvas.pack(pady=6)
        ttk.Label(parent, text=T("Left pair: what you hear (Creator). Right pair: what your stream hears "
                  "(Audience). A program has one pair. The white line beside a pair is its volume. "
                  "The levels shown here are examples."), foreground="#777", justify="left",
                  wraplength=int(PANEL_W * SCALE)).pack(anchor="w")

        b = ttk.Frame(parent)
        b.pack(fill="x", pady=(10, 0))
        self.path_label = ttk.Label(b, foreground="#777")
        self.path_label.pack(anchor="w", pady=(0, 6))
        ttk.Button(b, text=T("Revert"), command=self.revert).pack(side="left")
        ttk.Button(b, text=T("Close"), command=self.close).pack(side="right", padx=(8, 0))
        ttk.Button(b, text=T("Save"), command=self.apply).pack(side="right")
        self.status = ttk.Label(parent, text="", foreground="#2a7",
                                wraplength=int(PANEL_W * SCALE), justify="left")
        self.status.pack(anchor="w", pady=4)

    def _show_device(self):
        """Is the device connected? Refreshed every second."""
        text, colour = {"active": (T("● Hercules connected"), "#1a7f37"),
                        "idle": (T("● Hercules not connected"), "#c0392b")}.get(
            daemonctl.device_state(), (T("● Software is not running"), "#8a6d00"))
        self.device_label.config(text=text, foreground=colour)
        if self._follow_update():
            return
        from ui import VERSION
        new = updates.wanted(VERSION)            # found by the search in the tray
        if new:
            self.update_button.config(text=T("Update to %s…") % new)
            self.update_button.pack(side="right", padx=(0, 12))
        else:
            self.update_button.pack_forget()
        self._device_job = self.root.after(1000, self._show_device)

    def _follow_update(self):
        """The software was started again from another file, as after an update: this window still is
        the old program. Close it and open the editor of the new one. True if this one is closed."""
        if not os.environ.get("APPIMAGE") or self.root.grab_current():
            return False
        new = daemonctl.daemon_program()
        if not new or new[0] in (self._program, self._stay):
            return False
        self._stay = new[0]                      # ask only once if the user cancels
        if not self.close():
            return False
        if self.lock:
            self.lock.close()
        exe, src, env = new
        subprocess.Popen([exe, os.path.join(src, "configui.py")], env=env, start_new_session=True)
        return True

    def open_update(self):
        """The update window; it searches if no newer version is known."""
        from ui import VERSION
        self._update_win = updates.open_window(VERSION, updates.wanted(VERSION))

    # ------------------------------------------------------------ preview render

    def _short(self, p):
        h = os.path.expanduser("~")
        return p.replace(h, "~", 1) if p.startswith(h) else p

    def _paste_icon(self, img, name, x, y):
        name = (name or "").strip()
        if name and name not in self._icons:
            try:
                self._icons[name] = self.rend.icon_rgba(name)
            except Exception:
                return                           # tried again on the next change
        if name:
            img.paste(self._icons[name], (x * DRAW, y * DRAW), self._icons[name])

    def _paste_label(self, img, text, x, y):
        img.paste((255, 255, 255), (x * DRAW, y * DRAW), self.rend.label_mask(text or ""))

    @staticmethod
    def _box(d, x0, y0, x1, y1, fill):
        """Filled box in panel pixels, right and bottom edge excluded."""
        d.rectangle([x0 * DRAW, y0 * DRAW, x1 * DRAW - 1, y1 * DRAW - 1], fill=fill)

    def _draw_bar(self, d, x, spec, ui, level, volume):
        """One level bar like on the device: two 8 px halves, `x` = left edge of the gap."""
        top, bottom = 78, 198
        h = bottom - top
        track = rgb_of(ui.get("vu_bg_color", "#20a820"))
        cap = rgb_of(ui.get("vu_cap_color", "#ffffff"))
        stops = [rgb_of(s) for s in (spec if isinstance(spec, list) else [spec])] or [(128, 128, 128)]
        halves = ((x - 8, x), (x + 2, x + 10))
        for a, b in halves:
            self._box(d, a, top, b, bottom, track)
            for r in range(int(level * h)):
                self._box(d, a, bottom - r - 1, b, bottom - r, lerp_stops(stops, r / float(h)))
            y = bottom - int(level * h)
            self._box(d, a, y - 1, b, y, cap)
        y = bottom - int(volume * h)
        self._box(d, x + 12, y, x + 13, bottom, (255, 255, 255))
        self._box(d, x + 10, y, x + 13, y + 1, (255, 255, 255))

    def render_preview(self, page, ui):
        img = panel.background_image(self.rend, str(ui.get("background") or ""))
        img = img.resize((PANEL_W * DRAW, PANEL_H * DRAW), Image.BICUBIC)
        d = ImageDraw.Draw(img)
        self._box(d, 0, 202, PANEL_W, 203, (40, 40, 48))

        for c in range(4):
            left, cx = c * COLW, c * COLW + COLW // 2
            self._paste_icon(img, page["icons"][c], cx - 16, 12)
            self._paste_label(img, page["labels"][c] or page["lanes"][c], left + 5, 50)
            lane, spec = page["lanes"][c].strip(), spec_from_text(page["colors"][c])
            level, volume = DEMO[c]
            if lane.startswith("hw:"):           # mixed in the device: creator and audience
                self._draw_bar(d, left + 44, spec, ui, level * volume, volume)
                self._draw_bar(d, left + 73, spec, ui, level, 1.0)
            elif lane:                           # a program: one pair
                self._draw_bar(d, cx - 1, spec, ui, level, volume)

            empty = is_noop(page["buttons"][c])
            d.rounded_rectangle([v * DRAW for v in (left + 8, 206, left + COLW - 8, 262)],
                                radius=6 * DRAW, fill=(30, 30, 36) if empty else (44, 44, 54),
                                outline=(70, 70, 84), width=DRAW)
            if not empty:
                self._paste_icon(img, page["button_icons"][c], cx - 16, 210)
                self._paste_label(img, page["button_labels"][c], left + 5, 242)

        return img.resize((int(PANEL_W * SCALE), int(PANEL_H * SCALE)), Image.LANCZOS)

    # ------------------------------------------------------------ state sync

    def _page_dict(self, i):
        v = self.page_vars[i]
        return {
            "name": v["name"].get(),
            "lanes": [x.get() for x in v["lanes"]],
            "icons": [x.get() for x in v["icons"]],
            "labels": [x.get() for x in v["labels"]],
            "colors": [spec_from_text(x.get()) for x in v["colors"]],
            "buttons": [("none" if is_noop(x.get()) else x.get().strip()) for x in v["buttons"]],
            "button_icons": [x.get() for x in v["button_icons"]],
            "button_labels": [x.get() for x in v["button_labels"]],
        }

    def _ui_dict(self):
        out = {}
        for k, var in self.ui_vars.items():
            val = var.get()
            out[k] = val
        return out

    @staticmethod
    def _int_or(s, default=None):
        s = (s or "").strip()
        return int(s) if s.lstrip("-").isdigit() else default

    def _s200_dict(self):
        """Collect the Stream 200 tab into a [stream200] section dict — the RIGHT-SIDE additions
        only. Control names are FIXED (S200_BUTTONS/S200_DIALS). A button is written when it has
        a real action; the headphone dial when it has a lane. (byte/bit/offset are not here —
        that hardware map lives in src/stream200.py.)"""
        out = {k: v for k, v in (self.cfg.get("stream200") or {}).items()
               if k not in ("buttons", "dials")}        # keep what this tab does not show (routes)
        out["poll_hz"] = self._int_or(self.s200_vars["poll_hz"].get(), 50)
        buttons = []
        for rv in self.s200_vars["buttons"]:
            act = rv["action"].get().strip()
            if not is_noop(act):
                buttons.append({"name": rv["name"], "action": act})
        if buttons:
            out["buttons"] = buttons
        dials = []
        for rv in self.s200_vars["dials"]:
            lane = rv["lane"].get().strip()
            if lane:
                d = {"name": rv["name"], "lane": lane}
                if rv["invert"].get():
                    d["invert"] = True
                dials.append(d)
        if dials:
            out["dials"] = dials
        return out

    def _raw_tab_index(self):
        try:
            return self.nb.index(self.nb.select())
        except Exception:
            return None

    def _sync_all(self):
        for i in range(len(self.page_vars)):
            self.cfg["pages"][i].clear()
            self.cfg["pages"][i].update(self._page_dict(i))
        self.cfg["ui"].update(self._ui_dict())
        self.cfg["stream200"] = self._s200_dict()

    def schedule(self, *_):
        if self._pending:
            self.root.after_cancel(self._pending)
        self._pending = self.root.after(120, self.refresh_preview)

    def refresh_preview(self):
        self._pending = None
        if not self.page_vars:
            self.canvas.delete("all")
            return
        i = min(self.last_page, len(self.page_vars) - 1)    # sticky: Display keeps last page
        try:
            img = self.render_preview(self._page_dict(i), self._ui_dict())
        except Exception as e:
            self.status.config(text=T("preview error: %s") % e, foreground="#c33")
            return
        self._preview_imgtk = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._preview_imgtk)
        self.nb.tab(i, text=self.page_vars[i]["name"].get() or "Page")
        self._live_soon()

    # ------------------------------------------------------------ changes go to the device at once

    def _live_soon(self, ms=400):
        if self._live_job:
            self.root.after_cancel(self._live_job)
        self._live_job = self.root.after(ms, self._live_push)

    def _live_push(self):
        """Show the current values on the device. Nothing is saved."""
        self._live_job = None
        if not self.profile:                     # some other file: the daemon may not even use it
            return
        self._sync_all()
        text = toml_dump(self.cfg)
        if text == self._sent or not daemonctl.apply_live(text, min(self.last_page, len(self.page_vars) - 1)):
            return
        self._sent = text
        if text != self._clean:
            self.status.config(text=T("Shown on the device. Save to keep it."), foreground="#777")

    def close(self):
        if self._dirty():
            keep = messagebox.askyesnocancel(T("Close"), T("Save the changes to '%s' first?")
                                             % (self.profile or self._short(self.path)))
            if keep is None or (keep and not self._save()):
                return False
        if self.profile and self._clean != self._sent:       # back to what is saved
            daemonctl.apply_live(self._clean, 0)
        self.root.destroy()
        return True

    # ------------------------------------------------------------ tabs / page state

    def _on_tab(self, *_):
        i = self._raw_tab_index()
        if i is not None and i < len(self.page_vars):       # a page tab → remember it
            self.last_page = i
        self._update_page_buttons()
        self.schedule()

    def _update_page_buttons(self):
        i = self._raw_tab_index()
        on_display = i is not None and i >= len(self.page_vars)   # the Display tab
        st = "disabled" if on_display else "normal"
        self.btn_add.configure(state=st)
        self.btn_del.configure(state=st)

    def _rebuild(self, sel=0):
        for w in self.nb.winfo_children():
            w.destroy()
        self.page_vars = []
        for pg in self.cfg["pages"]:
            self._build_page_tab(pg)
        self._build_display_tab()
        self._build_stream200_tab()
        self._build_about_tab()
        if self.cfg["pages"]:
            sel = min(sel, len(self.cfg["pages"]) - 1)
            self.last_page = sel
            self.nb.select(sel)
        self._update_page_buttons()
        self.refresh_preview()

    def add_page(self):
        self._sync_all()
        self.cfg["pages"].append(blank_page(len(self.cfg["pages"]) + 1))
        self._rebuild(len(self.cfg["pages"]) - 1)
        self.status.config(text=T("Added a page (unsaved)."), foreground="#777")

    def delete_page(self):
        if len(self.cfg["pages"]) <= 1:
            messagebox.showinfo(T("Delete page"), T("Keep at least one page."))
            return
        cur = min(self.last_page, len(self.page_vars) - 1)
        if not messagebox.askyesno(T("Delete page"),
                                   T("Delete page '%s'?") % self.page_vars[cur]["name"].get()):
            return
        self._sync_all()
        del self.cfg["pages"][cur]
        self._rebuild(cur)
        self.status.config(text=T("Deleted a page (unsaved)."), foreground="#777")

    # ------------------------------------------------------------ profiles

    def _build_profile_bar(self, parent):
        """Hidden for a file that is not a profile (--config other.toml)."""
        self.profile = profiles.of(self.path)
        bar = ttk.Frame(parent)
        self.profile_var = tk.StringVar()
        ttk.Label(bar, text=T("Profile")).pack(side="left")
        self.profile_box = ttk.Combobox(bar, textvariable=self.profile_var, state="readonly", width=22)
        self.profile_box.pack(side="left", padx=6)
        self.profile_box.bind("<<ComboboxSelected>>", self._profile_chosen)
        ttk.Button(bar, text=T("New…"), command=self.new_profile).pack(side="left")
        self.btn_reset = ttk.Button(bar, text=T("Reset to default"), command=self.reset_profile)
        self.btn_del_profile = ttk.Button(bar, text=T("Delete"), command=self.delete_profile)
        if self.profile:
            bar.pack(fill="x", pady=(0, 6))

    def _loaded(self):
        """The widgets now show what is on disk."""
        self._sync_all()
        self._clean = toml_dump(self.cfg)
        self.path_label.config(text=T("Config: %s") % self._short(self.path))
        self.profile_box.config(values=profiles.names())
        self.profile_var.set(self.profile or "")
        self.btn_reset.pack_forget()
        self.btn_del_profile.pack_forget()
        (self.btn_reset if self.profile == profiles.DEFAULT else self.btn_del_profile).pack(
            side="left", padx=6)

    def _dirty(self):
        self._sync_all()
        return toml_dump(self.cfg) != self._clean

    def _load(self, name=None):
        """Show profile `name` (default: the current file again)."""
        path = profiles.path(name) if name else self.path
        cfg = load_cfg(path)
        self.path, self.profile = path, name or self.profile
        self.cfg = cfg
        self.cfg.setdefault("ui", {})
        self.cfg.setdefault("pages", [])
        self._rebuild(0)
        self._loaded()

    def _profile_chosen(self, _=None):
        name = self.profile_var.get()
        self.profile_box.selection_clear()
        if name == self.profile:
            return
        if self._dirty():
            keep = messagebox.askyesnocancel(T("Profile"), T("Save the changes to '%s' first?") % self.profile)
            if keep is None or (keep and not self._write()):
                self.profile_var.set(self.profile)
                return
        try:
            self._load(name)
            profiles.activate(name)
        except Exception as e:
            self.profile_var.set(self.profile)
            messagebox.showerror(T("Profile"), T("Cannot load '%s': %s") % (name, e))
            return
        self.status.config(text=T("Profile '%s' is in use now.") % name,
                           foreground="#777")

    def new_profile(self):
        name = simpledialog.askstring(T("New profile"), T("Name (starts as a copy of what you see now):"),
                                      parent=self.root)
        if name is None:
            return
        name = name.strip()
        self._sync_all()
        try:
            profiles.create(name, toml_dump(self.cfg))
            self._load(name)
            profiles.activate(name)
        except (ValueError, OSError) as e:
            messagebox.showerror(T("New profile"), str(e))
            return
        self.status.config(text=T("Profile '%s' created, it is in use now.") % name,
                           foreground="#2a7")

    def delete_profile(self):
        name = self.profile
        if not messagebox.askyesno(T("Delete profile"), T("Delete profile '%s'?") % name):
            return
        try:
            profiles.delete(name)
            self._load(profiles.DEFAULT)
        except (ValueError, OSError) as e:
            messagebox.showerror(T("Delete profile"), str(e))
            return
        self.status.config(text=T("Profile '%s' deleted. Default is in use now.") % name, foreground="#777")

    def reset_profile(self):
        if not messagebox.askyesno(T("Reset to default"), T("Replace the Default profile with the original "
                                   "settings?\n\nYour current version is kept as config.toml.bak.")):
            return
        try:
            profiles.reset(TEMPLATE)
            self._load(profiles.DEFAULT)
        except OSError as e:
            messagebox.showerror(T("Reset to default"), str(e))
            return
        self.status.config(text=T("Default profile reset."),
                           foreground="#2a7")

    # ------------------------------------------------------------ save / revert

    def _save(self):
        """Write the file and make its profile the one the daemon uses."""
        if not self._write():
            return False
        try:
            if self.profile:
                profiles.activate(self.profile)
            return True
        except OSError as e:
            messagebox.showerror(T("Save failed"), str(e))
            return False

    def _write(self):
        """Write the config from values (rewritten from scratch; comments are not kept). An
        unchanged file is left alone. Returns True on success."""
        if not self._dirty() and os.path.exists(self.path):
            return True
        try:
            if os.path.exists(self.path):
                import shutil
                shutil.copy2(self.path, self.path + ".bak")   # keep the previous file
            self._clean = toml_dump(self.cfg)
            with open(self.path, "w", encoding="utf-8") as f:
                f.write(self._clean)
            return True
        except Exception as e:
            messagebox.showerror(T("Save failed"), str(e))
            return False

    def apply(self):
        if not self._save():
            return
        self._live_push()
        self.status.config(text=T("Saved %s.") % self._short(self.path) if self._sent == self._clean else
                           T("Saved %s. It takes effect with the next start.") % self._short(self.path),
                           foreground="#2a7")

    def revert(self):
        if not messagebox.askyesno(T("Revert"), T("Discard edits and reload from disk?")):
            return
        self._load()
        self.status.config(text=T("Reverted to on-disk config."), foreground="#777")


def main():
    ap = argparse.ArgumentParser(description="Hercules Stream config editor (prototype)")
    ap.add_argument("--config", help="path to config.toml")
    args = ap.parse_args()
    if _toml is None:
        sys.exit("needs Python 3.11+ (tomllib)")
    path = args.config or config_path()
    if profiles.of(path):                    # the tray may still know the previous profile
        path = config_path()
    if not os.path.exists(path):
        sys.exit("config not found: %s" % path)
    lock = daemonctl.only_window("editor")
    if lock is None:                         # already open
        return
    cfg = load_cfg(path)
    root = tk.Tk()
    try:
        ttk.Style().theme_use("clam")
    except Exception:
        pass
    ConfigUI(root, cfg, path).lock = lock
    daemonctl.bring_up(root)
    root.mainloop()


if __name__ == "__main__":
    main()
