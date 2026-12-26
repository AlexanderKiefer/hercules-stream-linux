"""actions.py — what a button can do besides mute, page and profile (those are in stream200.py).

  vol:<source>:<+n|-n>   louder / quieter, for programs and the outputs of the PC (stream200.py)
  media:<command>        playpause, next, prev, stop: the player that is running (MPRIS)
  open:<address|file>    website, file or folder with the standard program
  app:<id>               program by the name of its .desktop file
  sound:<file>           play a sound on the standard output, a second press stops it
  key:<keys>             keyboard shortcut, "ctrl+shift+m" or with the codes the editor recorded:
                         "Ctrl+Y=29+21" (codes of linux/input-event-codes.h, right on every layout)
  cmd:<shell>            any command

run() is called in the audio worker, never in the device loop.
"""
import configparser
import os
import re
import shlex
import shutil
import struct
import subprocess
import time

MEDIA = {"playpause": "PlayPause", "next": "Next", "prev": "Previous", "stop": "Stop"}
SCHEMES = ("media", "open", "app", "sound", "key", "cmd")
_playing = {}                                    # sound file -> its player process
_started = []                                    # programs we started, so that none stays a zombie


def _start(args, **kw):
    import updates
    _started[:] = [p for p in _started if p.poll() is None]
    p = subprocess.Popen(args, env=updates.fresh_env(), start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
    _started.append(p)
    return p


# ---------------------------------------------------------------- media


def _bus(*args):
    return subprocess.run(["busctl", "--user", "--no-pager"] + list(args), capture_output=True, text=True,
                          timeout=2).stdout


def player():
    """D-Bus name of the player that plays, else of a paused one, else None."""
    paused = None
    names = [w for w in _bus("list", "--no-legend").split() if w.startswith("org.mpris.MediaPlayer2.")]
    for name in names:
        state = _bus("get-property", name, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player",
                     "PlaybackStatus")
        if "Playing" in state:
            return name
        if "Paused" in state:
            paused = paused or name
    return paused or (names[0] if names else None)


def media(what):
    name = player()
    if not name:
        print("  media: no player is running")
        return
    _bus("call", name, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player", MEDIA[what])


# ---------------------------------------------------------------- programs


def _folders():
    home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    data = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    data += [os.path.join(home, "flatpak/exports/share"), "/var/lib/flatpak/exports/share"]
    return [os.path.join(d, "applications") for d in [home] + data if d]


def _entry(path):
    cp = configparser.RawConfigParser(strict=False, interpolation=None, delimiters=("=",))
    cp.optionxform = str
    with open(path, encoding="utf-8") as fh:
        cp.read_file(fh)
    return cp["Desktop Entry"]


def apps(lang="en"):
    """{id: name} of the installed programs, sorted by name."""
    out, hidden = {}, set()
    for folder in _folders():
        for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
            key = f[:-8]
            if not f.endswith(".desktop") or key in out or key in hidden:
                continue
            try:
                e = _entry(os.path.join(folder, f))
                if (e.get("Type") == "Application" and e.get("Exec")
                        and "true" not in (e.get("NoDisplay"), e.get("Hidden"))):
                    out[key] = e.get("Name[%s]" % lang) or e.get("Name") or key
                else:
                    hidden.add(key)
            except (OSError, KeyError, UnicodeDecodeError, configparser.Error):
                pass
    return dict(sorted(out.items(), key=lambda kv: kv[1].lower()))


def command(line):
    """Exec line of a .desktop file -> arguments, without the places for files."""
    return [a.replace("%%", "%") for a in shlex.split(line)
            if not re.fullmatch(r"%[a-zA-Z]|@@u?", a)]


def app(key):
    for folder in _folders():
        path = os.path.join(folder, os.path.basename(key) + ".desktop")
        if os.path.isfile(path):
            e = _entry(path)
            args = command(e["Exec"])
            if e.get("Terminal") == "true" and shutil.which("xdg-terminal-exec"):
                args = ["xdg-terminal-exec"] + args
            _start(args, cwd=os.path.expanduser(e.get("Path") or "~"))
            return
    print("  app: %r is not installed" % key)


# ---------------------------------------------------------------- keyboard

UINPUT = "/dev/uinput"
KEYS = {"ctrl": 29, "shift": 42, "alt": 56, "altgr": 100, "super": 125, "meta": 125, "win": 125, "esc": 1,
        "tab": 15, "enter": 28, "space": 57, "backspace": 14, "delete": 111, "insert": 110, "home": 102, "end": 107,
        "pageup": 104, "pagedown": 109, "up": 103, "down": 108, "left": 105, "right": 106, "print": 99, "pause": 119,
        "f11": 87, "f12": 88}
KEYS.update(("f%d" % n, 58 + n) for n in range(1, 11))
KEYS.update(("f%d" % n, 170 + n) for n in range(13, 25))
for _row, _first in (("1234567890", 2), ("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44)):
    KEYS.update((c, _first + n) for n, c in enumerate(_row))
_keyboard = None


def key_codes(arg):
    """Codes of a shortcut, [] if one of its keys is unknown."""
    names, _, codes = arg.rpartition("=")
    if names and re.fullmatch(r"\d{1,3}(\+\d{1,3})*", codes):
        out = [int(c) for c in codes.split("+")]
        return out if all(0 < c < 248 for c in out) else []
    out = [KEYS.get(k.strip().lower()) for k in arg.split("+")]
    return out if all(out) else []


def _emit(fd, *events):
    os.write(fd, b"".join(struct.pack("qqHHi", 0, 0, *e) for e in events) + struct.pack("qqHHi", 0, 0, 0, 0, 0))


def _open_keyboard():
    """A keyboard of our own (kernel uinput): works for every window, on X11 and Wayland."""
    import fcntl
    fd = os.open(UINPUT, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        fcntl.ioctl(fd, 0x40045564, 1)                                          # UI_SET_EVBIT, EV_KEY
        for code in range(1, 248):
            fcntl.ioctl(fd, 0x40045565, code)                                   # UI_SET_KEYBIT
        fcntl.ioctl(fd, 0x405C5503, struct.pack("4H80sI", 6, 0, 0, 1, b"Hercules Stream buttons", 0))
        fcntl.ioctl(fd, 0x5501)                                                 # UI_DEV_CREATE
    except OSError:
        os.close(fd)
        raise
    time.sleep(.6)                               # the desktop has to notice it
    return fd


def key(arg):
    global _keyboard
    codes = key_codes(arg)
    if not codes:
        print("  key: %r is not known" % arg)
        return
    if _keyboard is None:
        _keyboard = _open_keyboard()
    try:
        for c in codes:
            _emit(_keyboard, (1, c, 1))
            time.sleep(.01)
        time.sleep(.03)
    finally:                                     # no key may stay pressed
        for c in reversed(codes):
            _emit(_keyboard, (1, c, 0))


# ---------------------------------------------------------------- the rest


def address(text):
    """What xdg-open gets: a path as it is, 'example.com' as a website."""
    text = os.path.expanduser(text.strip())
    if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", text) or text.startswith("/"):
        return text
    return "https://" + text.lstrip("-")


def sound(path):
    path = os.path.expanduser(path)
    old = _playing.pop(path, None)
    if old and old.poll() is None:
        old.terminate()
        return
    if not os.path.isfile(path):
        print("  sound: %s not found" % path)
        return
    tool = shutil.which("pw-play") or shutil.which("paplay")
    if tool:
        _playing[path] = _start([tool, path])


def run(scheme, arg):
    if scheme == "media" and arg in MEDIA:
        media(arg)
    elif scheme == "open" and arg:
        _start(["xdg-open", address(arg)])
    elif scheme == "app" and arg:
        app(arg)
    elif scheme == "sound" and arg:
        sound(arg)
    elif scheme == "key" and arg:
        key(arg)
    elif scheme == "cmd" and arg:
        _start(arg, shell=True)
    else:
        print("  unknown button action: %s:%s" % (scheme, arg))


def selftest():
    global _bus, _start
    real, calls = (_bus, _start), []
    states = {"org.mpris.MediaPlayer2.a": 's "Paused"', "org.mpris.MediaPlayer2.b": 's "Playing"'}

    def bus(*a):
        calls.append(a)
        return "\n".join(n + " 1 x" for n in states) if a[0] == "list" else states.get(a[1], "")
    _bus, _start = bus, lambda args, **kw: calls.append(args)
    try:
        run("media", "next")
        ok = calls[-1][1].endswith(".b") and calls[-1][-1] == "Next"
        states["org.mpris.MediaPlayer2.b"] = 's "Stopped"'
        ok = ok and player().endswith(".a")
        states.clear()
        ok = ok and player() is None
        run("open", "example.com/x")
        ok = ok and calls[-1] == ["xdg-open", "https://example.com/x"]
        run("cmd", "true")
        ok = ok and calls[-1] == "true"
    finally:
        _bus, _start = real
    ok = ok and command('flatpak run --file-forwarding "a b" @@u %U @@ 100%%') == [
        "flatpak", "run", "--file-forwarding", "a b", "100%"]
    ok = ok and address("/tmp/x") == "/tmp/x" and address("mailto:a") == "mailto:a" and address("-x") == "https://x"
    ok = ok and key_codes("Ctrl+Shift+m") == [29, 42, 50] and key_codes("Strg+Y=29+21") == [29, 21]
    ok = ok and key_codes("f13") == [183] and key_codes("f24") == [194] and key_codes("ctrl+?") == [] == key_codes("a=999")
    print("  actions: media, open, programs, shortcuts, command: %s" % ("OK" if ok else "FAIL"))
    return ok
