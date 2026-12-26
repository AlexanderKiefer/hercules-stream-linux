"""livelink.py — connects the locked editor window with the running software.

A unix socket in $XDG_RUNTIME_DIR, one JSON value per line. The software sends its state about 20
times a second (Server.state plus measured levels), the window sends what was clicked. Nothing is
measured while no window is connected. The device loop only sets `state` and empties `q`.
"""
import json
import math
import os
import queue
import select
import socket
import threading
import time

RATE = 0.05


def path():
    """None without a private runtime folder: then there is no link."""
    rt = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(rt, "hercules-stream.sock") if rt else None


def bar(peak, percent=100):
    """Peak 0..1 behind a volume -> bar 0..100 for -60..0 dB. The device takes 40.28 * log10 as dB."""
    if not peak or peak <= 0 or percent <= 0:
        return 0
    db = 20 * math.log10(peak) + 40.28 * math.log10(min(100, percent) / 100)
    return max(0, min(100, round((db + 60) / 0.6)))


class Server(threading.Thread):
    def __init__(self, meter, log=lambda *a: None):
        """meter() starts measuring: an object with peaks() -> 4 values 0..1 or None, and stop()."""
        super().__init__(daemon=True)
        self.meter, self.log = meter, log
        self.q = queue.Queue()                   # lists from the window, see _Daemon.remote
        self.state = None                        # dict: page, vol, muted, red, all, mix, head
        self.wanted = False                      # is a window connected?
        self.end = threading.Event()
        self.sock = None
        try:
            if path():
                try:
                    os.unlink(path())            # left over; only one software runs at a time
                except FileNotFoundError:
                    pass
                self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.sock.bind(path())
                os.chmod(path(), 0o600)
                self.sock.listen(4)
        except OSError as e:
            log("LINK not available: %r", e)
            self.sock = None

    def _read(self, conn, client):
        """False when the window is gone."""
        try:
            data = conn.recv(4096)
        except OSError:
            return False
        client["rest"] += data
        *lines, client["rest"] = client["rest"].split(b"\n")
        for line in lines:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if isinstance(msg, list) and len(msg) >= 2:
                if msg[0] == "button":
                    (client["held"].add if msg[-1] == "press" else client["held"].discard)(str(msg[1]))
                self.q.put(msg)
        return bool(data) and len(client["rest"]) < 4096

    def message(self, peaks):
        s = dict(self.state)
        s["bars"] = [None if not v else [bar(p, x) if not m >> k & 1 else 0 for k, x in enumerate(v)]
                     for p, v, m in zip(peaks, s["vol"], s["muted"])]
        return json.dumps(s, separators=(",", ":")).encode() + b"\n"

    def run(self):
        if not self.sock:
            return
        clients, meter, due = {}, None, 0
        try:
            while not self.end.is_set():
                ready, _, _ = select.select([self.sock] + list(clients), [], [], RATE)
                gone = []
                for s in ready:
                    if s is self.sock:
                        conn, _ = s.accept()
                        conn.setblocking(False)
                        clients[conn] = {"rest": b"", "held": set()}
                    elif not self._read(s, clients[s]):
                        gone.append(s)
                self.wanted = bool(clients)
                if clients and meter is None:
                    meter = self.meter()
                if clients and self.state and time.monotonic() >= due:
                    due = time.monotonic() + RATE
                    text = self.message(meter.peaks())
                    for c in clients:
                        try:
                            if c.send(text) != len(text):
                                gone.append(c)
                        except BlockingIOError:  # the window is busy: it gets the next one
                            pass
                        except OSError:
                            gone.append(c)
                for c in set(gone):
                    for name in clients.pop(c)["held"]:      # closed with a button held down
                        self.q.put(["button", name, "release"])
                    c.close()
                if meter and not clients:
                    meter.stop()
                    meter = None
        except Exception as e:                   # never costs the sound
            self.log("LINK ended: %r", e)
        finally:
            self.wanted = False
            if meter:
                meter.stop()
            for c in clients:
                c.close()
            self.sock.close()
            try:
                os.unlink(path())
            except OSError:
                pass

    def stop(self):
        self.end.set()


class Client:
    """The side of the window. No call waits."""

    def __init__(self):
        self.sock, self.rest, self.tried, self.last = None, b"", 0, 0

    def poll(self):
        """The newest state, None = nothing new. `connected` tells whether there is a connection."""
        if self.sock is None:
            if time.monotonic() - self.tried < 1 or not path():
                return None
            self.tried = time.monotonic()
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.setblocking(False)
            try:
                s.connect(path())
            except OSError:
                s.close()
                return None
            self.sock, self.rest, self.last = s, b"", time.monotonic()
        try:
            while True:
                data = self.sock.recv(65536)
                if not data:
                    self.close()
                    return None
                self.rest += data
        except BlockingIOError:
            pass
        except OSError:
            self.close()
            return None
        *lines, self.rest = self.rest.split(b"\n")
        if not lines:
            return None
        self.last = time.monotonic()
        try:
            return json.loads(lines[-1])
        except ValueError:
            return None

    @property
    def connected(self):
        return self.sock is not None and time.monotonic() - self.last < 2

    def send(self, *msg):
        if self.sock:
            try:
                self.sock.send(json.dumps(msg).encode() + b"\n")
            except BlockingIOError:
                pass
            except OSError:
                self.close()

    def close(self):
        if self.sock:
            self.sock.close()
            self.sock = None


def selftest():
    """Offline: both sides over a real socket in a temporary folder."""
    import tempfile
    old = os.environ.get("XDG_RUNTIME_DIR")
    log = []

    class Meter:
        def peaks(self): return [1.0, 0.1, None, 1.0]
        def stop(self): log.append("stop")

    def until(what):
        end = time.monotonic() + 3
        while time.monotonic() < end:
            got = what()
            if got:
                return got
            time.sleep(.01)
    with tempfile.TemporaryDirectory() as d:
        os.environ["XDG_RUNTIME_DIR"] = d
        try:
            s = Server(lambda: log.append("start") or Meter())
            s.state = {"page": 1, "vol": [[100, 0], [100], None, [100, 100]], "muted": [0, 0, 0, 2]}
            s.start()
            time.sleep(.1)
            ok = not log and os.stat(path()).st_mode & 0o777 == 0o600
            c = Client()
            m = until(c.poll)
            ok = ok and m and m["page"] == 1 and m["bars"] == [[100, 0], [67], None, [100, 0]] and c.connected
            c.send("button", "act1", "press")
            ok = ok and s.q.get(timeout=3) == ["button", "act1", "press"]
            c.close()                            # with the button held: it is let go
            ok = ok and s.q.get(timeout=3) == ["button", "act1", "release"]
            ok = ok and until(lambda: log == ["start", "stop"] and not s.wanted)
            s.stop()
            s.join(3)
            ok = ok and not os.path.exists(path()) and Client().poll() is None
        except (OSError, queue.Empty) as e:
            print("  link: %r" % e)
            ok = False
        finally:
            os.environ.pop("XDG_RUNTIME_DIR")
            if old is not None:
                os.environ["XDG_RUNTIME_DIR"] = old
    ok = bool(ok) and bar(1, 50) == 80 and bar(0) == 0
    print("  link: state, clicks, held button, end: %s" % ("OK" if ok else "FAIL"))
    return ok
