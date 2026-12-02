# Anleitung für die automatischen Aktualisierungsläufe

Repo: `jonasmichel-spec/Live-Sports-Calendar` (öffentlich). Abonnierbarer Sportkalender für Jonas (Luzern, Zeitzone Europe/Zurich).
Daten liegen in `data/<JJJJ-MM>/<sportart>.json`. Bei jedem Push baut eine GitHub Action mit `build.py` die Kalender und veröffentlicht sie auf
`https://jonasmichel-spec.github.io/Live-Sports-Calendar/<gruppe>.ics` (Gruppen: alle, wintersport, motorsport, rennrad, mtb, triathlon, klettern).

## Ziel
Ein Kalendertermin pro Ereignis mit **Rennstart-Zeit**. Damen und Herren getrennt, wenn sie getrennt starten. Zwei Läufe (Ski) bzw. Quali/Finals (Sprint) als eigene Termine.
Aufnehmen nur, was in der Schweiz **frei** zu sehen ist: Free-TV (SRF, ARD/ZDF, ORF, Eurosport 1, NITRO, ServusTV, BR/NDR/HR) oder Gratis-Stream (Red Bull TV, YouTube, Play SRF, gratis TriathlonLive). Nur teilweise frei: „⚠️“ im Titel plus Erklärung.

## Sportarten (= Dateiname)
ski-alpin, biathlon, langlauf, motorsport (Hard Enduro inkl. Erzberg/Romaniacs, WRC, W2RC/Dakar, WEC, 24h Nürburgring), rennrad (Grand Tours, Klassiker, Tour de Suisse/Romandie, WM/EM, Damen & Herren), mtb (World Series XC/DH, WM, Crankworx, Rampage, Hardline, Freeride/Slopestyle), triathlon (IRONMAN Pro Series, T100, Roth, WM-Finals), klettern (Boulder & Lead, KEIN Speed).
Keine weiteren Sportarten ohne ausdrücklichen Wunsch von Jonas.

## Datenformat (eine Datei = Liste von Ereignissen eines Monats und einer Sportart)
```
{"id":"eindeutig, nie ändern","title":"🎯 Sprint Herren – Hochfilzen (AUT)",
 "start":"2026-12-04T13:15Z","end":"2026-12-04T15:00Z",        // UTC! ODER ganztägig: "date":"2027-07-02","date_end":"2027-07-25"
 "loc":"Hochfilzen (AUT)","tv":"BIA","note":"Biathlon-Weltcup 2026/27.","flag":"nahost"(optional),
 "status":"geplant|verschoben|abgesagt"(optional, Standard geplant),"checked":"JJJJ-MM-TT"}
```
- `tv` verweist auf einen Text in `data/sender.json` (z.B. SKI, BIA, LL, MTB, CW, RAD_EURO, TDF, IM, T100, HE, RB, WRC, WEC, W2RC, CLIMB_WARN). Neue Sender-Texte dort ergänzen, abweichende Angaben in `note`.
- Zeiten in **UTC**: MEZ = UTC+1, MESZ (28.03.–30.10.2027) = UTC+2. Das Ereignis gehört in die Datei des Monats seines Starts.
- Dauer, wenn unbekannt: Biathlon Sprint 105 min, Verfolgung 50, Massenstart 45, Einzel 110, Staffel 80; Ski Speed 120, Technik je Lauf 75; Langlauf 70; Radetappe 4 h; Triathlon Mitteldistanz 4 h, Langdistanz 9 h; MTB XCO 100, DH-Finals 120.
- Sind die Startzeiten eines ganztägigen Mehrtagestermins bekannt, wird er in Einzeltermine aufgeteilt und der Sammeltermin gelöscht.
- Neue ids: kurz und eindeutig, z.B. `mtb-lenzerheide-2027-08-22-xco-h`.
- Absage: Ereignis bleibt drin, `status:"abgesagt"`. Verschiebung: Zeit anpassen, `status:"verschoben"`.

## Ablauf je Lauf
1. Repo mit Schreibzugriff einbinden (Tool `add_repo`, owner `jonasmichel-spec`, repo `Live-Sports-Calendar`, access `push`) und wie dort beschrieben klonen. Heutiges Datum in Europe/Zurich bestimmen.
2. Für das Zeitfenster des Modus recherchieren (WebSearch/WebFetch, offizielle Quellen zuerst: Veranstalter, Verbände, Sender-Programme wie srf.ch/sport, sportschau.de, zdf.de, eurosport.de, redbull.com):
   - Startzeiten nachtragen/korrigieren, Absagen und Verschiebungen erfassen, Sender prüfen.
   - **Kurzfristige Ereignisse** suchen, die neu frei übertragen werden (Ersatzrennen, neue Termine, kurzfristig angekündigte Free-TV-/Stream-Übertragungen).
3. Nur ändern, was eine Quelle belegt. Geprüfte Termine: `checked` auf heute setzen (nur in Dateien, die du ohnehin änderst).
4. Lokal prüfen: `python3 build.py /tmp/site`. Bei Fehlern korrigieren. Nichts Fehlerhaftes hochladen.
5. Änderungen direkt auf `main` committen und pushen (`git commit` + `git push origin main`; bei Konflikt zuerst `git pull --rebase`). Commit-Nachricht: `Update <Modus> <Datum>: <Kurzfassung>`. Ohne Änderung: nichts committen. GitHub Actions baut und veröffentlicht danach automatisch.
6. Am Ende 1–3 Zeilen Zusammenfassung ausgeben (Änderungen oder „keine Änderungen“).

## Modi
- **kurz** (alle 4 h): heute bis +7 Tage. Startzeiten, Absagen, Verschiebungen, Sender, kurzfristige Ereignisse.
- **täglich**: Tag 8 bis 35. Startzeiten nachtragen, Rennprogramme der Veranstalter prüfen, kurzfristige Ereignisse.
- **wöchentlich**: Tag 36 bis +3 Monate. Neue Kalender und Termine der Serien aufnehmen (z.B. Weltcup-Kalender 2027/28, Rampage, Hardline), TV-Rechte prüfen, kurzfristige Ereignisse. Zusätzlich Monatsordner löschen, die älter als 2 Monate sind (per git).

Nicht tun: keine Termine erfinden, keine reinen Pay-TV-Ereignisse aufnehmen, nur Dateien unter `data/` ändern (Ausnahme: diese Anleitung oder build.py auf ausdrücklichen Wunsch von Jonas).
