# Quick guide

[Deutsch](ANLEITUNG.md)

The Hercules mixes the sound itself. The software gives it its settings, sends your programs to the right
track and draws the display. Everything here describes the **Default** profile: the state after the first
start or after **Reset to default**.

## First start

1. Connect the Hercules and start the software. If something is missing, it offers to set it up.
2. In the Linux sound settings, select **Hercules_System** as output and **Hercules_XLR_Pure** as input. On
   its own, Linux often uses "Hercules Stream 200 XLR Multichannel" as input. That carries the stream mix,
   so games and system sound too, not only your microphone. A window at the start shows whether both
   are right. The tick box in it switches it off.
3. In Discord, select **Hercules_XLR_Pure** as microphone and leave the output on "Default".

After plugging in it takes about 8 seconds until the display shows your page. Without a Hercules the
software waits. The tray menu shows whether it is connected.

## Two mixes

| Mix | Who hears it | Bars on the display |
|---|---|---|
| **Creator** | you | left pair |
| **Audience** | your stream | right pair |

The **Creator / Audience** button selects the mix. The knobs change only this mix, and the headphones play
it. That way you can check what your stream hears. Switch back to Creator afterwards.

## Page 1: Main

| | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| **Knob** | Microphone | System | Discord | Games |
| **Button** | Mute XLR | Mute System | Mute Discord | Mute Game |

- **Turn a knob:** volume in the selected mix.
- **Press a knob:** mute, in the selected mix only. The bars of this mix lose their colour.
- **Press a button:** mute in both mixes. Icon and name turn grey.
- **Knob 1** sets how loud you hear yourself. Discord gets your microphone even at 0.
- **Mute XLR** switches the microphone off for everyone, Discord included.

Discord and games go to their own track when they start. Everything else runs through System.

## Page 2: Media

| | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| **Knob** | Spotify | Browser | VLC / mpv | Default output |
| **Button** | Mute Spotify | Mute Browser | free | next page |

Here the software sets the volume of the programs in Linux. That is why there is only one pair of bars, and
turning and pressing affect both mixes. A program appears once it plays sound.

## Buttons on the right

| Button | Function |
|---|---|
| Speaker | mutes all tracks in the device, press again to undo |
| Page | next page |
| Creator / Audience | selects the mix |
| Link | function of the device, the software does not change it |

**Careful:** it is not tested whether others in Discord still hear you while the speaker button is on. Use
**Mute XLR** to mute yourself safely.

Set the brightness with the button on the back (three steps).

## Changing settings

![Settings](images/settings.png)

Click the tray icon, then **Configure…**.

- Changes appear on the device at once. **Save** keeps them, **Revert** goes back to the saved state.
- **Match:** `hw:…` is a track in the device. A program name such as `spotify`, `browser` or `default` is
  controlled in Linux. Separate several names with `|`.
- **Theme** (top right) changes the look of the window; "Retro" is the plain one with tables.
- **Background:** a colour, one of the 12 supplied pictures or your own, ideally 480 × 272 pixels.
- **Profiles:** **New…** makes a copy. A profile is in use as soon as you select it.
- **Reset to default** exists only for the Default profile. The previous state stays as `config.toml.bak`.

The software starts at login only if you switch that on in the tray menu.

## Button actions

| Action | What happens |
|---|---|
| Mute source / Hold | switch a source, or only while you press (with a muted source: push to talk) |
| Solo | mutes all other tracks of the device, the next press brings them back |
| Volume / Set levels | one source louder, quieter or fixed / several tracks at once |
| Media, Sound | play / pause, change the track, play a sound file |
| Website, File, Program, Command | open or start |
| Shortcut | presses keys like a keyboard (needs access to `/dev/uinput`, SteamOS has it) |
| Page, Profile | change |

Drag in the picture to swap two knobs or two buttons, also onto another page; with **Ctrl** it is copied. Sources
and actions can be dragged from the right onto the picture.

Own icons: best a square PNG with a transparent background, shown with 32 x 32 pixels.

## Streamer mode

![Streamer mode: the device with live levels](images/streamer-mode.png)

The **padlock** at the bottom left of the picture switches the streamer mode on: all settings are hidden. The picture then shows levels, volumes and mutes live,
and clicks operate the device: press buttons, click a knob (mutes it in the selected mix), turn a knob with the wheel or
by dragging (up or right = louder). The ring around the knob shows the volume in the selected mix; the device takes it over
when you let go. Grey bars are muted. The headphone dial only works on the device.

**Creator/Audience and Link** in the window only choose what its knobs change: one mix or, with Link, both together. A small
headphone symbol marks the mix you hear; that one, the lights and the knobs of the device are only switched on the device.
Pressing Creator/Audience there switches the window too.

There is no level for Optical. A second click on the padlock brings the settings back. The Retro theme has no padlock.

The window opens when the software starts, in streamer mode or not, as you last used it. Closing it leaves the software in the tray.
Under **Settings** you can keep the window always in front.

## If something does not work

| Problem | Solution |
|---|---|
| `Hercules_System` is missing | Select the "Multichannel" or "Pro Audio" profile for the Hercules in the sound settings, restart the software |
| No sound from a program | Set its output to "Default" or `Hercules_System`, check level and mute |
| Others hear your games or themselves | Select **Hercules_XLR_Pure** as microphone instead of "Multichannel" |
| Still nobody hears you, the XLR bar stays empty in streamer mode | Open `alsamixer`, choose the Hercules with F6, press F4 and switch on every muted capture channel (space or M) |
| Nobody hears you | Check **Mute XLR** and the microphone selected in Discord |
| The display shows the factory picture | Wait 8 seconds, otherwise restart the software |
| Volumes differ after unplugging | The device forgets them without power, set them again |

If that does not help, start the software with `--debug` and report the problem with the newest log from
`~/.local/state/hercules-stream/`.

## Not tested yet

- Distributions other than SteamOS
- Line in, optical, music and aux on a knob
- There is no ready-made input with only the audience mix yet, for example for OBS
