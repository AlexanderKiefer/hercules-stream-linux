# Kurzanleitung

[English](GUIDE.md)

Das Hercules mischt den Ton selbst. Die Software gibt ihm seine Einstellungen, schickt deine Programme
auf die richtige Spur und zeichnet das Display. Alles hier gilt für das Profil **Default**, also für den
Zustand nach dem ersten Start oder nach **Auf Standard zurücksetzen**.

## Erster Start

1. Hercules anschließen und die Software starten. Fehlt etwas, bietet sie die Einrichtung an.
2. In den Toneinstellungen von Linux **Hercules_System** als Ausgabe und **Hercules_XLR_Pure** als Eingabe
   wählen. Von allein nimmt Linux als Eingabe oft „Hercules Stream 200 XLR Multichannel“ (Mehrkanal). Darin
   steckt der Stream-Mix, also auch Spiele und System, nicht nur dein Mikrofon. Beim Start zeigt ein
   Fenster, ob beides stimmt. Der Haken darin schaltet es ab.
3. In Discord als Mikrofon **Hercules_XLR_Pure** wählen, als Ausgabe „Default“ lassen.

Nach dem Einstecken dauert es rund 8 Sekunden, bis das Display deine Seite zeigt. Ohne Hercules wartet
die Software. Im Tray-Menü steht, ob es verbunden ist.

## Zwei Mixe

| Mix | Wer hört ihn | Balken am Display |
|---|---|---|
| **Creator** | du | linkes Paar |
| **Audience** | dein Stream | rechtes Paar |

Mit der Taste **Creator / Audience** wählst du den Mix. Die Regler ändern nur diesen Mix, und die Kopfhörer
spielen ihn ab. So prüfst du, was dein Stream hört. Stell danach wieder auf Creator.

## Seite 1: Main

| | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| **Regler** | Mikrofon | System | Discord | Spiele |
| **Taste** | Mute XLR | Mute System | Mute Discord | Mute Game |

- **Regler drehen:** Lautstärke im gewählten Mix.
- **Regler drücken:** stumm, nur im gewählten Mix. Das Balkenpaar dieses Mixes verliert seine Farbe.
- **Taste drücken:** stumm in beiden Mixen. Symbol und Name werden grau.
- **Regler 1** bestimmt, wie laut du dich selbst hörst. Discord bekommt dein Mikrofon auch bei 0.
- **Mute XLR** schaltet das Mikrofon für alle ab, auch für Discord.

Discord und Spiele landen beim Start automatisch auf ihrer Spur. Alles andere läuft über System.

## Seite 2: Media

| | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| **Regler** | Spotify | Browser | VLC / mpv | Standardausgabe |
| **Taste** | Mute Spotify | Mute Browser | frei | nächste Seite |

Hier regelt die Software die Lautstärke der Programme unter Linux. Deshalb gibt es nur ein Balkenpaar, und
Drehen und Drücken wirken auf beide Mixe. Ein Programm erscheint erst, wenn es Ton abspielt.

## Tasten rechts

| Taste | Funktion |
|---|---|
| Lautsprecher | alle Spuren im Gerät stumm, nochmal drücken hebt es auf |
| Seite | nächste Seite |
| Creator / Audience | Mix wählen |
| Kette | Funktion des Geräts, die Software ändert daran nichts |

**Achtung:** Ob dich andere in Discord bei gedrückter Lautsprechertaste noch hören, ist nicht getestet. Zum
sicheren Stummschalten nimm **Mute XLR**.

Die Helligkeit stellst du mit der Taste auf der Rückseite ein (drei Stufen).

## Einstellungen ändern

Klick auf das Symbol im Tray, dann **Einstellungen…**.

- Änderungen erscheinen sofort am Gerät. **Speichern** behält sie, **Verwerfen** holt den gespeicherten Stand zurück.
- **Quelle:** `hw:…` ist eine Spur im Gerät. Ein Programmname wie `spotify`, `browser` oder `default` wird unter
  Linux geregelt. Mehrere Namen trennst du mit `|`.
- **Hintergrund:** Farbe oder Bild, am besten 480 × 272 Pixel.
- **Profile:** **Neu…** legt eine Kopie an. Ein Profil gilt, sobald du es auswählst.
- **Auf Standard zurücksetzen** gibt es nur beim Profil Default. Der alte Stand bleibt als `config.toml.bak`.

Beim Anmelden startet die Software nur, wenn du das im Tray-Menü einschaltest.

## Wenn etwas nicht klappt

| Problem | Lösung |
|---|---|
| `Hercules_System` fehlt | In den Toneinstellungen beim Hercules das Profil „Mehrkanal“ oder „Pro Audio“ wählen, Software neu starten |
| Kein Ton aus einem Programm | Ausgabe des Programms auf „Default“ oder `Hercules_System` stellen, Balken und Stummschaltung prüfen |
| Andere hören deine Spiele oder sich selbst | Als Mikrofon **Hercules_XLR_Pure** statt „Multichannel“ wählen |
| Niemand hört dich | **Mute XLR** und das Mikrofon in Discord prüfen |
| Display zeigt das Herstellerbild | 8 Sekunden warten, sonst Software neu starten |
| Nach dem Ausstecken sind Lautstärken anders | Das Gerät vergisst sie ohne Strom, einmal neu einstellen |

Hilft das nicht, starte die Software mit `--debug` und melde das Problem mit dem neuesten Protokoll aus
`~/.local/state/hercules-stream/`.

## Noch nicht getestet

- Andere Distributionen als SteamOS
- Line In, Optisch, Music und Aux als Regler
- Ein fertiger Eingang mit nur dem Audience-Mix, etwa für OBS, fehlt noch
