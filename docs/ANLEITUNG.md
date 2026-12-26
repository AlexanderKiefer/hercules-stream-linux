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

![Einstellungen](images/settings.png)

Klick auf das Symbol im Tray, dann **Einstellungen…**.

- Änderungen erscheinen sofort am Gerät. **Speichern** behält sie, **Verwerfen** holt den gespeicherten Stand zurück.
- **Quelle:** `hw:…` ist eine Spur im Gerät. Ein Programmname wie `spotify`, `browser` oder `default` wird unter
  Linux geregelt. Mehrere Namen trennst du mit `|`.
- **Aussehen** (oben rechts) ändert die Fenster; „Retro“ ist die schlichte Ansicht mit Tabellen.
- **Hintergrund:** Farbe, eines der 12 mitgelieferten Bilder oder ein eigenes, am besten 480 × 272 Pixel.
- **Profile:** **Neu…** legt eine Kopie an. Ein Profil gilt, sobald du es auswählst.
- **Auf Standard zurücksetzen** gibt es nur beim Profil Default. Der alte Stand bleibt als `config.toml.bak`.

Beim Anmelden startet die Software nur, wenn du das im Tray-Menü einschaltest.

## Aktionen für Tasten

| Aktion | Was passiert |
|---|---|
| Stumm / Halten | Quelle umschalten, oder nur solange du drückst (bei stummer Quelle: Push-to-Talk) |
| Allein | alle anderen Spuren des Geräts stumm, nächster Druck holt sie zurück |
| Lautstärke / Pegel setzen | eine Quelle lauter, leiser oder fest / mehrere Spuren auf einmal |
| Medien, Klang | Play / Pause, Titel wechseln, eine Klangdatei abspielen |
| Webseite, Datei, Programm, Befehl | öffnen oder starten |
| Kürzel | drückt Tasten wie eine Tastatur (braucht Zugriff auf `/dev/uinput`, unter SteamOS vorhanden) |
| Seite, Profil | wechseln |

Ziehen im Gerätebild tauscht zwei Regler oder zwei Tasten, auch auf eine andere Seite; mit **Strg** wird kopiert.
Quellen und Aktionen lassen sich von rechts auf das Bild ziehen.

Eigene Symbole: am besten ein quadratisches PNG mit transparentem Hintergrund, angezeigt mit 32 x 32 Pixeln.

## Streamer-Modus

![Streamer-Modus: das Gerät mit Live-Pegeln](images/streamer-mode.png)

Das **Schloss** unten links im Gerätebild schaltet den Streamer-Modus ein: Alle Einstellungen verschwinden. Das Bild zeigt dann live Pegel, Lautstärken und
Stummschaltungen, und Klicks bedienen das Gerät: Tasten drücken, Regler anklicken (stumm im gewählten Mix), Regler
drehen mit Mausrad oder durch Ziehen (nach oben oder rechts = lauter). Der Ring am Regler zeigt die Lautstärke im
gewählten Mix, das Gerät übernimmt sie beim Loslassen. Graue Balken sind stumm. Der Kopfhörerregler geht nur am Gerät.

**Creator/Audience und Link** legen im Fenster nur fest, was dessen Regler ändern: einen Mix oder mit Link beide zusammen.
Ein kleines Kopfhörersymbol zeigt den Mix, den du hörst. Der, die LEDs und die Regler am Gerät lassen sich nur dort
umschalten. Drückst du dort Creator/Audience, wechselt das Fenster mit.

Für „Optisch“ gibt es keinen Pegel. Ein zweiter Klick auf das Schloss holt die Einstellungen zurück. Im Theme Retro
gibt es das Schloss nicht.

Beim Start öffnet sich das Fenster so, wie du es zuletzt genutzt hast, im Streamer-Modus oder nicht. Schließt du es, läuft die
Software im Tray weiter. Unter **Einstellungen** lässt sich das Fenster immer im Vordergrund halten.

## Wenn etwas nicht klappt

| Problem | Lösung |
|---|---|
| `Hercules_System` fehlt | In den Toneinstellungen beim Hercules das Profil „Mehrkanal“ oder „Pro Audio“ wählen, Software neu starten |
| Kein Ton aus einem Programm | Ausgabe des Programms auf „Default“ oder `Hercules_System` stellen, Balken und Stummschaltung prüfen |
| Andere hören deine Spiele oder sich selbst | Als Mikrofon **Hercules_XLR_Pure** statt „Multichannel“ wählen |
| Dich hört trotzdem niemand, der XLR-Balken im Streamer-Modus bleibt leer | `alsamixer` öffnen, mit F6 das Hercules wählen, F4 drücken und jeden stummen Aufnahmekanal einschalten (Leertaste oder M) |
| Niemand hört dich | **Mute XLR** und das Mikrofon in Discord prüfen |
| Display zeigt das Herstellerbild | 8 Sekunden warten, sonst Software neu starten |
| Nach dem Ausstecken sind Lautstärken anders | Das Gerät vergisst sie ohne Strom, einmal neu einstellen |

Hilft das nicht, starte die Software mit `--debug` und melde das Problem mit dem neuesten Protokoll aus
`~/.local/state/hercules-stream/`.

## Noch nicht getestet

- Andere Distributionen als SteamOS
- Line In, Optisch, Music und Aux als Regler
- Ein fertiger Eingang mit nur dem Audience-Mix, etwa für OBS, fehlt noch
