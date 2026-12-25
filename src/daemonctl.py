"""Reach the running daemon — used by the config editor and the tray menu.

Dependency-free (stdlib). The daemon's single-instance lock file holds its pid
(ui.single_instance() truncates it and writes os.getpid()), so we can find a running daemon
from any process in the same session, whether the editor was launched from the tray or standalone.
"""
import os
import signal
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
