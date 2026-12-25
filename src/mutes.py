"""mutes.py — mute switches and button LEDs inside the Stream 200 XLR.

Decoded from a capture of the Windows app with every button pressed (2026-12-25). The device has
16 mute switches: bit 0-7 = the tracks in the creator mix, bit 8-15 = the same in the audience
mix. It reports them in every telemetry frame (bytes 100-101).
"""
import struct
from collections import deque

ALL = 0xFFFF
MIC = 0x0101                             # track 0 in both mixes
LED_SPEAKER = 1 << 16                    # LED bits 0-3 = the four action buttons
OFF = 100


def device_mask(frame):
    """Mute switches the device reports."""
    return struct.unpack_from("<H", frame, OFF)[0]


def mute_frame(bit, on):
    """op 0x04 type 4: one switch per frame, like the Windows app."""
    return struct.pack("<IBBBB2I16x2I", 40, 1, 4, 0, 0, 0, 4, bit, bit if on else 0)


def led_frame(mask, idle, muted):
    """op 0x06 type 1: LEDs in `mask`; `idle` / `muted` select the two states, neither = off."""
    return struct.pack("<IBBBB6I", 32, 1, 6, 0, 0, 0, 1, mask, idle, muted, 0)


class Mutes:
    """Queue of mute and LED frames. The device loop sends one per poll, so nothing blocks."""

    def __init__(self, log=lambda *a: None):
        self.log = log
        self.queue = deque()
        self.mask = 0                    # as reported by the device
        self.mic = None                  # wanted microphone state, None = not known yet
        self.leds = {}

    def set(self, bits, on):
        self.log("DEVICE mute %04x %s", bits, "on" if on else "off")
        for i in range(16):
            if bits >> i & 1:
                self.queue.append(mute_frame(1 << i, on))

    def follow_mic(self, muted):
        """Bring the device's own microphone tracks in line with the PC side."""
        if muted == self.mic:
            return
        self.mic = muted
        if muted or self.mask != ALL:    # "everything muted" stays until it is switched off
            self.set(MIC, muted)

    def toggle_all(self):
        """The speaker button: every track in both mixes. A muted microphone stays muted."""
        if self.mask == ALL:
            self.set(ALL & ~MIC if self.mic else ALL, False)
        else:
            self.set(ALL, True)

    def lane(self, track):
        """Where the track is muted: 0 nowhere, 1 creator mix, 2 audience mix, 3 both. Pressing a
        knob mutes its track in the selected mix only; the device does that by itself."""
        return (self.mask >> track & 1) | (self.mask >> (8 + track) & 1) << 1

    def light(self, mask, idle, muted):
        want = (idle & mask, muted & mask)
        if self.leds.get(mask) != want:
            self.leds[mask] = want
            self.queue.append(led_frame(mask, *want))

    def pump(self, tr, seq, next_seq):
        """Send one waiting frame. Returns the next seq."""
        if not self.queue:
            return seq
        b = bytearray(self.queue.popleft())
        b[6] = seq
        tr.write(bytes(b))
        a = tr.read_in(512)
        if not a or len(a) < 7 or a[5] != b[5] | 0x80 or a[6] != seq:
            self.log("DEVICE op%02x not acknowledged", b[5])
        return next_seq(seq)


def selftest():
    m = Mutes()
    m.follow_mic(False)
    m.follow_mic(True)
    ok = [struct.unpack_from("<2I", f, 32) for f in m.queue] == [(1, 0), (256, 0), (1, 1), (256, 256)]
    ok = ok and mute_frame(0x8000, True).hex() == (
        "2800000001040000" "0000000004000000" + "00" * 16 + "0080000000800000")
    ok = ok and led_frame(LED_SPEAKER, LED_SPEAKER, 0).hex() == (
        "2000000001060000" "0000000001000000" "0000010000000100" "0000000000000000")
    m.queue.clear()
    m.mask = 0x2030
    ok = ok and [m.lane(t) for t in (3, 4, 5)] == [0, 1, 3]
    m.mask = ALL
    m.toggle_all()                       # microphone stays muted
    ok = ok and len(m.queue) == 14
    m.queue.clear()
    m.follow_mic(False)                  # everything is muted: no single release
    ok = ok and not m.queue
    m.toggle_all()
    ok = ok and len(m.queue) == 16 and device_mask(bytes(100) + b"\xff\xff\0\0") == ALL
    print("  mutes: device switches, LEDs, speaker button: %s" % ("OK" if ok else "FAIL"))
    return ok
