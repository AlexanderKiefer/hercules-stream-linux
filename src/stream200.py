#!/usr/bin/env python3
"""stream200.py — userspace driver and daemon for the Hercules Stream 200 XLR (06f8:e054, and
the e055 sibling).

The device mixes its audio itself. The daemon sends the start-up configuration, puts tracks on
the four knobs ("hw:" lanes, see docs/STREAM200.md), creates one PipeWire output per track and
moves Discord and games to theirs. Lanes that name an app or "default" are driven through
PipeWire volumes instead.

Controls: 4 dials (each with push) and 4 action buttons, configured per page via [[pages]]. The
right side adds 5 buttons and the headphone dial, configured in [stream200]. Where each control
sits in the telemetry is a hardware fact: BUTTON_BITS / DIAL_FIELDS below, never user config and
never guessed.

Wire facts used here (all wire-confirmed 2026-06-15, NO byte is invented):
  topology   : vendor interface IF3 — bulk OUT 0x01 (commands) / bulk IN 0x81 (telemetry)
  frame      : [len:u32 LE][0x01][opcode][seq:u8][0x00] + payload      (NO CRC anywhere)
  op-0x01    : 12-byte GET-STATE poll ; reply = 104-byte telemetry on IN 0x81
  transport  : bulk OUT + a ZLP when len % wMaxPacketSize == 0 ; bulk IN = ack/telemetry
  seq        : rolling u8 1..255, skips ONLY 0x00 (0xFF is valid) — capture-confirmed
               (the vendor app's poll stream shows 254->255->1; an earlier decompile note
               claimed "skips 0x00/0xFF" but the wire disproves it — captures win)

Display: panel.py draws background, icons, labels and bar colours.

Subcommands:
  info      Dump the IF3 descriptors and a few telemetry polls (read-only).
  run       Poll telemetry and drive PipeWire (4 lanes via [[pages]] + [stream200] extras).
  selftest  OFFLINE (no device): frame builder + control-map + decoder + daemon checks.
"""
import argparse
import os
import re
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from i18n import T
from paths import config_path, ROOT
import actions
import audio                     # PipeWire backend: volume, mute, stream matching
from sm200 import next_seq       # shared rolling seq — defined once, in the wire-frame builder

VID = 0x06F8
PIDS = (0xE054, 0xE055)          # e054 on the wire; e055 = undocumented sibling (HSM02)
IFACE = 3                        # vendor interface (bulk OUT 0x01 / bulk IN 0x81)
EP_OUT = 0x01
EP_IN = 0x81
TELEM_LEN = 104                  # bulk-IN telemetry frame length

# Telemetry regions (decoded). The EXACT bit/offset of each physical control is a HARDWARE fact
# (see BUTTON_BITS / DIAL_FIELDS below), never user config.
BTN_LO, BTN_HI = 12, 15          # button bitmask bytes [12,13,14] -> a 24-bit field
DIAL_LO, DIAL_HI = 16, 84        # f32 dial fields (incl. dial3 @ off80 = bytes 80-83)
VU_LO, VU_HI = 84, 92            # per-channel level/VU telemetry (int16)
MIX_OFF = 97                     # bit 0 = selected mix: 1 creator, 0 audience
HEADSET_OFF = 92                 # bounded headset pot, absolute u8 0..100
SEQ_OFF = 6                      # rolling seq in both command and telemetry frames

# --- physical control -> telemetry location (THE HARDWARE MAP) ------------------------------
# The main area has 4 dials (each with push-to-mute) + 4 action buttons, configured per page
# via [[pages]]. The right side adds 5
# buttons + 1 headphone dial, configured in [stream200]. These tables say WHICH telemetry bit /
# offset each physical control is. Per CLAUDE.md we never guess these bytes and they live here in
# code (one place), never in user config; confirm/extend on a real device with
# `dev/src-re/stream200_probe.py input` (it prints ready-to-paste entries).
#
# Values below were recovered by TIME-CORRELATING the two USB input streams in the full capture
# (dev/pcap/Hercules-200-XLR-Export.pcapng): the labeled UAC2 control-change events (intr 0x82,
# CN/CS + timestamps) against the vendor-telemetry bit/float changes (bulk IN 0x81). Confidence
# tags: CONFIRMED (strong time-correlation), LIKELY (value solid, label/order a best guess),
# None (UNKNOWN — not exercised in the capture; pin with the probe on hardware).
#
# BUTTON_BITS: name -> (byte, bit). The capture is BYTE-ALIGNED, one control type per byte
# (recovered 2026-06-19 from the full pcap's labeled press order; tools dev/pcap/xlr_button_edges.py
# + xlr_byte_changes.py, ~1 s over the 955 MB capture):
#   * byte-14 bits 0..3 = the 4 dial-PUSH mutes (1st press group, t=16.7/17.9/19.2/21.2 s) —
#     bits CONFIRMED vs UAC2 MUTE CN 7/5/3/9; wired left-to-right (push1=b14.0 .. push4=b14.3).
#     push3 and push4 seen on SteamOS 2026-12-25: the device mutes the track in the selected mix.
#   * byte-13 bits 0..3 = the 4 ACTION buttons under the dials (2nd press group,
#     t=32.7/33.9/35.3/37.1 s; tester pressed them left-to-right -> act1=b13.0 .. act4=b13.3).
#   * byte-12 bits 0..3 = the 4 MAIN DIALS turning (t=48.9..56.0 s; "Drehknöpfe v.l.n.r.") —
#     NOT buttons; the dial values come from DIAL_FIELDS, so these bits are not wired here.
# STILL None: the 5 RIGHT-SIDE deck buttons (All-mute/Link/Page/Creator/Audience). They leave
# almost no telemetry edge in this capture — only a lone byte-12 bit-4 transient (t=39.7 s) sits
# in the deck window — so they may not be host-readable via the poll frame; pin on hardware with
# dev/src-re/stream200_probe.py input. (Earlier the page button was guessed as byte-13 bit-0; that
# bit is act1, so the guess is dropped.)
BUTTON_BITS = {                  # control name -> (byte, bit)
    "push1": (14, 0), "push2": (14, 1), "push3": (14, 2), "push4": (14, 3),  # dial-push mutes (L->R press order)
    "act1": (13, 0), "act2": (13, 1), "act3": (13, 2), "act4": (13, 3),  # action buttons (L->R): 2nd press group
    # right side, from the capture with every button pressed (2026-12-25). "creator" is the one
    # creator/audience button; the device switches the mix itself, like it handles link itself.
    "mute": (12, 0), "page": (12, 1), "creator": (12, 2), "link": (12, 3),
}
# DIAL_FIELDS: name -> (offset, kind). The 4 MAIN dials are endless rotary encoders (like the
# counters), reported as little-endian FLOAT32 (clamped value ~0..10000) → driven RELATIVELY
# (delta). The HEADSET dial is a bounded ~270° pot → reported as an absolute u8 0..100 (offset 92)
# → driven ABSOLUTELY (knob position = volume); see ABSOLUTE_DIALS. Recovered by sweeping each dial
# full-CW then full-CCW in the capture and time-correlating (one dial per window). RE-VERIFIED
# 2026-06-18 against the full 174 s capture (7233 telemetry frames, 194 UAC2 events): an
# exhaustive byte-by-byte (aligned + unaligned) scan over offsets 16..103 found EXACTLY three
# clean, low-reversal (revfrac ~0.00-0.04), temporally NON-OVERLAPPING f32 sweep windows in the
# dial region, plus one bounded u8 sweep — one control per window, sequential as the owner swept:
#   off 80 (f32) t=68..77s,  CONFIRMED dial (NOT VU): single CCW→hold@7→CW gesture, 233 pts,
#                1 reversal. Companion bytes 84/88/92 quiet in this window. No CN emitted.
#   off 16 (f32) t=93..104s, CONFIRMED dial: clean up-then-down sweep 0..10000, 4 reversals.
#                off 48 == off16 EXACTLY (true mirror, 0 diffs) — do NOT wire it. No CN emitted.
#   off 28 (f32) t=107..116s, CONFIRMED dial = UAC2 CN1/CN2 (the ONLY dial that emitted VOLUME
#                events: 162 CS=2 events on CN1&CN2 in 107.7..115.6s, exact window overlap).
#                off 60 == off28 - 1600 (constant-bias companion VIEW of the same dial) — do NOT wire.
#   off 92 (u8)  t=158..167s, CONFIRMED headset pot: bounded 0..100, hold@100 → 100→0 → hold@0 →
#                0→100 → hold@100 (52 runs, 1 reversal) = the ~270° absolute pot. No CN emitted.
# Only 4 of the 5 knobs were swept in this capture → the 4th MAIN lane dial is genuinely ABSENT
# from the telemetry (no sweep window anywhere in 16..103) → stays None (probe it on hardware).
# ⚠ which f32 offset is which physical lane is still LIKELY (only off28↔CN1/CN2 is anchored).
# CORRECTIONS to earlier passes (do not regress):
#   * 60/64/68/72/76 are NOT dials — they only stepped once in the 0.4s init burst (stored defaults).
#   * The earlier "two more dials at off 80 and off 92" claim was HALF right: off 80 IS a dial
#     (3rd main), off 92 IS the headset — neither is VU. The actual VU/level telemetry lives in
#     bytes 84..91 (signed int16 level fields, e.g. value at 88-89, nonzero in all 7233 frames,
#     ramping/oscillating in audio-correlated windows 16-55s/91-116s/118-139s) — NOT dial sweeps.
DIAL_FIELDS = {                  # control name -> (offset, kind in _DIAL_SIZE)
    # MEASURED ON REAL HARDWARE (dialscan, 2026-12-23): each main dial = little-endian 16-bit counter
    "dial1":   (84, "u16"),   # left-most dial
    "dial2":   (86, "u16"),
    "dial3":   (88, "u16"),
    "dial4":   (90, "u16"),
    "headset": (80, "f32"),   # bounded pot, float ~0..10000 -> percent = value / 100 (see ABSOLUTE_DIALS)
}
_DIAL_SIZE = {"u8": 1, "u16": 2, "u32": 4, "f32": 4}   # bytes per dial-field kind
# Bounded-pot dials whose value IS the volume (absolute): emit a ("dial_abs", name, percent) set
# instead of relative steps. The 4 endless main encoders are NOT here (they drive relative deltas).
ABSOLUTE_DIALS = {"headset"}
DIAL_STEP_DEFAULT = 100.0        # f32 units of (relative) dial movement per volume step; the f32
                                 # dials run ~0..10000, so ~100/step ≈ 100 steps end-to-end (HW-tune)
