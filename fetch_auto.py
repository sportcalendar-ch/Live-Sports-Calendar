#!/usr/bin/env python3
"""Holt Ski alpin, Langlauf, Freestyle (FIS-Feed), Biathlon (biathlonworld.com), die Freeride World Tour
(freerideworldtour.com) und die NFL ohne KI und schreibt data/auto/<sportart>.json. Bei Fehlern oder
auffällig wenigen Terminen bleibt die letzte gute Datei stehen."""
import json, re, os, sys, html, datetime as dt, urllib.request
from quellen import melde

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "data", "auto")
UA = {"User-Agent": "Mozilla/5.0 (Sportkalender; github.com/sportcalendar-ch/Live-Sports-Calendar)"}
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

# ---------------- Freestyle (FIS iCal) ----------------
# FIS-Disziplin -> (Emoji = Unterkalender, Name im Kalender, Dauer in Minuten). Längere Namen stehen vorne.
FS_DISC = [("freeski big air", "🤸", "Big Air", 120), ("freeski slopestyle", "🤸", "Slopestyle", 120),
           ("freeski halfpipe", "🤸", "Halfpipe", 120), ("ski cross team", "🏁", "Skicross Team-Event", 90),
           ("ski cross", "🏁", "Skicross", 120), ("dual moguls team", "〽️", "Dual Moguls Team-Event", 90),
           ("dual moguls", "〽️", "Dual Moguls", 120), ("moguls", "〽️", "Buckelpiste", 120),
           ("aerials team", "🌀", "Aerials Team-Event", 90), ("aerials", "🌀", "Aerials", 120)]
FS_ORT = {"Beijing": "Peking", "3 Zinnen Dolomites": "Innichen", "Copper": "Copper Mountain", "Arosa Lenzerheide": "Arosa",
          "Val St. Come": "Val Saint-Côme", "Idre Fjall": "Idre Fjäll", "Are": "Åre"}

def freestyle(season, cat):
    """Weltcup und WM ohne Qualifikationen. Starten Damen und Herren gleichzeitig am selben Ort, gibt es einen Termin."""
    url = f"https://www.fis-ski.com/DB/services/public/icalendar-feed-fis-events.html?seasoncode={season}&sectorcode=FS&categorycode={cat}"
    roh = []
    for e in parse_ics(get(url)):
        summ, desc = e.get("SUMMARY", "").strip(), e.get("DESCRIPTION", "")
        name = re.sub(r"^.*?World (?:Cup|Championships?)\s*", "", summ).lower()
        if re.search(r"qualification|training", name): continue
        d = next((x for x in FS_DISC if name.startswith(x[0])), None)
        if not d: continue
        ort = re.sub(r"\s*-\s*Freestyle.*$", "", summ)
        m = re.fullmatch(r"(.*?)\s*\(([A-Z]{3})\)", ort)
        if m: ort = f"{FS_ORT.get(m.group(1), m.group(1))} ({m.group(2)})"
        g = re.search(r"Gender:\s*([A-Za-z &]+?)(?:\\|\n|Event:|$)", desc)
        start = ics_time(e.get("DTSTART", ""))
        tag = re.sub(r"[^0-9]", "", e.get("DTSTART", ""))[:8]
        if not start and len(tag) != 8: continue
        roh.append(dict(uid=e.get("UID", "").strip() or f"FS{tag}{d[2]}", emo=d[1], disc=d[2], dauer=d[3], ort=ort,
                        gender=GEN.get(g.group(1).strip().lower() if g else "", ""), start=start, tag=tag,
                        wm=cat == "WSC" or "World Championships" in summ, nacht="night event" in desc.lower(),
                        abgesagt=bool(re.search(r"\bcancel", desc + summ, re.I))))
    gruppen = {}
    for r in roh: gruppen.setdefault((r["ort"], r["disc"], r["start"] or r["tag"], r["wm"]), []).append(r)
    out = []
    for (ort, disc, _, wm), rs in gruppen.items():
        rs.sort(key=lambda r: r["uid"]); r0 = rs[0]
        gs = {r["gender"] for r in rs}
        gtxt = ("Damen & Herren" if {"Damen", "Herren"} <= gs else "(Mixed)" if gs == {"Mixed"}
                else next(iter(gs)) if len(gs) == 1 else "")
        serie = {"🤸": "Freeski", "🏁": "Skicross"}.get(r0["emo"], "Freestyle")
        nacht = (", Night Event" if r0["emo"] == "🤸" else ", unter Flutlicht") if r0["nacht"] else ""
        note = ("Freestyle-WM" if wm else f"{serie}-Weltcup") + nacht + " (Quelle: FIS)."
        ev = dict(id=f"fis-{r0['uid']}", cat="freestyle", tv="FS", loc=ort, note=note,
                  status="abgesagt" if all(r["abgesagt"] for r in rs) else "geplant",
                  title=f"{r0['emo']} {'WM: ' if wm else ''}{disc} {gtxt}".rstrip() + f" – {ort}")
        if r0["start"]:
            ev.update(start=iso(r0["start"]), end=iso(r0["start"] + dt.timedelta(minutes=r0["dauer"])))
        else:
            ev.update(date=f"{r0['tag'][:4]}-{r0['tag'][4:6]}-{r0['tag'][6:]}", note=note + " Startzeit noch offen.")
        out.append(ev)
    return out

