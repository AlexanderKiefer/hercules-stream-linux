"""profiles.py — named configurations.

"Default" is the ordinary config.toml; it always exists. Every other profile is a file in
profiles/ next to it. The file `active_profile` holds the name of the one the daemon uses.
"""
import os
import re
import shutil

import paths

DEFAULT = "Default"


def _dir():
    return os.path.join(os.path.dirname(paths.default_config()), "profiles")


def _active_file():
    return os.path.join(os.path.dirname(paths.default_config()), "active_profile")


def valid(name):
    """Letters, digits, space, - and _ only: the name is also the file name."""
    return bool(re.fullmatch(r"\w[\w \-]{0,29}", name)) and name == name.strip()


def names():
    try:
        files = os.listdir(_dir())
    except OSError:
        files = []
    own = [f[:-5] for f in files if f.endswith(".toml")]
    return [DEFAULT] + sorted((n for n in own if valid(n) and n.lower() != DEFAULT.lower()),
                              key=str.lower)


def path(name):
    return paths.default_config() if name == DEFAULT else os.path.join(_dir(), name + ".toml")


def of(cfgpath):
    """Name of the profile stored at `cfgpath`, None for any other file."""
    want = os.path.realpath(cfgpath)
    return next((n for n in names() if os.path.realpath(path(n)) == want), None)


def active():
    try:
        with open(_active_file(), encoding="utf-8") as f:
            name = f.read().strip()
    except (OSError, UnicodeDecodeError):
        return DEFAULT
    return name if name in names() else DEFAULT


def activate(name):
    tmp = _active_file() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(name + "\n")
    os.replace(tmp, _active_file())


def create(name, text):
    """New profile with the given TOML text. ValueError explains a name that cannot be used."""
    if not valid(name):
        raise ValueError("Use 1 to 30 letters, digits, spaces, - or _.")
    if name.lower() in [n.lower() for n in names()]:
        raise ValueError("There is already a profile with this name.")
    os.makedirs(_dir(), exist_ok=True)
    with open(path(name), "x", encoding="utf-8") as f:
        f.write(text)


def delete(name):
    """The file stays as <name>.toml.bak."""
    if name == DEFAULT:
        raise ValueError("The Default profile cannot be deleted.")
    os.replace(path(name), path(name) + ".bak")
    if active() != name:
        activate(active())


def reset(template):
    """Default profile = bundled configuration again; the previous one stays as .bak."""
    p = path(DEFAULT)
    if os.path.exists(p):
        shutil.copy2(p, p + ".bak")
    shutil.copyfile(template, p)
    import firstrun
    firstrun.refresh_config(p, template)         # unedited again: follows the next bundled default


def selftest():
    import tempfile
    saved = paths.default_config
    ok = True
    with tempfile.TemporaryDirectory() as d:
        paths.default_config = lambda: os.path.join(d, "config.toml")
        try:
            tpl = os.path.join(d, "template")
            for f, t in ((tpl, "a = 1\n"), (path(DEFAULT), "a = 2\n")):
                with open(f, "w") as h:
                    h.write(t)
            ok = active() == DEFAULT and paths.config_path() == path(DEFAULT)
            create("Büro 1", "a = 3\n")
            for bad in ("", "../x", "a/b", ".x", "büro 1", "default", "x" * 31, "a "):
                try:
                    create(bad, "")
                    ok = False
                except ValueError:
                    pass
            activate("Büro 1")
            ok = ok and names() == [DEFAULT, "Büro 1"] and paths.config_path() == path("Büro 1")
            ok = ok and of(path("Büro 1")) == "Büro 1" and of(tpl) is None
            delete("Büro 1")
            ok = ok and names() == [DEFAULT] and active() == DEFAULT
            ok = ok and os.path.exists(path("Büro 1") + ".bak")
            reset(tpl)
            with open(path(DEFAULT)) as a, open(path(DEFAULT) + ".bak") as b:
                ok = ok and (a.read(), b.read()) == ("a = 1\n", "a = 2\n")
            ok = ok and os.path.exists(path(DEFAULT) + ".default")
        finally:
            paths.default_config = saved
    print("  profiles: names, switch, delete, reset: %s" % ("OK" if ok else "FAIL"))
    return ok
