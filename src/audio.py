"""PipeWire side of the daemon: find streams, read and set volume/mute, run button actions.

Everything goes through `pactl`. Volumes change only because the user turned a knob, never above
100%. AudioWorker owns the blocking calls so the device poll loop never waits for one.

    python3 src/audio.py list        current playback streams (to find config match strings)
    python3 src/audio.py selftest    offline checks
"""
import os
import queue as _queue
import subprocess
import sys
import threading
import time

import actions

try:                                 # stdlib on 3.11+; tomli on older source installs
    import tomllib as toml
except ImportError:                  # pragma: no cover
    try:
        import tomli as toml
    except ImportError:
        toml = None


# --------------------------------------------------------------------------- pactl

# pactl translates its output ("Sink Input #", "Mute: yes", ...): force the untranslated text.
PACTL_ENV = dict(os.environ, LC_ALL="C.UTF-8", LANGUAGE="")


def _pactl(*args_):
    return subprocess.run(["pactl", *args_], capture_output=True, text=True, env=PACTL_ENV).stdout


def client_names():
    """Parse `pactl list clients` into {client index: (application.name, process.binary)}."""
    out, cur, names = _pactl("list", "clients"), None, {}
    for raw in out.splitlines():
        line = raw.strip()
        if line.startswith("Client #"):
            cur = int(line.split("#")[1])
            names[cur] = ["", ""]
        elif cur is None:
            continue
        elif line.startswith("application.name ="):
            names[cur][0] = line.split("=", 1)[1].strip().strip('"')
        elif line.startswith("application.process.binary ="):
            names[cur][1] = line.split("=", 1)[1].strip().strip('"')
    return names


def sink_inputs():
    """Parse `pactl list sink-inputs` into [{index, mute, vol, app, binary, media, client}].

    Some apps (e.g. Spotify via its own PipeWire loop) attach NO application.* properties to
    the stream itself — only `media.name = "audio-src"` — and the human-readable name lives on
    the owning CLIENT object (pavucontrol shows "spotify: audio-src" by joining the two). For
    such anonymous streams the client's name/binary is filled in, so matching works."""
    out, cur, items = _pactl("list", "sink-inputs"), None, []
    for raw in out.splitlines():
        line = raw.strip()
        if line.startswith("Sink Input #"):
            cur = {"index": int(line.split("#")[1]), "mute": False, "vol": None,
                   "app": "", "binary": "", "media": "", "client": None, "corked": False}
            items.append(cur)
        elif cur is None:
            continue
        elif line.startswith("Client:"):
            tail = line.split(":", 1)[1].strip()
            cur["client"] = int(tail) if tail.isdigit() else None
        elif line.startswith("Mute:"):
            cur["mute"] = line.endswith("yes")
        elif line.startswith("Corked:"):
            cur["corked"] = line.endswith("yes")     # paused stream — silent by definition
        elif line.startswith("Volume:"):
            for tok in line.replace("/", " ").split():
                if tok.endswith("%") and tok[:-1].isdigit():
                    cur["vol"] = int(tok[:-1])
                    break
        elif line.startswith("application.name ="):
            cur["app"] = line.split("=", 1)[1].strip().strip('"')
        elif line.startswith("application.process.binary ="):
            cur["binary"] = line.split("=", 1)[1].strip().strip('"')
        elif line.startswith("media.name ="):
            cur["media"] = line.split("=", 1)[1].strip().strip('"')
    if any(not si["app"] and not si["binary"] and si["client"] is not None for si in items):
        names = client_names()
        for si in items:
            if not si["app"] and not si["binary"] and si["client"] in names:
                si["app"], si["binary"] = names[si["client"]]
    return items


# Generic lane ALIASES: expand to curated alternatives, matched on app/binary ONLY (media
# names carry song/page titles — short tokens like "opera"/"edge" must not match those).
MATCH_ALIASES = {
    "browser": "firefox|waterfox|librewolf|floorp|zen|chrom|brave|opera|vivaldi|edge|falkon|epiphany",
    "game": "wine|proton|.exe|steam_app|gamescope",   # wine/proton incl. Battle.net; Windows exes
}


