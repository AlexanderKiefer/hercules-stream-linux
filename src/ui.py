#!/usr/bin/env python3
"""Entry point of the Hercules Stream 200 XLR Linux Integration.

Checks the system (firstrun), loads the config, makes sure only one instance runs, then hands
over to the device daemon (stream200.run_daemon).

    ui.py [-c config.toml] [--debug] [--no-preflight]
    ui.py --selftest          offline checks, no device needed
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audio
import daemonctl
import paths
from paths import ICONS, ROOT, LOGS, config_path, default_config

VERSION = "dev"                  # stamped with the release version by packaging/build-appimage.sh
CONFIG_VERSION = 1               # config schema; missing keys always take built-in defaults,
                                 # so this only gates future changes to EXISTING keys' meaning


def single_instance():
    """One daemon per user: exclusive flock on a runtime-dir lockfile (repo checkout and
    AppImage hit the same file). The returned fd must stay open for the process lifetime;
    the kernel releases the lock on ANY exit, including SIGKILL."""
    import fcntl
    import tempfile
    rt = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    f = open(os.path.join(rt, "hercules-stream.lock"), "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.seek(0)
        sys.exit("another instance is already running (pid %s) — it owns the device."
                 % (f.read().strip() or "?"))
    f.seek(0)
    f.truncate()
    f.write(str(os.getpid()))
    f.flush()
    return f


def spawn_tray(cfgpath, dbg, state_path=None):
    """Tray icon (src/tray.py) runs as a SEPARATE process — the device loop can't
    host an event loop. The child binds itself to our lifetime (PDEATHSIG) and exits
    silently when there is no session bus / dbus-next; the daemon runs fine trayless.
    state_path: a file where the daemon publishes 'idle'/'active' so the tray greys its
    icon while no device is attached (the daemon polls/writes it at session boundaries)."""
    icon = next((os.path.join(ICONS, n) for n in
                 ("hercules.png", "hercules.svg", "stream.png", "stream.svg")
                 if os.path.exists(os.path.join(ICONS, n))), "")
    cmd = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tray.py"),
           "--pid", str(os.getpid()), "--config", cfgpath or "",
           "--version", VERSION, "--icon", icon]
    if state_path:
        cmd += ["--state-file", state_path]
    try:
        os.makedirs(LOGS, exist_ok=True)
        err = open(os.path.join(LOGS, "tray.err"), "wb")   # why a tray didn't appear
        t = subprocess.Popen(cmd, stdout=err, stderr=err, pass_fds=paths.MOUNT)
        dbg.log("tray spawned pid %d", t.pid)
        return t
    except Exception as e:
        print("  (tray not started: %s)" % e)
        return None


def load_config(cfgpath):
    """Parse config.toml and apply build-time overrides. Raises on bad/missing TOML."""
    import features                            # internal build overrides win over config.toml
    with open(cfgpath, "rb") as f:
        cfg = audio.toml.load(f)
    return features.apply_overrides(cfg)


def selftest():
    """Offline: the bundled config parses and every module's own checks pass."""
    import actions
    import render
    import stream200
    ok = audio.selftest()
    cfg = load_config(os.path.join(ROOT, "config.example.toml"))
    rend = render.Renderer()
    for pg in cfg["pages"]:
        for c in pg.get("colors", []):
            for stop in (c if isinstance(c, list) else [c]):
                render.parse_color(stop)
        for name in pg.get("icons", []) + pg.get("button_icons", []):
            if name and rend.resolve(name) is None:
                print("  icon %r of page %r is missing" % (name, pg.get("name")))
                ok = False
        for lane in pg.get("lanes", []):
            if stream200.is_hw(lane) and stream200.hw_track(lane) is None:
                print("  unknown device track %r on page %r" % (lane, pg.get("name")))
                ok = False
    print("  config.example.toml: pages, colours, icons, lanes checked")
    import i18n
    import livelink
    import mutes
    import panel
    import profiles
    import themes
    ok = i18n.selftest() and ok
    ok = profiles.selftest() and ok
    ok = themes.selftest() and ok
    ok = mutes.selftest() and ok
    ok = livelink.selftest() and ok
    ok = actions.selftest() and ok
    import updates
    ok = updates.selftest() and ok
    ok = panel.selftest(cfg) and ok
    ok = stream200.selftest() == 0 and ok
    print("ui selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    args = sys.argv[1:]
    if audio.toml is None:
        sys.exit("No TOML parser (need Python 3.11+ or `pip install tomli`).")
    if "--selftest" in args:
        sys.exit(selftest())
    try:                                     # persist a downloaded copy / adopt a tool-installed
        from tray import maybe_self_install  # one, then repoint autostart. No-op unless we are an
        maybe_self_install()                 # AppImage. Guarded: a host without dbus_next raises on
    except Exception as e:                   # the tray import (SystemExit-safe) -> daemon runs on.
        print(f"self-install skipped: {e!r}", file=sys.stderr)
    # Turn a C-level abort (e.g. a libusb assert) into a thread-stack dump in logs/crash.log
    # instead of a silent death. The handle stays open for the process lifetime.
    import faulthandler
    try:
        os.makedirs(LOGS, exist_ok=True)
        _crashlog = open(os.path.join(LOGS, "crash.log"), "a")
        faulthandler.enable(file=_crashlog)
    except Exception:
        pass
    own_cfg = next((args[args.index(k) + 1] for k in ("-c", "--config") if k in args), None)
    cfgpath = own_cfg or config_path()       # repo config.toml (dev) or XDG home (packaged)
    import firstrun
    if "--no-preflight" not in args:         # dialogs for missing config / udev rule / tools
        firstrun.preflight(cfgpath)
    if not os.path.exists(cfgpath):
        sys.exit("no config at %s\n  copy %s\n  there and edit lanes/icons (icons/README.md)"
                 % (cfgpath, firstrun.TEMPLATE))
    if own_cfg is None and cfgpath == default_config():   # new bundled defaults, only while the user has not
        firstrun.refresh_config(cfgpath, firstrun.TEMPLATE)          # edited the config
    cfg = load_config(cfgpath)
    cv = int(cfg.get("config_version", 1))    # absent = v1; additive keys need no migration
    if cv > CONFIG_VERSION:
        print("note: config_version %d is newer than this build understands (%d) — "
              "unknown keys are ignored; compare with config.example.toml" % (cv, CONFIG_VERSION))
    if daemonctl.daemon_pid() not in (None, os.getpid()) and daemonctl.daemon_program():      # started twice: show its window
        daemonctl.open_editor(cfgpath)
    lock = single_instance()                 # held (fd open) until the process exits
    if os.environ.get("DISPLAY") and not os.environ.get("HERCULES_WINDOW"):
        os.environ["HERCULES_WINDOW"] = "1"      # not again after a restart in place
        daemonctl.open_editor(cfgpath)
    import stream200
    reload = stream200.run_daemon(cfg, cfgpath=cfgpath, debug="--debug" in args, tray=spawn_tray)
    lock.close()
    if reload:                               # same process, terminal and options, fresh config
        sys.stdout.flush()
        end = time.monotonic() + 1.0
        try:
            while time.monotonic() < end:    # collect helpers that were just stopped
                if os.waitpid(-1, os.WNOHANG)[0] == 0:
                    time.sleep(0.02)
        except ChildProcessError:
            pass
        os.execv(sys.executable, [sys.executable] + (getattr(sys, "orig_argv", None)
                                                     or [sys.executable] + sys.argv)[1:])


if __name__ == "__main__":
    main()
