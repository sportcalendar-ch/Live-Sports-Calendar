#!/usr/bin/env python3
"""Holt Ski alpin, Langlauf (FIS-Feed) und Biathlon (biathlonworld.com) ohne KI
und schreibt data/auto/<sportart>.json. Bei Fehlern oder auffällig wenigen Rennen
bleibt die letzte gute Datei stehen."""
import json, re, os, sys, datetime as dt, urllib.request
from quellen import melde

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "data", "auto")
UA = {"User-Agent": "Mozilla/5.0 (Sportkalender; github.com/jonasmichel-spec/Live-Sports-Calendar)"}
TFMT = "%Y-%m-%dT%H:%MZ"
NOW = dt.datetime.now(dt.timezone.utc)
log = []

def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")

def iso(t): return t.strftime(TFMT)

# ---------------- FIS iCal ----------------
def parse_ics(text):
    text = re.sub(r"\r?\n[ \t]", "", text)  # unfold
    evs = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        e = {}
        for line in block.strip().splitlines():
            if ":" not in line: continue
            k, v = line.split(":", 1)
            e[k.split(";")[0]] = v.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")
        evs.append(e)
    return evs

def ics_time(v):
    v = v.strip()
    if v.endswith("Z"): return dt.datetime.strptime(v, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
    return None

AL_DISC = [("team combined", "Team-Kombination"), ("alpine combined", "Kombination"), ("team parallel", "Team-Parallel (Mixed)"),
           ("parallel", "Parallel"), ("giant slalom", "Riesenslalom"), ("super g", "Super-G"), ("downhill", "Abfahrt"),
           ("slalom", "Slalom"), ("team event", "Team-Event (Mixed)")]
GEN = {"men": "Herren", "women": "Damen", "mixed": "Mixed", "men & women": "Damen & Herren"}

def cc_name(ev):
    s = ev
    for a, b in [("Interval Start", "Einzelstart"), ("Mass Start Heat", "Massenstart (Heats)"), ("Mass Start", "Massenstart"),
                 ("Sprint Qualification", "Sprint · Qualifikation"), ("Sprint Final", "Sprint · Finals"),
                 ("Team Sprint Qualification", "Team-Sprint · Qualifikation"), ("Team Sprint Final", "Team-Sprint · Finals"),
                 ("Team Sprint", "Team-Sprint"), ("Pursuit", "Verfolgung"), ("Relay", "Staffel"), ("Classic", "klassisch"),
                 ("Free", "Skating"), ("Mixed", "Mixed")]:
        s = s.replace(a, b)
    return s.replace("km", " km")

def cc_dur(name):
    n = name.lower()
    if "50 km" in n or "50km" in n: return 150
    if "sprint" in n: return 75
    if "relay" in n or "staffel" in n: return 85
    return 70

def fis(sector, season, cat):
    url = f"https://www.fis-ski.com/DB/services/public/icalendar-feed-fis-events.html?seasoncode={season}&sectorcode={sector}&categorycode={cat}"
    out = []
    for e in parse_ics(get(url)):
        start = ics_time(e.get("DTSTART", ""))
        desc = e.get("DESCRIPTION", "")
        summ = e.get("SUMMARY", "")
        if not start:
            ds = re.sub(r"[^0-9]", "", e.get("DTSTART", ""))[:8]
            if ds and re.search(r"\bcancel", desc + summ, re.I):
                g0 = re.search(r"Gender:\s*([A-Za-z &]+?)(?:\\|\n|Event:|$)", desc)
                ev0 = re.search(r"Event:\s*(.*?)\s+Run 1", desc, re.S)
                out.append(dict(cancel=True, cat="ski-alpin" if sector == "AL" else "langlauf",
                                date=f"{ds[:4]}-{ds[4:6]}-{ds[6:8]}", gender=GEN.get((g0.group(1).strip().lower() if g0 else ""), ""),
                                disc=next((b for a, b in AL_DISC if ev0 and a in ev0.group(1).lower()), "")))
            continue
        m = re.search(r"Event:\s*(.*?)\s+Run 1 loc:\s*(\d{1,2}:\d{2})(?:\s+Run 2 loc:\s*(\d{1,2}:\d{2}))?", desc, re.S)
        evname = (m.group(1) if m else summ.split("World Cup")[-1]).strip()
        if "training" in evname.lower() or "training" in summ.lower(): continue
        g = re.search(r"Gender:\s*([A-Za-z &]+?)(?:\\|\n|Event:|$)", desc)
        gender = GEN.get((g.group(1).strip().lower() if g else ""), "")
        loc = re.sub(r"\s*-\s*(Alpine Skiing|Cross-Country).*$", "", summ).strip()
        loc = loc.replace("Val Gardena-Groeden Südtirol", "Gröden").replace("Val d'Isere", "Val d'Isère").replace("Kitzbuehel", "Kitzbühel").replace("Are ", "Åre ")
        wm = cat == "WSC" or "World Championships" in summ
        status = "abgesagt" if re.search(r"\bcancel", desc + summ, re.I) else "geplant"
        uid = e.get("UID", "").strip() or f"{sector}{start:%Y%m%d%H%M}"
        if sector == "AL":
            dname = next((b for a, b in AL_DISC if a in evname.lower()), evname)
            gtxt = "" if gender in ("Mixed", "") and "Mixed" in dname else gender
            title = f"⛷️ {'WM: ' if wm else ''}{dname} {gtxt}".strip() + f" – {loc}"
            speed = dname in ("Abfahrt", "Super-G")
            base = dict(cat="ski-alpin", tv="SKI", loc=loc, status=status,
                        note="Ski-WM (Quelle: FIS)." if wm else "Ski-Weltcup (Quelle: FIS).")
            if m and m.group(3):
                r1, r2 = [dt.datetime.strptime(x, "%H:%M") for x in (m.group(2), m.group(3))]
                s2 = start + (r2 - r1)
                out.append(dict(base, id=f"fis-{uid}-r1", title=title + " · 1. Lauf", start=iso(start), end=iso(start + dt.timedelta(minutes=75))))
                out.append(dict(base, id=f"fis-{uid}-r2", title=title + " · 2. Lauf", start=iso(s2), end=iso(s2 + dt.timedelta(minutes=75))))
            else:
                out.append(dict(base, id=f"fis-{uid}", title=title, start=iso(start), end=iso(start + dt.timedelta(minutes=120 if speed else 90))))
        else:
            n = cc_name(evname)
            title = f"🎿 {'WM: ' if wm else ''}{n} {gender}".strip() + f" – {loc}"
            if "Tour de Ski" in desc + summ: title += " (Tour de Ski)"
            out.append(dict(id=f"fis-{uid}", cat="langlauf", tv="LL", loc=loc, status=status, title=title,
                            note="Langlauf-WM (Quelle: FIS)." if wm else "Langlauf-Weltcup (Quelle: FIS).",
                            start=iso(start), end=iso(start + dt.timedelta(minutes=cc_dur(evname)))))
    return out

# ---------------- Biathlon ----------------
BIA_PLACE = {"Otepaa": "Otepää", "Oestersund": "Östersund", "Nove Mesto na Morave": "Nové Město", "Antholz-Anterselva": "Antholz",
             "Le Grand Bornand": "Le Grand-Bornand", "Oslo Holmenkollen": "Oslo Holmenkollen"}
BIA_DUR = {"SP": 105, "PU": 50, "MS": 45, "IN": 110, "SI": 60, "RL": 80, "MX": 75, "SR": 45}

def bia_title(desc):
    s = desc
    for a, b in [("Single Mixed Relay", "Single-Mixed-Staffel"), ("Mixed Relay", "Mixed-Staffel"), ("Short Individual", "Kurzeinzel"),
                 ("Individual", "Einzel"), ("Mass Start", "Massenstart"), ("Pursuit", "Verfolgung"), ("Sprint", "Sprint"), ("Relay", "Staffel")]:
        if a in s:
            disc = b; break
    else:
        disc = s
    g = "Damen" if s.startswith("Women") else "Herren" if s.startswith("Men") else ""
    km = re.search(r"(\d+(?:\.\d+)?)\s*km", s)
    return f"{disc} {g}".strip(), (km.group(1).replace(".", ",") + " km") if km else ""

def next_data(html):
    return json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S).group(1))["props"]["pageProps"]