def match_inputs(needle, items=None):
    """Substring match. `needle` may give ALTERNATIVES separated by '|' (e.g.
    "firefox|waterfox") and/or generic ALIASES ("browser", "game" — see MATCH_ALIASES).
    Plain needles match app/binary/media; alias expansions match app/binary only.
    `items` = a pre-fetched sink_inputs() list (caller batches one read for all lanes); when
    None, fetch our own (a single-lane caller)."""
    full, appbin = [], []
    for part in needle.split("|"):
        p = part.strip().lower()
        if not p:
            continue
        if p in MATCH_ALIASES:
            appbin += MATCH_ALIASES[p].lower().split("|")
        else:
            full.append(p)
    out = []
    for si in (items if items is not None else sink_inputs()):
        a, b, m = si["app"].lower(), si["binary"].lower(), si["media"].lower()
        if (any(n in a or n in b or n in m for n in full)
                or any(n in a or n in b for n in appbin)):
            out.append(si)
    return out


def mic_match(lane):
    """Mic-lane syntax: "mic" (or "default mic") = the default input source; "mic:<needle>"
    = a capture source matched by name/description. Returns None if `lane` is not a mic lane,
    "" for the default source, else the needle."""
    s = lane.lower().strip()
    if s in ("mic", "default mic", "mic:default", "mic:"):
        return ""
    if s.startswith("mic:"):
        return lane.split(":", 1)[1].strip()
    return None


def sources():
    """Parse `pactl list sources` into [{index, name, desc, mute, vol, monitor}]. Monitor
    sources (sink loopbacks) are flagged so mic matching can skip them."""
    out, cur, items = _pactl("list", "sources"), None, []
    for raw in out.splitlines():
        line = raw.strip()
        if line.startswith("Source #"):
            cur = {"index": int(line.split("#")[1]), "name": "", "desc": "",
                   "mute": False, "vol": None, "monitor": False}
            items.append(cur)
        elif cur is None:
            continue
        elif line.startswith("Name:"):
            cur["name"] = line.split(":", 1)[1].strip()
            if cur["name"].endswith(".monitor"):
                cur["monitor"] = True
        elif line.startswith("Description:"):
            cur["desc"] = line.split(":", 1)[1].strip()
        elif line.startswith("Monitor of Sink:"):
            if line.split(":", 1)[1].strip() not in ("n/a", ""):
                cur["monitor"] = True
        elif line.startswith("Mute:"):
            cur["mute"] = line.endswith("yes")
        elif line.startswith("Volume:"):
            for tok in line.replace("/", " ").split():
                if tok.endswith("%") and tok[:-1].isdigit():
                    cur["vol"] = int(tok[:-1])
                    break
    return items


def match_sources(needle, items=None):
    """Substring match against source name/description; '|' separates alternatives.
    `items` = a pre-fetched sources() list (caller batches one read); None -> fetch our own."""
    ns = [n.strip().lower() for n in needle.split("|") if n.strip()]
    return [s for s in (items if items is not None else sources()) if not s["monitor"]
            and any(n in s["name"].lower() or n in s["desc"].lower() for n in ns)]


def mute_toggle(match, verbose):
    mic = mic_match(match)
    if mic is not None:
        if mic == "":
            _pactl("set-source-mute", "@DEFAULT_SOURCE@", "toggle")
            if verbose:
                print("  default source mute toggle")
        else:
            for s in match_sources(mic):
                _pactl("set-source-mute", str(s["index"]), "toggle")
                if verbose:
                    print(f"  {s['desc'] or s['name']} #{s['index']} mute toggle")
        return
    if match in ("default", "master"):
        _pactl("set-sink-mute", "@DEFAULT_SINK@", "toggle")
        if verbose:
            print("  default sink mute toggle")
        return
    for si in match_inputs(match):
        _pactl("set-sink-input-mute", str(si["index"]), "toggle")
        if verbose:
            print(f"  {si['app'] or si['binary'] or si['media']} #{si['index']} mute toggle")