# ---------------- Freeride World Tour (freerideworldtour.com) ----------------
FWT = "https://www.freerideworldtour.com"
FWT_LAND = {"ES": "ESP", "FR": "FRA", "GE": "GEO", "AT": "AUT", "US": "USA", "CH": "SUI", "CA": "CAN", "AD": "AND",
            "IT": "ITA", "DE": "GER", "NO": "NOR", "SE": "SWE", "JP": "JPN", "NZ": "NZL", "AR": "ARG", "CL": "CHI"}
MONATE_EN = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                             "september", "october", "november", "december"])}
ZONEN = {"CET": 1, "CEST": 2, "GMT": 0, "UTC": 0, "WET": 0, "WEST": 1, "EET": 2, "EEST": 3, "GET": 4,
         "EST": -5, "EDT": -4, "MST": -7, "MDT": -6, "PST": -8, "PDT": -7, "AKST": -9, "AKDT": -8}
FWT_NOTE = "Freeride World Tour (Ski & Snowboard, Damen & Herren)."

def sichtbar(seite):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", seite, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()

def _tag_en(monat, tag, jahr):
    try: return dt.date(int(jahr), MONATE_EN[monat.lower()], int(tag))
    except (KeyError, ValueError): return None

def fwt_fenster(text):
    """'The weather window runs from January 16–21, 2027' / 'March 27 – April 4, 2027' -> (erster, letzter Tag)"""
    m = re.search(r"weather window[^.]{0,40}?\b([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?\s*(?:[–—-]|to|until)\s*"
                  r"(?:([A-Za-z]+)\s+)?(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", text, re.I)
    if not m: return None
    a, z = _tag_en(m.group(1), m.group(2), m.group(5)), _tag_en(m.group(3) or m.group(1), m.group(4), m.group(5))
    return (a, z) if a and z and a <= z else None

def fwt_bestaetigt(text):
    """'officially confirmed for Thursday, January 15, 2026' / 'will take place on Saturday, March 28, 2026'"""
    treffer = re.findall(r"(?:confirmed for|take place on|be held on|is set for|goes? ahead on)\s+(?:[A-Za-z]+day,?\s+)?"
                         r"([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", text, re.I)
    return [d for d in (_tag_en(*t) for t in treffer) if d]