N_LANES = 4                      # main lanes
LANE_DIALS = ["dial1", "dial2", "dial3", "dial4"]
LANE_PUSHES = ["push1", "push2", "push3", "push4"]
ACTION_BTNS = ["act1", "act2", "act3", "act4"]
GLOBAL_BTNS = ["creator", "link", "mute", "page"]   # right-side, config-actioned


# Per-track mix levels in the telemetry: 8 x f32 (0..10000) for each of the two on-device mixes.
# Verified 2026-12-25 against the Windows app (capture + screenshot: mic 0/100 %, line-in 43/98 %).
CREATOR_OFF, AUDIENCE_OFF, N_TRACKS = 16, 48, 8
# "hw:<track>" lanes are mixed by the device itself: the knob/push act in firmware, the host only
# shows the levels and must never touch a PipeWire volume for them.
HW_TRACKS = {"mic": 0, "linein": 1, "optical": 2, "system": 3, "game": 4, "chat": 5, "music": 6, "aux": 7}
HW_LABELS = {"mic": "XLR microphone", "linein": "Line In", "optical": "Optical", "system": "System", "game": "Game",
             "chat": "Chat", "music": "Music", "aux": "Aux"}
TRACK_HOST = 8                   # the PC supplies level and volume (a program, like Discord on Windows)
TRACK_NONE = 9                   # unused knob: the device draws nothing above it
MIC_SOURCE = "Hercules_XLR_Pure"
# Streams the daemon moves to a track output: (sink track, lane match), first hit wins.
ROUTES_DEFAULT = {"chat": "Discord", "game": "game"}


def device_bits(arg):
    """Switches in the device for a mute target that has no output on the PC, else 0."""
    if arg in ("creator", "audience"):
        return 0xFF if arg == "creator" else 0xFF00
    return 0x101 << HW_TRACKS[hw_track(arg)] if hw_track(arg) in ("linein", "optical") else 0


def device_red(action, mask):
    """Is the action of a button active, going by the mute switches in the device?"""
    scheme, _, arg = (action or "").partition(":")
    if scheme == "solo" and hw_track(arg):
        bits = 0xFFFF & ~(0x101 << HW_TRACKS[hw_track(arg)])
    else:
        bits = (0xFFFF if arg == "all" else device_bits(arg)) if scheme in ("mute", "hold") else 0
    return bool(bits) and mask & bits == bits


def mix_values(arg):
    """'game=70/50,chat=40' -> [(track, creator, audience)], what cannot be read is left out."""
    out = []
    for part in arg.split(","):
        m = re.fullmatch(r"\s*(\w+)\s*=\s*(\d{1,3})(?:/(\d{1,3}))?\s*", part)
        if m and m[1] in HW_TRACKS:
            out.append((HW_TRACKS[m[1]], min(100, int(m[2])), min(100, int(m[3] or m[2]))))
    return out


def hw_sink(track):
    """PipeWire output that feeds a device track, or None (mic / line-in have no output)."""
    from xlr_source import SINKS
    return SINKS[track][0] if track in SINKS else None


def hw_state(lane):
    """{"muted": bool} of the PipeWire side of an "hw:" lane, None if it has none. Runs pactl."""
    t = hw_track(lane)
    if t == "mic":
        out = audio._pactl("get-source-mute", MIC_SOURCE)
    elif t and hw_sink(t):
        out = audio._pactl("get-sink-mute", hw_sink(t))
    else:
        return None
    return {"muted": out.strip().endswith("yes")}


def unmapped_bytes(f):
    """The telemetry bytes no known control uses, for finding the right-side buttons (--debug)."""
    return (bytes(f[8:12]) + bytes((f[12], f[13] & 0xF0, f[14] & 0xF0, f[15]))
            + bytes(f[92:TELEM_LEN]))


def lane_tracks(lanes):
    """Device track per knob for one page; TRACK_HOST for programs, TRACK_NONE for unused knobs."""
    return bytes(HW_TRACKS.get(hw_track(m), TRACK_NONE if not m or is_hw(m) else TRACK_HOST)
                 for m in (list(lanes) + [""] * 4)[:4])


def hw_track(lane):
    """Track name of a "hw:<track>" lane, or None for every other lane."""
    s = (lane or "").strip().lower()
    return s[3:] if s.startswith("hw:") and s[3:] in HW_TRACKS else None


def is_hw(lane):
    return (lane or "").strip().lower().startswith("hw:")


def mix_levels(frame):
    """(creator, audience) track levels in percent from one telemetry frame."""
    def block(off):
        return tuple(max(0, min(100, int(round(v / 100.0))))
                     for v in struct.unpack_from("<%df" % N_TRACKS, frame, off))
    return block(CREATOR_OFF), block(AUDIENCE_OFF)


def _mapped(table):
    """(name, loc) for every control with a known location (skips the None placeholders)."""
    return [(n, loc) for n, loc in table.items() if loc is not None]


def _dial_value(frame, off, kind):
    """Read a dial field as its numeric value (float32 or unsigned int)."""
    raw = frame[off:off + _DIAL_SIZE[kind]]
    return struct.unpack("<f", raw)[0] if kind == "f32" else int.from_bytes(raw, "little")


# --------------------------------------------------------------------------- frame builder
def build_op1(seq):
    """op-0x01 GET-STATE poll: [0c 00 00 00][01][01][seq][00] + 4 zero payload bytes."""
    body = bytes([0x01, 0x01, seq & 0xFF, 0x00]) + b"\x00\x00\x00\x00"
    return struct.pack("<I", 4 + len(body)) + body


def valid_telemetry(f):
    """A 104-byte telemetry reply with the expected constant header (len/marker/opcode-echo)."""
    return (f is not None and len(f) >= TELEM_LEN
            and f[4] == 0x01 and f[5] == 0x81)


def decode_regions(f):
    """Structured view of a telemetry frame — raw region bytes, no control interpretation."""
    if not valid_telemetry(f):
        return {"short": f.hex() if f else None}
    return {"seq": f[SEQ_OFF],
            "buttons": f[BTN_LO:BTN_HI].hex(),
            "dials": f[DIAL_LO:DIAL_HI].hex(),
            "vu": f[VU_LO:VU_HI].hex(),
            "headset": f[HEADSET_OFF]}


# --------------------------------------------------------------------------- control map
class ControlMap:
    """The [stream200] intent: what each RIGHT-SIDE addition does. The 4 main lanes + 4 action
    buttons are NOT here — they come from [[pages]]. Buttons map a
    global-button name -> action (mute:/cmd:/page:/none); the headset dial maps -> an audio lane.
    Byte/bit/offset are NOT here either — those are the hardware map (BUTTON_BITS/DIAL_FIELDS)."""

    def __init__(self, actions, headset_lane, headset_inv):
        self.actions = actions              # global button name -> action string
        self.headset_lane = headset_lane
        self.headset_inv = headset_inv

    @classmethod
    def from_config(cls, cfg):
        s = cfg.get("stream200", {}) or {}
        actions = {n: "none" for n in GLOBAL_BTNS}
        actions["page"] = "page:next"       # the next-page button switches pages by default
        actions["mute"] = "mute:all"        # the speaker button, like in the Windows app
        for b in s.get("buttons", []) or []:
            n = b.get("name")
            if n in GLOBAL_BTNS:
                actions[n] = b.get("action") or "none"
            elif n:
                print("  [stream200] ignoring unknown button %r (expected one of: %s)"
                      % (n, ", ".join(GLOBAL_BTNS)))
        headset_lane, headset_inv = "", False
        for d in s.get("dials", []) or []:
            if d.get("name") == "headset":
                headset_lane = d.get("lane", "") or ""
                headset_inv = bool(d.get("invert", False))
            elif d.get("name"):
                print("  [stream200] ignoring unknown dial %r (only \"headset\" is global; the "
                      "4 lane dials are configured per page)" % d.get("name"))
        return cls(actions, headset_lane, headset_inv)


def _signed_delta(cur, prev, size):
    """Wrap-safe signed difference of two unsigned `size`-byte counters."""
    mod = 1 << (size * 8)
    d = (cur - prev) % mod
    return d - mod if d >= mod // 2 else d


def new_state(cps=6, dial_step=DIAL_STEP_DEFAULT):
    """`cps` = integer counts per step (u8/u16/u32 dial fields); `dial_step` = float-units per
    step (f32 dial fields). The 200's dials are f32 (capture-derived) so `dial_step` is what
    matters; both are calibratable on hardware."""
    return {"btn_mask": None, "dial_prev": {}, "dial_acc": {},
            "cps": max(1, int(cps)), "dial_step": float(dial_step) or 1.0}


def decode_events(frame, state):
    """Decode one telemetry frame into raw control events using the HARDWARE map (BUTTON_BITS /
    DIAL_FIELDS); only mapped (non-None) controls fire. Events:
        ("button",   name, "press"|"release")   — name is a BUTTON_BITS key
        ("dial",     name, +/-steps)             — endless encoder, RELATIVE movement
        ("dial_abs", name, percent)              — bounded pot (name in ABSOLUTE_DIALS), 0..100
    A relative dial emits one step per `state["cps"]` of integer movement (u* fields) or per
    `state["dial_step"]` of float movement (f32 fields). An absolute dial emits its 0..100
    position whenever it changes. The daemon interprets each name (lane push / action button /
    global button / lane dial / headset). The first frame only sets the baseline (no events)."""
    ev = []
    mask = frame[BTN_LO] | (frame[BTN_LO + 1] << 8) | (frame[BTN_LO + 2] << 16)
    if state["btn_mask"] is None:
        state["btn_mask"] = mask                   # baseline; don't act on the resting state
    else:
        changed = mask ^ state["btn_mask"]
        for name, (byte, bit) in _mapped(BUTTON_BITS):
            pos = (byte - BTN_LO) * 8 + bit
            if changed & (1 << pos):
                ev.append(("button", name, "press" if (mask & (1 << pos)) else "release"))
        state["btn_mask"] = mask

    for name, (off, kind) in _mapped(DIAL_FIELDS):
        val = _dial_value(frame, off, kind)
        prev = state["dial_prev"].get(name)
        state["dial_prev"][name] = val
        if prev is None:
            continue
        if name in ABSOLUTE_DIALS:                 # bounded pot: position IS the volume %
            scale = 100.0 if kind == "f32" else 1.0
            pct = max(0, min(100, int(round(val / scale))))
            if pct != max(0, min(100, int(round(prev / scale)))):
                ev.append(("dial_abs", name, pct))
            continue
        if kind == "f32":
            delta, unit = val - prev, state["dial_step"]
        else:
            delta, unit = _signed_delta(val, prev, _DIAL_SIZE[kind]), state["cps"]
        if not delta:
            continue
        delta *= state.get("sign", 1)
        acc = state["dial_acc"].get(name, 0.0) + delta
        steps = int(acc / unit)                    # trunc toward 0; works for either sign
        if steps:
            acc -= steps * unit
            ev.append(("dial", name, steps))
        state["dial_acc"][name] = acc
    return ev


