"""updates.py — is there a newer release, get it, start it. Used by the tray, the editor and the
update window (updatewin.py). Only an AppImage can replace itself; a source checkout is sent to the
download page. Nothing here runs unless the user switched the automatic search on or asked for it.
"""
import hashlib
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import urllib.request

import paths

APP_ID = "hercules-stream"
RELEASES_URL = "https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/releases/latest"
GH_API_LATEST = "https://api.github.com/repos/AlexanderKiefer/hercules-stream-200-xlr-linux/releases/latest"


def _ver_key(s):
    """Sortable: 1.3.0-beta.2 < 1.3.0-beta.3 < 1.3.0 < 1.3.1. None for strings like 'dev', which
    never get an update offered."""
    m = re.match(r"v?(\d+(?:\.\d+)*)(?:-[A-Za-z]+\.?(\d*))?", s or "")
    if not m:
        return None
    beta = m.group(2)
    return tuple(int(x) for x in m.group(1).split(".")), beta is None, int(beta or 0)


def newer(new, current):
    a, b = _ver_key(new), _ver_key(current)
    return bool(a and b and a > b)


def latest_release_version():
    """Latest release tag without the GitHub API (no token, no rate limit): /releases/latest
    redirects to /releases/tag/vX.Y.Z."""
    req = urllib.request.Request(RELEASES_URL, method="HEAD", headers={"User-Agent": APP_ID})
    with urllib.request.urlopen(req, timeout=6) as resp:
        final = resp.geturl()
    m = re.search(r"/tag/(v?[0-9][0-9A-Za-z.-]*)", final)
    return m.group(1) if m else None


def download_latest_appimage(appimage_path, api_url=GH_API_LATEST, progress=lambda part: None):
    """Replace the AppImage by the one of the latest release. It is loaded to <appimage>.new, its
    checksum is compared with the one GitHub gives, then os.replace() swaps it: the running program
    keeps its old file. Returns the release tag; raises on any failure, then nothing has changed."""
    req = urllib.request.Request(api_url, headers={"User-Agent": APP_ID})
    with urllib.request.urlopen(req, timeout=15) as resp:
        rel = json.load(resp)
    # one architecture today, so there is one .AppImage (the other file is its .zsync)
    asset = next(a for a in rel["assets"] if a["name"].endswith(".AppImage"))
    tmp = appimage_path + ".new"
    dl = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": APP_ID})
    try:
        done, size, sha = 0, asset.get("size") or 0, hashlib.sha256()
        with urllib.request.urlopen(dl, timeout=60) as resp, open(tmp, "wb") as fh:
            while block := resp.read(1 << 18):
                fh.write(block)
                sha.update(block)
                done += len(block)
                if size:
                    progress(min(1.0, done / size))
        want = asset.get("digest") or ""
        if (size and done != size) or (want.startswith("sha256:") and want[7:] != sha.hexdigest()):
            raise OSError("the download is incomplete or damaged")
        os.chmod(tmp, 0o755)
        os.replace(tmp, appimage_path)
    except BaseException:
        try:
            os.unlink(tmp)               # never leave a half-written .new behind
        except OSError:
            pass
        raise
    return rel.get("tag_name") or "the latest version"


# ---- small notes between tray, editor and update window

def _note(name):
    return os.path.join(os.path.dirname(paths.default_config()), name)


def _read(name):
    try:
        with open(_note(name), encoding="utf-8") as f:
            return f.read().strip()
    except (OSError, UnicodeDecodeError):
        return ""


def _write(name, text):
    try:
        with open(_note(name), "w", encoding="utf-8") as f:
            f.write(text + "\n")
    except OSError:
        pass


def skip(version):
    """The user does not want this version. The next one is offered again."""
    _write("update_skipped", version)


def found(version):
    """Remember the newest version the search has seen, for the button in the editor."""
    if _read("update_found") != version:
        _write("update_found", version)


def wanted(current, version=None):
    """`version` (default: the one the search has seen) if it is newer than `current` and the user
    did not skip it, else None."""
    version = version or _read("update_found")
    return version if newer(version, current) and version != _read("update_skipped") else None


# ---- start things

