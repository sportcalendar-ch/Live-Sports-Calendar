#!/usr/bin/env python3
"""TV-Programm-Abgleich: Liest das frei verfügbare Programm (XMLTV) der Free-TV-Sender
und schreibt jede passende Sport-Live-Übertragung nach data/auto/tv.json.
build.py hängt diese Infos an bestehende Termine an oder legt neue Termine an.
Quelle: epgshare01.online (Schweizer Senderpaket, reicht ca. 3 Tage voraus). Ohne KI."""
import gzip, io, json, os, re, sys, urllib.request, datetime as dt, hashlib
import xml.etree.ElementTree as ET
from sportarten import erkenne, geschlecht
from quellen import melde

ROOT = os.path.dirname(os.path.abspath(__file__))
ZIEL = os.path.join(ROOT, "data", "auto", "tv.json")
QUELLE = "https://epgshare01.online/epgshare01/epg_ripper_CH1.xml.gz"
NOW = dt.datetime.now(dt.timezone.utc)

# Frei empfangbare Sender (Kennung in der Quelle -> Anzeigename). Reihenfolge = Vorrang beim Titel.
SENDER = {
    "SRF.zwei.ch": "SRF zwei", "SRF.1.ch": "SRF 1", "SRF.info.ch": "SRF info",
    "Das.Erste.ch": "Das Erste", "ZDF.ch": "ZDF", "ORF.1.ch": "ORF 1", "ORF.2.ch": "ORF 2",
    "Eurosport.1.D.ch": "Eurosport 1", "Servus.TV.ch": "ServusTV", "RTL.ch": "RTL", "Nitro.ch": "NITRO",
    "BR.ch": "BR", "SWR.ch": "SWR", "3sat.ch": "3sat", "ZDFinfo.ch": "ZDFinfo", "Sport1.ch": "Sport1",
    "blue.Zoom.D.ch": "blue Zoom", "HR.ch": "hr-fernsehen", "NDR.ch": "NDR",
}
RANG = {s: i for i, s in enumerate(SENDER.values())}

# Keine Live-Übertragung, sondern Begleitprogramm
NEIN = re.compile(r"highlights|zusammenfassung|magazin|rückblick|countdown|analyse|vorschau|best of|classics|legende|"
                  r"doku|reportage|\bnews\b|wiederholung|\(wh|kompakt|studio(?! live)|talk|gespräch|ranking|"
                  r"bergretter|die geschichte|porträt|portrait|\bfilm\b|\bserie\b|quiz|replay|re-live|relive|nachlese", re.I)
ANDERE = re.compile(r"nordische kombination|kombinierer|skisprung|skispring|skiflug|snowboard|rodeln|\bbob\b|skeleton|eisschnell|"
                    r"eiskunst|eishockey|fussball|fußball|handball|tennis|darts|snooker|curling|motogp|formel 1|formula 1", re.I)
SAMMEL = re.compile(r"sportschau|sportstudio|wintersport|sport live|live-?sport|sport am|sport extra|sport aktuell", re.I)

def lade():
    req = urllib.request.Request(QUELLE, headers={"User-Agent": "Sportkalender (github.com/sportcalendar-ch/Live-Sports-Calendar)"})
    raw = urllib.request.urlopen(req, timeout=120).read()
    return ET.parse(io.BytesIO(gzip.decompress(raw))).getroot()

def zeit(s):  # "20261204102000 +0000"
    return dt.datetime.strptime(s, "%Y%m%d%H%M%S %z").astimezone(dt.timezone.utc)

