# Configuration

Use the editor (tray icon, or `python3 src/configui.py`) or edit the file:
`~/.config/hercules-stream/config.toml`, in a source checkout `config.toml`. Restart the program after editing the file by hand.

The editor can keep several **profiles**. "Default" is always there and can be reset to the original
settings. A new profile starts as a copy. Changes appear on the device while
you edit; **Save** keeps them. Choosing a profile uses it at once.
The language is chosen at the bottom of the editor: English, German, French, Spanish, Brazilian Portuguese, Italian or
Polish. All but English and German still need a check by native speakers, see [languages](../languages/README.md).

- `lanes`: what the four knobs control. `hw:mic`, `hw:linein`, `hw:optical`, `hw:system`, `hw:game`, `hw:chat`,
  `hw:music`, `hw:aux` are tracks inside the device. An app name (`"spotify"`, `"vlc|mpv"`),
  `"browser"`, `"game"`, `"default"` or `"mic"` is controlled through PipeWire instead.
- `icons`, `labels`, `colors`, `button_icons`, `button_labels`: what the display shows per page.
  `[ui] background` is a colour, a name from [backgrounds](../backgrounds/README.md) or the path of a picture. 480×272 pixels fit exactly, other sizes are scaled
  to fill and cut at the edges; PNG, JPG, WebP, BMP or GIF, shown with 256 colours.
- `buttons`: `mute:<lane>`, `page:next|prev|<n>`, `cmd:<shell>`, `none`.
- `[stream200] routes`: which programs move to which track.

`python3 src/audio.py list` shows the names of the programs that are playing. Once you edit the file,
updates no longer replace it.
