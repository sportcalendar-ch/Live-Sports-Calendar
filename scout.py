#!/usr/bin/env python3
"""Saison-Scout (ohne KI): liest die Saisonseiten auf Wikipedia (Kalendertabellen) und schreibt
gefundene Rennen nach data/auto/scout.json. build.py ergänzt damit fehlende Termine (neue Saisons)
und übernimmt Absagen, die auf Wikipedia vermerkt sind. Läuft einmal täglich."""
import json, os, re, sys, time, hashlib, unicodedata, urllib.request, urllib.parse, datetime as dt
from quellen import melde

ROOT = os.path.dirname(os.path.abspath(__file__))
ZIEL = os.path.join(ROOT, "data", "auto", "scout.json")
UA = {"User-Agent": "Sportkalender/1.0 (https://github.com/sportcalendar-ch/Live-Sports-Calendar)"}
HEUTE = dt.date.today()

# Serie: Seitentitel ({J} = Jahr), Sportart, Emoji, Titel-Präfix, Sender-Schlüssel,
# modus "alle" = jedes Rennen aufnehmen, "bekannt" = nur Rennen, die schon im Kalender vorkommen (Free-TV-Auswahl)
SERIEN = [
    dict(key="wrc",  seite="{J} World Rally Championship", cat="motorsport", emo="🚗", pre="WRC", tv="WRC", modus="alle"),
    dict(key="w2rc", seite="{J} World Rally-Raid Championship", cat="motorsport", emo="🏜️", pre="W2RC", tv="W2RC", modus="alle"),
    dict(key="wec",  seite="{J} FIA World Endurance Championship", cat="motorsport", emo="🏁", pre="WEC", tv="WEC", modus="alle"),
    dict(key="hewc", seite="{J} FIM Hard Enduro World Championship", cat="motorsport", emo="🏍️", pre="Hard Enduro WM", tv="HE", modus="alle"),
    dict(key="uciwt", seite="{J} UCI World Tour", cat="rennrad", emo="🚴", pre="", tv="RAD_EURO", modus="bekannt"),
    dict(key="uciwwt", seite="{J} UCI Women's World Tour", cat="rennrad", emo="🚴", pre="Damen:", tv="RAD_EURO", modus="bekannt"),
    dict(key="mtbwc", seite="{J} UCI Mountain Bike World Cup", cat="mtb", emo="🚵", pre="MTB-Weltcup", tv="MTB", modus="alle"),
    dict(key="mtbws", seite="{J} UCI Mountain Bike World Series", cat="mtb", emo="🚵", pre="MTB-Weltcup", tv="MTB", modus="alle"),
    dict(key="ifsc", seite="{J} World Climbing Series", cat="klettern", emo="🧗", pre="Kletter-Weltcup", tv="CLIMB_WARN", modus="alle"),
    dict(key="ifsc2", seite="{J} IFSC Climbing World Cup", cat="klettern", emo="🧗", pre="Kletter-Weltcup", tv="CLIMB_WARN", modus="alle"),
    dict(key="t100", seite="{J} T100 Triathlon World Tour", cat="triathlon", emo="🏊", pre="T100", tv="T100", modus="alle"),
    dict(key="wtcs", seite="{J} World Triathlon Championship Series", cat="triathlon", emo="🏊", pre="WTCS", tv=None, modus="bekannt"),
]

MONATE = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                          "september", "october", "november", "december"])}
MON = {**MONATE, **{k[:3]: v for k, v in MONATE.items()}, "sept": 9}
NAME_KOPF = re.compile(r"\b(rally|race|event|grand prix|name|competition|round name|course)\b", re.I)
ORT_KOPF = re.compile(r"\b(venue|location|headquarters|circuit|city|host|place|track)\b", re.I)
DATUM_KOPF = re.compile(r"\bdates?\b", re.I)
ENDE_KOPF = re.compile(r"finish|end date|until", re.I)
ABSAGE = re.compile(r"cancel|called off|<s>|\{\{(s|strike|strikethrough)\|", re.I)
VERSCHOBEN = re.compile(r"postpone|rescheduled", re.I)
ABSCHNITT_OK = re.compile(r"calendar|schedule|overview|events|races|rounds|season|cross-country|short track|downhill|enduro|boulder|lead|results", re.I)
ABSCHNITT_NEIN = re.compile(r"standings|entrants|teams|points|drivers|riders|see also|references|notes|external|junior|under 23|u23|eliminator|speed|para|youth|overall", re.I)

