#!/usr/bin/env python3
"""Baut aus data/<JJJJ-MM>/<sportart>.json die abonnierbaren Kalender.
Aufruf: python3 build.py [Zielordner]   (Standard: _site). Bricht bei Datenfehlern ab."""
import json, datetime as dt, hashlib, os, sys, glob, re
from zoneinfo import ZoneInfo
ZH = ZoneInfo("Europe/Zurich")

ROOT = os.path.dirname(os.path.abspath(__file__))
CATS = {"ski-alpin": "Ski alpin", "biathlon": "Biathlon", "langlauf": "Langlauf", "motorsport": "Motorsport",
        "rennrad": "Rennrad", "mtb": "MTB", "triathlon": "Triathlon", "klettern": "Klettern"}
GROUPS = {"alle": None, "wintersport": ["ski-alpin", "biathlon", "langlauf"], "motorsport": ["motorsport"],
          "rennrad": ["rennrad"], "mtb": ["mtb"], "triathlon": ["triathlon"], "klettern": ["klettern"]}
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
    return merge_auto(evs), sender

def local_date(e):
    if "start" in e:
        return dt.datetime.strptime(e["start"], TFMT).replace(tzinfo=dt.timezone.utc).astimezone(ZH).date().isoformat()
    return e["date"]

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
        if os.path.basename(path).startswith("_"): continue
        for e in json.load(open(path, encoding="utf-8")):
            if e.get("cancel"): marks.append(e); continue
            e["_cat"] = e.pop("cat"); e.setdefault("checked", checked); auto.append(e)
    groups = {}
    for e in auto: groups.setdefault((e["_cat"], local_date(e)), []).append(e)
    out, used = [], set()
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

def vevent(e, sender, stamp):
    title = e["title"]
    st = e.get("status", "geplant")
    if st == "abgesagt": title = "❌ ABGESAGT: " + title
    elif st == "verschoben": title = "🔁 VERSCHOBEN: " + title
    parts = [e.get("note", ""), sender.get(e.get("tv"), "")]
    if e.get("flag") == "nahost": parts.append(sender["_nahost"])
    if "start" in e: parts.append(sender["_startzeit"])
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
    links = []
    for g, cats in GROUPS.items():
        sel = sorted([e for e in evs if cats is None or e["_cat"] in cats], key=lambda e: e.get("start") or e["date"])
        name = "Sport Free-TV" if g == "alle" else f"Sport: {g.capitalize()}"
        L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Sportkalender//DE", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             f"X-WR-CALNAME:{name}", "X-WR-TIMEZONE:Europe/Zurich", "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
        for e in sel: L += vevent(e, sender, stamp)
        L.append("END:VCALENDAR")
        with open(os.path.join(out, f"{g}.ics"), "w", encoding="utf-8", newline="") as fh:
            fh.write("\r\n".join(fold(l) for l in L) + "\r\n")
        links.append(f'<li><a href="{g}.ics">{name}</a> ({len(sel)} Termine)</li>')
        print(f"{g}.ics: {len(sel)} Termine")
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as fh:
        fh.write("<!doctype html><meta charset=utf-8><title>Sportkalender</title><h1>Sportkalender (Free-TV / Gratis-Streams)</h1>"
                 f"<p>Stand: {dt.datetime.now(dt.timezone.utc):%d.%m.%Y %H:%M} UTC</p><ul>{''.join(links)}</ul>")
    open(os.path.join(out, ".nojekyll"), "w").close()

if __name__ == "__main__":
    main()
