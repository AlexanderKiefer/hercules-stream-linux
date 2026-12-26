"""Language of the visible texts: English in the code, other languages from the tables below.

The choice is one word in the file `language` next to config.toml, so it is the same for all
profiles. Without the file it is English. Log lines and command output for developers stay English.
"""
import ast
import os
import re

import paths

try:
    import tomllib
except ImportError:                              # Python 3.10
    import tomli as tomllib

LANGUAGES = {"en": "English", "de": "Deutsch", "fr": "Français", "es": "Español", "pt_BR": "Português (BR)",
             "it": "Italiano", "pl": "Polski"}
_lang = None
_tables = {}


def _file():
    return os.path.join(os.path.dirname(paths.default_config()), "language")


def language():
    global _lang
    if _lang is None:
        try:
            with open(_file(), encoding="utf-8") as fh:
                _lang = fh.read().strip()
        except (OSError, UnicodeDecodeError):
            _lang = ""
        if _lang not in LANGUAGES:
            _lang = "en"
    return _lang


def set_language(code):
    global _lang
    if code not in LANGUAGES:
        raise ValueError(code)
    os.makedirs(os.path.dirname(_file()), exist_ok=True)
    with open(_file(), "w", encoding="utf-8") as fh:
        fh.write(code + "\n")
    _lang = code


def T(text):
    """The text in the chosen language; a text without a translation stays English."""
    return table(language()).get(text, text)


def table(code):
    """{English: translation}. German is below, the others are in languages/<code>.toml."""
    if code == "de":
        return DE
    if code not in _tables:
        _tables[code] = {}
        if code != "en":
            try:
                with open(os.path.join(paths.ROOT, "languages", code + ".toml"), "rb") as fh:
                    _tables[code] = tomllib.load(fh)
            except (OSError, ValueError) as e:             # stays English
                print("language %s: %s" % (code, e))
    return _tables[code]