def fwt_zeit(text):
    """'Live coverage begins: 9.15 AM CET' -> (Stunde, Minute, UTC-Versatz) oder None"""
    m = re.search(r"(?:live coverage|live broadcast|live ?stream|broadcast)\s+(?:begins|starts)\s*(?:at|:)?\s*"
                  r"(\d{1,2})(?:[:.](\d{2}))?\s*([AaPp]\.?[Mm]\.?)?\s*\(?([A-Z]{3,4})\)?", text, re.I)
    if not m or m.group(4).upper() not in ZONEN: return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    ampm = (m.group(3) or "").lower().replace(".", "")
    if ampm == "pm" and h < 12: h += 12
    if ampm == "am" and h == 12: h = 0
    return (h, mi, ZONEN[m.group(4).upper()]) if h < 24 and mi < 60 else None

def _kopf(pp):
    """HTML-Text und Link des Kopfbereichs einer FWT-Seite (dort stehen Wetterfenster und Bestätigung)."""
    for b in (pp.get("node") or {}).get("blocksJSON") or []:
        if b.get("name") == "supt/header-text-media":
            a = b.get("attributes") or {}
            return a.get("text") or "", (a.get("button") or {}).get("href") or ""
    return "", ""

def fwt():
    """Jeder Stopp steht als ganztägiger Block über dem Wetterfenster im Kalender. Sobald die FWT den Wettkampftag
    bestätigt, wird daraus ein Termin an diesem Tag (mit Uhrzeit, wenn sie den Beginn der Übertragung nennt)."""
    liste = next_data(get(FWT + "/events/"))["node"]["initialData"]["events"]["events"]
    live_html, live_link, news = "", "", None
    try: live_html, live_link = _kopf(next_data(get(FWT + "/live/")))
    except Exception as ex: log.append(f"FWT: Live-Seite nicht lesbar ({type(ex).__name__})")
    heute, out = NOW.date(), []
    for ev in (liste.get("current") or []) + (liste.get("completed") or []):
        try: a0, z0 = (dt.datetime.fromisoformat(ev[k]).date() for k in ("start", "end"))
        except Exception: continue
        if z0 < heute - dt.timedelta(days=12): continue
        link = ev.get("link") or ""
        name = re.sub(r"^yeti\s+", "", re.sub(r"^\d{4}\s+|\s+by\s+.*$", "", ev.get("title", ""), flags=re.I), flags=re.I)
        name = re.sub(r"\bpro\b", "Pro", name).strip()
        land = FWT_LAND.get(ev.get("country") or "", ev.get("country") or "")
        loc = re.sub(r"\s*\bPro\b|\bXtreme\s+", "", name).strip() + (f" ({land})" if land else "")
        status, kopf, fenster = ev.get("status") or "", "", None
        try:
            seite = get(FWT + link)
            pp = next_data(seite)
            node = pp.get("node") or {}
            status = node.get("status") or status
            if node.get("start") and node.get("end"):
                a0, z0 = (dt.datetime.fromisoformat(node[k]).date() for k in ("start", "end"))
            kopf = sichtbar(_kopf(pp)[0])
            fenster = fwt_fenster(kopf) or fwt_fenster(sichtbar(seite))
        except Exception as ex:
            log.append(f"FWT {name}: Seite nicht lesbar ({type(ex).__name__}) – nur Grunddaten")
        a, z = fenster or (a0, z0)
        if max(z, z0) < heute - dt.timedelta(days=2): continue
        texte = [kopf]
        if link and link.rstrip("/") in live_html:          # Live-Seite kündigt diesen Stopp an
            texte.append(sichtbar(live_html))
            if news is None and live_link.startswith("/news"):
                try: news = sichtbar(get(FWT + live_link))
                except Exception: news = ""
            texte.append(news or "")
        tage = [d for t in texte for d in fwt_bestaetigt(t) if a - dt.timedelta(days=1) <= d <= z + dt.timedelta(days=3)]
        if not tage and a0 == z0 and a <= a0 <= z and (fenster is None or a < z):
            tage = [a0]                                      # FWT hat Start und Ende auf den Wettkampftag gesetzt
        zeit = next((x for x in map(fwt_zeit, texte) if x), None)
        abgesagt = "cancel" in status.lower() or bool(re.search(
            r"\b(?:has been|is)\s+(?:officially\s+)?(?:cancell?ed|called off)\b|\bwill not take place\b", kopf, re.I))
        basis = dict(id=f"fwt-{ev.get('id') or link.strip('/').split('/')[-1]}", cat="freeride", tv="FWT", loc=loc,
                     status="abgesagt" if abgesagt else "geplant", title=f"🏔️ FWT: {name}" + (f" ({land})" if land else ""))
        if tage and zeit:
            h, mi, off = zeit
            st = dt.datetime(tage[0].year, tage[0].month, tage[0].day, h, mi,
                             tzinfo=dt.timezone(dt.timedelta(hours=off))).astimezone(dt.timezone.utc)
            out.append(dict(basis, start=iso(st), end=iso(st + dt.timedelta(minutes=270)),
                            note=f"{FWT_NOTE} Wettkampftag bestätigt, Ende geschätzt (Quelle: freerideworldtour.com)."))
        elif tage:
            out.append(dict(basis, date=tage[0].isoformat(),
                            note=f"{FWT_NOTE} Wettkampftag bestätigt, Beginn der Übertragung noch offen – meist am Vormittag "
                                 "Ortszeit (Quelle: freerideworldtour.com)."))
        else:
            out.append(dict(basis, title=basis["title"] + " · Wetterfenster", date=a.isoformat(), date_end=z.isoformat(),
                            note=f"{FWT_NOTE} Wetterfenster {a.day}.{a.month}.–{z.day}.{z.month}.{z.year}: Der Wettkampftag "
                                 "wird kurzfristig festgelegt (meist 1–3 Tage vorher) und erscheint dann hier als eigener "
                                 "Termin (Quelle: freerideworldtour.com)."))
    return out