# --------------------------------------------------------------------------- transport
def _is_access_error(e):
    if getattr(e, "errno", None) in (1, 13):       # EPERM, EACCES
        return True
    s = str(e).lower()
    return "access" in s or "permission" in s or "denied" in s


MIC_INIT_PACKETS = [   # Geraetestart: 12x op03 + 1x op04 (Mikrofon an), 5x op05 (Mikrofon im Geraet auf Regler 1)
    "580000000103d90000000000ff7f000000000000000084c20000803f0000c842000040c100008040010000000000803f0000c8420000a040000001000000f041cdcc4c3fcdcc4cbe010000000000c0c00000803f00007042",
    "580000000103d900000000000004000000000000000084c20000803f0000c842000040c100008040010000000000803f0000c8420000a0400100020000f04a46cdcc4c3f9a9939c0010000000000c0c00000803f00007042",
    "580000000103d900000000000004000000000000000084c20000803f0000c842000040c100008040010000000000803f0000c8420000a040020000000000fa42cdcc4c3f00000000010000000000c0c00000803f00007042",
    "580000000103d900000000000004000000000000000084c20000803f0000c842000040c100008040010000000000803f0000c8420000a0400300000000007a43cdcc4c3f00000000010000000000c0c00000803f00007042",
    "580000000103d900000000000004000000000000000084c20000803f0000c842000040c100008040010000000000803f0000c8420000a040040000000000fa43cdcc4c3f00000000010000000000c0c00000803f00007042",
    "580000000103d900000000000004000000000000000084c20000803f0000c842000040c100008040010000000000803f0000c8420000a0400500000000007a44cdcc4c3f00000000010000000000c0c00000803f00007042",
    "580000000103d900000000000004000000000000000084c20000803f0000c842000040c100008040010000000000803f0000c8420000a040060000000000fa44cdcc4c3f00000000010000000000c0c00000803f00007042",
    "580000000103d900000000000004000000000000000084c20000803f0000c842000040c100008040010000000000803f0000c8420000a0400700000000007a45cdcc4c3f00000000010000000000c0c00000803f00007042",
    "580000000103d900000000000004000000000000000084c20000803f0000c842000040c100008040010000000000803f0000c8420000a040080000000000fa45cdcc4c3f00000000010000000000c0c00000803f00007042",
    "580000000103d900000000000004000000000000000084c20000803f0000c842000040c100008040010000000000803f0000c8420000a0400900000000803b46cdcc4c3f00000000010000000000c0c00000803f00007042",
    "580000000103d900000000000004000000000000000084c20000803f0000c842000040c100008040010000000000803f0000c8420000a0400a00000000007a46cdcc4c3f00000000010000000000c0c00000803f00007042",
    "580000000103d900000000000004000000000000000084c20000803f0000c842000040c100008040010000000000803f0000c8420000a0400b00000000409c46cdcc4c3f00000000010000000000c0c00000803f00007042",
    "280000000104da000000000001000000000300000000000000000000000000000000000000000000",
    "480000000105f70000000000020000000000000000010903000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000",
    "480000000105120000000000400000000000000000000000000000000000000000000000000000000100000000000000000000000000000000000000000000000000000010270000",
    "480000000105130000000000400000000100000000000000000000000000000000000000000000000100000000000000000000000000000000000000000000000000000000000000",
    "480000000105140000000000400000000200000000000000000000000000000000000000000000000100000000000000000000000000000000000000000000000000000000000000",
    "480000000105150000000000400000000300000000000000000000000000000000000000000000000100000000000000000000000000000000000000000000000000000010270000",
]

TRACK_ASSIGN_PACKET = MIC_INIT_PACKETS[13]


class Transport:
    """Bulk vendor-interface transport for the 200 XLR. Open claims IF3 only (never the UAC2
    audio interfaces — the device stays a normal sound card). `write` appends a ZLP on a
    wMaxPacketSize boundary; `poll` sends op-0x01 and reads the 104-byte telemetry reply."""

    def __init__(self):
        import usb.core
        import usb.util
        import usbdev
        self._core = usb.core
        self._util = usb.util
        self._find = usbdev.find
        self.dev = None
        self.pid = None
        self.maxout = 512

    def _open_handle(self):
        for pid in PIDS:
            d = self._find(idVendor=VID, idProduct=pid)
            if d is not None:
                self.pid = pid
                return d
        return None

    def open(self, panel=None):
        """Claim the device and send the start-up configuration; `panel` draws its background
        first, in the order the Windows app uses."""
        dev = self._open_handle()
        if dev is None:
            raise SystemExit("Stream 200 XLR (06f8:e054/e055) not found — is it plugged in?")
        try:
            if dev.is_kernel_driver_active(IFACE):
                dev.detach_kernel_driver(IFACE)
        except (NotImplementedError, self._core.USBError):
            pass
        last = None
        for attempt in range(4):
            try:
                self._util.claim_interface(dev, IFACE)
                last = None
                break
            except self._core.USBError as e:
                last = e
                if _is_access_error(e):
                    break
                if attempt == 1:
                    try:
                        dev.reset()
                    except Exception:
                        pass
                time.sleep(0.4)
        if last is not None:
            if _is_access_error(last):
                raise SystemExit(
                    "no access to the Stream 200 XLR vendor interface (permissions).\n"
                    "  install the udev rule and replug:\n"
                    "    sudo cp %s /etc/udev/rules.d/ && sudo udevadm control --reload-rules"
                    " && sudo udevadm trigger" % os.path.join(ROOT, "99-hercules-stream.rules"))
            raise SystemExit("IF%d busy — another process holds it." % IFACE)
        # IF3 endpoints 0x01/0x81 exist only on alternate setting 1.
        try:
            dev.set_interface_altsetting(interface=IFACE, alternate_setting=1)
        except self._core.USBError as e:
            self._util.release_interface(dev, IFACE)
            self._util.dispose_resources(dev)
            raise RuntimeError("Cannot activate IF3 alternate setting 1: %s" % e) from e
        self.dev = dev
        try:                                       # resolve OUT maxpacket for the ZLP rule
            for intf in dev.get_active_configuration():
                if intf.bInterfaceNumber == IFACE:
                    for ep in intf:
                        if ep.bEndpointAddress == EP_OUT:
                            self.maxout = int(ep.wMaxPacketSize)
        except Exception:
            pass
        if panel:
            panel.begin(self)
        self._send_mic_init()
        return self.pid

    def _send_mic_init(self):
        # Gleiche Pakete und Reihenfolge wie hercules_replay2.py
        for i, h in enumerate(MIC_INIT_PACKETS):
            p = bytearray(bytes.fromhex(h))
            p[6] = (i + 1) & 0xFF
            try:
                self.write(bytes(p))
                self.read_in(512, timeout=400)
            except Exception as exc:
                print("XLR start-up: packet %d/%d (opcode %02x) failed: %s" % (
                    i + 1, len(MIC_INIT_PACKETS), p[5], exc), file=sys.stderr)
                raise RuntimeError("XLR start-up incomplete") from exc
            time.sleep(0.02)

    def assign_tracks(self, tracks, seq):
        """Put device tracks on the 4 knobs (op-0x05 type 2, bytes 20-23 — the init constant with
        only the track numbers replaced). Returns the next seq."""
        p = bytearray(bytes.fromhex(TRACK_ASSIGN_PACKET))
        p[6] = seq & 0xFF
        p[20:24] = bytes(tracks)
        self.write(bytes(p))
        self.read_in(512, timeout=400)
        return next_seq(seq)

    def write(self, buf):
        self.dev.write(EP_OUT, buf, timeout=800)
        if self.maxout and len(buf) % self.maxout == 0:
            try:
                self.dev.write(EP_OUT, b"", timeout=300)     # ZLP — end-of-transfer
            except Exception:
                pass

    def read_in(self, n=TELEM_LEN, timeout=600):
        try:
            return bytes(self.dev.read(EP_IN, n, timeout=timeout))
        except self._core.USBError:
            return None

    def poll(self, seq):
        self.write(build_op1(seq))
        return self.read_in(TELEM_LEN)

    def close(self):
        try:
            if self.dev is not None:
                self._util.release_interface(self.dev, IFACE)
                self._util.dispose_resources(self.dev)
        except Exception:
            pass


