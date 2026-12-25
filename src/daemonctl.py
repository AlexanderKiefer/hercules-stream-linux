"""Locate and restart the running daemon — used by the config editor's "Apply & Restart".

Dependency-free (stdlib). The daemon's single-instance lock file holds its pid
(ui.single_instance() truncates it and writes os.getpid()), so we can find a running daemon
from any process in the same session, whether the editor was launched from the tray or standalone.
"""
import os
import signal
import tempfile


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


def restart_daemon(pid=None):
    """Let the running daemon load the current config: it stops cleanly and starts itself again
    in the same process, so a terminal and options like --debug are kept. Returns its pid, or None
    if no daemon is running."""
    if pid is None:
        pid = daemon_pid()
    if not pid:
        return None
    try:
        os.kill(pid, signal.SIGUSR1)
    except OSError:
        return None
    return pid