def do_button(action, verbose, npages, cur):
    """Run an action-button action. Returns a new page index, or None."""
    if not action or action == "none":
        return None
    scheme, _, arg = action.partition(":")
    if scheme == "mute":
        mute_toggle(arg, verbose)
    elif scheme in actions.SCHEMES:
        if verbose:
            print(f"  {scheme}: {arg}")
        actions.run(scheme, arg)
    elif scheme == "page":
        if arg == "next":
            return (cur + 1) % npages
        if arg == "prev":
            return (cur - 1) % npages
        if arg.isdigit():
            return int(arg) % npages
    else:
        print(f"  unknown button action: {action!r}")
    return None


# --------------------------------------------------------------------------- lane state

def _first_pct(text):
    for tok in text.replace("/", " ").split():
        if tok.endswith("%") and tok[:-1].isdigit():
            return int(tok[:-1])
    return None


def audio_snapshot():
    """One batched read of everything a periodic sync needs, so the sync shells a FIXED handful
    of pactl instead of several PER LANE. Each pactl is a short-lived PipeWire client, and a high
    client-spawn rate drives session-manager (wireplumber) weak-ref churn — keeping the count
    flat keeps the daemon from being a churn source. The set->read-back user paths deliberately
    do NOT use this — they must read the fresh post-write value."""
    return {
        "sink_inputs": sink_inputs(),
        "sources": sources(),
        "sink_pct": _first_pct(_pactl("get-sink-volume", "@DEFAULT_SINK@")),
        "sink_mute": _pactl("get-sink-mute", "@DEFAULT_SINK@").strip().endswith("yes"),
        "src_pct": _first_pct(_pactl("get-source-volume", "@DEFAULT_SOURCE@")),
        "src_mute": _pactl("get-source-mute", "@DEFAULT_SOURCE@").strip().endswith("yes"),
    }


def lane_state(match, snap=None):
    """Read a lane's CURRENT volume/mute from PipeWire (read-only). Raw pct (can be >100).
    VU binding hints: "si" = tuple of ALL matched sink-input indices (apps like browsers run
    one stream per tab/media — volume fans out to all, so the VU meters all of them too);
    "dev" = parec device (default sink's monitor / a capture source for mic lanes).
    `snap` = an audio_snapshot() to read from (the periodic sync passes one batched read for all
    lanes); None -> read live (one-time init, or a single user read-back)."""
    none = {"pct": 0, "muted": False, "si": None, "dev": None}
    mic = mic_match(match) if match else None
    if mic is not None:
        if mic == "":
            if snap is not None:
                pct, muted = snap["src_pct"], snap["src_mute"]
            else:
                pct = _first_pct(_pactl("get-source-volume", "@DEFAULT_SOURCE@"))
                muted = _pactl("get-source-mute", "@DEFAULT_SOURCE@").strip().endswith("yes")
            return {"pct": pct if pct is not None else 50, "muted": muted,
                    "si": None, "dev": "@DEFAULT_SOURCE@"}
        hits = match_sources(mic, snap["sources"] if snap is not None else None)
        if hits:
            return {"pct": hits[0]["vol"] if hits[0]["vol"] is not None else 50,
                    "muted": hits[0]["mute"], "si": None, "dev": hits[0]["name"]}
        return none
    if match in ("default", "master"):
        if snap is not None:
            pct, muted = snap["sink_pct"], snap["sink_mute"]
        else:
            pct = _first_pct(_pactl("get-sink-volume", "@DEFAULT_SINK@"))
            muted = _pactl("get-sink-mute", "@DEFAULT_SINK@").strip().endswith("yes")
        return {"pct": pct if pct is not None else 50, "muted": muted,
                "si": None, "dev": "@DEFAULT_MONITOR@"}
    hits = match_inputs(match, snap["sink_inputs"] if snap is not None else None) if match else []
    if hits:
        # meter only streams that are actually PLAYING (corked = paused = silent), and at
        # most 4 — a browser holds one stream per tab, no point tapping paused ones
        live = [si["index"] for si in hits if not si.get("corked")]
        return {"pct": hits[0]["vol"] if hits[0]["vol"] is not None else 50,
                "muted": hits[0]["mute"],
                "si": tuple(sorted(live)[:4]), "dev": None}
    return none


