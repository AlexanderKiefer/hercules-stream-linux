"""Reach the running daemon — used by the config editor and the tray menu.

Dependency-free (stdlib). The daemon's single-instance lock file holds its pid
(ui.single_instance() truncates it and writes os.getpid()), so we can find a running daemon
from any process in the same session, whether the editor was launched from the tray or standalone.
"""
import fcntl
import importlib.util
import os
import signal
import stat
import subprocess
import sys
import tempfile

import paths


def lockfile():
    """The single-instance lock path — mirrors ui.single_instance()."""
    rt = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    return os.path.join(rt, "hercules-stream.lock")


def daemon_pid():
    """PID of the running daemon (from the lock file) if it is alive, else None."""
    try:
        with open(lockfile()) as f:
            pid = int(f.read().strip())
    except (OSError, ValueError):
        return None
    try:
        os.kill(pid, 0)
    except OSError:
        return None
    return pid


def daemon_program():
    """(interpreter, folder of ui.py, environment) of the running daemon, or None. After an update it
    is another program than the one an open window came from."""
    pid = daemon_pid()
    try:
        exe = os.readlink("/proc/%d/exe" % pid)
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            script = next(a for a in os.fsdecode(f.read()).split("\0") if a.endswith("/ui.py"))
        with open("/proc/%d/environ" % pid, "rb") as f:
            env = dict(e.split("=", 1) for e in os.fsdecode(f.read()).split("\0") if "=" in e)
    except (OSError, TypeError, StopIteration):
        return None
    return (exe, os.path.dirname(script), env) if os.path.isabs(script) else None


def only_window(name):
    """The lock that makes this process the only `name` window, keep it open. None if there is one
    already: it was told to come to the front."""
    rt = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    f = open(os.path.join(rt, "hercules-stream-%s.lock" % name), "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.seek(0)
        try:
            pid = int(f.read())
            if _handles(pid, signal.SIGUSR1):
                os.kill(pid, signal.SIGUSR1)
        except (OSError, ValueError):
            pass
        f.close()
        return None
    f.truncate(0)
    f.write(str(os.getpid()))
    f.flush()
    return f


def is_open(name):
    """Is there a window that only_window(name) and bring_up() made?"""
    rt = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    try:
        with open(os.path.join(rt, "hercules-stream-%s.lock" % name)) as f:
            return _handles(int(f.read()), signal.SIGUSR1)
    except (OSError, ValueError):
        return False


def open_editor(cfgpath):
    """The settings window as its own process; an open one comes to the front. False without Tk."""
    if not all(importlib.util.find_spec(m) for m in ("tkinter", "PIL")):
        return False
    try:
        os.makedirs(paths.LOGS, exist_ok=True)
        with open(os.path.join(paths.LOGS, "configui.err"), "ab") as err:      # why it did not open
            subprocess.Popen([sys.executable, os.path.join(paths.SRC, "configui.py"), "--config", cfgpath],
                             start_new_session=True, stdin=subprocess.DEVNULL, stdout=err, stderr=err,
                             pass_fds=paths.MOUNT)
        return True
    except OSError:
        return False


def close_editor():
    """Ask an open editor to close; it offers to save first."""
    rt = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    try:
        with open(os.path.join(rt, "hercules-stream-editor.lock"), "r+") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return                           # nobody holds it: the number in it is an old one
            except OSError:
                pid = int(f.read())
        if _handles(pid, signal.SIGUSR2):
            os.kill(pid, signal.SIGUSR2)
    except (OSError, ValueError):
        pass


def mount_of(pid):
    """Our own copies of what keeps the AppImage of `pid` mounted (paths.MOUNT)."""
    out = []
    for n in paths.MOUNT:
        try:
            if stat.S_ISFIFO(os.stat("/proc/%d/fd/%d" % (pid, n)).st_mode):
                out.append(os.open("/proc/%d/fd/%d" % (pid, n), os.O_RDONLY | os.O_NONBLOCK))
        except OSError:
            pass
    return out


def bring_up(root, stays=lambda: False):
    """Show a Tk window in front, now and whenever only_window() of a second start asks for it.
    stays() = keep it above all other windows."""
    def front(*_):
        root.deiconify()
        root.lift()
        root.attributes("-topmost", True)        # lift() alone is ignored by some desktops
        root.after(500, lambda: root.attributes("-topmost", stays()))
    signal.signal(signal.SIGUSR1, lambda *_: root.after_idle(front))
    root.after(100, front)


def device_state():
    """'active' = the device is being served, 'idle' = running but no device, None = not running."""
    if daemon_pid() is None:
        return None
    rt = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    try:
        with open(os.path.join(rt, "hercules-stream.state")) as f:
            return "active" if f.read().strip() == "active" else "idle"
    except OSError:
        return "idle"


def _handles(pid, sig):
    """Does the process handle this signal? An older daemon would simply be killed by it."""
    try:
        with open("/proc/%d/status" % pid) as f:
            mask = next(int(ln.split()[1], 16) for ln in f if ln.startswith("SigCgt"))
    except (OSError, StopIteration, ValueError):
        return False
    return bool(mask >> (sig - 1) & 1)


def apply_live(text, page):
    """Let the running daemon use this configuration (TOML text) at once and show `page`, without
    saving it. True if a daemon was told."""
    pid = daemon_pid()
    if not pid or not _handles(pid, signal.SIGUSR2):
        return False
    tmp = paths.live_config() + ".tmp"
    try:
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write("live_page = %d\n%s" % (page, text))
        os.replace(tmp, paths.live_config())
        os.kill(pid, signal.SIGUSR2)
    except OSError:
        return False
    return True


def restart_daemon(pid=None):
    """Let the running daemon load the current config: it stops cleanly and starts itself again
    in the same process, so a terminal and options like --debug are kept. Returns its pid, or None
    if no daemon is running."""
    if pid is None:
        pid = daemon_pid()
    if not pid or not _handles(pid, signal.SIGUSR1):
        return None
    try:
        os.kill(pid, signal.SIGUSR1)
    except OSError:
        return None
    return pid
