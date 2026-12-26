# Hercules Stream 200 XLR Linux Integration

Linux software for the **Hercules Stream 200 XLR** (USB `06f8:e054`). Unofficial project, not
affiliated with Hercules or Guillemot.

The Stream 200 XLR mixes its audio itself. This software gives it the configuration it needs,
creates one PipeWire output per mixer track and moves your programs to the right one.

![Streamer mode: the device in the window, with live levels](docs/images/streamer-mode.png)

*Streamer mode: live levels, and the device can be used with the mouse.*

![Settings: click a knob or button in the picture to set it up](docs/images/settings.png)

*Settings: click a knob, a button or a page in the picture to set it up. The program speaks seven languages.*

**How to use it:** [Quick guide](docs/GUIDE.md) · [Kurzanleitung (Deutsch)](docs/ANLEITUNG.md)

## What works

| Knob (default) | Controls |
|---|---|
| 1 | How loud you hear your own microphone. Other programs keep receiving it, even at 0. |
| 2 | System sound |
| 3 | Discord |
| 4 | Games (Wine/Proton, Steam, gamescope) |

- **Two mixes:** *Creator* is what you hear, *Audience* is what your stream gets. The button on the
  device selects which one the knobs change and the headphones play.
- **Automatic routing:** Discord and games go to their own output when they start.
- **Microphone source** `Hercules_XLR_Pure`: only the XLR microphone, no game or system sound.
- **Editor** with a picture of the device to click on and [themes](themes/README.md).
- **Streamer mode:** the window shows only the device, live, and you can use it with the mouse.
- **Display:** your own background, icons, names and bar colours; the device moves the level bars.
- **Buttons:** page turns the page, the speaker button mutes every track in the device, link and
  creator/audience keep their built-in function. Muting the microphone also mutes it inside the device.
- Your default output is never changed by the software.
- Unplugging and plugging the device back in, system tray icon, graphical config editor.

## What does not work yet

- **Display brightness:** set with the button on the back of the device (three steps), not by the software.
- Tested on SteamOS only. Other distributions with PipeWire should work, reports are welcome.

## Planned

- Plugins: OBS (scenes, recording, stream) and Discord
- Microphone settings of the device (microphone type, gain, effects)

## Setup

### AppImage

Download the AppImage from [Releases](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/releases/latest).

```sh
chmod +x Hercules-Stream-200-XLR-Linux-x86_64.AppImage
./Hercules-Stream-200-XLR-Linux-x86_64.AppImage
```

The first start offers to install what is missing: `pactl`/`parec`, a config file and the udev rule
that lets your user access the device. On SteamOS the rule needs a password for `sudo` and can be
lost with a large system update; start the program again to reinstall it.

### From source

Python 3.9+, `libusb-1.0`, PipeWire with `pactl`/`parec`, and `rsvg-convert` for the icons.

```sh
./setup.sh     # Python environment, udev rule, config.toml
./start.sh
```

### Sound settings

1. Select **Hercules_System** as output device.
2. Select **Hercules_XLR_Pure** as input device and as microphone in Discord. The *Multichannel* input
   that Linux may choose by itself carries the stream mix, not only the microphone.

If neither appears, select the *Multichannel* or *Pro Audio* profile for the Hercules in the sound
settings and restart the program.

## Configuration

Use the editor (tray icon, or `python3 src/configui.py`) or edit the file:
`~/.config/hercules-stream/config.toml`, in a source checkout `config.toml`. Restart the program after editing the file by hand.

The editor can keep several **profiles**. "Default" is always there and can be reset to the original
settings. A new profile starts as a copy. Changes appear on the device while
you edit; **Save** keeps them. Choosing a profile uses it at once.
The language is chosen at the bottom of the editor: English, German, French, Spanish, Brazilian Portuguese, Italian or
Polish. All but English and German still need a check by native speakers, see [languages](languages/README.md).

- `lanes`: what the four knobs control. `hw:mic`, `hw:linein`, `hw:optical`, `hw:system`, `hw:game`, `hw:chat`,
  `hw:music`, `hw:aux` are tracks inside the device. An app name (`"spotify"`, `"vlc|mpv"`),
  `"browser"`, `"game"`, `"default"` or `"mic"` is controlled through PipeWire instead.
- `icons`, `labels`, `colors`, `button_icons`, `button_labels`: what the display shows per page.
  `[ui] background` is a colour, a name from [backgrounds](backgrounds/README.md) or the path of a picture. 480×272 pixels fit exactly, other sizes are scaled
  to fill and cut at the edges; PNG, JPG, WebP, BMP or GIF, shown with 256 colours.
- `buttons`: `mute:<lane>`, `page:next|prev|<n>`, `cmd:<shell>`, `none`.
- `[stream200] routes`: which programs move to which track.

`python3 src/audio.py list` shows the names of the programs that are playing. Once you edit the file,
updates no longer replace it.

## Problems

Start with `--debug` and look at the newest log in `~/.local/state/hercules-stream/` (source checkout:
`logs/`). Please include it when you open an issue.

## Why this project exists

I used to stream with two PCs, because there was no Linux software for the Stream 200 XLR. In daily use
that caused too much trouble: changing cables all the time, ground noise on the AUX connection and
problems with TOSLINK. So I wanted a Linux version of my own.

While researching I found [hercules-stream-linux](https://github.com/cont1nuity/hercules-stream-linux) by
cont1nuity. It did not fully support the Stream 200 XLR, but it was a very good base to build on. Thank you!

## Credits and license

Based on [hercules-stream-linux](https://github.com/cont1nuity/hercules-stream-linux) by cont1nuity,
which supports the **Hercules Stream 100**. If you have that device, use the original project.

GPL-3.0-or-later, see [LICENSE](LICENSE). The Noto Sans fonts are under the SIL Open Font License 1.1
([fonts/OFL.txt](fonts/OFL.txt)). Hercules is a trademark of Guillemot Corporation S.A.
