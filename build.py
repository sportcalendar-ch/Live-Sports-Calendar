#!/usr/bin/env python3
"""Baut aus data/<JJJJ-MM>/<sportart>.json die abonnierbaren Kalender.
Aufruf: python3 build.py [Zielordner]   (Standard: _site). Bricht bei Datenfehlern ab."""
import json, datetime as dt, hashlib, os, sys, glob, re
from zoneinfo import ZoneInfo
ZH = ZoneInfo("Europe/Zurich")

ROOT = os.path.dirname(os.path.abspath(__file__))
CATS = {"ski-alpin": "Ski alpin", "biathlon": "Biathlon", "langlauf": "Langlauf", "freestyle": "Ski Freestyle",
        "freeride": "Freeride", "motorsport": "Motorsport", "rennrad": "Rennrad", "mtb": "MTB", "triathlon": "Triathlon",
        "klettern": "Klettern", "nfl": "NFL"}
EMO_KAT = ("motorsport", "freestyle")   # Sportarten, deren Unterkalender am Emoji im Titel hängen
def _cat(*cs): return lambda e: e["_cat"] in cs
def _moto(*emo): return lambda e: e["_cat"] == "motorsport" and e["title"][:2].strip() in emo
def _fs(*emo): return lambda e: e["_cat"] == "freestyle" and e["title"][:2].strip() in emo
# Abo-Kalender: Dateiname -> (Anzeigename, Auswahl). Reihenfolge = Reihenfolge auf der Abo-Seite.
GROUPS = {
    "ski-alpin": ("Ski alpin", _cat("ski-alpin")), "biathlon": ("Biathlon", _cat("biathlon")),
    "langlauf": ("Langlauf", _cat("langlauf")), "freeski": ("Freeski (Big Air, Slopestyle, Halfpipe)", _fs("🤸")),
    "skicross": ("Skicross", _fs("🏁")), "buckelpiste": ("Buckelpiste & Aerials", _fs("〽️", "〽", "🌀")),
    "freeride": ("Freeride World Tour", _cat("freeride")), "hard-enduro": ("Hard Enduro", _moto("🏍️", "🏍")),
    "rallye": ("Rallye (WRC & Dakar/W2RC)", _moto("🚗", "🏜️", "🏜")), "langstrecke": ("Langstrecke (WEC & 24h Nürburgring)", _moto("🏁")),
    "rennrad": ("Rennrad", _cat("rennrad")), "mtb": ("MTB", _cat("mtb")), "triathlon": ("Triathlon", _cat("triathlon")),
    "klettern": ("Klettern", _cat("klettern")), "nfl": ("NFL", _cat("nfl")),
    "wintersport": ("Wintersport gesamt", _cat("ski-alpin", "biathlon", "langlauf", "freestyle", "freeride")),
    "motorsport": ("Motorsport gesamt", _cat("motorsport")), "alle": ("Alles", lambda e: True),
}
STATIC = ["motorsport", "rennrad", "mtb", "triathlon", "klettern"]   # ohne automatische Quelle
STATUS = {"geplant", "verschoben", "abgesagt"}
TFMT = "%Y-%m-%dT%H:%MZ"