# --------------------------------------------------------------------------- daemon
class _Daemon:
    """Drives PipeWire from decoded telemetry events. The 4 main lanes + 4 action buttons behave
    as configured in [[pages]]; the right-side additions use [stream200].
    All pactl work is offloaded to the AudioWorker so the poll loop never blocks."""

    def __init__(self, cfg, worker, verbose):
        self.worker = worker
        self.verbose = verbose
        self.pages = []
        self.configure(cfg)
        self.held = {}                      # button -> what it mutes while it is pressed
        self.mutes = None                   # mutes.Mutes of this session
        self.use_profile = None             # switches to a profile by name, see _Live.switch
        self.levels = None                  # (creator, audience) percent, from the telemetry
        self.mix = 0                        # selected at the device: 0 creator, 1 audience
        self.head = 0                       # headphone dial, percent

    def configure(self, cfg, page=0):
        """Use this configuration from now on. Other threads read page and pages at any time, so
        the page number is valid at every step."""
        self.page = 0
        self.pages = cfg.get("pages", []) or []
        self.page = page if 0 <= page < len(self.pages) else 0
        self.step = int(cfg.get("settings", {}).get("volume_step", 1))
        self.cm = ControlMap.from_config(cfg)

    def _lanes(self):
        if not self.pages:
            return [""] * N_LANES
        return (self.pages[self.page].get("lanes", []) + [""] * N_LANES)[:N_LANES]

    def _page_buttons(self):
        if not self.pages:
            return [""] * N_LANES
        return (self.pages[self.page].get("buttons", []) + [""] * N_LANES)[:N_LANES]

    def _action(self, action):
        """Run the action of a button; the ones besides mute, page, vol and profile are in actions.py."""
        if not action or action == "none":
            return
        scheme, _, arg = action.partition(":")
        if scheme == "page":
            n = len(self.pages) or 1
            if arg == "next":
                self.page = (self.page + 1) % n
            elif arg == "prev":
                self.page = (self.page - 1) % n
            elif arg.isdigit():
                self.page = int(arg) % n
            if self.verbose:
                print("page -> %s" % (self.pages[self.page].get("name", self.page)
                                      if self.pages else self.page))
        elif scheme == "mute":
            self._mute(arg)
        elif scheme == "hold":                  # the release switches back, see handle
            self._mute(arg)
        elif scheme == "solo":
            if self.mutes and hw_track(arg):
                self.mutes.solo(HW_TRACKS[hw_track(arg)])
        elif scheme == "mix":
            for track, creator, audience in mix_values(arg):
                if self.mutes:
                    self.mutes.level(track, creator, audience)
        elif scheme == "vol":
            match, _, step = arg.rpartition(":")
            if match and re.fullmatch(r"[+-]?\d{1,3}", step):
                self._volume(match, int(step), step[0] in "+-")
        elif scheme == "profile":
            if self.use_profile:
                self.use_profile(arg)
        elif scheme in actions.SCHEMES:
            self.worker.q.put(("button", action))
        elif self.verbose:
            print("  unknown action %r" % action)

    def _mute(self, arg):
        """Toggle. Sound of the PC is muted there, so that programs see it too."""
        track, bits = hw_track(arg), device_bits(arg)
        if arg == "all":
            if self.mutes:
                self.mutes.toggle_all()
        elif bits:
            if self.mutes:
                self.mutes.toggle(bits)
        elif track == "mic":                    # the device follows via _StummWaechter
            self.worker.q.put(("mute", "mic:" + MIC_SOURCE))
        elif track:
            self.worker.q.put(("sinkmute", hw_sink(track)))
        elif not is_hw(arg):
            self.worker.q.put(("mute", arg))

    def _volume(self, match, n, relative):
        track = hw_track(match)
        if track:                               # both mixes, from what the device reports
            if self.mutes and (self.levels or not relative):
                t = HW_TRACKS[track]
                self.mutes.level(t, *(max(0, min(100, self.levels[m][t] + n)) if relative else n for m in (0, 1)))
        elif not is_hw(match):
            self.worker.q.put(("vol" if relative else "setvol", match, n))

    def release(self, name=None):
        """End of a held button (None = all of them, the session ends): switch back."""
        for key in [name] if name else list(self.held):
            arg, before = self.held.pop(key, (None, 0))
            bits = 0xFFFF if arg == "all" else device_bits(arg)
            if bits and self.mutes:             # the device may not have reported the press yet
                self.mutes.unhold(bits, before)
            elif arg and not bits:
                self._mute(arg)

    def remote(self, msg):
        """A click in the locked editor window. The device does some things by itself when its own
        controls are used; those are done here. ["push", knob, mixes]: 1 creator, 2 audience, 3 both;
        ["set", knob, [creator, audience] or [program]] in percent, None = leave it."""
        kind, what, val = (list(msg) + [None])[:3]
        if kind == "button" and what in (*ACTION_BTNS, "mute", "page", "link", "creator"):
            if val in ("press", "release"):
                self.handle((kind, what, val))
        elif kind == "page" and isinstance(what, int) and self.pages:
            self.page = what % len(self.pages)
        elif kind in ("push", "set") and what in range(N_LANES):
            lane = self._lanes()[what]
            track = HW_TRACKS.get(hw_track(lane))
            if kind == "push":
                if track is None:
                    self.handle(("button", LANE_PUSHES[what], "press"))
                elif self.mutes and val in (1, 2, 3):
                    self.mutes.toggle(sum(1 << track + 8 * m for m in (0, 1) if val >> m & 1))
            elif isinstance(val, list) and all(v is None or isinstance(v, int) and 0 <= v <= 100 for v in val):
                if track is None:                   # the volume, when the mouse button is let go
                    if lane and len(val) == 1 and val[0] is not None:
                        self._volume(lane, val[0], False)
                elif self.mutes and len(val) == 2:
                    self.mutes.level(track, *val)

    def handle(self, ev):
        kind, name, val = ev
        if kind == "button":
            if val != "press":
                self.release(name)
                return                          # everything else acts on the press edge only
            action = (self._page_buttons()[ACTION_BTNS.index(name)] if name in ACTION_BTNS
                      else self.cm.actions.get(name) or "")
            if action.startswith("hold:"):
                self.held[name] = action[5:], self.mutes.mask if self.mutes else 0
            if name in LANE_PUSHES:             # dial push -> mute that lane
                lane = self._lanes()[LANE_PUSHES.index(name)]
                if lane and not is_hw(lane):
                    self.worker.q.put(("mute", lane))
            elif name in ACTION_BTNS:           # action button -> this page's button action
                self._action(self._page_buttons()[ACTION_BTNS.index(name)])
            elif name in self.cm.actions:       # right-side global button -> its [stream200] action
                self._action(self.cm.actions[name])
        elif kind == "dial":                    # endless encoder -> RELATIVE volume change
            if name in LANE_DIALS:              # main lane dial -> that page-lane's volume
                lane = self._lanes()[LANE_DIALS.index(name)]
                if lane and not is_hw(lane):
                    self.worker.q.put(("vol", lane, val * self.step))
        elif kind == "dial_abs":                # bounded pot -> ABSOLUTE volume (% = position)
            if name == "headset" and self.cm.headset_lane:
                pct = (100 - val) if self.cm.headset_inv else val
                self.worker.q.put(("setvol", self.cm.headset_lane, pct))


import shutil as _shutil
import threading as _th


import subprocess as _sp


class _Pegelmesser:
    # Je Feld laufen parec-Prozesse; ein Lesethread merkt sich den Spitzenpegel (0..1).
    def __init__(self):
        self.slots = [None] * 4          # (spec, [(proc, thread)], [pegel])
        self.lock = _th.Lock()

    @staticmethod
    def _quelle(lane):
        if not lane or lane == "unbelegt":
            return None
        if is_hw(lane):
            sink = hw_sink(hw_track(lane))
            if sink:
                return (("-d", sink + ".monitor", "--channels=2"),)
            if hw_track(lane) not in ("mic", "linein"):
                return None
            line = hw_track(lane) == "linein"
            lane = "mic:hercules"            # read-only meter on the hardware source
        else:
            line = False
        if lane.startswith("mic"):
            muster = lane.partition(":")[2].lower() or "hercules"
            out = _sp.run(["pactl", "list", "short", "sources"], capture_output=True, text=True).stdout
            for z in out.splitlines():
                t = z.split("\t")
                if len(t) > 1 and muster in t[1].lower() and not t[1].endswith(".monitor"):
                    # The actual XLR input is AUX4/AUX5. Ignore remapped XLR_Pure here:
                    # this meter reads the original ten-channel hardware source.
                    if "10ch" not in z or ".multichannel-input" not in t[1]:
                        continue
                    return (("-d", t[1], "--channels=10",
                             "--channel-map=" + ",".join("aux%d" % n for n in range(10)), "LINE" if line else "MIC"),)
            return None
        if lane in ("default", "master"):
            return (("-d", "@DEFAULT_MONITOR@", "--channels=2"),)
        try:
            idx = sorted(si["index"] for si in audio.match_inputs(lane))
        except Exception:
            idx = []
        return tuple(("--monitor-stream=%d" % i, "--channels=2") for i in idx) or None

    def _lesen(self, proc, pegel, kanaele, nur):
        import array
        rahmen = 2 * kanaele
        rest = b""
        try:
            while True:
                d = proc.stdout.read1(4096) if hasattr(proc.stdout, "read1") else proc.stdout.read(4096)
                if not d:
                    break
                d = rest + d
                n = len(d) - len(d) % rahmen
                rest = d[n:]
                a = array.array("h", d[:n])
                if nur:                  # XLR liegt auf AUX4/AUX5, Line In auf 6/7 (10-Kanal-AUX-Map)
                    werte = [abs(a[i + c]) for i in range(0, len(a), kanaele) for c in nur]
                else:
                    werte = [abs(x) for x in a]
                spitze = (max(werte) if werte else 0) / 32768.0
                pegel[0] = max(spitze, pegel[0] * 0.85)
        except Exception:
            pass

    def setzen(self, lanes):
        with self.lock:
            for i in range(4):
                try:
                    spec = self._quelle(lanes[i] if i < len(lanes) else "")
                except Exception:
                    spec = None
                alt = self.slots[i]
                if alt and alt[0] == spec:
                    continue
                if alt:
                    for p, _t in alt[1]:
                        p.kill()
                pegel = [0.0]
                procs = []
                for arg in spec or ():
                    mic = (4, 5) if "MIC" in arg else (6, 7) if "LINE" in arg else None
                    arg = [x for x in arg if x not in ("MIC", "LINE")]
                    kan = int([x for x in arg if x.startswith("--channels=")][0].split("=")[1])
                    try:
                        p = _sp.Popen(["parec", "--raw", "--format=s16le", "--rate=16000",
                                       "--latency-msec=40"] + arg, stdout=_sp.PIPE, stderr=_sp.DEVNULL)
                    except Exception:
                        continue
                    t = _th.Thread(target=self._lesen, args=(p, pegel, kan, mic), daemon=True)
                    t.start()
                    procs.append((p, t))
                self.slots[i] = (spec, procs, pegel)

    def wert(self, i):
        s = self.slots[i]
        if not s or not s[1]:
            return None
        v = s[2][0]
        s[2][0] = v * 0.85                # abklingen, wenn nichts mehr kommt
        return v

    def stop(self):
        with self.lock:
            for s in self.slots:
                for p, _t in (s[1] if s else ()):
                    try:
                        p.kill()
                    except Exception:
                        pass


