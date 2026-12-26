# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

<!-- Release flow: accumulate entries under [Unreleased]; at release time rename it to
     "## [X.Y.Z] - YYYY-MM-DD" and tag vX.Y.Z. The release workflow pulls that section
     into the GitHub release notes automatically (packaging/changelog-section.sh). -->

## [Unreleased]

## [1.4.0] - 2026-12-26

### Added
- **New editor:** the device is shown as a picture. Click a knob, a button or a page to set it up.
- **Themes** for the windows: Night, Round, Square, Pixel, Ocean, Synthwave, Light, Contrast and Retro, which is
  the look used so far. A theme is a small text file, you can add your own (`themes/README.md`).
- **12 display backgrounds** to choose from. A new theme also sets its matching background, unless you use
  your own picture or colour. A background brings bar colours that go with it.
- Icons and colours are chosen from pictures, help texts are behind a question mark.
- **More button actions**, chosen from fields with a symbol: hold to mute (or to talk), solo, volume steps, set
  the levels of several tracks at once, media keys, play a sound, open a website, file or program, keyboard
  shortcuts and changing the profile. One whole mix (creator or audience), Line In and Optical can be muted too.
- Drag a knob or button in the picture onto another one to swap them, also on another page. With Ctrl it is copied.
  Sources and actions can be dragged onto the picture as well.
- **Five more languages:** French, Spanish, Brazilian Portuguese, Italian and Polish. They were translated with the
  help of AI, corrections are welcome (`languages/README.md`).
- Settings: a switch brings the start message with the sound settings back.
- **Streamer mode**, the padlock at the bottom left of the editor: only the picture of the device stays and shows
  levels, volumes and mutes live. Buttons can be pressed, knobs pushed and turned (wheel or drag) with the mouse.
  Creator/Audience and Link choose there which mix the knobs of the window change; what you hear stays as set on
  the device. The next start opens the window the same way. Not in the Retro theme.
- **The window opens when the software starts**, also at login. Closing it leaves the software in the tray. Starting the
  software a second time shows the window again.
- **Always in front**: a new setting keeps the window above all others, except the start message and the update window.
- The editor suggests a name and an icon that fit the chosen source or action.

### Changed
- Many level changes in a row no longer pile up: only the latest one is sent to the device.
- A new page starts empty, without Master on the first knob.
- Programs started by a button no longer get the environment of the AppImage.

### Fixed
- The editor did not open when another version of the software was already running.
- An editor still open after quitting lost its pictures and could not be closed any more. Quit now closes it too and
  offers to save first.
- After changing the language, the editor could be opened a second time.
- Many pages or long page names no longer push buttons out of the window.
- The connection state in the editor stopped changing after a list was open for more than a second.

## [1.3.1] - 2026-12-26

### Added
- **Update window:** when the automatic search finds a new version, a window offers Update now, Not now
  and Skip this version. It loads the update and can restart the software.
- The search starts 3 seconds after the start or after switching it on, before it was 20.
- The editor shows an update button, and the About page has "Check for updates".

### Changed
- The AppImage has no version in its name any more, so the name stays right after an update. The version is in
  the tray menu and on the About page.

### Fixed
- A downloaded update is only used if its checksum is right.
- Restart from the tray menu starts the updated file, not the older installed copy.
- After an update the open editor changes to the new version too. Before, the old window stayed and a
  second one opened behind it.
- There is only one editor window: opening it again brings it to the front.

## [1.3.0] - 2026-12-26

First version for the Stream 200 XLR. How to use it: [Quick guide](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/blob/master/docs/GUIDE.md),
[Kurzanleitung](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/blob/master/docs/ANLEITUNG.md).

### Known limits
- Tested on SteamOS only. Reports from other distributions are welcome.
- Not tested: whether others in Discord still hear you while the speaker button is on. Use the microphone
  mute button (Mute XLR) to mute yourself.
- Line in, optical, music and aux on a knob are not tested.
- There is no ready-made input with only the audience mix yet, for example for OBS.

