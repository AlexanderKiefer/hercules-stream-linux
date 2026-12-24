"""Create the measured Stream 200 XLR microphone source (AUX4/AUX5 only).

Only invoked by the Stream 200 daemon. Never changes default source, USB state,
other modules or existing sources. Repeated starts are safe.
"""
import subprocess

SOURCE_NAME = "Hercules_XLR_Pure"
SOURCE_PREFIX = "alsa_loopback_device.alsa_input.usb-Hercules_"


def _run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=8)


def ensure_xlr_pure():
    try:
        r = _run("pactl", "list", "short", "sources")
        if r.returncode:
            print("XLR Pure: pactl unavailable: " + r.stderr.strip())
            return False
        sources = [parts[1] for line in r.stdout.splitlines()
                   if len(parts := line.split("\t")) >= 2]
        masters = [s for s in sources if s.startswith(SOURCE_PREFIX)
                   and ".multichannel-input" in s and not s.endswith(".monitor")]
        if len(masters) != 1:
            print("XLR Pure: expected one Hercules multichannel source, got %d; skipped" % len(masters))
            return False
        master = masters[0]
        # Do not replace a user's existing source or risk creating a duplicate.
        if SOURCE_NAME in sources:
            # Confirm its module arguments before treating it as ours.
            modules = _run("pactl", "list", "modules", "short")
            expected = ("master_channel_map=aux4,aux5", "channel_map=aux4,aux5", "remix=no")
            good = (modules.returncode == 0 and any(
                "module-remap-source" in ln and "source_name="+SOURCE_NAME in ln
                and "master="+master in ln and all(k in ln for k in expected)
                for ln in modules.stdout.splitlines()))
            if not good:
                print("XLR Pure: existing source has unverified mapping; leaving it untouched")
            return good
        args = ["pactl", "load-module", "module-remap-source",
                "master=" + master,
                "source_name=" + SOURCE_NAME,
                "channels=2", "master_channel_map=aux4,aux5",
                "channel_map=aux4,aux5", "remix=no",
                "source_properties=device.description=" + SOURCE_NAME]
        r = _run(*args)
        if r.returncode:
            print("XLR Pure: failed to create source: " + r.stderr.strip())
            return False
        print("XLR Pure: created %s (AUX4/AUX5, module %s)" % (SOURCE_NAME, r.stdout.strip()))
        return True
    except (OSError, subprocess.TimeoutExpired) as exc:
        print("XLR Pure: " + str(exc))
        return False
