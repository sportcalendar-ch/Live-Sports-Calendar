# Anleitung für die automatischen Aktualisierungsläufe

Dieses Repo ist ein abonnierbarer Sportkalender für Jonas (Luzern, Schweiz, Zeitzone Europe/Zurich).
Einzige Datenquelle ist `data/events.json`. `python3 build.py` erzeugt daraus `docs/*.ics`, die über GitHub Pages veröffentlicht werden.

## Ziel
Für jedes Ereignis einen Kalendertermin mit **Rennstart-Zeit**. Wenn Damen und Herren getrennt starten, gibt es zwei Termine. Bei zwei Läufen (Ski) oder Quali/Finale (Sprint) sind es eigene Termine.
Aufgenommen werden nur Ereignisse, die in der Schweiz **frei** zu sehen sind: Free-TV (SRF, ARD/ZDF, ORF, Eurosport 1, NITRO, ServusTV, BR/NDR/HR) oder kostenloser Stream (Red Bull TV, YouTube, TriathlonLive gratis, Play SRF). Was nur teilweise frei ist, bekommt im Titel ein „⚠️“ und eine Erklärung.

## Sportarten (cat)
- `Motorsport`: Hard Enduro (FIM HEWC, Erzbergrodeo, Romaniacs), WRC, W2RC inkl. Dakar, WEC, 24h Nürburgring
- `Rennrad`: Grand Tours, Monumente/Klassiker, Tour de Suisse/Romandie, WM/EM, jeweils Damen und Herren
- `MTB`: World Series XCO/XCC/DH, WM, Crankworx, Red Bull Rampage/Hardline, Freeride/Slopestyle
- `Triathlon`: IRONMAN Pro Series, T100, Challenge Roth, WM-Finals
- `Klettern`: Boulder/Lead (kein Speed!), nur wenn frei empfangbar
- `Ski alpin`, `Biathlon`, `Langlauf`
Neue Sportarten nur, wenn Jonas sie ausdrücklich verlangt.

## Datenformat (data/events.json, Liste)
```
{"id": "eindeutig, nie ändern", "cat": "...", "title": "🎯 Sprint Herren – Hochfilzen (AUT)",
 "start_utc": "2026-12-04T13:15Z", "end_utc": "2026-12-04T15:00Z",   // ODER bei unbekannter Zeit:
 "date_start": "2027-07-02", "date_end": "2027-07-25",
 "location": "...", "description": "Wettbewerb. Frei: Sender ... Startzeit = Rennstart ...",
 "status": "geplant|verschoben|abgesagt", "last_checked": "YYYY-MM-DD"}
```
- Zeiten immer in **UTC** speichern. Umrechnung: MEZ = UTC+1, MESZ (ab 28.03.2027 bis 31.10.2027) = UTC+2.
- Dauer, wenn unbekannt: Sprint Biathlon 105 min, Verfolgung 50, Massenstart 45, Einzel 110, Staffel 80; Ski Speed 120, technische Disziplinen je Lauf 75; Radetappe ca. 4 h; Triathlon-Mitteldistanz 4 h, Langdistanz 8–9 h.
- Ein ganztägiger Mehrtagestermin wird zu Einzelterminen aufgeteilt, sobald die Startzeiten bekannt sind. Dann den alten Sammeltermin entfernen.
- Neue ids: kurze eindeutige Zeichenkette, z.B. `cat-ort-datum-disziplin`.
- Ein abgesagtes Rennen bleibt drin und bekommt `status: abgesagt`, damit es aus den abonnierten Kalendern sichtbar verschwindet bzw. markiert wird.

## Ablauf je Lauf (Modus steht im Auftrag)
1. Repo aktualisieren, `data/events.json` lesen, heutiges Datum bestimmen (Europe/Zurich).
2. Für das Zeitfenster des Modus recherchieren (WebSearch/WebFetch, offizielle Quellen zuerst):
   - Startzeiten nachtragen oder korrigieren, Verschiebungen und Absagen erfassen, Sender prüfen.
   - **Kurzfristige Ereignisse** suchen, die neu dazukommen und frei übertragen werden (Ersatzrennen, neue Termine, kurzfristig angekündigte Free-TV- oder Stream-Übertragungen).
3. Nur das ändern, was eine Quelle belegt. Bei geprüften Terminen `last_checked` setzen.
4. `python3 build.py` ausführen. Bricht es ab, den Fehler beheben, nichts Kaputtes committen.
5. Wenn sich etwas geändert hat: `git add -A && git commit -m "Update <Modus> <Datum>: <kurze Zusammenfassung>" && git push`. Wenn sich nichts geändert hat, nichts committen.
6. Zum Schluss eine Zusammenfassung in 1–3 Zeilen ausgeben (was geändert wurde oder „keine Änderungen“).

## Modi
- **kurz** (alle 4 h): heute + 7 Tage. Fokus auf Startzeiten, Absagen, Verschiebungen und Sender.
- **täglich**: Tag 8 bis Tag 35. Startzeiten nachtragen, Programme der Veranstalter prüfen.
- **wöchentlich**: Tag 36 bis 3 Monate voraus. Neue Kalender und Termine der Serien aufnehmen (z.B. Weltcup-Kalender 2027/28, Rampage, Hardline), TV-Rechte prüfen, vergangene Termine älter als 30 Tage löschen.

Nicht tun: keine Termine erfinden, keine Pay-Only-Ereignisse aufnehmen, keine anderen Dateien als `data/events.json` und `docs/` ändern (ausser diese Anleitung auf ausdrücklichen Wunsch).
