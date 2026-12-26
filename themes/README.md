# themes/ — looks for the windows

One file per theme. Your own ones go to `~/.config/hercules-stream/themes/`, for example `forest.toml`:

```toml
name = "Forest"
shape = "round"            # round, square, pixel or classic (the plain tables of "Retro")
radius = 8                 # only for round: 0 to 13
background = "topo"        # matching display background: a name from backgrounds/

[colors]
window = "#101c14"         # behind the device
panel  = "#1a2a20"         # behind the settings
text   = "#e6f2ea"
accent = "#4caf72"         # what is selected, main buttons
```

The other colours are mixed from these four. To set them yourself, add `field`, `line`, `muted`, `link`, `ok`,
`bad`, `warn`, `device` or `accent_text`. Open the editor again to see a new file in the list. A file with a
mistake is left out, the reason is printed in the terminal.