def load():
    sender = json.load(open(os.path.join(ROOT, "data", "sender.json"), encoding="utf-8"))
    evs, errs, ids = [], [], set()
    for path in sorted(glob.glob(os.path.join(ROOT, "data", "*", "*.json"))):
        month, cat = path.split(os.sep)[-2], os.path.basename(path)[:-5]
        rel = f"data/{month}/{cat}.json"
        if month == "auto": continue
        if not re.fullmatch(r"\d{4}-\d{2}", month): errs.append(f"{rel}: Ordnername muss JJJJ-MM sein"); continue
        if cat not in CATS: errs.append(f"{rel}: unbekannte Sportart"); continue
        try: lst = json.load(open(path, encoding="utf-8"))
        except Exception as ex: errs.append(f"{rel}: JSON ungültig ({ex})"); continue
        for e in lst:
            i = e.get("id", "?"); where = f"{rel} [{i}]"
            if i in ids: errs.append(f"{where}: doppelte id")
            ids.add(i)
            if not e.get("title"): errs.append(f"{where}: title fehlt")
            if e.get("status", "geplant") not in STATUS: errs.append(f"{where}: status ungültig")
            if e.get("tv") and e["tv"] not in sender: errs.append(f"{where}: tv-Schlüssel '{e['tv']}' fehlt in sender.json")
            try:
                if "start" in e:
                    s, en = dt.datetime.strptime(e["start"], TFMT), dt.datetime.strptime(e["end"], TFMT)
                    if en <= s: errs.append(f"{where}: Ende vor Start")
                    first = e["start"]
                elif "date" in e:
                    if dt.date.fromisoformat(e.get("date_end", e["date"])) < dt.date.fromisoformat(e["date"]):
                        errs.append(f"{where}: date_end vor date")
                    first = e["date"]
                else:
                    errs.append(f"{where}: weder start noch date"); continue
                if first[:7] != month: errs.append(f"{where}: liegt nicht im Monat {month}")
            except Exception as ex:
                errs.append(f"{where}: Datumsformat ({ex})"); continue
            e["_cat"] = cat
            evs.append(e)
    if errs: sys.exit("FEHLER in den Daten:\n" + "\n".join(errs))
    evs = merge_auto(evs)
    apply_scout(evs)
    apply_news(evs)
    apply_tv(evs)
    return evs, sender

def local_date(e):
    if "start" in e:
        return dt.datetime.strptime(e["start"], TFMT).replace(tzinfo=dt.timezone.utc).astimezone(ZH).date().isoformat()
    return e["date"]

EXTRA = ("tv.json", "news.json", "scout.json")   # Zusatzinfos, keine eigenen Terminlisten

def _auto(name, leer):
    try: return json.load(open(os.path.join(ROOT, "data", "auto", name), encoding="utf-8"))
    except Exception: return leer

def _utc(x): return dt.datetime.strptime(x, TFMT).replace(tzinfo=dt.timezone.utc)
def _hm(x): return _utc(x).astimezone(ZH).strftime("%H:%M")
GEGEN = {"Damen": re.compile(r"Herren|Männer"), "Herren": re.compile(r"Damen|Frauen")}

def apply_tv(evs):
    """TV-Programm (data/auto/tv.json): Sender an passende Termine hängen, sonst neuen Termin anlegen."""
    checked = _auto("_stand.json", {}).get("letzter_lauf_utc", "?")[:10]
    for t in _auto("tv.json", []):
        zeile = " · ".join(f"{k['sender']} {_hm(k['start'])}–{_hm(k['end'])}" for k in t["kanaele"])
        info = f"{zeile} (Sendung: {t['titel']})"
        ts, te = _utc(t["start"]), _utc(t["end"])
        treffer = [e for e in evs if "start" in e and e["_cat"] == t["cat"]
                   and (t["cat"] not in EMO_KAT or e["title"][:2].strip() == t["emo"][:2].strip())
                   and _utc(e["start"]) < te and _utc(e["end"]) > ts
                   and not (t.get("gender") and GEGEN[t["gender"]].search(e["title"]))]
        if treffer:
            for e in treffer:
                if info not in e.setdefault("_tv", []): e["_tv"].append(info)
        else:
            evs.append({"id": t["id"], "_cat": t["cat"], "title": f"{t['emo']} {t['titel']}", "start": t["start"], "end": t["end"],
                        "note": "Automatisch im TV-Programm entdeckt (ca. 3 Tage im Voraus). Zeiten = Sendezeiten.",
                        "_tv": [info], "checked": checked})

STOPP = set("""rally rallye world championship tour race races grand prix hours stunden weltcup series cup women womens femmes feminin
femenina men herren damen start wrc wec w2rc mtb inkl hard enduro red bull classic final finale the and des del les von und
kletter boulder lead triathlon ironman t100 wtcs radrennen rundfahrt""".split())
ALIAS = {"flandern": "flanders", "mailand": "milan", "sanremo": "remo", "lombardei": "lombardia", "luttich": "liege",
         "nizza": "nice", "baskenland": "basque", "katalonien": "catalunya", "rom": "italia", "italien": "italia",
         "singapur": "singapore", "monte": "carlo", "nurburgring": "nurburgring"}

def worte(t):
    import unicodedata
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return {ALIAS.get(w, w) for w in re.findall(r"[a-z]{3,}", t)} - STOPP