DE = {
    # editor
    "Profile": "Profil", "New…": "Neu…", "Delete": "Löschen",
    "Reset to default": "Auf Standard zurücksetzen",
    "New profile": "Neues Profil", "Delete profile": "Profil löschen",
    "Name (starts as a copy of what you see now):": "Name (beginnt als Kopie der jetzigen Ansicht):",
    "Save the changes to '%s' first?": "Änderungen an '%s' vorher speichern?",
    "Delete profile '%s'?": "Profil '%s' löschen?",
    "Replace the Default profile with the original settings?\n\n"
    "Your current version is kept as config.toml.bak.":
        "Das Profil Default durch die ursprünglichen Einstellungen ersetzen?\n\n"
        "Deine jetzige Version bleibt als config.toml.bak erhalten.",
    "Cannot load '%s': %s": "'%s' lässt sich nicht laden: %s",
    "Config: %s": "Datei: %s",
    "+  Add page": "+  Seite hinzufügen", "–  Delete page": "–  Seite löschen",
    "Delete page": "Seite löschen", "Delete page '%s'?": "Seite '%s' löschen?",
    "Keep at least one page.": "Mindestens eine Seite muss bleiben.",
    "Added a page (unsaved).": "Seite hinzugefügt (nicht gespeichert).",
    "Deleted a page (unsaved).": "Seite gelöscht (nicht gespeichert).",
    "Page name": "Seitenname",
    "Lanes  (encoder 1 → 4)": "Regler  (1 → 4)",
    "Action buttons  (1 → 4)": "Tasten  (1 → 4)",
    "Match (app / token)": "Quelle (Programm / Spur)", "Icon": "Symbol", "Label": "Name",
    "Colour / gradient": "Farbe / Verlauf", "Action": "Aktion",
    "Hover any column header for help. Empty action ≡ none.":
        "Hilfe: mit der Maus auf eine Überschrift zeigen. Leere Aktion = none.",
    "Which audio this encoder controls: an app-name substring (case-insensitive), or a special "
    "token — default / master (the output sink), mic (the input source), browser, game — or a|b "
    "for alternatives.":
        "Was dieser Regler steuert: ein Teil des Programmnamens (Groß/Klein egal) oder ein festes "
        "Wort – default / master (Ausgabe), mic (Aufnahme), browser, game – oder a|b für mehrere.",
    "Icon shown above the lane: pick a built-in name from the list, or click … to browse for a "
    "custom image (PNG/SVG/…).":
        "Symbol über dem Regler: aus der Liste wählen oder mit … ein eigenes Bild suchen "
        "(PNG/SVG/…).",
    "Text shown under the icon. Defaults to the match string if left blank.":
        "Text unter dem Symbol. Ohne Eingabe steht dort die Quelle.",
    "Colour of the level bars. A name, #rrggbb, or two colours like 'green, yellow' for a "
    "gradient. Click the swatch to pick from a colour wheel.":
        "Farbe der Pegelbalken. Ein Name, #rrggbb oder zwei Farben wie 'green, yellow' für einen "
        "Verlauf. Ein Klick auf das Farbfeld öffnet die Farbauswahl.",
    "Left dropdown = what the button does; right = its target. mute toggles a lane's mute "
    "(target = a match/token), cmd runs a shell command (target = the command), page switches "
    "page (target = next/prev/number). none (or a blank target) = does nothing.":
        "Links: was die Taste macht, rechts: womit. mute schaltet stumm (Ziel = Quelle), cmd führt "
        "einen Befehl aus, page wechselt die Seite (next/prev/Nummer). none oder leer = nichts.",
    "Choose a custom icon image": "Eigenes Symbol wählen", "Pick a colour": "Farbe wählen",
    "Picture…": "Bild…", "Choose a background picture": "Hintergrundbild wählen",
    "Display": "Anzeige", "Colours": "Farben",
    "Show the start message": "Startmeldung anzeigen",
    "The window with the sound settings to choose. \"Do not show this again\" there switches it off here too.":
        "Das Fenster mit den Toneinstellungen, die du wählen solltest. „Nicht mehr anzeigen“ dort schaltet es auch hier aus.",
    "Check for updates on startup": "Beim Start nach Updates suchen",
    "Background": "Hintergrund", "Bar background": "Balken-Hintergrund",
    "Bar marker": "Balken-Markierung",
    "AppImage only: on startup, check GitHub for a newer release and notify (the tray's 'Check "
    "for updates automatically' toggles this too).":
        "Nur AppImage: beim Start auf GitHub nach einer neuen Version sehen und Bescheid geben "
        "(auch im Tray-Menü schaltbar).",
    "A colour, the name of a supplied picture, or the path of your own (480x272).":
        "Eine Farbe, der Name eines mitgelieferten Bildes oder der Pfad eines eigenen (480x272).",
    # themes, device view
    "Theme": "Aussehen", "Device": "Gerät", "Knob %d": "Regler %d", "Button %d": "Taste %d",
    "What the knob controls. The tracks from XLR to Optical are mixed inside the device, with their own "
    "level for you (creator) and for your stream (audience). A program is controlled on the PC.":
        "Was der Regler steuert. Die Spuren von XLR bis Optisch mischt das Gerät selbst, mit eigenem Pegel für "
        "dich (Creator) und für deinen Stream (Audience). Ein Programm wird am PC geregelt.",
    "What a press does. Name and icon follow your choice until you set your own.":
        "Was ein Druck auslöst. Name und Symbol richten sich nach deiner Wahl, bis du eigene einstellst.",
    "Shown with 32 x 32 pixels. Your own picture is best a square PNG with a transparent background. JPG, BMP, "
    "GIF (no animation) and SVG work too. Large pictures are made smaller, small ones stay small.":
        "Angezeigt mit 32 x 32 Pixeln. Am besten ist ein quadratisches PNG mit transparentem Hintergrund. JPG, "
        "BMP, GIF (ohne Animation) und SVG gehen auch. Große Bilder werden verkleinert, kleine bleiben klein.",
    "Game": "Spiel", "Chat": "Chat", "Music": "Musik", "Aux": "Aux", "XLR": "XLR", "Empty": "Leer",
    "Volume": "Lautstärke", "Media": "Medien", "Sound": "Klang", "Website": "Webseite",
    "Command": "Befehl", "Nothing": "Nichts", "Play / Pause": "Play / Pause", "Next track": "Nächster Titel",
    "Previous track": "Voriger Titel", "Stop": "Stopp", "Previous page": "Vorige Seite",
    "Standard output": "Standardausgabe", "Standard microphone": "Standardmikrofon", "Browser": "Browser",
    "Games (programs)": "Spiele (Programme)", "Mute all": "Alles stumm", "Mute %s": "%s stumm",
    "Louder": "Lauter", "Quieter": "Leiser", "Everything": "Alles", "File…": "Datei…", "Choose a file": "Datei wählen",
    "Which program?": "Welches Programm?", "Which source?": "Welche Quelle?",
    "Which source, how much?": "Welche Quelle, wie viel?", "What should happen?": "Was soll passieren?",
    "Which sound?": "Welcher Klang?", "Address": "Adresse", "File or folder": "Datei oder Ordner",
    "Page": "Seite", "Levels": "Pegel", "Output": "Ausgabe", "Microphone": "Mikrofon", "Games": "Spiele",
    "Drag it in the picture onto another one to swap them, with Ctrl to copy it. The fields here can be "
    "dragged onto the picture too.":
        "Im Bild auf einen anderen Platz ziehen tauscht die beiden, mit Strg wird kopiert. Auch die Felder hier "
        "lassen sich auf das Bild ziehen.",
    "Hold": "Halten", "Solo": "Allein", "Set levels": "Pegel setzen", "File": "Datei", "Shortcut": "Kürzel",
    "Creator mix": "Creator-Mix", "Audience mix": "Audience-Mix", "Only %s": "Nur %s",
    "Mute which source while pressed?": "Welche Quelle beim Drücken stumm?",
    "If the source is already muted, it is open while you hold the button (push to talk).":
        "Ist die Quelle schon stumm, ist sie offen, solange du die Taste hältst (Push-to-Talk).",
    "Which source stays?": "Welche Quelle bleibt?",
    "Mutes all other tracks of the device. The next press brings them back.":
        "Schaltet alle anderen Spuren des Geräts stumm. Der nächste Druck holt sie zurück.",
    "Levels in percent": "Pegel in Prozent", "Which keys?": "Welche Tasten?",
    "Click into the field and press the shortcut. The button then presses these keys. Keys the "
    "desktop uses itself, like Super+D, may not arrive in this field.":
        "Ins Feld klicken und das Kürzel drücken. Die Taste am Gerät drückt dann genau diese Tasten. Kürzel, die "
        "der Desktop selbst belegt, etwa Super+D, kommen hier eventuell nicht an.",
    "Click here and press the keys": "Hier klicken, dann drücken",
    "No access to %s": "Kein Zugriff auf %s", "Plugins": "Plugins", "Settings": "Einstellungen",
    "Connections to other programs, for example to switch scenes in OBS with a "
    "button. They are not part of this version yet.":
        "Verbindungen zu anderen Programmen, etwa um in OBS per Taste die Szene zu wechseln. In dieser "
        "Version gibt es sie noch nicht.",
    "Scenes, recording and stream": "Szenen, Aufnahme und Stream", "Mute and deafen": "Mikrofon und Ton stumm",
    "planned": "geplant",
    "Which page?": "Welche Seite?", "Which profile?": "Welches Profil?", "Which command?": "Welcher Befehl?",
    "Sound source": "Tonquelle", "Colour": "Farbe", "Program": "Programm", "Headphone dial": "Kopfhörerregler",
    "Own picture": "Eigenes Bild", "Own picture…": "Eigenes Bild…", "Own colour": "Eigene Farbe",
    "Own colour…": "Eigene Farbe…", "Gradient to": "Verlauf nach", "Rename page…": "Seite umbenennen…",
    "The look of this window. The display gets the matching background, unless it shows your own picture or colour.":
        "Das Aussehen dieses Fensters. Die Anzeige bekommt den passenden Hintergrund, außer sie zeigt dein "
        "eigenes Bild oder deine eigene Farbe.",
    "mute:all switches every track in the device. The link and creator/audience buttons also keep their "
    "built-in function.":
        "mute:all schaltet alle Spuren im Gerät stumm. Link und Creator/Audience behalten zusätzlich ihre "
        "feste Funktion.",
    "Night": "Nacht", "Round": "Rund", "Square": "Eckig", "Pixel": "Pixel", "Retro": "Retro",
    "Ocean": "Ozean", "Synthwave": "Synthwave", "Light": "Hell", "Contrast": "Kontrast",
    "Nebula": "Nebel", "Aurora": "Polarlicht", "Waves": "Wellen", "Mountains": "Berge", "Topo": "Höhenlinien",
    "Hexagon": "Waben", "Lines": "Linien", "Bubbles": "Blasen", "Blocks": "Kacheln",
    "Background picture: 480 x 272 pixels fits exactly. Other sizes are scaled to fill the display "
    "and cut at the edges. PNG, JPG, WebP, BMP or GIF (no animation). It is shown with 256 colours, "
    "so soft gradients can show steps. Dark, calm pictures keep names and icons readable; the "
    "buttons cover the bottom.":
        "Hintergrundbild: 480 x 272 Pixel passen genau. Andere Größen füllen die Anzeige und werden "
        "am Rand beschnitten. PNG, JPG, WebP, BMP oder GIF (ohne Animation). Angezeigt werden 256 "
        "Farben, weiche Verläufe können daher Stufen zeigen. Auf dunklen, ruhigen Bildern bleiben "
        "Namen und Symbole gut lesbar, unten liegen die Tasten darüber.",
    "Colour of the marker on the bar.": "Farbe der Markierung am Balken.",
    "Colour of the bar behind the current level.": "Farbe des Balkens hinter dem Pegel.",
    "Brightness is set with the button on the back of the device.":
        "Die Helligkeit stellst du mit der Taste auf der Geräterückseite ein.",
    "Hercules Stream 200 XLR — extra controls": "Hercules Stream 200 XLR – weitere Bedienelemente",
    "These are the right-side additions only. The 4 main dials and action buttons are set per page "
    "in the page tabs. Set what each button does and which audio lane the headphone dial controls. "
    "mute:all switches every track in the device; link and creator/audience also keep their "
    "built-in function.":
        "Hier geht es nur um die rechte Seite. Die 4 Regler und Tasten stellst du je Seite in den "
        "Seiten-Reitern ein. mute:all schaltet alle Spuren im Gerät stumm. Link und "
        "Creator/Audience behalten zusätzlich ihre feste Funktion.",
    "Poll rate (Hz)": "Abfragen pro Sekunde",
    "Right-side buttons  (set what a press does)": "Tasten rechts  (was ein Druck auslöst)",
    "Headphone dial  (set which audio lane it controls)": "Kopfhörerregler  (was er steuert)",
    "Button": "Taste", "Dial": "Regler", "Lane (audio match)": "Quelle", "Invert": "Umkehren",
    "Speaker": "Lautsprecher", "Mute": "Stumm", "Link": "Link", "Next page": "Nächste Seite",
    "Creator / Audience": "Creator / Audience", "Headset": "Kopfhörer",
    "Action = what a button press does (mute a lane / run a command / switch page / none). The "
    "headphone dial drives its lane's volume.":
        "Aktion = was ein Druck auslöst (stumm schalten / Befehl / Seite wechseln / nichts). Der "
        "Kopfhörerregler stellt die Lautstärke seiner Quelle.",
    "● Hercules connected": "● Hercules verbunden",
    "● Hercules not connected": "● Hercules nicht angeschlossen",
    "● Software is not running": "● Software läuft nicht",
    "Live panel preview": "Vorschau der Anzeige",
    "Left pair: what you hear (Creator). Right pair: what your stream hears (Audience). A program "
    "has one pair. The white line beside a pair is its volume. The levels shown here are examples.":
        "Linkes Paar: was du hörst (Creator). Rechtes Paar: was dein Stream hört (Audience). Ein "
        "Programm hat nur ein Paar. Die weiße Linie daneben ist die Lautstärke. Die Pegel hier "
        "sind Beispiele.",
    "preview error: %s": "Fehler in der Vorschau: %s",
    "Revert": "Verwerfen", "Close": "Schließen",
    "Save": "Speichern",
    "Shown on the device. Save to keep it.": "Am Gerät sichtbar. Zum Behalten speichern.",
    "Saved %s.": "%s gespeichert.",
    "Saved %s. It takes effect with the next start.": "%s gespeichert. Gilt ab dem nächsten Start.",
    "Profile '%s' is in use now.": "Profil '%s' wird jetzt benutzt.",
    "Profile '%s' created, it is in use now.": "Profil '%s' angelegt, es wird jetzt benutzt.",
    "Profile '%s' deleted. Default is in use now.":
        "Profil '%s' gelöscht. Jetzt wird Default benutzt.",
    "Default profile reset.": "Profil Default zurückgesetzt.",
    "Discard edits and reload from disk?": "Änderungen verwerfen und Datei neu laden?",
    "Reverted to on-disk config.": "Gespeicherter Stand geladen.",
    "Save failed": "Speichern fehlgeschlagen",
    "Language": "Sprache",
    "About": "Über", "Version %s": "Version %s",
    "Linux software for the Hercules Stream 200 XLR. Unofficial project, not affiliated with "
    "Hercules or Guillemot.":
        "Linux-Software für das Hercules Stream 200 XLR. Inoffizielles Projekt, keine Verbindung "
        "zu Hercules oder Guillemot.",
    "Quick guide": "Kurzanleitung", "GUIDE.md": "ANLEITUNG.md",
    "Project page on GitHub": "Projektseite auf GitHub", "Report a problem": "Problem melden",
    "Based on hercules-stream-linux by cont1nuity, made for the Hercules Stream 100.":
        "Basiert auf hercules-stream-linux von cont1nuity für das Hercules Stream 100.",
    "Original project": "Ursprüngliches Projekt",
    "Free software under the GNU General Public License, version 3 or later. Font: Noto Sans (SIL "
    "Open Font License 1.1).":
        "Freie Software unter der GNU General Public License, Version 3 oder neuer. Schrift: Noto "
        "Sans (SIL Open Font License 1.1).",
    # first start
    "Sound settings": "Toneinstellungen", "Your Hercules is ready": "Dein Hercules ist bereit",
    "Please select these two devices in the sound settings of Linux:":
        "Bitte wähle in den Toneinstellungen von Linux diese beiden Geräte:",
    "Output": "Ausgabe", "Input": "Eingabe", "selected": "gewählt", "please select": "bitte wählen",
    "In Discord, select %s as microphone too.": "Wähle auch in Discord %s als Mikrofon.",
    "The input \"Multichannel\" is not only your microphone: it also carries games and system sound.":
        "Die Eingabe „Multichannel“ (Mehrkanal) ist nicht nur dein Mikrofon: Darin stecken auch Spiele "
        "und Systemton.",
    "This program does not change these settings itself.":
        "Dieses Programm ändert diese Einstellungen nicht selbst.",
    "Do not show this again": "Beim nächsten Start nicht mehr anzeigen",
    "Open the quick guide": "Kurzanleitung öffnen",
    "Missing audio tools": "Audio-Werkzeuge fehlen", "Setup error": "Fehler bei der Einrichtung",
    "Authorization": "Berechtigung", "Create config?": "Einstellungen anlegen?",
    "Device permissions": "Zugriff auf das Gerät", "No device access": "Kein Zugriff auf das Gerät",
    "Authorization was cancelled — nothing was changed.": "Abgebrochen – es wurde nichts geändert.",
    "%s not found.\n%s, then start again.": "%s nicht gefunden.\n%s, danach neu starten.",
    "pkexec (polkit) not found — run manually:\n%s":
        "pkexec (polkit) nicht gefunden – bitte von Hand ausführen:\n%s",
    "Failed (exit %d) — run manually:\n%s":
        "Fehlgeschlagen (Code %d) – bitte von Hand ausführen:\n%s",
    "udev rule %s not found in %s": "udev-Regel %s nicht gefunden in %s",
    "%s not found — the daemon needs the PipeWire/Pulse client tools.\n\nInstall package '%s' now "
    "via %s? (asks for the administrator password)":
        "%s nicht gefunden – die Software braucht die PipeWire/Pulse-Werkzeuge.\n\nPaket '%s' jetzt "
        "mit %s installieren? (fragt nach dem Administrator-Passwort)",
    "No config found at\n%s\n\nCreate it from the bundled default (Main page: microphone, system, "
    "Discord, game)?":
        "Keine Einstellungen gefunden in\n%s\n\nAus der Vorlage anlegen (Mikrofon, System, Discord, "
        "Spiel)?",
    "The %s was found, but this user may not access it yet.\n\nInstall the udev permission rule "
    "now? (asks for the administrator password once)":
        "%s gefunden, aber dieser Benutzer darf noch nicht darauf zugreifen.\n\nudev-Regel jetzt "
        "installieren? (fragt einmal nach dem Administrator-Passwort)",
    "The udev rule is installed but the %s is not accessible yet.\nUnplug and replug it, then "
    "choose Yes to retry.":
        "Die udev-Regel ist installiert, aber %s ist noch nicht erreichbar.\nBitte aus- und wieder "
        "einstecken, dann Ja wählen.",
    # tray
    "Hercules connected": "Hercules verbunden",
    "Hercules not connected": "Hercules nicht angeschlossen",
    "%s — version %s": "%s – Version %s", "Configure…": "Einstellungen…",
    "Edit config file: %s": "Datei bearbeiten: %s", "Start at login": "Beim Anmelden starten",
    "Check for updates automatically": "Automatisch nach Updates suchen",
    "Check for updates…": "Nach Updates suchen…",
    "Update available: %s — install now": "Update verfügbar: %s – jetzt installieren",
    "Update available: %s — open the tray to install":
        "Update verfügbar: %s – zum Installieren das Tray-Menü öffnen",
    # update window
    "Searching for updates…": "Suche nach Updates…", "Installed: %s": "Installiert: %s",
    "The search failed": "Die Suche ist fehlgeschlagen", "Is the computer online?": "Ist der Rechner online?",
    "Open the download page": "Download-Seite öffnen", "No update available": "Kein Update verfügbar",
    "Installed: %s. Latest version: %s.": "Installiert: %s. Neueste Version: %s.",
    "Update available: %s": "Update verfügbar: %s",
    "Installed: %s. Your settings are kept.": "Installiert: %s. Deine Einstellungen bleiben erhalten.",
    "Update now": "Jetzt aktualisieren", "Not now": "Nicht jetzt", "Skip this version": "Version überspringen",
    "What is new?": "Was ist neu?", "Loading %s…": "%s wird geladen…",
    "The Hercules keeps working meanwhile.": "Das Hercules läuft währenddessen weiter.",
    "The update failed": "Das Update ist fehlgeschlagen",
    "Nothing was changed. You can try again or load the file yourself.":
        "Es wurde nichts geändert. Du kannst es noch einmal versuchen oder die Datei selbst laden.",
    "Try again": "Noch einmal", "%s is installed": "%s ist installiert",
    "It is used after a restart. The sound stops for a moment.":
        "Sie gilt nach einem Neustart der Software. Der Ton setzt dabei kurz aus.",
    "Restart now": "Jetzt neu starten", "Later": "Später", "Update to %s…": "Update auf %s…",
    "Restart %s": "%s neu starten", "Quit %s": "%s beenden",
    # terminal
    "XLR microphone": "XLR-Mikrofon", "Line In": "Line In", "Optical": "Optisch",
    "System": "System",
    "Hercules Stream 200 XLR   Page: %s (%d/%d)": "Hercules Stream 200 XLR   Seite: %s (%d/%d)",
    "Knob             Volume                    Level":
        "Regler           Lautstärke                Pegel",
    " %d   (not used)": " %d   (nicht belegt)",
    "hear  %4s  stream %4s": "hören %4s  Stream %4s", "off": "aus",
    "unknown track": "unbekannte Spur", "MUTED": "STUMM", "not running": "läuft gerade nicht",
    "Buttons: ": "Tasten: ", "Last input: ": "Letzte Eingabe: ", "no input yet": "noch keine Eingabe",
    "Knob %s turned (%+d)": "Regler %s gedreht (%+d)", "Knob %s pressed": "Regler %s gedrückt",
    "Headphone dial %s%%": "Kopfhörerregler %s%%", "Button %s pressed": "Taste %s gedrückt",
    "Right-side button pressed: %s": "Taste rechts gedrückt: %s",
    "Read error: %s": "Fehler beim Lesen: %s",
    "Status display not available: %s\n": "Statusanzeige nicht verfügbar: %s\n",
    "The display stays off: %s": "Display bleibt aus: %s",
    "Display switched off: %s (sound and knobs keep working)":
        "Display abgeschaltet: %s (Ton und Regler laufen weiter)",
    "Hercules Stream 200 XLR not connected. Waiting for it ...":
        "Hercules Stream 200 XLR nicht angeschlossen. Warte auf das Einstecken ...",
    "Hercules found. It is still starting, a few seconds ...":
        "Hercules gefunden. Es startet noch, einen Moment ...",
    "Device not ready yet: %s": "Gerät noch nicht bereit: %s",
    "\nConnection to the Hercules lost (%s).": "\nVerbindung zum Hercules verloren (%s).",
    "\nLoading the new settings ...": "\nNeue Einstellungen werden geladen ...",
    "\nstopping.": "\nWird beendet.",
    # streamer mode (locked window)
    "Streamer mode: use the device from here": "Streamer-Modus: das Gerät von hier bedienen",
    "Back to the settings": "Zurück zu den Einstellungen",
    "Headphone symbol: the mix you hear": "Kopfhörersymbol: der Mix, den du hörst",
    "Always keep this window in front": "Dieses Fenster immer im Vordergrund",
}


