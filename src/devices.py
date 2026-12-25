"""The supported USB devices and their detection.

Transport constants (interfaces, endpoints, packet sizes) belong in stream200.py, not here.
"""
from collections import namedtuple

VID = 0x06F8

Device = namedtuple("Device", "name vid pid")

SUPPORTED = (
    Device("Hercules Stream 200 XLR", VID, 0xE054),
    # e055 = undocumented sibling (HSM02); same vendor transport as e054 per the RE captures.
    Device("Hercules Stream 200 XLR (HSM02)", VID, 0xE055),
)


def _find():
    """usbdev.find (honors the AppImage bundled-libusb pin); imported lazily so this module
    is importable without pyusb (e.g. for the offline selftests)."""
    import usbdev
    return usbdev.find


def detect(find=None):
    """Return the Device descriptor for the first supported unit currently attached, or None.

    `find` is injectable for tests; defaults to usbdev.find."""
    if find is None:
        find = _find()
    for d in SUPPORTED:
        try:
            if find(idVendor=d.vid, idProduct=d.pid) is not None:
                return d
        except Exception:
            # A backend hiccup for one id must not hide a different attached device.
            continue
    return None