def sendungen(root):
    gefunden = set()
    for p in root.iter("programme"):
        k = p.get("channel")
        if k not in SENDER: continue
        gefunden.add(k)
        titel = (p.findtext("title") or "").strip()
        unter = (p.findtext("sub-title") or "").strip()
        besch = (p.findtext("desc") or "").strip()
        text = f"{titel} {unter}"
        live = p.find("premiere") is not None or p.find("live") is not None or re.search(r"\blive\b", text, re.I)
        if not live or NEIN.search(text) or ANDERE.search(text): continue
        if re.match(r"^[^.]{0,80}zusammenfassung", besch, re.I): continue
        treffer = erkenne(text)
        if not treffer and SAMMEL.search(titel):
            treffer = erkenne(besch[:250]); text = f"{text} {besch[:250]}"
        if not treffer: continue
        s, e = zeit(p.get("start")), zeit(p.get("stop"))
        if e <= NOW or (e - s) < dt.timedelta(minutes=10): continue
        yield {"cat": treffer[0], "emo": treffer[1], "titel": (f"{titel}: {unter}" if unter else titel),
               "gender": geschlecht(text) or geschlecht(besch[:150]), "s": s, "e": e, "sender": SENDER[k]}
    sendungen.gefunden = gefunden

def bündeln(liste):
    """Dieselbe Übertragung auf mehreren Sendern zu einem Eintrag zusammenfassen."""
    liste.sort(key=lambda x: (x["s"], RANG[x["sender"]]))
    out = []
    for x in liste:
        for o in out:
            if o["cat"] == x["cat"] and o["emo"] == x["emo"] and (o["gender"] == x["gender"] or not (o["gender"] and x["gender"])):
                ov = (min(o["e"], x["e"]) - max(o["s"], x["s"])).total_seconds()
                if ov >= 0.5 * min((o["e"] - o["s"]).total_seconds(), (x["e"] - x["s"]).total_seconds()):
                    if x["sender"] not in [k["sender"] for k in o["kanaele"]]:
                        o["kanaele"].append({"sender": x["sender"], "start": x["s"], "end": x["e"]})
                    o["s"], o["e"] = min(o["s"], x["s"]), max(o["e"], x["e"])
                    o["gender"] = o["gender"] or x["gender"]
                    break
        else:
            out.append({**x, "kanaele": [{"sender": x["sender"], "start": x["s"], "end": x["e"]}]})
    f = lambda t: t.strftime("%Y-%m-%dT%H:%MZ")
    res = []
    for o in out:
        o["kanaele"].sort(key=lambda k: RANG[k["sender"]])
        hid = hashlib.md5(f"{o['cat']}{o['emo']}{o['gender']}{f(o['s'])}".encode()).hexdigest()[:10]
        res.append({"id": f"tv-{hid}", "cat": o["cat"], "emo": o["emo"], "gender": o["gender"], "titel": o["titel"],
                    "start": f(o["s"]), "end": f(o["e"]),
                    "kanaele": [{"sender": k["sender"], "start": f(k["start"]), "end": f(k["end"])} for k in o["kanaele"]]})
    return res

def main():
    alt = []
    try: alt = json.load(open(ZIEL, encoding="utf-8"))
    except Exception: pass
    try:
        neu = bündeln(list(sendungen(lade())))
    except Exception as ex:
        print(f"TV-Programm: Quelle nicht erreichbar ({ex}) – alte Daten bleiben."); return
    if len(getattr(sendungen, "gefunden", ())) < len(SENDER) // 2:
        print("TV-Programm: zu wenige Sender in der Quelle – alte Daten bleiben."); return
    melde("tv", True, len(neu))
    ab = min([x["start"] for x in neu] or [NOW.strftime("%Y-%m-%dT%H:%MZ")])
    grenze = (NOW - dt.timedelta(days=2)).strftime("%Y-%m-%dT%H:%MZ")
    # Ältere Einträge (vor dem neuen Zeitfenster) bis 2 Tage nach Ende behalten
    behalten = [x for x in alt if x["start"] < ab and x["end"] > grenze]
    daten = sorted(behalten + neu, key=lambda x: x["start"])
    with open(ZIEL, "w", encoding="utf-8") as fh:
        json.dump(daten, fh, ensure_ascii=False, indent=0)
    print(f"TV-Programm: {len(neu)} Live-Übertragungen gefunden ({len(sendungen.gefunden)} Sender).")
    for x in neu: print(f"  {x['start']} {x['cat']:10} {x['titel'][:60]} | {', '.join(k['sender'] for k in x['kanaele'])}")

if __name__ == "__main__":
    main()
