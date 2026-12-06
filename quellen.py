"""Selbstüberwachung: Jede Datenquelle meldet hier ihren letzten erfolgreichen Abruf.
build.py erzeugt daraus eine Warnung (-> GitHub-Issue), wenn eine Quelle zu lange nichts geliefert hat."""
import json, os, datetime as dt

DATEI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "auto", "_quellen.json")

# Quelle -> (Anzeigename, Tage ohne Erfolg bis zur Warnung, Monate in denen sie liefern muss)
REGELN = {
    "fis-ski":   ("FIS-Feed Ski alpin", 7, {10, 11, 12, 1, 2, 3}),
    "fis-ll":    ("FIS-Feed Langlauf", 7, {11, 12, 1, 2, 3}),
    "fis-fs":    ("FIS-Feed Freestyle", 7, {11, 12, 1, 2, 3}),
    "ibu":       ("IBU-Webseite Biathlon", 10, {12, 1, 2, 3}),
    "fwt":       ("Freeride-World-Tour-Webseite", 7, {12, 1, 2, 3}),
    "espn-nfl":  ("NFL-Spielplan (ESPN)", 7, {9, 10, 11, 12, 1}),
    "tv":        ("TV-Programm (epgshare01)", 3, set(range(1, 13))),
    "news":      ("Nachrichten-Feeds", 3, set(range(1, 13))),
    "wikipedia": ("Wikipedia-Saisonseiten", 7, set(range(1, 13))),
}

def _lade():
    try: return json.load(open(DATEI, encoding="utf-8"))
    except Exception: return {}

def melde(name, ok, anzahl=None):
    """Nur ein Erfolg wird gespeichert (Datum), damit die Datei höchstens einmal am Tag ändert."""
    if not ok: return
    d = _lade()
    heute = dt.date.today().isoformat()
    if d.get(name, {}).get("ok") == heute: return
    d[name] = {"ok": heute, "anzahl": anzahl}
    json.dump(d, open(DATEI, "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)

def warnungen(heute=None):
    heute = heute or dt.date.today()
    d, out = _lade(), []
    for name, (label, tage, monate) in REGELN.items():
        if heute.month not in monate: continue
        ok = d.get(name, {}).get("ok")
        if not ok: continue                      # noch nie gelaufen -> erst nach dem ersten Erfolg überwachen
        alter = (heute - dt.date.fromisoformat(ok)).days
        if alter >= tage:
            out.append(f"Quelle defekt – {label}: seit {alter} Tagen kein erfolgreicher Abruf (zuletzt {ok}). "
                       "Die zuletzt gespeicherten Termine bleiben im Kalender. Vermutlich hat sich die Webseite geändert – Skript prüfen.")
    return out
