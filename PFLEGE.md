# Wie der Kalender funktioniert und gepflegt wird

Der Kalender läuft vollständig auf GitHub, ohne KI und ohne bezahlte Dienste.

## Automatisch (stündlich, GitHub Actions)
- `fetch_auto.py` holt offizielle Daten:
  - **Ski alpin & Langlauf:** offizieller iCal-Feed der FIS (Weltcup und WM, inkl. Absagen und Startzeiten).
  - **Biathlon:** Webseite der IBU (biathlonworld.com). Sie zeigt jeweils die aktuelle Weltcup-Station, darum werden die Zeiten Station für Station übernommen und gespeichert.
- Die offiziellen Daten landen in `data/auto/` und ersetzen die recherchierten Termine desselben Tages.
- Danach baut `build.py` die Kalender und GitHub Pages veröffentlicht sie unter
  `https://jonasmichel-spec.github.io/Live-Sports-Calendar/<gruppe>.ics`
  (Gruppen: alle, wintersport, motorsport, rennrad, mtb, triathlon, klettern).
- Status des letzten Laufs: `https://jonasmichel-spec.github.io/Live-Sports-Calendar/stand.json`
- Damit GitHub die stündlichen Läufe nicht nach 60 Tagen ohne Aktivität abschaltet, speichert der Ablauf spätestens alle 20 Tage ein Lebenszeichen.

## Von Hand (alle übrigen Sportarten)
Motorsport, Rennrad, MTB, Triathlon und Klettern haben keine frei nutzbare Datenquelle.
Sie stehen in `data/<JJJJ-MM>/<sportart>.json` und werden von Hand ergänzt – im Browser oder in der GitHub-App:
Datei öffnen → Stift-Symbol → ändern → „Commit changes“. Nach etwa 2 Minuten ist der Kalender aktualisiert.

Format eines Termins (Zeiten in UTC; MEZ = UTC+1, MESZ = UTC+2):
```
{"id":"eindeutig","title":"🚵 XCO Herren – Lenzerheide (SUI)","start":"2027-08-22T13:00Z","end":"2027-08-22T14:40Z",
 "loc":"Lenzerheide (SUI)","tv":"MTB","note":"","status":"geplant","checked":"2027-08-15"}
```
Ganztägig statt `start`/`end`: `"date":"2027-07-02","date_end":"2027-07-25"`.
`status` kann `geplant`, `verschoben` oder `abgesagt` sein. Sendertexte (`tv`) stehen in `data/sender.json`.
Fehlerhafte Daten brechen den Bau ab – dann bleibt der zuletzt veröffentlichte Kalender online.
