# Wie der Kalender funktioniert und gepflegt wird

Der Kalender läuft vollständig auf GitHub, ohne bezahlte Dienste und ohne Claude. Nur der Nachrichtenwächter nutzt optional eine KI (Google Gemini, Gratis-Kontingent, eigener Schlüssel).

## Automatisch (stündlich, GitHub Actions)
- `fetch_auto.py` holt offizielle Daten:
  - **Ski alpin & Langlauf:** offizieller iCal-Feed der FIS (Weltcup und WM, inkl. Absagen und Startzeiten).
  - **Freestyle:** offizieller iCal-Feed der FIS (Weltcup und WM), ohne Qualifikationen. Starten Damen und Herren gleichzeitig,
    gibt es einen gemeinsamen Termin. Aufgeteilt auf drei Kalender: Freeski (Big Air, Slopestyle, Halfpipe), Skicross,
    Buckelpiste & Aerials – das Emoji im Titel (🤸 / 🏁 / 〽️ 🌀) bestimmt den Kalender.
  - **Biathlon:** Webseite der IBU (biathlonworld.com). Sie zeigt jeweils die aktuelle Weltcup-Station, darum werden die Zeiten Station für Station übernommen und gespeichert.
  - **Freeride World Tour:** Webseite freerideworldtour.com (Eventliste und Eventseiten). Jeder Stopp steht zuerst als ganztägiger Block
    über das Wetterfenster im Kalender. Sobald die FWT den Wettkampftag bestätigt («confirmed for …» / «will take place on …»),
    wird daraus ein Termin an diesem Tag – mit Uhrzeit, wenn die FWT den Beginn der Übertragung nennt («Live coverage begins: …»).
- Die offiziellen Daten landen in `data/auto/` und ersetzen die recherchierten Termine desselben Tages.
  - **NFL:** öffentlicher Spielplan (ESPN). Aufgenommen werden die Spiele, die RTL/NITRO frei zeigen (Thursday, Sunday und Monday Night Football, Thanksgiving, Playoffs, Super Bowl, International Games) sowie das Early und das Late Game von RTL am Sonntag.