def biathlon():
    pp = next_data(get("https://www.biathlonworld.com/calendar"))
    events = [e for e in pp["eventInitialState"]["events"] if e.get("Level") == 1]
    out = []
    for ev in events:
        eid = ev["EventId"]
        page = next_data(get(f"https://www.biathlonworld.com/calendar?eventId={eid}"))
        comps = [c for c in page.get("competitionsInitialState") or [] if c.get("RaceId", "").startswith(eid)]
        place = BIA_PLACE.get(ev["ShortDescription"], ev["ShortDescription"]) + f" ({ev.get('Nat','')})"
        wm = "Championships" in ev.get("Description", "")
        for c in comps:
            if not c.get("StartTime"): continue
            st = dt.datetime.strptime(c["StartTime"][:16], "%Y-%m-%dT%H:%M").replace(tzinfo=dt.timezone.utc)
            name, km = bia_title(c.get("ShortDescription") or c.get("Description", ""))
            status = "abgesagt" if "cancel" in (c.get("StatusText", "") + c.get("ScheduleStatus", "")).lower() else "geplant"
            out.append(dict(id=c["RaceId"], cat="biathlon", tv="BIA", status=status, loc=place,
                            title=f"🎯 {'WM: ' if wm else ''}{name} – {place}",
                            note=("Biathlon-WM" if wm else "Biathlon-Weltcup") + (f", {km}" if km else "") + " (Quelle: IBU).",
                            start=iso(st), end=iso(st + dt.timedelta(minutes=BIA_DUR.get(c.get("DisciplineId"), 75)))))
    return out