class _StatusAnzeige(_th.Thread):
    # Statusblock im Terminal: Seite, Spuren mit Lautstaerke + Live-Pegel, Tastenbelegung, letzte Eingabe.
    ZEILEN = 10

    def __init__(self, dmn):
        super().__init__(daemon=True)
        self.dmn = dmn
        self.lock = _th.Lock()
        self.ende = _th.Event()
        self.lanes = None
        self.zust = None
        self.letzte = T("no input yet")
        self.gezeichnet = False
        self.pegel = _Pegelmesser()

    @staticmethod
    def _text(ev):
        art, name, wert = ev
        name = str(name)
        if art == "dial":
            return T("Knob %s turned (%+d)") % (name[-1], wert)
        if art == "dial_abs":
            return T("Headphone dial %s%%") % wert
        if art == "button":
            if wert != "press":
                return None
            if name.startswith("push"):
                return T("Knob %s pressed") % name[-1]
            if name.startswith("act"):
                return T("Button %s pressed") % name[-1]
            return T("Right-side button pressed: %s") % name
        return str(ev)

    def event(self, ev):
        try:
            t = self._text(ev)
            if t is not None:
                self.letzte = "%s  %s" % (time.strftime("%H:%M:%S"), t)
        except Exception:
            pass

    @staticmethod
    def _balken(v, n):
        if v is None:
            return " " * n
        import math
        db = 20 * math.log10(v) if v > 0 else -99
        k = max(0, min(n, int(round((db + 60) / 60.0 * n))))
        return "█" * k + "░" * (n - k)

    def _zeichnen(self):
        with self.lock:
            if self.lanes is None:
                return
            d = self.dmn
            z = []
            seite = d.pages[d.page].get("name", d.page + 1) if d.pages else "-"
            z.append(T("Hercules Stream 200 XLR   Page: %s (%d/%d)") % (seite, d.page + 1, max(1, len(d.pages))))
            z.append("-" * 72)
            z.append(T("Knob             Volume                    Level"))
            namen = list((d.pages[d.page].get("labels") if d.pages else None) or []) + [""] * 4
            for i in range(4):
                m = self.lanes[i] if i < len(self.lanes) else ""
                s = self.zust[i] if i < len(self.zust) else None
                peg = self._balken(self.pegel.wert(i), 22)
                stumm = bool(s and s.get("muted"))
                name = (namen[i] or T(HW_LABELS.get(hw_track(m), m)) if m else "")[:12]
                if not m:
                    z.append(T(" %d   (not used)") % (i + 1))
                elif is_hw(m):
                    t = hw_track(m)
                    lv = d.levels
                    aus = d.mutes.lane(HW_TRACKS[t]) if t and d.mutes else 0
                    txt = (T("hear  %4s  stream %4s") % tuple(
                        T("off") if aus >> m & 1 else "%d%%" % lv[m][HW_TRACKS[t]] for m in (0, 1))
                           if t and lv else "-")
                    stumm = stumm or aus == 3
                    z.append(" %d %-13s %-24s  %s" % (
                        i + 1, name, txt,
                        T("unknown track") if not t else T("MUTED") if stumm else peg))
                elif s is None or (s.get("dev") is None and s.get("si") is None):
                    z.append(" %d %-13s %-24s  %s" % (i + 1, name, "-", T("not running")))
                else:
                    pct = max(0, min(100, int(s.get("pct") or 0)))
                    z.append(" %d %-13s %-24s  %s" % (
                        i + 1, name, "      %3d%%" % pct, T("MUTED") if stumm else peg))
            z.append("-" * 72)
            texte = list((d.pages[d.page].get("button_labels") if d.pages else None) or []) + [""] * 4
            z.append(T("Buttons: ") + " | ".join(
                "%d %s" % (i + 1, "-" if t in ("", "none", None) else texte[i] or t)
                for i, t in enumerate(d._page_buttons())))
            z.append(T("Last input: ") + self.letzte)
            breite = max(20, _shutil.get_terminal_size((100, 24)).columns - 1)
            out = []
            if self.gezeichnet:
                out.append("\033[%dA" % self.ZEILEN)
            for zeile in z:
                out.append("\r\033[K" + zeile[:breite] + "\n")
            sys.stdout.write("".join(out))
            sys.stdout.flush()
            self.gezeichnet = True

    def run(self):
        try:
            from audio import lane_state, audio_snapshot
        except Exception as e:
            sys.stdout.write(T("Status display not available: %s\n") % e)
            return
        naechste = 0.0
        while not self.ende.is_set():
            jetzt = time.monotonic()
            if jetzt >= naechste:                # Lautstaerken + Quellen alle 1,5 s
                naechste = jetzt + 1.5
                try:
                    lanes = list(self.dmn._lanes())
                    snap = audio_snapshot()
                    zust = [hw_state(m) if is_hw(m) else lane_state(m, snap) if m else None
                            for m in lanes]
                    with self.lock:
                        self.lanes, self.zust = lanes, zust
                    self.pegel.setzen(lanes)
                except Exception as e:
                    self.letzte = T("Read error: %s") % e
            try:
                self._zeichnen()                 # Pegel 10x pro Sekunde
            except Exception:
                pass
            self.ende.wait(0.1)

    def stop(self):
        self.ende.set()
        self.pegel.stop()


import queue as _qu
import subprocess as _sp


class _LautstaerkeHalter(_th.Thread):
    # Setzt neue Audiostroeme eines Programms auf den zuletzt am Regler eingestellten Wert.
    def __init__(self):
        super().__init__(daemon=True)
        self.ziel = {}                 # lane-match -> (prozent, stumm)
        self.bekannt = set()           # Strom-Indizes, die schon existierten
        self.q = _qu.Queue()
        self.neu = _th.Event()
        self.ende = _th.Event()
        self.proc = None

    def merken(self, res):
        # wird aus der Hauptschleife aufgerufen: nur einreihen, nichts Langsames tun
        try:
            if res and res[0] == "lane":
                self.q.put(res)
                self.neu.set()
        except Exception:
            pass

    def _lernen(self, res):
        _, match, pct, muted = res
        if match in ("default", "master") or audio.mic_match(match) is not None:
            return                      # Geraete (Master/Mikrofon) behalten ihren Wert selbst
        if not audio.match_inputs(match):
            return                      # kein Strom vorhanden -> der gemeldete Wert ist bedeutungslos
        self.ziel[match] = (max(0, min(100, int(pct))), bool(muted))

    def anwenden(self):
        items = audio.sink_inputs()
        neu = [si for si in items if si["index"] not in self.bekannt]
        self.bekannt = {si["index"] for si in items}
        if not neu or not self.ziel:
            return 0
        n = 0
        for match, (pct, muted) in list(self.ziel.items()):
            for si in audio.match_inputs(match, neu):
                if si.get("vol") is None or int(si["vol"]) != pct:
                    audio._pactl("set-sink-input-volume", str(si["index"]), "%d%%" % pct)
                    n += 1
                if bool(si.get("mute")) != muted:
                    audio._pactl("set-sink-input-mute", str(si["index"]), "1" if muted else "0")
                    n += 1
        return n

    def _lesen(self):
        try:
            for line in self.proc.stdout:
                if "'new'" in line and "sink-input" in line:
                    self.neu.set()
        except Exception:
            pass

    def run(self):
        try:
            self.bekannt = {si["index"] for si in audio.sink_inputs()}
        except Exception:
            self.bekannt = set()
        try:
            self.proc = _sp.Popen(["pactl", "subscribe"], stdout=_sp.PIPE, stderr=_sp.DEVNULL, text=True,
                                 env=audio.PACTL_ENV)
            _th.Thread(target=self._lesen, daemon=True).start()
        except Exception:
            self.proc = None
        while not self.ende.is_set():
            hat = self.neu.wait(1.0)
            self.neu.clear()
            try:
                while True:
                    try:
                        res = self.q.get_nowait()
                    except _qu.Empty:
                        break
                    self._lernen(res)
                if hat:
                    time.sleep(0.03)    # dem neuen Strom Zeit geben, vollstaendig zu erscheinen
                    self.anwenden()
            except Exception:
                pass

    def stop(self):
        self.ende.set()
        self.neu.set()
        try:
            if self.proc:
                self.proc.terminate()
        except Exception:
            pass


class _Zuordner(_th.Thread):
    """Moves matching playback streams to their track output (Discord -> Chat, games -> Game).
    A new stream is moved and then watched for HOLD_S seconds: Discord was seen falling back to
    the default sink right after the move. After that a manual choice is respected. Never
    touches the default sink, volumes or mutes."""

    HOLD_S = 15.0
    SETTLE_S = 1.0      # a second move while the first is still settling makes the stream fall back

    def __init__(self, routes, sinks, dbg):
        super().__init__(daemon=True)
        self.sinks = sinks
        self.setzen(routes)
        self.dbg = dbg
        self.fertig = set()
        self.halten = {}                    # stream index -> [sink, watch until, label, next check]
        self.neu = _th.Event()
        self.ende = _th.Event()
        self.proc = None

    def setzen(self, routes):
        self.routes = [(hw_sink(t), m) for t, m in routes.items() if m and hw_sink(t) in self.sinks]

    def anwenden(self, items=None):
        items = audio.sink_inputs() if items is None else items
        items = [si for si in items if not si["media"].startswith("Hercules_")]   # own remap streams
        self.fertig &= {si["index"] for si in items}
        for sink, match in self.routes:
            for si in audio.match_inputs(match, [x for x in items if x["index"] not in self.fertig]):
                audio._pactl("move-sink-input", str(si["index"]), sink)
                self.fertig.add(si["index"])
                name = si["app"] or si["binary"]
                now = time.monotonic()
                self.halten[si["index"]] = [sink, now + self.HOLD_S, name, now + self.SETTLE_S]
                self.dbg.log("ROUTE #%d %s -> %s", si["index"], name, sink)

    def nachpruefen(self):
        """Move a freshly routed stream again if it left its output within the watch time."""
        now = time.monotonic()
        self.halten = {i: h for i, h in self.halten.items() if h[1] > now}
        if not any(h[3] <= now for h in self.halten.values()):
            return
        def short(kind):
            return [ln.split("\t") for ln in audio._pactl("list", "short", kind).splitlines()]
        sinks = {f[0]: f[1] for f in short("sinks") if len(f) > 1}
        ist = {int(f[0]): sinks.get(f[1]) for f in short("sink-inputs") if len(f) > 1}
        for i, h in list(self.halten.items()):
            sink, _bis, name, ab = h
            if i not in ist:
                del self.halten[i]
            elif ist[i] != sink and ab <= now:
                h[3] = now + self.SETTLE_S
                audio._pactl("move-sink-input", str(i), sink)
                self.dbg.log("ROUTE #%d %s again -> %s (was on %s)", i, name, sink, ist[i])

    def _lesen(self):
        try:
            for line in self.proc.stdout:
                if "sink-input" in line and ("'new'" in line or "'change'" in line):
                    self.neu.set()
        except Exception:
            pass

    def run(self):
        if not self.routes:
            return
        try:
            self.proc = _sp.Popen(["pactl", "subscribe"], stdout=_sp.PIPE, stderr=_sp.DEVNULL, text=True,
                                 env=audio.PACTL_ENV)
            _th.Thread(target=self._lesen, daemon=True).start()
        except Exception as e:
            self.dbg.log("ROUTE subscribe failed: %s", e)
        while not self.ende.is_set():
            try:
                self.anwenden()
                self.nachpruefen()
            except Exception as e:
                self.dbg.log("ROUTE error: %s", e)
            self.ende.wait(0.3)              # let a burst of events (and stream properties) settle
            self.neu.wait(1.0 if self.halten else None)
            self.neu.clear()

    def stop(self):
        self.ende.set()
        self.neu.set()
        try:
            if self.proc:
                self.proc.terminate()
        except Exception:
            pass