def selftest():
    """Every literal T("...") has a translation, and translations keep the placeholders in order."""
    bad = []
    here = os.path.dirname(os.path.abspath(__file__))
    for name in sorted(os.listdir(here)):
        if name.endswith(".py"):
            with open(os.path.join(here, name), encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for n in ast.walk(tree):
                if (isinstance(n, ast.Call) and getattr(n.func, "id", "") == "T" and n.args
                        and isinstance(n.args[0], ast.Constant) and n.args[0].value not in DE):
                    bad.append("%s: %r" % (name, n.args[0].value))
    fields = re.compile(r"%[+0-9.]*[a-z%]")
    bad += ["placeholders: %r" % k for k, v in DE.items() if fields.findall(k) != fields.findall(v)]
    for code in LANGUAGES:
        if code not in ("en", "de"):
            words = table(code)
            bad += ["%s: missing %r" % (code, k) for k in DE if k not in words and k != "GUIDE.md"]
            bad += ["%s: unknown %r" % (code, k) for k in words if k not in DE]
            bad += ["%s: placeholders: %r" % (code, k) for k, v in words.items()
                    if fields.findall(k) != fields.findall(v)]
    for b in bad:
        print("  i18n " + b)
    print("  i18n: %d texts in %d languages: %s" % (len(DE), len(LANGUAGES), "OK" if not bad else "FAIL"))
    return not bad
