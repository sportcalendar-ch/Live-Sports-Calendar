#!/usr/bin/env python3
"""Erzeugt aus data/events.json die abonnierbaren Kalender in docs/.
Aufruf: python3 build.py   (validiert die Daten und bricht bei Fehlern ab)"""
import json, datetime as dt, hashlib, os, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
GROUPS = {
    "alle": None,
    "wintersport": ["Ski alpin", "Biathlon", "Langlauf"],
    "motorsport": ["Motorsport"],
    "rennrad": ["Rennrad"],
    "mtb": ["MTB"],
    "triathlon": ["Triathlon"],
    "klettern": ["Klettern"],
}
CATS = {c for v in GROUPS.values() if v for c in v}
STATUS = {"geplant", "verschoben", "abgesagt"}

def validate(evs):
    ids, errs = set(), []
    for e in evs:
        i = e.get("id", "?")
        if i in ids: errs.append(f"{i}: doppelte id")
        ids.add(i)
        if e.get("cat") not in CATS: errs.append(f"{i}: unbekannte cat {e.get('cat')}")
        if e.get("status", "geplant") not in STATUS: errs.append(f"{i}: unbekannter status")
        if not e.get("title"): errs.append(f"{i}: title fehlt")
        if "start_utc" in e:
            s = dt.datetime.strptime(e["start_utc"], "%Y-%m-%dT%H:%MZ")
            en = dt.datetime.strptime(e["end_utc"], "%Y-%m-%dT%H:%MZ")
            if en <= s: errs.append(f"{i}: Ende vor Start")
        elif "date_start" in e:
            if dt.date.fromisoformat(e["date_end"]) < dt.date.fromisoformat(e["date_start"]):
                errs.append(f"{i}: date_end vor date_start")
        else:
            errs.append(f"{i}: weder start_utc noch date_start")
    if errs:
        sys.exit("FEHLER in events.json:\n" + "\n".join(errs))

def esc(s): return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

def fold(line):
    if len(line.encode()) <= 75: return line
    out, cur = [], b""
    for ch in line:
        cb = ch.encode()
        if len(cur) + len(cb) > (75 if not out else 74):
            out.append(cur.decode()); cur = b""
        cur += cb
    out.append(cur.decode())
    return "\r\n ".join(out)

def vevent(e, stamp):
    title = e["title"]
    if e.get("status") == "abgesagt": title = "❌ ABGESAGT: " + title
    elif e.get("status") == "verschoben": title = "🔁 VERSCHOBEN: " + title
    desc = e.get("description", "") + f"\n\nZuletzt geprüft: {e.get('last_checked', '?')}"
    seq = int(hashlib.md5(json.dumps(e, sort_keys=True).encode()).hexdigest()[:6], 16) % 100000
    L = ["BEGIN:VEVENT", f"UID:{e['id']}@sportkalender", f"DTSTAMP:{stamp}", f"SEQUENCE:{seq}"]
    if "start_utc" in e:
        f = lambda x: x.replace("-", "").replace(":", "")[:-1] + "00Z"
        L += [f"DTSTART:{f(e['start_utc'])}", f"DTEND:{f(e['end_utc'])}"]
    else:
        ds = dt.date.fromisoformat(e["date_start"]); de = dt.date.fromisoformat(e["date_end"]) + dt.timedelta(days=1)
        L += [f"DTSTART;VALUE=DATE:{ds:%Y%m%d}", f"DTEND;VALUE=DATE:{de:%Y%m%d}", "TRANSP:TRANSPARENT"]
    L += [f"SUMMARY:{esc(title)}", f"DESCRIPTION:{esc(desc)}", f"CATEGORIES:{esc(e['cat'])}"]
    if e.get("status") == "abgesagt": L.append("STATUS:CANCELLED")
    if e.get("location"): L.append(f"LOCATION:{esc(e['location'])}")
    L.append("END:VEVENT")
    return L

def sort_key(e): return e.get("start_utc") or e["date_start"]

def main():
    evs = json.load(open(os.path.join(ROOT, "data", "events.json"), encoding="utf-8"))
    validate(evs)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    for g, cats in GROUPS.items():
        sel = [e for e in evs if cats is None or e["cat"] in cats]
        name = "Sport Free-TV" if g == "alle" else f"Sport: {g.capitalize()}"
        L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Sportkalender//DE", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", f"X-WR-CALNAME:{name}", "X-WR-TIMEZONE:Europe/Zurich",
             "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
        for e in sorted(sel, key=sort_key): L += vevent(e, stamp)
        L.append("END:VCALENDAR")
        with open(os.path.join(ROOT, "docs", f"{g}.ics"), "w", encoding="utf-8", newline="") as f:
            f.write("\r\n".join(fold(l) for l in L) + "\r\n")
        print(f"docs/{g}.ics: {len(sel)} Termine")

if __name__ == "__main__":
    main()
