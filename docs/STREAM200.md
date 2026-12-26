# Hercules Stream 200 XLR

USB `06f8:e054` (sibling `e055`). Audio is a standard 10-channel USB sound card; control runs over
vendor interface 3, alternate setting 1: bulk OUT `0x01`, bulk IN `0x81`, no checksum. The daemon sends
the start-up configuration captured from the Windows app, then polls the telemetry (op 0x01, 104-byte
reply) 50 times a second.

While no device is attached the daemon waits for it; after a replug it sends the configuration again.
A device that was just plugged in acknowledges display frames while it is still starting, but keeps its
factory picture. So the daemon waits until 8 s after plugging in (`SETTLE_S`, not measured exactly).

## On-device mixer (`hw:` lanes, hardware-verified 2026-12-25)

The device mixes 8 tracks itself into two mixes: **creator** (what you hear) and **audience** (the
stream). Its Creator/Audience button selects which mix the knobs change and which one the headphones
play. The host only assigns tracks to knobs.

- **Tracks:** 0 microphone, 1 line in, 2 optical, 3 system, 4 game, 5 chat, 6 music, 7 aux; 8 = supplied by the PC (a program), 9 = unused knob: the
  device then draws neither icon, label nor bars above it.
- **Levels in the telemetry:** 8 × f32 (0..10000) at byte 16 (creator) and byte 48 (audience).
- **Assignment:** op-0x05 type 2, bytes 20–23 = track per knob (`Transport.assign_tracks`), sent at
  start and on a page change.
- **Playback channels:** AUX0/1 system, 2/3 game, 4/5 chat, 6/7 music, 8/9 aux.
- **Capture channels:** AUX0/1 audience mix, 2/3 creator mix, 4/5 microphone, 6/7 line in, 8/9 aux.

A `hw:<track>` lane never touches a PipeWire volume. `mute:hw:mic` mutes only `Hercules_XLR_Pure`,
the microphone source for other apps. `src/xlr_source.py` creates that source and the track outputs.
`_Zuordner` moves streams listed in `[stream200] routes` and re-checks each for 15 s, because Discord
was seen falling back to the default output. Moving a stream twice within ~0.1 s also causes that.

## Telemetry map

104-byte reply to op 0x01, from captures and tests on the device. Tables in `src/stream200.py`.

- byte 12: 0 = speaker (mute), 1 = page, 2 = creator/audience, 3 = link
- byte 13 bits 0–3 = action buttons 1–4; byte 14 bits 0–3 = knob pushes 1–4
- bytes 16–47 / 48–79 = creator / audience level per track, float 0..10000
- byte 80 = headphone dial (float 0..10000); bytes 84–91 = knobs 1–4, 16-bit counters
- byte 97 bit 0 = selected mix: 1 creator, 0 audience
- bytes 100–101 = active mute switches (see below)

Creator/audience, link and the knob push work inside the device without any command from the host. A
knob push mutes its track in the selected mix only (seen: knob 4 = Game set 0x0010, knob 3 = Chat 0x0020,
creator selected). The display shows that on the bars of this mix.

## Mutes and LEDs (`src/mutes.py`)

- **op 0x04 type 4:** byte 32 = switch, byte 36 = the same bit to mute or 0 to release. Bits 0–7 = tracks
  in the creator mix, 8–15 = tracks in the audience mix. The Windows app sends one switch per frame.
- **op 0x04 type 2:** level in dB (float, byte 28) for the bit in byte 24, same bits as above. dB =
  40.28 * log10(percent / 100), from the crossfader of the Windows app; the telemetry then reports that percentage.
- **op 0x06 type 1:** button LEDs: bytes 16 / 20 / 24 = mask / normal / muted. Bits 0–3 = action buttons,
  16 = speaker. Bit 15 is set by the Windows app at start, meaning unknown.
- **op 0x05 type 0x20:** level of a knob whose sound is not a device track: byte 16 = knob, 40 = mix (the
  Windows app only sends 1), 60 / 64 = left / right, 0..100. Sent about every 90 ms by the Windows app.
  Here -60..0 dB is mapped to 0..100; the scale of the Windows app is unknown.
- **op 0x05 type 0x40:** volume mark of such a knob, byte 68: 0..10000.

## Display

`src/panel.py` draws it, `src/sm200.py` builds the frames. The firmware lays out icons, labels and bars
on top of the background and moves the bars itself; its button row covers the lower edge of the picture.
Without our elements it shows its factory set (MIC, MUSIC, CHAT, GAME).

- **op 0x08, background:** 1024-byte BGRA palette + 480×272 pixels, 8 bit each. Sent twice, between
  control frames copied from the capture, before the audio start-up packets.
- **op 0x07, 2048 bytes, icon:** 1024-byte BGRA palette + 32×32 pixels, 8 bit each. Alpha works.
- **op 0x07, 944 bytes, label:** 64-byte BGRA palette (16 colours) + 110×16 pixels, 4 bit each, high
  nibble first.
- Byte 12: 10 / 6 = icon / label of the knob row, 9 / 5 = icon / label of the button row. Byte 16 =
  position 0–3.
- **op 0x05 type 0x0c, bar colours:** byte 16 = position, 40 = mix (1 creator, 2 audience), then BGR0
  colours: 44 bar background, 48 and 52 bar, 56 marker.
- Every frame is acknowledged with op | 0x80 and the same sequence number.
- Open: which of the two bar colours is at the top, the meaning of the control frames (op 0x06 type 2
  with value 100 may be the brightness).