- Neue Saisons kommen dort von selbst dazu, sobald FIS, IBU, FWT bzw. NFL sie veröffentlichen.
- Danach baut `build.py` die Kalender und GitHub Pages veröffentlicht sie unter
  `https://sportcalendar-ch.github.io/Live-Sports-Calendar/<gruppe>.ics`
  (eine Datei pro Sportart, siehe Abo-Seite https://sportcalendar-ch.github.io/Live-Sports-Calendar/).
- Status des letzten Laufs: `https://sportcalendar-ch.github.io/Live-Sports-Calendar/stand.json`
- Damit GitHub die stündlichen Läufe nicht nach 60 Tagen ohne Aktivität abschaltet, speichert der Ablauf spätestens alle 20 Tage ein Lebenszeichen.

## TV-Programm-Abgleich (stündlich, ohne KI) – `fetch_tv.py`
- Liest das Programm von SRF 1/zwei/info, Das Erste, ZDF, ORF 1/2, Eurosport 1, ServusTV, RTL, NITRO, BR, SWR, 3sat, Sport1, blue Zoom
  (Quelle: epgshare01.online, Schweizer Senderpaket, reicht ca. 3 Tage voraus).
- Erkennt Live-Übertragungen aller Sportarten im Kalender (Stichwörter in `sportarten.py`), Wiederholungen und Magazine werden ignoriert.
- Passt eine Übertragung zu einem bestehenden Termin, bekommt dieser ein 📺 im Titel und Sender plus Sendezeiten in der Notiz.
  Sonst entsteht ein neuer Termin (z.B. kurzfristig angesetzte Übertragungen, NFL Thursday Night auf RTL).
- Ergebnis: `data/auto/tv.json`. Fällt die Quelle aus, bleiben die letzten Daten stehen.

## Saison-Scout (täglich, ohne KI) – `scout.py`
- Liest die Saisonseiten auf Wikipedia (laufendes und nächstes Jahr): WRC, World Rally-Raid (Dakar), WEC, Hard Enduro WM,
  UCI WorldTour (Herren/Damen), MTB-Weltcup, World Climbing Series (ohne reine Speed-Events), T100, WTCS.
- Fehlende Rennen kommen als ganztägige Termine mit ⚠️ dazu (Notiz: «Automatisch aus Wikipedia übernommen»).
  Beim Rennrad und bei der WTCS nur Rennen, die schon einmal im Kalender standen (also bekannte Free-TV-Rennen).
- Steht ein Rennen auf Wikipedia als abgesagt/verschoben (Vermerk oder durchgestrichen), wird der passende Termin markiert.
- Neue Serien: in `scout.py` in der Liste `SERIEN` eine Zeile ergänzen (Seitentitel mit `{J}` für das Jahr).

## Selbstüberwachung – `quellen.py`
Jede Quelle meldet ihren letzten erfolgreichen Abruf in `data/auto/_quellen.json`. Liefert eine Quelle in ihrer Saison zu lange nichts
(z.B. FIS 7 Tage, TV-Programm 3 Tage), erscheint ein Issue «Hinweis: Quelle defekt – …». Die alten Daten bleiben solange im Kalender.

## Nachrichtenwächter (alle 3 Stunden) – `fetch_news.py`
- Durchsucht Google News (Deutsch und Englisch) sowie DirtFish, Cyclingnews, Pinkbike, Gripped und SRF Sport nach Meldungen
  über Absagen, Verschiebungen und neue Kalender – für Hard Enduro, Rallye, Langstrecke, Rennrad, MTB, Triathlon und Klettern.
- **Mit KI-Schlüssel:** Die KI ordnet Meldungen den Terminen zu. Übernommen wird nur, was sie mit einem wörtlichen Zitat aus der Meldung
  belegt (das Programm prüft das Zitat nach). Klare Absagen/Verschiebungen erscheinen sofort im Kalender (❌/🔁) und als GitHub-Issue
  «Kalender automatisch geändert: …». Alles andere (neuer Saisonkalender, Ortswechsel, neue Rennen) kommt als Issue «Bitte prüfen: …».
- **Ohne Schlüssel:** nur Stichwortvergleich, nur Issues, keine Änderung am Kalender.
- Falsch erkannt? In `data/auto/news.json` den Eintrag mit der id löschen und speichern.
- Höchstens 8 Issues pro Lauf. Gesehene Meldungen merkt sich `data/auto/_news_gesehen.json`.

### KI-Schlüssel einrichten (einmalig, gratis)
Empfohlen: **Mistral** (französischer Anbieter). console.mistral.ai → anmelden, Telefonnummer bestätigen, Gratis-Plan «Experiment»,
«API Keys» → Schlüssel erstellen. Im Repo als Secret **`MISTRAL_SCHLUESSEL`** speichern. Fertig.
Hinweis: Im Gratis-Plan darf Mistral die Anfragen (hier nur öffentliche Schlagzeilen) zum Training verwenden.

Alternative: **Groq** (Gratis-Plan ohne Kreditkarte; bei Überschreitung gibt es nur eine Pause, keine Kosten).
1. https://console.groq.com öffnen, anmelden, «API Keys» → «Create API Key», Schlüssel (beginnt mit `gsk_`) kopieren.
2. Im Repo (im Browser, nicht in der GitHub-App): Settings → Secrets and variables → Actions → «New repository secret»,
   Name `KI_SCHLUESSEL`, Wert = Schlüssel.
3. Fertig. Das Programm erkennt Groq am Schlüssel und wählt das Modell selbst. Beim ersten Lauf mit KI werden die letzten 45 Tage nachgeholt.
- Alternativ geht ein Google-Gemini-Schlüssel (aistudio.google.com/apikey). In der Schweiz ist der Gratis-Plan von Gemini aber eingeschränkt.
- Anderer Anbieter mit OpenAI-kompatibler Schnittstelle (z.B. Groq): unter «Variables» `KI_URL` (…/chat/completions) und `KI_MODELL` setzen.

## Von Hand (alle übrigen Sportarten)
Läuft eine dieser Sportarten in weniger als 6 Monaten aus, eröffnet der Ablauf automatisch ein GitHub-Issue
„Hinweis: …“ – GitHub schickt dazu eine E-Mail. Dann die neue Saison eintragen (oder Claude darum bitten).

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
Bei Sportarten mit automatischer Quelle (Ski, Langlauf, Biathlon, Freestyle) ersetzen die offiziellen Daten die Handeinträge desselben Tages.
Für Sonderevents, die zusätzlich stattfinden (X Games, Engadin Skimarathon, Biathlon auf Schalke), `"extra": true` setzen – dann bleiben sie stehen.
Dort steht unter `_startzeit` auch, was die Uhrzeit eines Termins bedeutet – in den Begriffen der Sportart (Rennstart, Start des Laufs,
Kickoff, Beginn des Finals, Startschuss …). Schlüssel: `sportart` oder `sportart:x`, wobei x ein Emoji oder Stichwort aus dem Titel ist
(z.B. `ski-alpin:lauf`, `freestyle:🏁`); der erste passende Eintrag gewinnt.
Fehlerhafte Daten brechen den Bau ab – dann bleibt der zuletzt veröffentlichte Kalender online.