### Changed
- **The project now supports only the Stream 200 XLR** and is called Hercules Stream 200 XLR Linux Integration.
  For a Stream 100 use the original project, cont1nuity/hercules-stream-linux.
- One config template, `config.example.toml`. The `[features] stream200` switch is no longer needed.
- Start at login is off until you enable it in the tray menu.
- The update check looks at this repository, not at the original project.

### Added
- **The display shows your configuration:** background (`[ui] background`, colour or picture), icons,
  names and bar colours of each page. A display problem never stops the audio part.
- **Muted knobs turn grey on the display** and their level bars go dark, also when muted elsewhere.
- **Page and speaker button work.** Page turns the page, the speaker button mutes all tracks in the
  device (`mute:all`). The button LEDs show what is muted.
- **Muting the microphone also mutes it inside the device**, in both mixes.
- New lane `hw:optical`.
- **Profiles** in the editor. "Default" always exists and can be reset to the original settings; other
  profiles start as a copy.
- **Language:** English (default) or German for the editor, tray menu and terminal, chosen in the editor.
- **Quick guide** in English and German, linked in the README and on the About page.
- A window at the start tells which output and input to select and opens the quick guide. It comes until you
  tick "Do not show this again".
- **About** page with version, links and licences; the editor window has the program icon.
- An icon that cannot be read, or a missing `rsvg-convert`, leaves only that icon empty. A broken
  background picture gives a plain background.
- The editor has a button to choose a background picture.
- The editor and the tray menu show whether the Hercules is connected.
- After plugging in, the software waits until the device has started (8 s) before it draws the display;
  before, the factory picture could stay.
- **Changes in the editor appear on the device at once.** Save keeps them; "Apply & Restart" is gone.
- The display shows a track muted by pressing its knob: on the bars of the mix it is muted in.
- Bars have a green background by default.
- The editor explains which size and format a background picture should have.
- **Editor:** the preview is smooth and shows the bars like the device does. Settings without any
  effect and the scroll bars are gone.
- **Level bars for programs** (browser, media player, default output) on the display.
- **The Stream 200 XLR can be unplugged and plugged back in** while the program runs, and the program
  can start without it. The tray icon is now available for it too.
- **Stream 200 XLR: the four knobs drive the mixer inside the device.** New `hw:<track>` lanes
  (`mic`, `linein`, `system`, `game`, `chat`, `music`, `aux`); defaults are microphone monitoring,
  System, Discord and Game. The console shows both mixes (creator / audience).
- **Stream 200 XLR: one output per device track** (`Hercules_System`, `_Game`, `_Chat`, `_Music`,
  `_Aux`). Discord and game streams are moved to theirs automatically (`[stream200] routes`). The
  default output is never changed.

### Fixed
- The update check offers the finished version to users of a beta (1.3.0-beta.3 -> 1.3.0).
- The config editor no longer drops `[stream200] routes` when saving.
- Turning or pushing knob 1 no longer mutes the microphone for other apps; it only sets the
  device's own monitoring.
- An edited `config.toml` is no longer replaced by the bundled default at every start.
- The 200 XLR's audio nodes are found by USB ID and channel count instead of SteamOS node names, and
  `pactl` output is always read untranslated.

## [1.2.5] - 2026-06-27

### Fixed
- **"Update available — install now" now actually updates in place.** Clicking it only performed an
  in-place update when `appimageupdatetool`/`AppImageUpdate` happened to be installed; without that
  tool it silently fell back to opening the Releases page (often an unnoticed background browser tab),
  so the advertised tray auto-update never happened for most users. The tray now self-updates in pure
  Python when the tool is absent: `download_latest_appimage` resolves the latest release's `*.AppImage`
  asset via the GitHub API, downloads it off the dbus loop in a worker thread, and atomically
  `os.replace`s it over `$APPIMAGE` (reusing the bundled certifi/`SSL_CERT_FILE` TLS path from 1.2.4).
  The AppImageUpdate hand-off is kept for anyone who has the tool (zsync delta), and any failure or
  no-newer-version still falls back to the Releases page. The new version applies on next launch;
  there is no auto-restart (the daemon spawns the tray, so re-exec would collide with it).