class AudioWorker(threading.Thread):
    """Owns every pactl subprocess call so the 20 ms display cadence never blocks on one.
    Commands (self.q):  ("vol", match, delta) — coalesced per lane, applied as
    read -> clamp(cur+delta, 0..100) -> set (OS authoritative, never above 100%);
    ("mute", match); ("button", action); ("sync", page_idx, [matches]);
    ("meter", lane_idx, key) — (re)spawn a VU Meter (parec fork happens HERE, off-cadence).
    Results (self.results): ("lane", match, pct, muted) | ("sync", page_idx, [states])
    | ("meter", lane_idx, key, Meter-or-None)."""

    def __init__(self, verbose, dbg):
        super().__init__(daemon=True)
        self.q = _queue.Queue()
        self.results = _queue.Queue()
        self.verbose = verbose
        self.dbg = dbg
        self.meter_factory = None            # set by UI.run() (needs bars_live/usb imports)

    def run(self):
        while True:
            item = self.q.get()
            if item is None:                 # sentinel: session teardown -> stop the thread
                return
            t0 = time.monotonic()
            try:
                self._handle(item)
                self.dbg("WORKER %-6s %s done in %.0fms", item[0], item[1:2],
                         (time.monotonic() - t0) * 1000)
            except Exception as e:
                print("  audio worker error (%s): %s" % (item[0], e))
                self.dbg("WORKER %s ERROR %s", item[0], e)

    def _set_clamped(self, match, delta):
        """read current -> clamp(cur+delta, 0..100) -> set. Caps the OS at 100% even though
        PipeWire allows 150%; an out-of-range OS value snaps back into 0..100 on first turn."""
        mic = mic_match(match)
        if mic is not None:
            if mic == "":
                cur = _first_pct(_pactl("get-source-volume", "@DEFAULT_SOURCE@"))
                if cur is None:
                    return
                tgt = max(0, min(100, cur + delta))
                if tgt != cur:
                    _pactl("set-source-volume", "@DEFAULT_SOURCE@", "%d%%" % tgt)
                # re-read: if something rewrote it (e.g. an app's auto-gain-control fighting
                # the knob — the "can't hit 50%" symptom), display the TRUTH and log it
                act = _first_pct(_pactl("get-source-volume", "@DEFAULT_SOURCE@"))
                if act is not None and act != tgt:
                    self.dbg.log("OVERRIDE mic: set %d%% but OS now reads %d%% "
                                 "(external writer, e.g. app AGC?)", tgt, act)
                    tgt = act
                muted = _pactl("get-source-mute", "@DEFAULT_SOURCE@").strip().endswith("yes")
                if self.verbose:
                    print("  default source %d%% -> %d%%" % (cur, tgt))
                self.results.put(("lane", match, tgt, muted))
                return
            shown = None
            for s in match_sources(mic):
                cur = s["vol"] if s["vol"] is not None else 0
                tgt = max(0, min(100, cur + delta))
                if tgt != cur:
                    _pactl("set-source-volume", str(s["index"]), "%d%%" % tgt)
                if self.verbose:
                    print("  %s #%d %d%% -> %d%%" % (s["desc"] or s["name"], s["index"], cur, tgt))
                if shown is None:
                    shown = (tgt, s["mute"])
            if shown:
                self.results.put(("lane", match, shown[0], shown[1]))
            elif self.verbose:
                print("  (no capture source matches %r)" % mic)
            return
        if match in ("default", "master"):
            cur = _first_pct(_pactl("get-sink-volume", "@DEFAULT_SINK@"))
            if cur is None:
                return
            tgt = max(0, min(100, cur + delta))
            if tgt != cur:
                _pactl("set-sink-volume", "@DEFAULT_SINK@", "%d%%" % tgt)
            muted = _pactl("get-sink-mute", "@DEFAULT_SINK@").strip().endswith("yes")
            if self.verbose:
                print("  default sink %d%% -> %d%%" % (cur, tgt))
            self.results.put(("lane", match, tgt, muted))
            return
        shown = None
        for si in match_inputs(match):
            cur = si["vol"] if si["vol"] is not None else 0
            tgt = max(0, min(100, cur + delta))
            if tgt != cur:
                _pactl("set-sink-input-volume", str(si["index"]), "%d%%" % tgt)
            if self.verbose:
                print("  %s #%d %d%% -> %d%%" %
                      (si["app"] or si["binary"] or si["media"], si["index"], cur, tgt))
            if shown is None:
                shown = (tgt, si["mute"])
        if shown:
            self.results.put(("lane", match, shown[0], shown[1]))
        elif self.verbose:
            print("  (no sink-input matches %r)" % match)

    def _handle(self, item):
        kind = item[0]
        if kind == "vol":
            _, match, delta = item
            while True:                      # coalesce queued detents for the same lane
                try:
                    nxt = self.q.get_nowait()
                except _queue.Empty:
                    break
                if nxt[0] == "vol" and nxt[1] == match:
                    delta += nxt[2]
                else:
                    self.q.put(nxt)
                    break
            if delta:
                self._set_clamped(match, delta)
        elif kind == "setvol":               # absolute set (bounded-pot dials, e.g. 200 headset)
            _, match, target = item
            while True:                      # coalesce queued setvols for the same lane (keep last)
                try:
                    nxt = self.q.get_nowait()
                except _queue.Empty:
                    break
                if nxt[0] == "setvol" and nxt[1] == match:
                    target = nxt[2]
                else:
                    self.q.put(nxt)
                    break
            st = lane_state(match)           # reach the target via the clamped relative path
            if st["pct"] is not None:
                self._set_clamped(match, int(target) - int(st["pct"]))
        elif kind == "mute":
            mute_toggle(item[1], self.verbose)
            st = lane_state(item[1])         # read back the true state
            self.results.put(("lane", item[1], st["pct"], st["muted"]))
        elif kind == "sinkmute":
            _pactl("set-sink-mute", item[1], "toggle")
        elif kind == "button":
            do_button(item[1], self.verbose, 1, 0)   # non-page actions only
        elif kind == "sync":
            _, page_idx, matches = item
            snap = audio_snapshot()                       # one batched read for ALL lanes
            self.results.put(("sync", page_idx, [lane_state(m, snap) for m in matches]))
        elif kind == "meter":
            _, k, key = item
            self.results.put(("meter", k, key,
                              self.meter_factory(key) if key and self.meter_factory else None))
        elif kind == "close":                # reap parec here, never on the cadence thread
            for m in item[1] or ():
                m.close()