class _StummWaechter(_th.Thread):
    """Knows which lanes of the current page are muted, whoever muted them. `stand` = (page,
    lanes: four bools, action buttons: four bools) or None; `mikro` = microphone muted. The
    device loop reads them and never waits for pactl."""

    def __init__(self, dmn, dbg):
        super().__init__(daemon=True)
        self.dmn, self.dbg = dmn, dbg
        self.stand = None
        self.marks = [None] * N_LANES       # volume 0..100 of the lanes the device does not mix
        self.mikro = None
        self.neu = _th.Event()
        self.ende = _th.Event()
        self.proc = None

    def lesen(self):
        page, lanes = self.dmn.page, list(self.dmn._lanes())
        lanes += [b[5:] if b[:5] in ("mute:", "hold:") and b[5:] != "all" and not device_bits(b[5:]) else ""
                  for b in self.dmn._page_buttons()]
        snap = audio.audio_snapshot() if any(m and not is_hw(m) for m in lanes) else None
        z = {m: hw_state(m) if is_hw(m) else audio.lane_state(m, snap) for m in set(lanes) if m}
        vol = z
        z = tuple(bool((z.get(m) or {}).get("muted")) for m in lanes)
        self.mikro = hw_state("hw:mic")["muted"]
        self.marks = [None if not m or is_hw(m) else
                      max(0, min(100, int((vol.get(m) or {}).get("pct") or 0)))
                      for m in lanes[:N_LANES]]
        self.stand = (page, z[:N_LANES], z[N_LANES:])

    def _hoeren(self):
        try:
            for line in self.proc.stdout:
                if "sink" in line or "source" in line:      # also sink-input; not "client"
                    self.neu.set()
        except Exception:
            pass

    def run(self):
        try:
            self.proc = _sp.Popen(["pactl", "subscribe"], stdout=_sp.PIPE, stderr=_sp.DEVNULL, text=True,
                                 env=audio.PACTL_ENV)
            _th.Thread(target=self._hoeren, daemon=True).start()
        except Exception as e:
            self.dbg.log("MUTE subscribe failed: %s", e)
        while not self.ende.is_set():
            self.neu.clear()
            try:
                self.lesen()
            except Exception as e:
                self.dbg.log("MUTE error: %s", e)
            self.ende.wait(0.2)              # at most five reads a second
            self.neu.wait()

    def stop(self):
        self.ende.set()
        self.neu.set()
        try:
            if self.proc:
                self.proc.terminate()
        except Exception:
            pass


class _LaneMeter(_th.Thread):
    """Measures the lanes the device does not mix (programs, default output) for the display.
    Only reads audio. `values()` never blocks; pactl and parec are handled in this thread."""

    def __init__(self, dmn, dbg, every=False):
        """every = the tracks of the device too, for the editor window."""
        super().__init__(daemon=True)
        self.dmn, self.dbg, self.every = dmn, dbg, every
        self.meter = _Pegelmesser()
        self.lanes = None
        self.neu = _th.Event()
        self.ende = _th.Event()

    @staticmethod
    def scale(v):
        """Peak 0..1 -> bar 0..100, -60..0 dB."""
        import math
        return max(0, min(100, round((20 * math.log10(v) + 60) / 0.6))) if v and v > 0 else 0

    def values(self, muted):
        """Bar per knob; None for device tracks and unused knobs."""
        now = list(self.dmn._lanes())
        fresh = now == self.lanes             # else still measuring the previous page
        return [None if not m or is_hw(m) else
                self.scale(self.meter.wert(i)) if fresh and not muted[i] else 0
                for i, m in enumerate(now)]

    def peaks(self):
        """Peak 0..1 per knob, None = nothing to measure."""
        if list(self.dmn._lanes()) != self.lanes:
            self.neu.set()                    # another page
            return [None] * N_LANES
        return [self.meter.wert(i) for i in range(N_LANES)]

    def run(self):
        while not self.ende.is_set():
            self.neu.clear()
            lanes = list(self.dmn._lanes())
            try:
                self.meter.setzen(["" if is_hw(m) and not self.every else m for m in lanes])
                self.lanes = lanes
            except Exception as e:
                self.dbg.log("LEVEL error: %s", e)
            self.neu.wait(1.5)                # programs come and go
        self.meter.stop()

    def stop(self):
        self.ende.set()
        self.neu.set()


def _publish(path, state):
    """Tell the tray whether a device is being served ('active') or not ('idle')."""
    try:
        with open(path, "w") as f:
            f.write(state)
    except OSError:
        pass


class _Live(_th.Thread):
    """The configuration in use, and changes to it that the editor sends while we run (SIGUSR2).
    Reading and drawing happen in this thread, the device loop only picks up the result."""

    def __init__(self, cfg, dbg):
        super().__init__(daemon=True)
        self.cfg, self.dbg = cfg, dbg
        self.panel = self._draw(cfg)
        self.neu = _th.Event()
        self.bereit = None
        self.profil = None                       # profile a button asked for

    def switch(self, name):
        """Use another profile from now on, also after the next start."""
        self.profil = name
        self.neu.set()

    def _draw(self, cfg):
        try:                                     # a broken icon or font must not cost the audio
            import panel as _panel
            return _panel.Panel(cfg, self.dbg.log)
        except Exception as e:
            print(T("The display stays off: %s") % e)
            self.dbg.log("PANEL unavailable: %r", e)
            return None

    def run(self):
        import features
        from paths import live_config
        while True:
            self.neu.wait()
            self.neu.clear()
            name, self.profil = self.profil, None
            try:
                if name:
                    import profiles
                    if name not in profiles.names() or name == profiles.active():
                        continue
                with open(profiles.path(name) if name else live_config(), "rb") as f:
                    cfg = features.apply_overrides(audio.toml.load(f))
                if not name:
                    os.unlink(live_config())
                page = int(cfg.pop("live_page", 0))
                ControlMap.from_config(cfg)
                import panel as _panel
                self.bereit = (cfg, _panel.Panel(cfg, self.dbg.log), page)
                if name:
                    profiles.activate(name)
            except Exception as e:               # half-typed values: keep what we have
                self.dbg.log("LIVE change ignored: %r", e)

    def take(self):
        """(panel, page) once after each change, else None; `cfg` and `panel` are up to date."""
        n, self.bereit = self.bereit, None
        if n is None:
            return None
        self.cfg, self.panel, page = n
        self.dbg.log("LIVE new configuration, page %d", page)
        return self.panel, page


SETTLE_S = 8.0       # after plugging in: the device is still starting and paints over our display


def _still_starting(dev, waited_since):
    """Seconds left until a device that was just plugged in may be configured, else 0."""
    import usbdev
    age = usbdev.connected_seconds(dev)
    if age is None:                              # unknown: count from when we first saw it
        age = SETTLE_S if waited_since is None else time.monotonic() - waited_since
    return max(0.0, SETTLE_S - age)


class _Reload(KeyboardInterrupt):
    """SIGUSR1 (config editor, tray): stop cleanly, then start again with the current config."""


def run_daemon(cfg, cfgpath=None, debug=False, tray=None):
    """Serve the device while it is attached and wait for it while it is not.

    `tray` = ui.spawn_tray, or None for no tray icon. A problem opening the device at launch
    ends the program with its message; after a replug it is retried. Returns True if the caller
    should start the program again (_Reload)."""
    import signal
    import tempfile
    from runlog import Dbg

    def _term(_s, _f):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, _term)

    def _reload(_s, _f):
        raise _Reload
    signal.signal(signal.SIGUSR1, _reload)

    dbg = Dbg(debug)
    live = _Live(cfg, dbg)
    live.start()
    signal.signal(signal.SIGUSR2, lambda _s, _f: live.neu.set())
    state = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir(),
                         "hercules-stream.state")
    _publish(state, "idle")
    icon = (tray(cfgpath, dbg, state)
            if tray and (cfg.get("ui") or {}).get("tray", True) else None)
    first, told = True, None
    seen = None                                  # when a device appeared while we were waiting
    try:
        while True:
            live.take()
            tr = Transport()
            dev = tr._open_handle()
            if dev is None:
                seen = None
                if told != "wait":
                    print(T("Hercules Stream 200 XLR not connected. Waiting for it ..."))
                    dbg.log("waiting for a device")
                    told = "wait"
                first = False
                time.sleep(1.0)
                continue
            if seen is None and not first:
                seen = time.monotonic()
            left = _still_starting(dev, seen)
            if left:
                if told != "start":
                    print(T("Hercules found. It is still starting, a few seconds ..."))
                    dbg.log("device found, waiting %.1f s until it has started", left)
                    told = "start"
                time.sleep(min(left, 1.0))
                continue
            try:
                tr.open(live.panel)
            except (SystemExit, RuntimeError, OSError) as e:
                tr.close()
                if first:
                    raise
                if told != str(e):               # e.g. permissions not granted yet after a replug
                    print(T("Device not ready yet: %s") % e)
                    dbg.log("open failed: %s", e)
                    told = str(e)
                time.sleep(1.0)
                continue
            first, told = False, None
            _publish(state, "active")
            try:
                _session(live.cfg, tr, dbg, live.panel, live)
            except OSError as e:                 # usb.core.USBError: unplugged or transfer failed
                print(T("\nConnection to the Hercules lost (%s).") % e)
                dbg.log("session ended: %r", e)
            _publish(state, "idle")
            time.sleep(1.0)
    except _Reload:
        signal.signal(signal.SIGUSR1, signal.SIG_IGN)      # once is enough
        print(T("\nLoading the new settings ..."))
        return True
    except KeyboardInterrupt:
        print(T("\nstopping."))
    finally:
        try:
            os.unlink(state)
        except OSError:
            pass
        if icon and icon.poll() is None:
            icon.terminate()
            try:
                icon.wait(2)
            except Exception:
                icon.kill()
    return False