## [1.2.4] - 2026-06-26

### Fixed
- **Tray update check died with `CERTIFICATE_VERIFY_FAILED` on hosts without a system CA store** —
  the bundled manylinux CPython ships no CA bundle, so the HTTPS release check (added in 1.2.1/1.2.2)
  could never verify a certificate on a clean distro and the update notice never fired. The AppImage
  now bundles `certifi` and `AppRun` exports `SSL_CERT_FILE` pointed at the in-mount `cacert.pem`
  (a host-set `SSL_CERT_FILE` still wins), making the update check work self-contained on any distro.

## [1.2.3] - 2026-06-25

### Fixed
- **VU bar could stick on the wrong source (or go flat) after a lane lost its match** —
  `rebind_meter` failed to release a lane's meter when its target became `None` (a dedup guard
  matched `None == meter_pending`), so the lane kept its previous tap — usually the default-sink
  monitor (the master mix on the wrong bar) or a now-dead stream. Latent since the first release;
  surfaced under heavy lane churn (e.g. a virtual-audio-cable moving streams, or page switching).

### Changed
- **Metering re-sync is event-driven instead of a fixed 2 s `pactl` poll.** Per-lane OS reads are
  batched into one snapshot per sync; the re-sync is driven by `pactl subscribe` (the periodic poll
  is demoted to a 60 s safety net), and event-driven re-syncs are throttled to ≤1 per 3 s so a stream
  start/stop storm coalesces instead of spawning a snapshot apiece. The subscribe handler reacts only
  to sink-input/source and default sink/source changes — it **ignores client/link churn**, so the
  daemon can't be amplified into hammering `pactl` when another tool floods the graph with short-lived
  clients; it now drips ~0.07 `pactl`/s while idle (one snapshot per safety-net tick).
  (Hardens against a host-side WirePlumber per-client resource leak.)

## [1.2.2] - 2026-06-25

### Fixed
- **Startup update check could miss a release** — the check fired exactly once at tray boot and
  silently swallowed any failure, so if the network wasn't ready at that instant (login/resume race)
  the notification never appeared for the life of the daemon (days, for the hotplug daemon). It now
  waits a short settle delay, retries on failure (logging the reason to `tray.err` instead of
  vanishing), and re-checks periodically so a release published while the daemon idles still
  surfaces — each newer version announced once per session.

### Changed
- **README** now documents that one-click *in-place* updates require
  [AppImageUpdate](https://github.com/AppImageCommunity/AppImageUpdate) on `PATH` (otherwise the
  tray/notification just open the Releases page to download manually), how to install it, and why
  it isn't bundled.

## [1.2.1] - 2026-06-25

### Fixed
- **VU meter could go permanently flat for a lane** — meters are `parec` taps that are only
  respawned when a lane's binding *key* changes. App lanes self-heal because their sink-input
  index churns, but a device lane (mic → `@DEFAULT_SOURCE@`, master → `@DEFAULT_MONITOR@`) has a
  key that never changes, so if its tap ever died — e.g. the source was momentarily unresolved
  when the tap was spawned (observed with a virtual-audio-cable reconfiguring the default
  source) — it was never detected, reaped, or respawned and read silence forever. The 2 s
  re-sync now checks each tap's liveness (`Meter.dead()`) and drops a dead binding so it gets
  respawned; this also reaps the orphaned `parec` and recovers any stale app tap.

## [1.2.0] - 2026-06-24

### Added
- **Config hot-reload** — editing `config.toml` (by hand or via the config editor) now applies
  live without a restart: the daemon watches the file's mtime (on the existing 1 Hz off-cadence
  poll) and, on change, rebuilds the config and bounces the device session (brief panel blink; the
  process, tray, and lock survive). A broken edit (bad TOML, no `[[pages]]`) is rejected and the
  running config kept.

## [1.1.2] - 2026-06-23