def hole(titel):
    url = "https://en.wikipedia.org/w/index.php?" + urllib.parse.urlencode({"title": titel, "action": "raw"})
    for versuch in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode("utf-8")
        except urllib.error.HTTPError as ex:
            if ex.code == 404: return None
            if ex.code == 429 and versuch < 2: time.sleep(15); continue
            raise

# ---------- Wikitext aufräumen ----------
def _vorlagen(s):
    behalten = {"nowrap", "nobr", "small", "abbr", "tooltip", "nowrap begin"}
    for _ in range(6):
        neu = re.sub(r"\{\{([^{}]*)\}\}", lambda m: _vorlage(m.group(1), behalten), s)
        if neu == s: break
        s = neu
    return s

def _vorlage(inhalt, behalten):
    teile = inhalt.split("|"); name = teile[0].strip().lower()
    if name in ("s", "strike", "strikethrough", "del"): return "<s>" + (teile[-1] if len(teile) > 1 else "") + "</s>"
    if name in ("dts", "date", "start date", "end date"): return " ".join(t for t in teile[1:] if "=" not in t)
    if name in behalten and len(teile) > 1: return teile[1] if name in ("abbr", "tooltip") else teile[-1]
    if name in ("flagathlete", "flagicon", "flag", "flagcountry", "flagu"): return teile[1] if name in ("flag", "flagcountry", "flagu") and len(teile) > 1 else ""
    if name.startswith("efn") or name.startswith("ref") or name in ("cn", "citation needed", "tba", "tbc", "tbd"): return " TBA " if name in ("tba", "tbc", "tbd") else ""
    return ""