def _spanne(e):
    a = local_date(e)
    z = (_utc(e["end"]).astimezone(ZH).date().isoformat() if "start" in e else e.get("date_end", e["date"]))
    return dt.date.fromisoformat(a), dt.date.fromisoformat(z)

def apply_scout(evs):
    """Saison-Scout (data/auto/scout.json, aus Wikipedia): fehlende Rennen ergänzen, dort vermerkte Absagen übernehmen."""
    for s in _auto("scout.json", []):
        s = dict(s); s["_cat"] = s.pop("cat")
        gruppe = next((g for g, (_, pick) in GROUPS.items() if g not in ("wintersport", "motorsport", "alle") and pick(s)), None)
        if not gruppe: continue
        pick = GROUPS[gruppe][1]
        a, z = _spanne(s)
        ws = worte(s["title"])
        gleiche = [e for e in evs if pick(e) and not e["id"].startswith("wiki-")]
        treffer = []
        for e in gleiche:
            ea, ez = _spanne(e)
            if ea > z + dt.timedelta(days=2) or ez < a - dt.timedelta(days=2): continue
            if ws & worte(e["title"]) or (s.get("modus") == "alle" and e["title"][:2] == s["title"][:2] and gruppe != "rennrad"):
                treffer.append(e)
        if treffer:
            if s["status"] in ("abgesagt", "verschoben"):
                for e in treffer:
                    if e.get("status", "geplant") == "geplant":
                        e["status"] = s["status"]
                        e["note"] = f"⚠️ Laut Wikipedia («{s['quelle']}») {s['status']}. " + e.get("note", "")
            continue
        if s["status"] == "abgesagt": continue
        if s.get("modus") == "bekannt" and not any(ws & worte(e["title"]) for e in gleiche): continue
        for k in ("serie", "modus", "quelle"): s.pop(k, None)
        evs.append(s)

def apply_news(evs):
    """Nachrichtenwächter (data/auto/news.json): erkannte Absagen/Verschiebungen übernehmen."""
    news = _auto("news.json", {})
    for e in evs:
        n = news.get(e["id"])
        if not n: continue
        if n.get("status") in STATUS: e["status"] = n["status"]
        e["note"] = f"⚠️ {n.get('hinweis', '')} (automatisch erkannt am {n.get('erkannt', '?')}, Quelle: {n.get('quelle', '?')})  " + e.get("note", "")

def merge_auto(evs):
    """Offizielle Daten (data/auto) ersetzen die recherchierten Termine desselben Tages."""
    adir = os.path.join(ROOT, "data", "auto")
    if not os.path.isdir(adir): return evs
    stand = {}
    try: stand = json.load(open(os.path.join(adir, "_stand.json"), encoding="utf-8"))
    except Exception: pass
    checked = stand.get("letzter_lauf_utc", "?")[:10]
    auto, marks = [], []
    for path in glob.glob(os.path.join(adir, "*.json")):
        if os.path.basename(path).startswith("_") or os.path.basename(path) in EXTRA: continue
        for e in json.load(open(path, encoding="utf-8")):
            if e.get("cancel"): marks.append(e); continue
            e["_cat"] = e.pop("cat"); e.setdefault("checked", checked); auto.append(e)
    groups = {}
    for e in auto: groups.setdefault((e["_cat"], local_date(e)), []).append(e)
    extra = [e for e in evs if e.get("extra")]       # Sonderevents (z.B. X Games) bleiben neben den offiziellen Daten stehen
    evs = [e for e in evs if not e.get("extra")]
    out, used = list(extra), set()
    cur_groups = {}
    for e in evs: cur_groups.setdefault((e["_cat"], local_date(e)), []).append(e)
    for key, cur in cur_groups.items():
        a = groups.get(key)
        if a and len(a) >= len(cur):
            used.add(key)            # Tag wird komplett aus offiziellen Daten übernommen
        else:
            out += cur
    for key, a in groups.items():
        if key in used or key not in cur_groups: out += a
    for m in marks:                  # Absagen ohne Uhrzeit auf recherchierte Termine übertragen
        for e in out:
            if e["_cat"] == m["cat"] and local_date(e) == m["date"] and (not m.get("gender") or m["gender"] in e["title"]) \
               and (not m.get("disc") or m["disc"] in e["title"]):
                e["status"] = "abgesagt"
    return out