def _session(cfg, tr, dbg, panel=None, live=None):
    """One plug-in: poll telemetry -> drive PipeWire until the device goes away (OSError) or the
    user quits (KeyboardInterrupt). The poll loop never blocks on pactl (offloaded to the
    AudioWorker). The display is redrawn on start and page change (a few ms)."""
    settings = cfg.get("settings", {})
    verbose = bool(settings.get("verbose", True))
    _status_an = sys.stdout.isatty() and not os.environ.get("HERCULES_PLAIN")
    if _status_an:
        verbose = False          # die Statusanzeige ersetzt die Textmeldungen
    s200 = cfg.get("stream200", {}) or {}
    cps = s200.get("counts_per_step", settings.get("counts_per_step", 6))
    dial_step = float(s200.get("dial_step", DIAL_STEP_DEFAULT))   # f32 units/step (calibrate HW)
    poll_hz = float(s200.get("poll_hz", 50))
    period = 1.0 / max(1.0, poll_hz)

    pid = tr.pid
    import xlr_source as _xlr_source
    _xlr_source.wait_ready()
    _mic = _xlr_source.ensure_xlr_pure()
    _sinks = _xlr_source.ensure_sinks()
    if _mic and hw_sink("system") in _sinks:
        try:
            import firstrun
            dbg.log("WELCOME %s", firstrun.welcome())
        except Exception as e:                  # only a hint
            dbg.log("WELCOME failed: %r", e)
    worker = audio.AudioWorker(verbose, dbg)
    worker.start()                              # meter_factory stays None: the device meters itself
    dmn = _Daemon(cfg, worker, verbose)
    dmn.use_profile = live.switch if live else None

    n_btn, n_dial = len(_mapped(BUTTON_BITS)), len(_mapped(DIAL_FIELDS))
    print("Stream 200 XLR (06f8:%04x) daemon up: %d page(s); hardware map: %d/%d buttons, "
          "%d/%d dials." % (pid, len(dmn.pages), n_btn, len(BUTTON_BITS),
                            n_dial, len(DIAL_FIELDS)))
    if n_dial:
        print("  dials: capture-derived float fields (offsets confirmed; which knob is which + "
              "dial_step are PROVISIONAL — verify on hardware).")
    if n_btn == 0:
        print("  buttons: UNMAPPED — their telemetry bits must be filled in "
              "BUTTON_BITS (src/stream200.py) from a real device before they work.")
    print("  Ctrl-C to stop.")
    dbg.log("STREAM200 daemon start pid=%04x pages=%d mapped_btn=%d mapped_dial=%d poll_hz=%.0f",
            pid, len(dmn.pages), n_btn, n_dial, poll_hz)

    _status = _StatusAnzeige(dmn) if _status_an else None
    if _status:
        _status.start()
    _halter = _LautstaerkeHalter()
    _halter.start()
    _zuordner = _Zuordner(dict(ROUTES_DEFAULT, **(s200.get("routes") or {})), _sinks, dbg)
    _zuordner.start()
    tracks = None                               # device tracks currently on the 4 knobs
    shown = None                                # page currently on the display
    muted = OPEN_LANES = (0,) * N_LANES         # drawn as muted, per knob as in Mutes.lane
    import mutes as _mutes
    dmn.mutes = _mutes.Mutes(dbg.log)
    _stumm = _StummWaechter(dmn, dbg)
    _stumm.start()
    _meter = levels = None
    import livelink

    def _measure():
        m = _LaneMeter(dmn, dbg, every=True)
        m.start()
        return m
    link = livelink.Server(_measure, dbg.log)
    link.start()
    red = 0
    if panel:
        import panel as _panel
        _meter, levels = _LaneMeter(dmn, dbg), _panel.Levels(dbg.log)
        _meter.start()
    raw, debug_raw = None, 2000                 # log at most this many changes per session
    state = new_state(cps, dial_step)
    state["sign"] = -1 if s200.get("invert_dials", False) else 1
    seq = 1
    next_t = time.monotonic()
    last_mon = next_t
    n_poll = n_telem = n_ev = 0
    try:
        while True:
            change = live.take() if live else None
            if change:                           # the editor changed something
                old, (panel, page) = panel, change
                s200 = live.cfg.get("stream200", {}) or {}
                dmn.configure(live.cfg, page)
                _zuordner.setzen(dict(ROUTES_DEFAULT, **(s200.get("routes") or {})))
                period = 1.0 / max(1.0, float(s200.get("poll_hz", 50)))
                if old is None or old.back != panel.back or not old.ok:
                    seq = panel.begin(tr, seq)
                tracks = shown = _stumm.stand = None        # assign and draw the page again
                if _meter is None:
                    import panel as _panel
                    _meter, levels = _LaneMeter(dmn, dbg), _panel.Levels(dbg.log)
                    _meter.start()
            want = lane_tracks(dmn._lanes())
            if want != tracks:                   # start and every page change
                seq = tr.assign_tracks(want, seq)
                tracks = want
                dbg.log("TRACKS %s", list(want))
            if shown != dmn.page:
                if panel:
                    seq = panel.show(tr, dmn.page, seq)
                    levels.reset()
                    bars = [None] * N_LANES      # nothing left over from the previous page
                    _meter.neu.set()
                shown, muted = dmn.page, OPEN_LANES
                _stumm.neu.set()
            if n_telem and _stumm.mikro is not None:         # needs the device's own mute state
                dmn.mutes.follow_mic(_stumm.mikro)
            st = _stumm.stand
            if st and st[0] == shown:
                now_muted = tuple(3 if m else dmn.mutes.lane(t) if t < TRACK_HOST else 0
                                  for m, t in zip(st[1], tracks))
                if panel and now_muted != muted:
                    seq = panel.mark(tr, shown, muted, now_muted, seq)
                muted = now_muted
                used = sum(1 << i for i, b in enumerate(dmn._page_buttons()) if b and b != "none")
                red = sum(1 << i for i, (m, b) in enumerate(zip(st[2], dmn._page_buttons()))
                          if m or device_red(b, dmn.mutes.mask))
                dmn.mutes.light(0xF, used & ~red, red)
            while not link.q.empty():            # clicks in the editor window
                try:
                    dmn.remote(link.q.get_nowait())
                except Exception as e:
                    dbg.log("LINK click ignored: %r", e)
            if link.wanted and n_telem and dmn.levels and st and st[0] == shown == dmn.page:
                link.state = {
                    "page": dmn.page, "pages": len(dmn.pages), "mix": dmn.mix, "head": dmn.head,
                    "all": dmn.mutes.mask == _mutes.ALL, "red": red, "muted": list(muted),
                    "vol": [[dmn.levels[0][t], dmn.levels[1][t]] if t < TRACK_HOST else
                            None if v is None else [v] for t, v in zip(tracks, _stumm.marks)]}
            if n_telem:
                dmn.mutes.light(_mutes.LED_SPEAKER,
                                _mutes.LED_SPEAKER if dmn.mutes.mask == _mutes.ALL else 0, 0)
            seq = dmn.mutes.pump(tr, seq, next_seq)
            if levels and n_poll % 4 == 3:
                bars = _meter.values(muted)
            if levels and panel.ok:
                marks = _stumm.marks if st and st[0] == shown else [None] * N_LANES
                seq = levels.send(tr, bars, seq, marks)
            frame = tr.poll(seq)
            seq = next_seq(seq)
            n_poll += 1
            if valid_telemetry(frame):
                n_telem += 1
                dmn.mutes.mask = _mutes.device_mask(frame)
                dmn.mix = 0 if frame[MIX_OFF] & 1 else 1
                dmn.head = max(0, min(100, round(_dial_value(frame, *DIAL_FIELDS["headset"]) / 100)))
                if debug_raw and unmapped_bytes(frame) != raw:
                    raw = unmapped_bytes(frame)
                    debug_raw -= 1
                    dbg("RAW 8-15=%s 92-103=%s", raw[:8].hex(), raw[8:].hex())
                lv = mix_levels(frame)
                if lv != dmn.levels:
                    dbg("LEVELS creator=%s audience=%s", lv[0], lv[1])
                    dmn.levels = lv
                for ev in decode_events(frame, state):
                    n_ev += 1
                    dbg("EVENT %s", ev)
                    dmn.handle(ev)
                    if _status:
                        _status.event(ev)
            while True:                          # drain worker readbacks (no display: discard)
                try:
                    _res = worker.results.get_nowait()
                    _halter.merken(_res)
                except Exception:
                    break
            now = time.monotonic()
            if verbose and now - last_mon > 10.0:
                print("[mon] polls=%d telemetry=%d events=%d page=%d worker_q=%d"
                      % (n_poll, n_telem, n_ev, dmn.page, worker.q.qsize()))
                dbg.log("STATS polls=%d telemetry=%d events=%d", n_poll, n_telem, n_ev)
                last_mon = now
            next_t += period                     # absolute pacing -> no cumulative drift
            dt = next_t - time.monotonic()
            if dt > 0:
                time.sleep(dt)
            elif dt < -0.5:
                next_t = time.monotonic()
    finally:
        dbg.log("STREAM200 daemon stop polls=%d telemetry=%d events=%d", n_poll, n_telem, n_ev)
        link.stop()
        _halter.stop()
        _zuordner.stop()
        _stumm.stop()
        if _meter:
            _meter.stop()
            _meter.join(2)                       # no parec may outlive the session
        if _status:
            _status.stop()
        link.join(3)                             # it stops its own parec
        dmn.release()                            # a button held down right now
        worker.q.put(None)                       # stop the worker thread
        tr.close()


# --------------------------------------------------------------------------- cli modes
def cmd_info(_args):
    tr = Transport()
    pid = tr.open()
    print("Hercules Stream 200 XLR  %04x:%04x" % (VID, pid))
    cfg = tr.dev.get_active_configuration()
    for intf in cfg:
        print("  IF%d alt%d class=0x%02x" % (intf.bInterfaceNumber, intf.bAlternateSetting,
                                             intf.bInterfaceClass))
        for ep in intf:
            print("    ep 0x%02x %-3s maxpkt=%d" % (
                ep.bEndpointAddress, "IN" if ep.bEndpointAddress & 0x80 else "OUT",
                ep.wMaxPacketSize))
    print("  telemetry polls:")
    seq = 1
    for _ in range(5):
        f = tr.poll(seq)
        seq = next_seq(seq)
        print("    %s" % decode_regions(f))
        time.sleep(0.05)
    tr.close()


def cmd_run(args):
    from ui import load_config
    cfg = load_config(args.config)
    run_daemon(cfg, cfgpath=args.config, debug=args.debug)


