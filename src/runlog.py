"""Run log: one file per session under paths.LOGS."""
import os
import time

from paths import LOGS

MAX_LOGS = 10                    # session logs kept in logs/ (oldest pruned at startup)


class Dbg:
    """Run log: ONE file per session, logs/ui-YYYYmmdd-HHMMSS.log, oldest pruned beyond
    MAX_LOGS. Always written (health/STATS lines, errors, watchdog, meter binds,
    external-override warnings); the heavy per-report/per-frame I/O trace goes in too with
    --debug. Line-buffered; selftest runs without a file."""

    def __init__(self, trace, logfile=True):
        self.trace = trace
        self.t0 = time.monotonic()
        self.n = {}                          # counters for the periodic stats line
        self.f = None
        if logfile:
            os.makedirs(LOGS, exist_ok=True)
            self.path = os.path.join(LOGS, "ui-%s.log" % time.strftime("%Y%m%d-%H%M%S"))
            self.f = open(self.path, "w", buffering=1)
            print("log -> %s%s" % (self.path, " (+ full I/O trace)" if trace else ""))
            try:
                for legacy in ("ui.log", "ui-debug.log"):    # pre-rotation scheme leftovers
                    p = os.path.join(LOGS, legacy)
                    if os.path.exists(p):
                        os.unlink(p)
                runs = sorted(f for f in os.listdir(LOGS)    # ui-<timestamp>.log, oldest first
                              if f.startswith("ui-") and f.endswith(".log") and f[3].isdigit())
                for f_ in runs[:-MAX_LOGS]:
                    os.unlink(os.path.join(LOGS, f_))
            except OSError:
                pass

    def _write(self, fmt, a):
        if self.f:
            self.f.write("%9.3f %s\n" % (time.monotonic() - self.t0, (fmt % a) if a else fmt))

    def __call__(self, fmt, *a):             # trace level — only recorded with --debug
        if self.trace:
            self._write(fmt, a)

    def log(self, fmt, *a):                  # always recorded
        self._write(fmt, a)

    def count(self, key, inc=1):
        self.n[key] = self.n.get(key, 0) + inc

    def stats(self):
        self.log("STATS %s", " ".join("%s=%d" % kv for kv in sorted(self.n.items())))
