# CLAUDE.md

Guidance for contributors and for Claude Code.

Hercules Stream 200 XLR Linux Integration: Linux software for the Hercules Stream 200 XLR (USB `06f8:e054`, sibling
`e055`). Forked from cont1nuity/hercules-stream-linux; Stream 100 support was removed on purpose
because it cannot be tested here. The last state with it is commit `5deace8`.

## Rules

- **Don't guess protocol bytes.** Send only what was decoded, measured on the device, or taken
  verbatim from a capture of the Windows app.
- **Never change system audio as a side effect.** No change of the default output or input. Volumes
  change only because the user turned a knob, never above 100%. Tests restore what they touch.
- **The device does the mixing.** `hw:` lanes must not touch PipeWire volumes.
- **Nothing in the poll loop may block.** `pactl` calls belong in the worker threads.
- One instance owns the device (lock in `$XDG_RUNTIME_DIR`).
- File locations come from `src/paths.py`.

## Commands

```bash
./setup.sh && ./start.sh             # source checkout
python3 src/ui.py --selftest         # offline checks incl. audio.py and stream200.py
python3 src/sm200.py                 # display frame builder
python3 src/tray.py --selftest       # tray, self-install, updates
python3 src/features.py              # build overrides
python3 src/audio.py list            # playing streams and their names
python3 src/stream200.py info        # USB interfaces and telemetry (daemon must not run)
packaging/build-appimage.sh [VERSION]
```

The selftests need no device. Anything touching sound, USB or the panel needs a test on hardware;
record the result in [docs/STATUS.md](docs/STATUS.md).

Docs: [src/README.md](src/README.md) (modules), [docs/STREAM200.md](docs/STREAM200.md) (device and
protocol), [docs/RUNTIME.md](docs/RUNTIME.md) (packaging, start, tray, editor).