# ---------------- NFL (ESPN-Spielplan, frei zugänglich) ----------------
NFL_TV = ("Frei: RTL zeigt jeden Sonntag ein Topspiel um ca. 19 Uhr und eines um ca. 22:25 Uhr, dazu meist Sunday Night und "
          "Monday Night Football sowie Playoffs und Super Bowl. Welche Paarung RTL zeigt, wird jeweils in der Spielwoche bekanntgegeben "
          "(RTL/NITRO in der Schweiz über Kabel/IPTV empfangbar).")

def nfl():
    season = NOW.year if NOW.month >= 3 else NOW.year - 1
    allev = []
    for y in (season, season + 1):
        for stype, weeks in ((2, range(1, 19)), (3, range(1, 6))):
            for w in weeks:
                try:
                    d = json.loads(get(f"https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates={y}&seasontype={stype}&week={w}"))
                except Exception:
                    continue
                for e in d.get("events", []):
                    e["_stype"], e["_week"] = stype, w
                    allev.append(e)
            if y > season and not allev: break
    out, sunday_slots = [], {}
    for e in allev:
        c = e["competitions"][0]
        st = dt.datetime.strptime(e["date"][:16], "%Y-%m-%dT%H:%M").replace(tzinfo=dt.timezone.utc)
        nets = " ".join(n for b in c.get("broadcasts", []) for n in b.get("names", []))
        stype = e["_stype"]
        venue = c.get("venue", {})
        country = (venue.get("address") or {}).get("country", "USA")
        name = e.get("name", "").replace(" at ", " @ ")
        status = "abgesagt" if "CANCEL" in e["status"]["type"]["name"] else "verschoben" if "POSTPONE" in e["status"]["type"]["name"] else "geplant"
        local = st.astimezone(dt.timezone(dt.timedelta(hours=-5)))   # grob US-Ostküste für den Wochentag
        snf = local.weekday() == 6 and local.hour >= 19 and "NBC" in nets
        mnf = local.weekday() == 0 and any(x in nets for x in ("ESPN", "ABC"))
        intl = country not in ("USA", "", None)
        playoff = stype == 3
        if "pro bowl" in name.lower() or (playoff and e["_week"] == 4): continue
        if st < NOW - dt.timedelta(days=2): continue
        if snf or mnf or intl or playoff:
            tag = ("Super Bowl" if playoff and e["_week"] == 5 else "Playoffs" if playoff else
                   "Sunday Night" if snf else "Monday Night" if mnf else "International Game")
            ev = dict(id=f"nfl-{e['id']}", cat="nfl", tv="NFL", status=status, loc=venue.get("fullName", ""),
                      title=f"🏈 NFL {tag}: {name}", note=f"US-Sender: {nets or '–'}.")
            if st.hour == 5 and st.minute == 0:      # Anstosszeit noch offen
                ev.update(date=(st - dt.timedelta(hours=5)).date().isoformat(), note=ev["note"] + " Anstosszeit noch offen.")
            else:
                ev.update(start=iso(st), end=iso(st + dt.timedelta(minutes=210)))
            out.append(ev)
        elif local.weekday() == 6:
            slot = "früh" if st.hour < 20 else "spät"
            sunday_slots.setdefault((local.date(), slot), []).append((st, name))
    for (day, slot), lst in sorted(sunday_slots.items()):
        if len(lst) < 2: continue          # nur die grossen Sonntags-Slots
        st = min(t for t, _ in lst); games = [n for _, n in sorted(lst)]
        out.append(dict(id=f"nfl-slot-{st:%Y%m%d%H%M}", cat="nfl", tv="NFL", status="geplant", loc="",
                        title=f"🏈 NFL-Sonntag: {'frühes' if slot == 'früh' else 'spätes'} Topspiel auf RTL",
                        note="Zur Auswahl (RTL zeigt eines davon): " + "; ".join(games) + ".",
                        start=iso(st), end=iso(st + dt.timedelta(minutes=210))))
    return out