# --------------------------------------------------------------------------- cli

def cmd_list():
    for si in sink_inputs():
        print(f"#{si['index']:<4} mute={'Y' if si['mute'] else 'n'}  "
              f"app={si['app']!r} bin={si['binary']!r} media={si['media']!r}")


def selftest():
    """Offline: a snapshot-backed lane read must not spawn pactl."""
    global _pactl
    real, calls = _pactl, []
    _pactl = lambda *a: (calls.append(a), "")[1]
    try:
        snap = {"sink_inputs": [{"index": 7, "app": "spotify", "binary": "", "media": "",
                                 "mute": False, "vol": 33, "corked": False, "client": None}],
                "sources": [], "sink_pct": 60, "sink_mute": False, "src_pct": 40, "src_mute": True}
        ok = (lane_state("master", snap) == {"pct": 60, "muted": False, "si": None,
                                             "dev": "@DEFAULT_MONITOR@"}
              and lane_state("mic", snap) == {"pct": 40, "muted": True, "si": None,
                                              "dev": "@DEFAULT_SOURCE@"}
              and lane_state("spotify", snap)["si"] == (7,)
              and not calls)
    finally:
        _pactl = real
    print("audio selftest:", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    if sys.argv[1:] == ["list"]:
        cmd_list()
    elif sys.argv[1:] == ["selftest"]:
        sys.exit(0 if selftest() else 1)
    else:
        sys.exit("usage: audio.py list | selftest")