### Added
- **Update notification** — on startup the tray checks GitHub for a newer release (AppImage runs
  only) without using the API (a `HEAD` on `/releases/latest`, no token/rate-limit) and, if one
  exists, shows a desktop notification and relabels its menu item to "Update available: vX.Y.Z".
  Toggle it via the tray's **Check for updates automatically** checkmark or `[ui] check_updates`
  (default on) on the config editor's Display tab.

## [1.1.1] - 2026-06-23

### Added
- **AppImage auto-update** — the AppImage embeds update-information for the GitHub-releases zsync
  transport and ships a `.zsync` asset, so `AppImageUpdate` / `appimageupdatetool` delta-updates
  it in place from the latest release. The tray gains a **Check for updates…** item (AppImage runs
  only) that invokes the updater if installed, else opens the Releases page. Takes effect for
  releases built from this version onward.

## [1.1.0] - 2026-06-23

### Added
- **Device-less tray idle + bidirectional hotplug** — with no device attached the daemon idles
  in the tray with all functionality off (no audio worker / input / metering / lane matching);
  it brings a full session up on attach, tears it down on removal, and resumes on replug.
- **Greyed tray icon while idle** — the tray icon dims while no device is served and returns to
  normal once a session is active.
- **Crash logging** — `faulthandler` dumps every thread's stack to `logs/crash.log` on a fatal
  signal, so a C-level abort self-records instead of dying silently.

### Fixed
- **Surprise removal no longer aborts the process** — an isochronous write to a just-removed
  device made pyusb feed libusb a negative iso-packet count, triggering an uncatchable `SIGABRT`.
  `Scheduler.send` now gates every isoc write on the device's usbfs node still existing.
- A device-session error now drops to tray idle instead of killing the daemon.

### Changed
- Removed the tray on/off toggle from the config editor (the `tray` key stays in `config.toml`
  and is still honored).
- Documentation restructured into per-component sub-docs under `docs/` (`PROTOCOL`, `CODECS`,
  `DEVICE-IO`, `DAEMON`, `STREAM200`) with a slimmed CLAUDE.md hub and a `src/` module map.

## [1.0.0] - 2026-06-22

First release. Full support for the Hercules **Stream 100** (USB `06f8:e053`),
reverse-engineered from the Windows *Hercules Stream Control* app.

### Added
- **Input** — 4 encoders (turn + push-to-mute) and 4 action buttons decoded from the
  HID stream, with multi-page navigation.
- **LCD panel (480×272)** — backgrounds, 32×32 icons, text labels, per-lane VU bars,
  volume arcs, brightness, and channel LED states; every frame built from intent and
  CRC-gated before send.
- **Audio** — per-app PipeWire volume/mute driven by the knobs (OS-authoritative:
  set → read back → display, capped at 100%); read-only per-lane VU metering via `parec`
  taps with instant-attack/hold/fall ballistics.
- **Pages & lanes** — configurable `[[pages]]` with lane match strings (`default`, `mic`,
  app names, `|` alternatives, aliases), icons (built-in 18-icon set or any image by path),
  labels, and per-lane colors/gradients.
- **Graphical config editor** (`src/configui.py`) — live 480×272 preview, per-page
  lane/button editing, icon/match/color pickers, comment-preserving TOML save, and
  Apply & Restart.
- **System integration** — system tray (SNI/DBusMenu), login autostart (opt-out),
  single-instance lock, and a first-run udev/setup flow.
- **AppImage packaging** — self-contained build (bundled CPython + deps) via
  `packaging/build-appimage.sh`, published automatically on tagged releases.
- **Stream 200 XLR** (`06f8:e054`) — experimental backend behind a feature flag
  (off by default): telemetry-driven audio control; on-panel display not yet implemented.

[Unreleased]: https://github.com/cont1nuity/hercules-stream-linux/compare/v1.1.2...HEAD
[1.1.2]: https://github.com/cont1nuity/hercules-stream-linux/compare/v1.1.1...v1.1.2
[1.1.1]: https://github.com/cont1nuity/hercules-stream-linux/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/cont1nuity/hercules-stream-linux/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/cont1nuity/hercules-stream-linux/releases/tag/v1.0.0