# ---------------- Ablauf ----------------
def season_codes():
    y = NOW.year + (1 if NOW.month >= 7 else 0)   # FIS-Saison 2027 = Winter 26/27
    return [y, y + 1]

def save(name, evs, minimum, merge=False):
    path = os.path.join(OUT, f"{name}.json")
    old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else []
    if merge:
        ids = {e.get("id") for e in evs}
        evs = evs + [e for e in old if e.get("id") not in ids and not e.get("cancel")]
        minimum = 1
    if len(evs) < minimum or (name not in ("nfl",) and old and len(evs) < 0.5 * len(old)):
        log.append(f"{name}: nur {len(evs)} Rennen erhalten (vorher {len(old)}) – alte Daten bleiben")
        return
    # vergangene Rennen > 2 Tage entfernen
    cut = iso(NOW - dt.timedelta(days=2))
    marks = [e for e in evs if e.get("cancel")]
    evs = sorted([e for e in evs if not e.get("cancel") and (e.get("end") or e.get("date", "")) >= cut[:10]], key=lambda e: e.get("start") or e["date"])
    seen, uniq = set(), []
    for e in evs:
        if e["id"] in seen: continue
        seen.add(e["id"]); uniq.append(e)
    uniq += [m for m in marks if m["date"] >= cut[:10]]
    new = "[\n" + ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in uniq) + "\n]\n"
    if not os.path.exists(path) or open(path, encoding="utf-8").read() != new:
        open(path, "w", encoding="utf-8").write(new)
        log.append(f"{name}: {len(uniq)} Rennen, aktualisiert")
    else:
        log.append(f"{name}: {len(uniq)} Rennen, unverändert")

def main():
    os.makedirs(OUT, exist_ok=True)
    for name, fn, minimum in [
        ("ski-alpin", lambda: [x for s in season_codes() for c in ("WC", "WSC") for x in safe(lambda: fis("AL", s, c))], 5),
        ("langlauf", lambda: [x for s in season_codes() for c in ("WC", "WSC") for x in safe(lambda: fis("CC", s, c))], 5),
        ("biathlon", biathlon, 1),
        ("nfl", nfl, 1),
    ]:
        try:
            roh = fn()
            melde({"ski-alpin": "fis-ski", "langlauf": "fis-ll", "biathlon": "ibu", "nfl": "espn-nfl"}[name], len(roh) >= minimum, len(roh))
            save(name, roh, minimum, merge=(name == "biathlon"))
        except Exception as ex:
            log.append(f"{name}: FEHLER {type(ex).__name__}: {ex} – alte Daten bleiben")
    stand = {"letzter_lauf_utc": NOW.strftime("%Y-%m-%d %H:%M"), "protokoll": log}
    json.dump(stand, open(os.path.join(OUT, "_stand.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n".join(log))

def safe(f):
    try: return f()
    except Exception as ex:
        log.append(f"Teilabruf fehlgeschlagen: {type(ex).__name__}: {ex}")
        return []

if __name__ == "__main__":
    main()