def esc(s): return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

def fold(line):
    if len(line.encode()) <= 75: return line
    out, cur = [], b""
    for ch in line:
        cb = ch.encode()
        if len(cur) + len(cb) > (75 if not out else 74): out.append(cur.decode()); cur = b""
        cur += cb
    out.append(cur.decode())
    return "\r\n ".join(out)

def startzeit(e, sender):
    """Hinweis, was die Startzeit bedeutet – in den Begriffen der jeweiligen Sportart (data/sender.json, «_startzeit»).
    Zuerst gilt der erste Schlüssel «sportart:x», dessen x (Emoji oder Stichwort) im Titel vorkommt, dann «sportart», dann «standard»."""
    sz = sender["_startzeit"]
    if isinstance(sz, str): return sz
    cat, titel = e["_cat"], e["title"].lower()
    text = next((v for k, v in sz.items() if k.startswith(cat + ":") and k.split(":", 1)[1].lower() in titel), None)
    return f"{text or sz.get(cat) or sz['standard']} {sz.get('_zusatz', '')}".strip()

def vevent(e, sender, stamp):
    title = e["title"]
    st = e.get("status", "geplant")
    if st == "abgesagt": title = "❌ ABGESAGT: " + title
    elif st == "verschoben": title = "🔁 VERSCHOBEN: " + title
    if e.get("_tv"): title += " 📺"
    parts = [("📺 Live im Free-TV laut Programm: " + " | ".join(e["_tv"]) + ".") if e.get("_tv") else "",
             e.get("note", ""), sender.get(e.get("tv"), "")]
    if e.get("flag") == "nahost": parts.append(sender["_nahost"])
    if "start" in e and not e["id"].startswith("tv-"): parts.append(startzeit(e, sender))
    desc = " ".join(p for p in parts if p).strip() + f"\n\nZuletzt geprüft: {e.get('checked', '?')}"
    seq = int(hashlib.md5(json.dumps({k: v for k, v in e.items() if k != "checked"}, sort_keys=True).encode()).hexdigest()[:6], 16) % 100000
    L = ["BEGIN:VEVENT", f"UID:{e['id']}@sportkalender", f"DTSTAMP:{stamp}", f"SEQUENCE:{seq}"]
    if "start" in e:
        f = lambda x: dt.datetime.strptime(x, TFMT).strftime("%Y%m%dT%H%M%SZ")
        L += [f"DTSTART:{f(e['start'])}", f"DTEND:{f(e['end'])}"]
    else:
        ds = dt.date.fromisoformat(e["date"]); de = dt.date.fromisoformat(e.get("date_end", e["date"])) + dt.timedelta(days=1)
        L += [f"DTSTART;VALUE=DATE:{ds:%Y%m%d}", f"DTEND;VALUE=DATE:{de:%Y%m%d}", "TRANSP:TRANSPARENT"]
    L += [f"SUMMARY:{esc(title)}", f"DESCRIPTION:{esc(desc)}", f"CATEGORIES:{esc(CATS[e['_cat']])}"]
    if st == "abgesagt": L.append("STATUS:CANCELLED")
    if e.get("loc"): L.append(f"LOCATION:{esc(e['loc'])}")
    L.append("END:VEVENT")
    return L