def open_window(current, latest=None):
    """Update window as its own process, None without Tk. Without `latest` it searches first."""
    if not all(importlib.util.find_spec(m) for m in ("tkinter", "PIL")):
        return None
    os.makedirs(paths.LOGS, exist_ok=True)
    cmd = [sys.executable, os.path.join(paths.SRC, "updatewin.py"), current] + ([latest] if latest else [])
    with open(os.path.join(paths.LOGS, "update.err"), "wb") as err:
        return subprocess.Popen(cmd, start_new_session=True, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=err, pass_fds=paths.MOUNT)


def open_page(url=RELEASES_URL):
    try:
        subprocess.Popen(["xdg-open", url], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def fresh_env():
    """Environment for a new start of the AppImage, without what points into the mounted old one:
    its certificate file is gone as soon as the old program ends."""
    mount = os.environ.get("APPDIR")
    env = {k: v for k, v in os.environ.items() if k not in ("APPIMAGE", "ARGV0", "HERCULES_WELCOME", "HERCULES_WINDOW")}
    for k, v in list(env.items()) if mount else ():
        if mount in v:                           # lists like PATH keep their other entries
            env[k] = ":".join(p for p in v.split(":") if not p.startswith(mount))
            if not env[k]:
                del env[k]
    return env


def relaunch(pid, cmd):
    """End the daemon `pid` cleanly and start `cmd` once it is gone: only one may own the device.
    `pid` None = nothing is running. False if the new start could not be prepared."""
    waiter = ('i=0; while [ -n "$DPID" ] && kill -0 "$DPID" 2>/dev/null && [ "$i" -lt 75 ]; do '
              'sleep 0.2; i=$((i+1)); done; unset DPID; exec "$0"')
    try:
        subprocess.Popen(["/bin/sh", "-c", waiter, cmd], start_new_session=True,
                         env={**fresh_env(), "DPID": str(pid or "")}, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    return True


def selftest():
    """Offline: version order, and the swap with a stubbed network."""
    import io
    import shutil
    import tempfile
    order = [_ver_key(v) for v in ("1.2.5", "1.3.0-beta.2", "1.3.0-beta.3", "1.3.0-beta.10", "v1.3.0",
                                   "1.3.1", "1.10.0")]
    ok = order == sorted(set(order)) and _ver_key("v1.2.0") == _ver_key("1.2.0") and _ver_key("dev") is None
    ok = ok and newer("v1.3.1", "1.3.0") and not newer("v1.3.0", "1.3.0") and not newer("v9.0.0", "dev")

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): self.close()
    d = tempfile.mkdtemp()
    app = os.path.join(d, "x.AppImage")
    real, saved = urllib.request.urlopen, paths.default_config
    paths.default_config = lambda: os.path.join(d, "config.toml")

    def run(data, digest):
        api = {"tag_name": "v1.0.1", "assets": [
            {"name": "x.AppImage.zsync", "browser_download_url": "z"},
            {"name": "x.AppImage", "browser_download_url": "http://x/app", "size": 3, "digest": digest}]}

        def opened(req, timeout=None):
            if "/app" in req.full_url and data is None:
                raise OSError("network down")
            return Resp(data if "/app" in req.full_url else json.dumps(api).encode())
        urllib.request.urlopen = opened
        with open(app, "wb") as f:
            f.write(b"OLD")
        try:
            tag = download_latest_appimage(app, api_url="http://api/latest")
        except OSError:
            tag = None
        with open(app, "rb") as f:
            return tag, f.read(), os.path.exists(app + ".new")
    good = "sha256:" + hashlib.sha256(b"NEW").hexdigest()
    try:
        ok = ok and run(b"NEW", good) == ("v1.0.1", b"NEW", False) and bool(os.stat(app).st_mode & 0o111)
        for data, digest in ((None, good), (b"NE", good), (b"BAD", good)):
            ok = ok and run(data, digest) == (None, b"OLD", False)
        ok = ok and wanted("1.3.0") is None
        found("v1.3.1")
        ok = ok and wanted("1.3.0") == "v1.3.1" and wanted("1.3.1") is None
        skip("v1.3.1")
        ok = ok and wanted("1.3.0") is None and wanted("1.3.0", "v1.3.2") == "v1.3.2"
    finally:
        urllib.request.urlopen, paths.default_config = real, saved
        shutil.rmtree(d, ignore_errors=True)
    print("  updates: versions, download, checksum, skip: %s" % ("OK" if ok else "FAIL"))
    return ok