def sauber(s):
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"<ref[^>]*/>", "", s); s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.S | re.I)
    s = _vorlagen(s)
    s = re.sub(r"\[\[(?:File|Image|Datei|Bild):[^\]]*\]\]", "", s, flags=re.I)
    s = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", s); s = re.sub(r"\[\[([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+ ([^\]]*)\]", r"\1", s)
    s = re.sub(r"<br\s*/?>", " / ", s, flags=re.I)
    s = re.sub(r"</?(?!s>|/s>)[a-z][^>]*>", "", s, flags=re.I)
    s = s.replace("&nbsp;", " ").replace("&ndash;", "–").replace("'''", "").replace("''", "")
    return re.sub(r"\s+", " ", s).strip()

def _zelle(roh):
    """'attr=wert | inhalt' -> (attribute, inhalt)"""
    teile = re.split(r"(?<!\|)\|(?!\|)", roh, maxsplit=1)
    if len(teile) == 2 and ("=" in teile[0] or teile[0].strip() in ("nowrap",)) and "[[" not in teile[0] and "{{" not in teile[0]:
        return teile[0], teile[1]
    return "", roh

def tabellen(text):
    """Liefert [(abschnitt, kopf, zeilen)] für jede Wikitabelle; Zeilen als Listen von Zellen (rowspan aufgelöst)."""
    out, abschnitt, i = [], "", 0
    zeilen = text.split("\n")
    while i < len(zeilen):
        z = zeilen[i]
        m = re.match(r"^(=+)\s*(.*?)\s*\1\s*$", z)
        if m: abschnitt = m.group(2) if len(m.group(1)) <= 2 else abschnitt.split(" / ")[0] + " / " + m.group(2)
        if z.lstrip().startswith("{|"):
            tiefe, block = 1, []
            i += 1
            while i < len(zeilen) and tiefe:
                l = zeilen[i]
                if l.lstrip().startswith("{|"): tiefe += 1
                elif l.lstrip().startswith("|}"): tiefe -= 1
                if tiefe: block.append(l)
                i += 1
            out.append((abschnitt,) + _parse(block))
            continue
        i += 1
    return out

def _parse(block):
    reihen, akt = [], None
    for l in block:
        s = l.strip()
        if s.startswith("|+"): continue
        if s.startswith("|-"):
            akt = []; reihen.append(akt); continue
        if s.startswith("!") or s.startswith("|"):
            if akt is None: akt = []; reihen.append(akt)
            kopf = s.startswith("!")
            for teil in re.split(r"!!|\|\|", s[1:]):
                attr, inhalt = _zelle(teil)
                rs = re.search(r"rowspan\s*=\s*\"?(\d+)", attr); cs = re.search(r"colspan\s*=\s*\"?(\d+)", attr)
                akt.append({"kopf": kopf, "text": inhalt, "rs": int(rs.group(1)) if rs else 1, "cs": int(cs.group(1)) if cs else 1})
        elif akt:
            if akt: akt[-1]["text"] += " " + s
    kopf, daten, offen = [], [], {}
    for r in reihen:
        if not r: continue
        if all(c["kopf"] for c in r) and not daten and not any(DATUM_KOPF.search(sauber(c["text"])) is None and False for c in r):
            if not kopf:
                for c in r: kopf += [sauber(c["text"])] * c["cs"]
                continue
        zeile, col, it = [], 0, iter(r)
        rest = list(r)
        while rest or col in offen:
            if col in offen:
                txt, n = offen[col]; zeile.append(txt)
                if n <= 1: del offen[col]
                else: offen[col] = (txt, n - 1)
                col += 1; continue
            c = rest.pop(0)
            for _ in range(c["cs"]):
                zeile.append(c["text"])
                if c["rs"] > 1: offen[col] = (c["text"], c["rs"] - 1)
                col += 1
        daten.append(zeile)
    return kopf, daten

# ---------- Datum ----------
def _tagmon(s):
    """Findet 'Tag Monat' oder 'Monat Tag' -> Liste von (tag, monat) in Reihenfolge."""
    out = []
    for m in re.finditer(r"(\d{1,2})\s*(?:–|-|—|to)\s*(\d{1,2})\s+([A-Za-z]{3,9})|(\d{1,2})\s+([A-Za-z]{3,9})|([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:\s*(?:–|-|—)\s*(\d{1,2})\b)?", s):
        if m.group(1):
            mo = MON.get(m.group(3).lower().rstrip("."));
            if mo: out += [(int(m.group(1)), mo), (int(m.group(2)), mo)]
        elif m.group(4):
            mo = MON.get(m.group(5).lower().rstrip("."))
            if mo: out.append((int(m.group(4)), mo))
        else:
            mo = MON.get(m.group(6).lower().rstrip("."))
            if mo:
                out.append((int(m.group(7)), mo))
                if m.group(8): out.append((int(m.group(8)), mo))
    return out

def datum(start_txt, ende_txt, jahr):
    a = _tagmon(start_txt) + (_tagmon(ende_txt) if ende_txt else [])
    if not a: return None
    try:
        d1 = dt.date(jahr, a[0][1], a[0][0]); d2 = dt.date(jahr, a[-1][1], a[-1][0])
    except ValueError: return None
    if d2 < d1: d2 = dt.date(jahr + 1, d2.month, d2.day)
    if (d2 - d1).days > 40: d2 = d1
    return d1, d2

# ---------- Auswertung ----------
def wähle(kopf, muster, ausser=()):
    for i, k in enumerate(kopf):
        if muster.search(k) and i not in ausser: return i
    return None

def rennen(serie, jahr):
    titel = serie["seite"].format(J=jahr)
    text = hole(titel)
    if text and text.lstrip().upper().startswith("#REDIRECT"):
        ziel = re.search(r"\[\[([^\]|#]+)", text)
        if not ziel or not re.search(str(jahr), ziel.group(1)): return titel, None
        titel = ziel.group(1); text = hole(titel)
    if not text: return titel, None
    funde = []
    for abschnitt, kopf, zeilen in tabellen(text):
        if ABSCHNITT_NEIN.search(abschnitt) or not ABSCHNITT_OK.search(abschnitt or "calendar"): continue
        k = [x.lower() for x in kopf]
        di = wähle(kopf, DATUM_KOPF); ei = wähle(kopf, ENDE_KOPF, (di,))
        ni = wähle(kopf, NAME_KOPF, (di, ei)); oi = wähle(kopf, ORT_KOPF, (di, ei, ni))
        if di is None: di = oi          # z.B. Klettern: Datum steht in der Ortsspalte
        if di is None or (ni is None and oi is None): continue
        dzi = wähle(kopf, re.compile(r"disciplin", re.I))
        disz = ""
        if serie["key"].startswith("mtb"):
            a = abschnitt.split(" / ")[0].lower()
            disz = "XCC" if "short" in a else "XCO" if "cross" in a else "DH" if "down" in a else "Enduro" if "enduro" in a else ""
        for z in zeilen:
            if len(z) <= max(x for x in (di, ni, oi, ei) if x is not None): continue
            roh = " ".join(z)
            d = datum(sauber(z[di]), sauber(z[ei]) if ei is not None else "", jahr)
            if not d: continue
            name = sauber(z[ni]) if ni is not None else ""
            ort = sauber(z[oi]) if oi is not None else ""
            name = re.sub(r"<s>|</s>", "", name).strip(" /").split(" / ")[0].strip()
            ort = re.sub(r"<s>|</s>", "", ort).strip(" /").split(" / ")[0].strip()
            if re.search(r"prologue|test day|official test|rookie test", name, re.I): continue
            if not (name or ort) or re.fullmatch(r"[\d\s.–-]*", name or ort): continue
            if dzi is not None and dzi < len(z):
                code = sauber(z[dzi]).upper()
                disz = {"B": "Boulder", "L": "Lead", "BL": "Boulder & Lead", "B&L": "Boulder & Lead"}.get(code, "Speed" if code.startswith("S") else code)
            status = "abgesagt" if ABSAGE.search(roh) else "verschoben" if VERSCHOBEN.search(roh) else "geplant"
            funde.append({"name": name, "ort": ort, "von": d[0], "bis": d[1], "status": status, "disz": disz})
        if funde and not serie["key"].startswith("mtb"): break     # erste passende Kalendertabelle genügt
    # MTB: Disziplinen am selben Ort und Wochenende zusammenfassen
    zus = []
    for f in sorted(funde, key=lambda f: f["von"]):
        for z in zus:
            if (z["ort"] or z["name"]) == (f["ort"] or f["name"]) and abs((f["von"] - z["bis"]).days) <= 4:
                z["von"], z["bis"] = min(z["von"], f["von"]), max(z["bis"], f["bis"])
                if f["disz"] and f["disz"] not in z["disz"]: z["disz"] = (z["disz"] + ", " + f["disz"]).strip(", ")
                break
        else: zus.append(dict(f))
    if serie["cat"] == "klettern":   # reine Speed-Weltcups weglassen
        zus = [z for z in zus if re.search(r"boulder|lead", z["disz"], re.I) or not z["disz"]]
        for z in zus: z["disz"] = ", ".join(d for d in z["disz"].split(", ") if d != "Speed")
    return titel, zus

def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()

def main():
    alt = []
    try: alt = json.load(open(ZIEL, encoding="utf-8"))
    except Exception: pass
    jahre = [HEUTE.year, HEUTE.year + 1]
    neu, gelesen, fehler = [], 0, 0
    for s in SERIEN:
        for j in jahre:
            time.sleep(2)
            try: seite, funde = rennen(s, j)
            except Exception as ex: print(f"  {s['key']} {j}: Fehler {ex}"); fehler += 1; continue
            gelesen += 1
            if not funde: continue
            print(f"  {seite}: {len(funde)} Rennen")
            for n, f in enumerate(funde, 1):
                if f["bis"] < HEUTE - dt.timedelta(days=2): continue
                name = f["name"] or f["ort"]
                zusatz = f" ({f['disz']})" if f["disz"] else ""
                ort = f["ort"] if f["ort"] and norm(f["ort"]) not in norm(name) else ""
                titel = f"{s['emo']} {s['pre'] + ': ' if s['pre'] and not s['pre'].endswith(':') else s['pre'] + ' ' if s['pre'] else ''}{name}{zusatz}".strip()
                hid = hashlib.md5(f"{s['key']}{j}{norm(name)}".encode()).hexdigest()[:10]
                e = {"id": f"wiki-{hid}", "cat": s["cat"], "serie": s["key"], "modus": s["modus"], "title": titel + " ⚠️",
                     "date": f["von"].isoformat(), "status": f["status"], "loc": ort, "quelle": seite,
                     "note": f"Automatisch aus Wikipedia übernommen («{seite}») – Termin vorläufig, Sender noch nicht bestätigt."}
                if f["bis"] != f["von"]: e["date_end"] = f["bis"].isoformat()
                if s["tv"]: e["tv"] = s["tv"]
                neu.append(e)
    if gelesen == 0 or fehler > gelesen:
        print("Saison-Scout: Wikipedia nicht erreichbar – alte Daten bleiben."); return
    melde("wikipedia", True, len(neu))
    # Serien, die diesmal fehlschlugen, aus den alten Daten behalten
    da = {e["serie"] for e in neu}
    neu += [e for e in alt if e.get("serie") not in da and e.get("date_end", e["date"]) >= (HEUTE - dt.timedelta(days=2)).isoformat()]
    seen, uniq = set(), []
    for e in sorted(neu, key=lambda e: e["date"]):
        if e["id"] in seen: continue
        seen.add(e["id"]); uniq.append(e)
    with open(ZIEL, "w", encoding="utf-8") as fh:
        fh.write("[\n" + ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in uniq) + "\n]\n")
    print(f"Saison-Scout: {len(uniq)} Rennen aus Wikipedia.")

if __name__ == "__main__":
    if dt.datetime.now(dt.timezone.utc).hour != 4 and not os.environ.get("SCOUT_IMMER") and os.path.exists(ZIEL):
        print("Saison-Scout: läuft einmal täglich (04 UTC) – diesmal übersprungen."); sys.exit(0)
    main()