def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "_site")
    evs, sender = load()
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    os.makedirs(out, exist_ok=True)
    rows = []
    for g, (label, pick) in GROUPS.items():
        sel = sorted([e for e in evs if pick(e)], key=lambda e: e.get("start") or e["date"])
        name = "Sport Free-TV" if g == "alle" else f"Sport: {label}"
        L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Sportkalender//DE", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             f"X-WR-CALNAME:{name}", "X-WR-TIMEZONE:Europe/Zurich", "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
        for e in sel: L += vevent(e, sender, stamp)
        L.append("END:VCALENDAR")
        with open(os.path.join(out, f"{g}.ics"), "w", encoding="utf-8", newline="") as fh:
            fh.write("\r\n".join(fold(l) for l in L) + "\r\n")
        rows.append((g, label, len(sel)))
        print(f"{g}.ics: {len(sel)} Termine")
    # Warnungen: Sportarten ohne automatische Quelle, deren Termine bald auslaufen
    today = dt.date.today(); warn = []
    for c in STATIC:
        last = max([(e.get("start") or e.get("date_end") or e["date"])[:10] for e in evs if e["_cat"] == c] or ["0000-00-00"])
        if last < (today + dt.timedelta(days=180)).isoformat():
            warn.append(f"{CATS[c]}: letzter Termin am {last} – Kalender für die nächste Saison von Hand ergänzen (siehe PFLEGE.md).")
    try:
        from quellen import warnungen
        warn += warnungen()
    except Exception as ex: print(f"Quellenprüfung fehlgeschlagen: {ex}")
    json.dump(warn, open(os.path.join(out, "warnungen.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    write_index(out, rows, warn)
    open(os.path.join(out, ".nojekyll"), "w").close()

BASE = "sportcalendar-ch.github.io/Live-Sports-Calendar"

def write_index(out, rows, warn):
    items = "".join(
        f'<li><span><b>{lab}</b><small>{n} Termine</small></span>'
        f'<a class=btn href="webcal://{BASE}/{g}.ics">Abonnieren</a>'
        f'<a class=lnk href="https://calendar.google.com/calendar/r?cid=webcal://{BASE}/{g}.ics">Google</a>'
        f'<button onclick="navigator.clipboard.writeText(\'https://{BASE}/{g}.ics\');this.textContent=\'kopiert\'">Link</button></li>'
        for g, lab, n in rows)
    w = "".join(f"<li>{x}</li>" for x in warn)
    html = f"""<!doctype html><html lang=de><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Sportkalender Free-TV</title><style>
body{{font-family:-apple-system,system-ui,sans-serif;max-width:640px;margin:0 auto;padding:20px;color:#1d1d1f;background:#fafafa}}
h1{{font-size:1.5em;margin:.2em 0}} p{{color:#555;line-height:1.45}} ul{{list-style:none;padding:0}}
li{{display:flex;align-items:center;gap:8px;background:#fff;border:1px solid #e5e5e5;border-radius:12px;padding:10px 12px;margin:8px 0}}
li span{{flex:1}} small{{display:block;color:#888}} .btn{{background:#0a84ff;color:#fff;padding:7px 12px;border-radius:8px;text-decoration:none}}
.lnk{{color:#0a84ff;text-decoration:none;font-size:.9em}} button{{border:1px solid #ccc;background:#fff;border-radius:8px;padding:6px 8px}}
.warn li{{background:#fff8e6;border-color:#f0d58a;display:block}}</style>
<h1>📺 Sportkalender (Free-TV & Gratis-Streams)</h1>
<p>Wähle aus, was du sehen willst – jede Sportart ist ein eigener Kalender. «Abonnieren» öffnet direkt deine Kalender-App (iPhone/Mac).
Abbestellen: auf dem iPhone unter Einstellungen → Kalender → Accounts → Abonnierte Kalender. Ein- und ausblenden in der Kalender-App unter «Kalender».</p>
<p>Alle Zeiten erscheinen automatisch in deiner Ortszeit. Ski alpin, Freestyle, Biathlon, Langlauf, Freeride World Tour und NFL werden stündlich aus offiziellen Quellen aktualisiert.
Bei der Freeride World Tour steht jeder Stopp zuerst als Block über das Wetterfenster im Kalender; sobald der Wettkampftag bestätigt ist, wird daraus ein Termin an diesem Tag.
Zusätzlich wird stündlich das TV-Programm von SRF, ARD, ZDF, ORF, Eurosport 1, RTL, NITRO, ServusTV u.a. durchsucht: Termine mit 📺 sind dort als Live-Übertragung angekündigt (Sender und Zeiten stehen in der Notiz).
Ein Nachrichtenwächter markiert gemeldete Absagen und Verschiebungen.</p>
<ul>{items}</ul>{('<h3>Hinweise</h3><ul class=warn>' + w + '</ul>') if warn else ''}
<p><small>Stand: {dt.datetime.now(dt.timezone.utc):%d.%m.%Y %H:%M} UTC · Quellen: FIS, IBU, Freeride World Tour, ESPN-Spielplan, TV-Programm (epgshare01), Nachrichten, eigene Recherche · ohne Gewähr</small></p></html>"""
    open(os.path.join(out, "index.html"), "w", encoding="utf-8").write(html)

if __name__ == "__main__":
    main()