def selftest(_args=None):
    """OFFLINE (no device): frame builder, control-map parsing, the telemetry decoder, and the
    daemon's event routing — incl. that the 4 main lanes follow [[pages]]."""
    ok = True

    f1 = build_op1(0xC7)
    if f1.hex() != "0c0000000101c70000000000":
        print("  build_op1 FAIL: %s" % f1.hex()); ok = False
    else:
        print("  build_op1 byte-shape: OK (%s)" % f1.hex())

    if [next_seq(x) for x in (0xFE, 0xFF, 0x00)] != [0xFF, 0x01, 0x01]:
        print("  next_seq wrap FAIL"); ok = False
    else:
        print("  next_seq 0xFE->0xFF, 0xFF->0x01, 0x00->0x01 (skip only 0x00): OK")

    # ControlMap: only the right-side additions (global button actions + headset lane); the
    # 4 main lanes/buttons come from [[pages]]. Unknown names are ignored.
    cfg = {"settings": {"volume_step": 1},
           "pages": [{"name": "P1", "lanes": ["default", "mic", "discord", "game"],
                      "buttons": ["mute:mic", "none", "none", "page:next"]},
                     {"name": "P2", "lanes": ["a", "b", "c", "d"],
                      "buttons": ["none", "none", "none", "page:prev"]}],
           "stream200": {"buttons": [{"name": "creator", "action": "cmd:true"},
                                     {"name": "mute", "action": "mute:default"},
                                     {"name": "bogus", "action": "x"}],          # ignored
                         "dials": [{"name": "headset", "lane": "default"},
                                   {"name": "line9", "lane": "x"}]}}             # ignored
    cm = ControlMap.from_config(cfg)
    if (cm.actions.get("creator") == "cmd:true" and cm.actions.get("mute") == "mute:default"
            and cm.actions.get("page") == "page:next" and cm.headset_lane == "default"
            and "bogus" not in cm.actions):
        print("  control map: global actions + headset lane parsed, unknown ignored: OK")
    else:
        print("  control map FAIL: %s headset=%r" % (cm.actions, cm.headset_lane)); ok = False

    # Shipped (pcap-derived) map: 3 endless f32 dials + the u8 headset pot; mutes (byte14) and
    # the 4 action buttons (byte13 bits0-3) wired from the capture's labeled press order.
    sd = {n: v for n, v in DIAL_FIELDS.items() if v is not None}
    sb = {n: v for n, v in BUTTON_BITS.items() if v is not None}
    pushes = ("push1", "push2", "push3", "push4")
    acts = ("act1", "act2", "act3", "act4")
    f32off = sorted(v[0] for v in sd.values() if v[1] == "f32")
    if (f32off == [80] and sd.get("headset") == (80, "f32")
            and "headset" in ABSOLUTE_DIALS
            and all(sb.get(p) == (14, i) for i, p in enumerate(pushes))
            and all(sb.get(a) == (13, i) for i, a in enumerate(acts))):
        print("  shipped map: f32 dials @16/28/80 + u8 headset@92(abs), push mutes byte14 (L->R), "
              "action buttons byte13 bits0-3 (L->R): OK")
    else:
        print("  shipped map FAIL: dials=%s buttons=%s" % (sd, sb)); ok = False

    # Decoder + daemon: install a clean test hardware map (one f32 endless dial + the u8 headset
    # pot), synthesize frames/events.
    saved_b, saved_d = dict(BUTTON_BITS), dict(DIAL_FIELDS)
    BUTTON_BITS.clear(); BUTTON_BITS.update({"creator": (13, 1), "push1": (12, 0)})
    DIAL_FIELDS.clear(); DIAL_FIELDS.update({"dial1": (16, "f32"), "headset": (20, "u8")})
    try:
        def frame(btn=0, d1=0.0, hs=0):
            f = bytearray(TELEM_LEN)
            f[0:8] = bytes([0x68, 0, 0, 0, 0x01, 0x81, 0x01, 0x00])
            f[12], f[13] = btn & 0xFF, (btn >> 8) & 0xFF
            f[16:20] = struct.pack("<f", d1)
            f[20] = hs & 0xFF                         # headset: absolute u8 0..100
            return bytes(f)

        st = new_state(cps=4, dial_step=100.0)
        creator = 1 << ((13 - BTN_LO) * 8 + 1)       # byte13 bit1
        decode_events(frame(), st)                   # baseline (no events)
        e1 = decode_events(frame(btn=creator), st)   # creator press
        e2 = decode_events(frame(btn=0), st)         # creator release
        e3 = decode_events(frame(d1=250.0), st)      # endless dial +250.0 @ step 100 -> +2 steps
        e4 = decode_events(frame(d1=250.0, hs=50), st)  # headset pot 0 -> 50 (absolute)
        press = ("button", "creator", "press") in e1
        rel = ("button", "creator", "release") in e2
        dials = [e for e in e3 if e[0] == "dial" and e[1] == "dial1"]
        habs = [e for e in e4 if e[0] == "dial_abs" and e[1] == "headset"]
        if (press and rel and dials == [("dial", "dial1", 2)]
                and habs == [("dial_abs", "headset", 50)]):
            print("  decoder: button edges + f32 relative steps + headset absolute %: OK")
        else:
            print("  decoder FAIL: press=%s rel=%s dials=%s habs=%s"
                  % (press, rel, dials, habs)); ok = False

        class _Q:
            def __init__(s): s.items = []
            def put(s, x): s.items.append(x)

        class _W:
            def __init__(s): s.q = _Q()

        w = _W()
        dmn = _Daemon(cfg, w, verbose=False)
        dmn.handle(("dial", "dial1", 3))             # page0 lane0 "default" volume +3 (relative)
        dmn.handle(("button", "push1", "press"))     # dial push -> mute page0 lane0 "default"
        dmn.handle(("button", "creator", "press"))   # right-side -> cmd:true
        dmn.handle(("button", "mute", "press"))      # right-side -> mute:default
        dmn.handle(("dial_abs", "headset", 50))      # bounded pot -> setvol "default" 50 (absolute)
        routed = w.q.items == [("vol", "default", 3), ("mute", "default"),
                               ("button", "cmd:true"), ("mute", "default"),
                               ("setvol", "default", 50)]
        # a device-mixed lane must never reach PipeWire: turn, push and mute action are all no-ops
        hw = _W()
        hd = _Daemon({"pages": [{"lanes": ["hw:mic", "default", "", ""],
                                 "buttons": ["mute:hw:mic", "mute:hw:chat", "none", "none"]}]}, hw, False)
        for e in (("dial", "dial1", -50), ("button", "push1", "press")):
            hd.handle(e)
        silent = not hw.q.items
        for e in (("button", "act1", "press"), ("button", "act2", "press")):
            hd.handle(e)
        mutes, hw.q.items = hw.q.items, []
        hd.handle(("dial", "dial2", 1))
        lf = bytearray(TELEM_LEN)
        struct.pack_into("<2f", lf, CREATOR_OFF, 0.0, 4300.0)
        struct.pack_into("<2f", lf, AUDIENCE_OFF, 10000.0, 9800.0)
        c, a = mix_levels(bytes(lf))
        calls, saved_pactl = [], audio._pactl
        audio._pactl = lambda *x: (calls.append(x), "")[1]
        try:
            zo = _Zuordner(ROUTES_DEFAULT, {"Hercules_Chat", "Hercules_Game"},
                           type("D", (), {"log": lambda *x, **k: None})())
            mk = lambda i, app, binary, media="": {"index": i, "app": app, "binary": binary, "media": media}
            streams = [mk(1, "WEBRTC VoiceEngine", "Discord"), mk(2, "Firefox", "firefox-bin"),
                       mk(3, "Game", "wine64-preloader"), mk(4, "", "", "Hercules_Game output")]
            zo.anwenden(streams)
            zo.anwenden(streams)                 # a stream is moved once only
        finally:
            audio._pactl = saved_pactl
        routed_ok = calls == [("move-sink-input", "1", "Hercules_Chat"),
                              ("move-sink-input", "3", "Hercules_Game")]
        tracks_ok = (lane_tracks(["hw:mic", "hw:system", "hw:chat", "hw:game"]) == bytes([0, 3, 5, 4])
                     and lane_tracks(["spotify", ""]) == bytes([8, 9, 9, 9]))
        mutes_ok = mutes == [("mute", "mic:Hercules_XLR_Pure"),
                             ("sinkmute", "Hercules_Chat")]
        import mutes as _mutes
        ha = _Daemon({"pages": [{"buttons": ["hold:hw:mic", "hold:creator", "mix:game=70/50,chat=40,x=1",
                                             "vol:hw:game:-10"]}]}, _W(), False)
        ha.mutes, ha.levels = _mutes.Mutes(), ([50] * 8, [5] * 8)
        for n in (1, 2, 3, 4):
            ha.handle(("button", "act%d" % n, "press"))
        ha.release("act2")
        ha.release()
        sent = [struct.unpack_from("<I", f, 24 if f[12] == 2 else 32)[0] for f in ha.mutes.queue]
        hold_ok = (ha.worker.q.items == [("mute", "mic:Hercules_XLR_Pure")] * 2 and not ha.held
                   and sent == [1 << i for i in range(8)] + [32, 8192, 16, 4096] + [1 << i for i in range(8)]
                   and device_red("solo:hw:game", 0xEFEF) and not device_red("solo:hw:game", 0xEFEE)
                   and device_red("mute:creator", 0xFF) and not device_red("mute:hw:mic", 0xFFFF))
        print("  actions: hold, solo, mix and levels in the device: %s" % ("OK" if hold_ok else "FAIL"))
        ok = ok and hold_ok
        if routed_ok and tracks_ok and mutes_ok:
            print("  hw tracks: page -> track numbers, mute targets, stream routing (once): OK")
        else:
            print("  hw tracks FAIL: %s %s %s" % (calls, tracks_ok, mutes)); ok = False
        if silent and hw.q.items == [("vol", "default", 1)] and c[:2] == (0, 43) and a[:2] == (100, 98):
            print("  hw lane: knob/push never touch PipeWire, creator/audience levels: OK")
        else:
            print("  hw lane FAIL: %s %s %s" % (hw.q.items, c, a)); ok = False
        dmn.handle(("button", "act4", "press"))      # page0 button[3] = page:next -> page 1
        p1 = dmn.page
        dmn.handle(("button", "page", "press"))      # global page btn = page:next -> wraps to 0
        paging = (p1 == 1 and dmn.page == 0)
        if routed and paging:
            print("  daemon: 4 lanes + headset absolute + paging works: OK")
        else:
            print("  daemon FAIL: routed=%s items=%s paging=%s" % (routed, w.q.items, paging))
            ok = False
    finally:
        BUTTON_BITS.clear(); BUTTON_BITS.update(saved_b)
        DIAL_FIELDS.clear(); DIAL_FIELDS.update(saved_d)

    if _signed_delta(2, 0xFFFFFFFE, 4) == 4 and _signed_delta(0xFFFFFFFE, 2, 4) == -4:
        print("  wrap-safe counter delta: OK")
    else:
        print("  wrap-safe delta FAIL"); ok = False

    import xlr_source
    ok = xlr_source.selftest() and ok

    print("stream200 selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    p = argparse.ArgumentParser(description="Hercules Stream 200 XLR Linux driver")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info").set_defaults(func=cmd_info)
    pr = sub.add_parser("run")
    pr.add_argument("-c", "--config", default=config_path())
    pr.add_argument("--debug", action="store_true", help="device-level trace -> logs/")
    pr.set_defaults(func=cmd_run)
    sub.add_parser("selftest").set_defaults(func=selftest)
    args = p.parse_args()
    sys.exit(args.func(args) or 0)


if __name__ == "__main__":
    main()