# ---------------- NFL (ESPN-Spielplan, frei zugänglich) ----------------
NFL_RUNDE = {"wild card": "NFL Wild Card Round", "divisional": "NFL Divisional Round",
             "afc championship": "AFC Championship Game", "nfc championship": "NFC Championship Game"}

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
        teams = {t.get("homeAway"): (t.get("team") or {}).get("shortDisplayName") or "" for t in c.get("competitors", [])}
        away, home = teams.get("away", ""), teams.get("home", "")
        name = f"{away} @ {home}" if away and home and "TBD" not in (away, home) else "Matchup noch offen"
        headline = " ".join(n.get("headline") or "" for n in c.get("notes", [])).strip()
        week = e["_week"]
        status = "abgesagt" if "CANCEL" in e["status"]["type"]["name"] else "verschoben" if "POSTPONE" in e["status"]["type"]["name"] else "geplant"
        local = st.astimezone(dt.timezone(dt.timedelta(hours=-5)))   # grob US-Ostküste für den Wochentag
        snf = local.weekday() == 6 and local.hour >= 19 and "NBC" in nets
        mnf = local.weekday() == 0 and any(x in nets for x in ("ESPN", "ABC"))
        donnerstag = local.weekday() == 3 and stype == 2      # TNF (RTL zeigt alle Night Games frei) und Thanksgiving
        thanksgiving = donnerstag and local.month == 11 and 22 <= local.day <= 28
        intl = country not in ("USA", "", None)
        playoff = stype == 3
        if "pro bowl" in (e.get("name", "") + headline).lower() or (playoff and week == 4): continue
        if st < NOW - dt.timedelta(days=2): continue
        if snf or mnf or intl or playoff or donnerstag:
            if playoff and week == 5:
                tag = headline if "super bowl" in headline.lower() else "Super Bowl"
            elif playoff:
                tag = next((v for k, v in NFL_RUNDE.items() if k in headline.lower()), "NFL Playoffs")
            elif thanksgiving:
                tag = "NFL Thanksgiving Game"
            elif donnerstag:
                tag = "NFL Kickoff Game" if week == 1 else "Thursday Night Football"
            else:
                tag = ("Sunday Night Football" if snf else "Monday Night Football" if mnf else
                       "NFL International Game " + ((venue.get("address") or {}).get("city") or "")).strip()
            us = f", US-TV: {nets}" if nets else ""
            ev = dict(id=f"nfl-{e['id']}", cat="nfl", tv="NFL", status=status, loc=venue.get("fullName", ""),
                      title=f"🏈 {tag}: {name}", note=("NFL Playoffs" if playoff else f"NFL Week {week}") + us + ".")
            if st.hour == 5 and st.minute == 0:      # Kickoff-Zeit noch offen
                ev.update(date=(st - dt.timedelta(hours=5)).date().isoformat(), note=ev["note"] + " Kickoff-Zeit noch offen.")
            else:
                ev.update(start=iso(st), end=iso(st + dt.timedelta(minutes=210)))
            out.append(ev)
        elif local.weekday() == 6:
            slot = "Early Game" if st.hour < 20 else "Late Game"
            sunday_slots.setdefault((local.date(), slot), []).append((st, name, week))
    for (day, slot), lst in sorted(sunday_slots.items()):
        if len(lst) < 2: continue          # nur die grossen Sonntags-Slots
        st = min(x[0] for x in lst); games = [x[1] for x in sorted(lst)]
        out.append(dict(id=f"nfl-slot-{st:%Y%m%d%H%M}", cat="nfl", tv="NFL", status="geplant", loc="",
                        title=f"🏈 NFL Week {lst[0][2]}: {slot} auf RTL",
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
        log.append(f"{name}: nur {len(evs)} Termine erhalten (vorher {len(old)}) – alte Daten bleiben")
        return
    # vergangene Termine > 2 Tage entfernen
    cut = iso(NOW - dt.timedelta(days=2))
    marks = [e for e in evs if e.get("cancel")]
    evs = sorted([e for e in evs if not e.get("cancel") and (e.get("end") or e.get("date_end") or e.get("date", "")) >= cut[:10]],
                 key=lambda e: e.get("start") or e["date"])
    seen, uniq = set(), []
    for e in evs:
        if e["id"] in seen: continue
        seen.add(e["id"]); uniq.append(e)
    uniq += [m for m in marks if m["date"] >= cut[:10]]
    new = "[\n" + ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in uniq) + "\n]\n"
    if not os.path.exists(path) or open(path, encoding="utf-8").read() != new:
        open(path, "w", encoding="utf-8").write(new)
        log.append(f"{name}: {len(uniq)} Termine, aktualisiert")
    else:
        log.append(f"{name}: {len(uniq)} Termine, unverändert")

def main():
    os.makedirs(OUT, exist_ok=True)
    for name, fn, minimum in [
        ("ski-alpin", lambda: [x for s in season_codes() for c in ("WC", "WSC") for x in safe(lambda: fis("AL", s, c))], 5),
        ("langlauf", lambda: [x for s in season_codes() for c in ("WC", "WSC") for x in safe(lambda: fis("CC", s, c))], 5),
        ("freestyle", lambda: [x for s in season_codes() for c in ("WC", "WSC") for x in safe(lambda: freestyle(s, c))], 5),
        ("biathlon", biathlon, 1),
        ("freeride", fwt, 1),
        ("nfl", nfl, 1),
    ]:
        try:
            roh = fn()
            melde({"ski-alpin": "fis-ski", "langlauf": "fis-ll", "freestyle": "fis-fs", "biathlon": "ibu", "freeride": "fwt",
                   "nfl": "espn-nfl"}[name], len(roh) >= minimum, len(roh))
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
