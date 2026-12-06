#!/usr/bin/env python3
"""Nachrichtenwächter: liest Google News und Fach-Feeds, sucht Meldungen über Absagen,
Verschiebungen und Kalenderänderungen und gleicht sie mit den Terminen im Kalender ab.

- Mit KI-Schlüssel (GitHub-Secret KI_SCHLUESSEL, Standard: Google Gemini, Gratis-Kontingent):
  Die KI ordnet Meldungen den Terminen zu. Übernommen wird nur, was sie mit einem wörtlichen
  Zitat aus der Meldung belegen kann (das Programm prüft das Zitat nach).
  Absagen/Verschiebungen -> data/auto/news.json (wird im Kalender angezeigt) + GitHub-Issue.
  Sonstige Hinweise (neuer Kalender, Ortswechsel, neue Rennen) -> nur GitHub-Issue.
- Ohne Schlüssel: einfacher Stichwortvergleich, nur GitHub-Issues zum Prüfen.
Läuft unabhängig von Claude in GitHub Actions."""
import json, os, re, sys, time, urllib.request, urllib.parse, datetime as dt, html
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import build
from sportarten import erkenne
from quellen import melde

AUTO = os.path.join(ROOT, "data", "auto")
NEWS = os.path.join(AUTO, "news.json")
GESEHEN = os.path.join(AUTO, "_news_gesehen.json")
NOW = dt.datetime.now(dt.timezone.utc)
HEUTE = NOW.date()
UA = {"User-Agent": "Mozilla/5.0 (Sportkalender; github.com/sportcalendar-ch/Live-Sports-Calendar)"}

# Gruppen wie auf der Abo-Seite (nur Sportarten ohne offizielle Datenquelle)
SUCHE = {
    "hard-enduro": '"Hard Enduro" OR Erzberg OR Romaniacs OR "Sea to Sky" OR "Red Bull Outliers" OR "Xross Hard Enduro"',
    "rallye": 'WRC OR "World Rally Championship" OR "Rallye-WM" OR Dakar OR W2RC',
    "langstrecke": 'WEC OR "Le Mans" OR "24h Nürburgring" OR "24-Stunden-Rennen Nürburgring" OR "World Endurance Championship"',
    "rennrad": '"UCI WorldTour" OR "Tour de France" OR "Giro d\'Italia" OR Vuelta OR "Tour de Suisse" OR "Paris-Roubaix" OR Radrennen',
    "mtb": '"UCI Mountain Bike World Series" OR "MTB World Cup" OR "Mountainbike-Weltcup" OR Crankworx OR "Red Bull Rampage" OR "Red Bull Hardline" OR "Enduro World Cup"',
    "triathlon": 'IRONMAN OR T100 OR "Challenge Roth" OR "World Triathlon"',
    "klettern": 'IFSC OR "Boulder World Cup" OR "Kletter-Weltcup" OR "climbing world cup"',
}
AENDERUNG_Q = '(cancelled OR canceled OR postponed OR rescheduled OR "called off" OR abgesagt OR verschoben OR Absage OR "neuer Termin" OR Kalender OR calendar)'
AENDERUNG = re.compile(r"cancel|postpone|reschedul|called off|abgesagt|absage|verschoben|verschiebung|neuer termin|"
                       r"annul|\breport(é|ée|és)\b|rinviat|annullat|calendar|kalender|new date|moved to|verlegt|evaku|"
                       r"abgebrochen|stopped|neutralis|wetter|weather|moved|relocat|verleg|new venue|austragungsort|replac|ersetzt|"
                       r"dropped|gestrichen|switch|added to|aufgenommen|confirmed|bestätigt", re.I)
FEEDS = [  # (URL, Standardgruppe falls keine Sportart erkannt wird; None = nur per Stichwort)
    ("https://dirtfish.com/feed/", "rallye"),
    ("https://www.cyclingnews.com/feeds.xml", "rennrad"),
    ("https://www.pinkbike.com/pinkbike_xml_feed.php", "mtb"),
    ("https://gripped.com/feed/", "klettern"),
    ("https://www.srf.ch/sport/bnf/rss/718", None),
]

NACHHOLEN, FENSTER = False, dt.timedelta(days=5)
KI_FEHLER = []

def hole(url, timeout=30):
    for versuch in range(2):
        try: return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except urllib.error.HTTPError as ex:
            if ex.code != 429 or versuch: raise
            time.sleep(20)

def text(s): return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()

def gruppe_von(cat, emo):
    if cat != "motorsport": return cat
    return {"🏍️": "hard-enduro", "🚗": "rallye", "🏜️": "rallye", "🏁": "langstrecke"}.get(emo)

def rss(url):
    out = []
    root = ET.fromstring(hole(url))
    for it in root.iter("item"):
        t = text(it.findtext("title")); d = text(it.findtext("description"))[:400]
        link = (it.findtext("link") or "").strip()
        guid = (it.findtext("guid") or link).strip()
        try: pub = parsedate_to_datetime(it.findtext("pubDate"))
        except Exception: pub = NOW
        src = text(it.findtext("source")) or urllib.parse.urlparse(url).netloc
        out.append({"guid": guid, "titel": t, "text": d if d and not d.startswith(t[:30]) else "", "link": link,
                    "datum": pub.astimezone(dt.timezone.utc), "quelle": src})
    return out

def sammle(gesehen):
    neu = {g: [] for g in SUCHE}
    quellen = []
    for g, q in SUCHE.items():
        for hl, gl, ceid in (("de", "CH", "CH:de"), ("en-US", "US", "US:en")):
            quellen.append((f"https://news.google.com/rss/search?q={urllib.parse.quote(f'({q}) {AENDERUNG_Q} when:4d')}"
                            f"&hl={hl}&gl={gl}&ceid={ceid}", g))
    quellen += FEEDS
    gelesen = 0
    for url, g in quellen:
        if "news.google" in url: time.sleep(3)
        try: items = rss(url); gelesen += 1
        except Exception as ex: print(f"  Feed nicht lesbar: {url[:70]} ({ex})"); continue
        for x in items:
            if (x["guid"] in gesehen and not NACHHOLEN) or NOW - x["datum"] > FENSTER: continue
            voll = f"{x['titel']} {x['text']}"
            if "news.google" not in url and not AENDERUNG.search(voll): continue   # Google-Suche filtert schon
            gg = g
            if g is None or url in dict(FEEDS):
                t = erkenne(voll)
                gg = gruppe_von(*t) if t else (None if re.search(r"cyclo-?cross|gravel|track|bahn", voll, re.I) else g)
            if gg not in neu: continue
            if any(y["titel"] == x["titel"] for y in neu[gg]): gesehen[x["guid"]] = HEUTE.isoformat(); continue
            neu[gg].append(x)
    melde("news", gelesen >= len(quellen) // 2, gelesen)
    return neu

def termine(evs, g):
    pick = build.GROUPS[g][1]
    res = []
    for e in evs:
        if not pick(e) or e.get("status") == "abgesagt": continue
        a = (e.get("start") or e["date"])[:10]; z = (e.get("end") or e.get("date_end") or e.get("date"))[:10]
        if z >= (HEUTE - dt.timedelta(days=1)).isoformat() and a <= (HEUTE + dt.timedelta(days=240)).isoformat():
            res.append({"id": e["id"], "datum": a if a == z else f"{a} bis {z}", "titel": e["title"]})
    return res

# ---------- KI (OpenAI-kompatibel; Standard: Google Gemini) ----------
MISTRAL_KEY = os.environ.get("MISTRAL_SCHLUESSEL", "").strip()   # Mistral (Frankreich), Gratis-Plan «Experiment»
KEY = MISTRAL_KEY or os.environ.get("KI_SCHLUESSEL", "").strip()
GROQ = KEY.startswith("gsk_")   # Groq-Schlüssel erkennt man am Anfang "gsk_"
URL = os.environ.get("KI_URL", "").strip() or ("https://api.mistral.ai/v1/chat/completions" if MISTRAL_KEY
      else "https://api.groq.com/openai/v1/chat/completions" if GROQ
      else "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions")
MODELL = os.environ.get("KI_MODELL", "").strip() or ("mistral-small-latest" if MISTRAL_KEY else "")

def groq_modell():
    """Wählt bei Groq automatisch ein grosses Textmodell (Modellnamen ändern sich)."""
    req = urllib.request.Request("https://api.groq.com/openai/v1/models", headers={**UA, "Authorization": f"Bearer {KEY}"})
    ids = [m["id"] for m in json.loads(urllib.request.urlopen(req, timeout=30).read()).get("data", []) if m.get("active", True)]
    for bevorzugt in ("openai/gpt-oss-120b", "llama-3.3-70b-versatile"):
        if bevorzugt in ids: return bevorzugt
    kand = [i for i in ids if re.search(r"gpt-oss|llama|qwen", i) and not re.search(r"guard|whisper|tts|vision|instant|8b|safeguard", i)]
    if kand: return sorted(kand)[-1]
    raise RuntimeError("kein passendes Groq-Modell gefunden")

def gemini_modell():
    """Wählt automatisch das neueste stabile Gemini-Flash-Lite-Modell (Modellnamen ändern sich oft)."""
    data = json.loads(hole(f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key={KEY}"))
    namen = [m["name"].split("/")[-1] for m in data.get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    gut = lambda n: not re.search(r"preview|exp|image|tts|live|audio|thinking|embedding|learnlm|gemma", n)
    def ver(n):
        m = re.search(r"gemini-(\d+)(?:\.(\d+))?", n); return (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)
    for muster in ("flash-lite", "flash"):
        kand = [n for n in namen if muster in n and gut(n) and "latest" not in n]
        if kand: return max(kand, key=ver)
    raise RuntimeError("kein passendes Gemini-Modell gefunden")

def ki(prompt):
    body = {"model": MODELL, "temperature": 0, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": "Du prüfst Sportnachrichten auf Änderungen an Kalenderterminen. Antworte ausschliesslich mit gültigem JSON."},
                         {"role": "user", "content": prompt}]}
    for versuch in range(3):
        try:
            req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})
            r = json.loads(urllib.request.urlopen(req, timeout=90).read())
            inhalt = r["choices"][0]["message"]["content"]
            return json.loads(re.search(r"\{.*\}", inhalt, re.S).group(0))
        except urllib.error.HTTPError as ex:
            if ex.code == 429 and versuch < 2: time.sleep(30); continue
            raise RuntimeError(f"KI-Fehler {ex.code}: {ex.read()[:300]!r}")
    return {"treffer": []}

AUFGABE = """Kalender ({gruppe}) – kommende Termine:
{termine}

Neue Meldungen:
{meldungen}

Aufgabe: Finde Meldungen, die einen der Kalendertermine betreffen oder für diese Sportart relevante Terminänderungen melden.
aktion:
- "abgesagt": Meldung sagt klar, dass der Termin (das ganze Rennen/Event) abgesagt ist.
- "verschoben": Meldung sagt klar, dass der Termin auf ein anderes Datum verlegt wurde.
- "hinweis": andere relevante Änderung (neuer Saisonkalender veröffentlicht, neues Rennen, Ortswechsel, Teil-Absage, Unsicherheit).
Ignoriere Meldungen über vergangene Rennen, Ergebnisse, Fahrer-News und reine Gerüchte.
"beleg" MUSS ein wörtliches, unverändertes Teilstück (5–20 Wörter) aus Titel oder Text der Meldung sein.
"id" nur setzen, wenn die Meldung eindeutig genau diesen Kalendertermin betrifft, sonst null.
Antworte als JSON: {{"treffer":[{{"meldung":<Nummer>,"id":<id oder null>,"aktion":"abgesagt|verschoben|hinweis","neuer_termin":"JJJJ-MM-TT oder null","beleg":"...","zusammenfassung":"ein Satz auf Deutsch","sicherheit":<0 bis 1>}}]}}
Wenn nichts zutrifft: {{"treffer":[]}}"""

def norm(s): return re.sub(r"[^\w]+", " ", (s or "").lower()).strip()

# ---------- GitHub-Issues ----------
ISSUES = {"n": 0}
def issue(titel, body):
    ISSUES["n"] += 1
    if ISSUES["n"] > 8: print(f"  (Issue-Limit pro Lauf erreicht) {titel}"); return
    tok, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not (tok and repo): print(f"  (Issue lokal nicht erstellt) {titel}"); return
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/issues", method="POST",
                                 data=json.dumps({"title": titel[:250], "body": body, "labels": ["nachrichtenwächter"]}).encode(),
                                 headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "User-Agent": "sportkalender"})
    try: urllib.request.urlopen(req, timeout=30); print(f"  Issue: {titel}")
    except Exception as ex: print(f"  Issue fehlgeschlagen ({ex}): {titel}")

RUECKGAENGIG = ("\n\n---\nFalls die Erkennung falsch ist: in der GitHub-App die Datei `data/auto/news.json` öffnen, "
                "den Eintrag mit der id oben löschen und speichern. Der Kalender ist nach dem nächsten Lauf wieder normal.")

STOPP = set("""start rennen etappe etappen races series world weltcup finale final finals herren damen frauen männer rally rallye
ironman championship grand classic challenge season saison stage stages women mountain short track downhill enduro inkl
langdistanz mitteldistanz sprint klassiker monument tour giro vuelta""".split())

def main():
    if NOW.hour % 3 and not os.environ.get("NEWS_IMMER"):
        print("Nachrichtenwächter: läuft alle 3 Stunden – diesmal übersprungen."); return
    try: gesehen = json.load(open(GESEHEN, encoding="utf-8"))
    except Exception: gesehen = {}
    try: news = json.load(open(NEWS, encoding="utf-8"))
    except Exception: news = {}
    evs, _ = build.load()
    global MODELL, KEY, NACHHOLEN, FENSTER
    if KEY and not MODELL:
        try: MODELL = groq_modell() if GROQ else gemini_modell(); print(f"KI-Modell: {MODELL}")
        except Exception as ex: print(f"KI nicht verfügbar ({ex}) – Stichwortmodus."); KEY = ""
    if KEY:
        try: ki('Antworte mit {"treffer":[]}')      # Probeanfrage: Schlüssel/Abo gültig?
        except Exception as ex: print(f"KI nicht nutzbar ({str(ex)[:160]}) – Stichwortmodus."); KEY = ""
    # Beim ersten Lauf mit KI die letzten 45 Tage nachholen
    NACHHOLEN = bool(KEY) and not gesehen.get("_ki_erstlauf")
    FENSTER = dt.timedelta(days=45 if NACHHOLEN else 5)
    meld = sammle(gesehen)
    print(f"Nachrichtenwächter ({'KI' if KEY else 'ohne KI'}): " + ", ".join(f"{g} {len(v)}" for g, v in meld.items()))
    for g, items in meld.items():
        if not items: continue
        items = sorted(items, key=lambda x: x["datum"], reverse=True)[:25]
        kal = termine(evs, g)
        ids = {t["id"]: t for t in kal}
        ok = True
        if KEY and kal:
            liste = "\n".join(f"{t['id']} | {t['datum']} | {t['titel']}" for t in kal)
            ml = "\n".join(f"[{i}] {x['datum']:%Y-%m-%d} {x['quelle']}: {x['titel']}" + (f" — {x['text']}" if x["text"] else "")
                           for i, x in enumerate(items))
            try:
                res = ki(AUFGABE.format(gruppe=build.GROUPS[g][0], termine=liste, meldungen=ml))
            except Exception as ex:
                print(f"  {g}: {ex}"); ok = False; KI_FEHLER.append(g); res = {"treffer": []}
            for t in res.get("treffer", []):
                try: x = items[int(t.get("meldung"))]
                except Exception: continue
                if not t.get("beleg") or norm(t["beleg"]) not in norm(f"{x['titel']} {x['text']}"):
                    print(f"  verworfen (Zitat nicht belegt): {t}"); continue
                ev = ids.get(t.get("id"))
                akt = t.get("aktion")
                zus = t.get("zusammenfassung", "")
                nt = t.get("neuer_termin") if t.get("neuer_termin") not in (None, "null", "") else None
                kopf = f"**Meldung:** [{x['titel']}]({x['link']}) ({x['quelle']}, {x['datum']:%d.%m.%Y})\n\n**Beleg:** «{t['beleg']}»\n\n**KI-Zusammenfassung:** {zus}"
                if ev and akt in ("abgesagt", "verschoben") and float(t.get("sicherheit", 0)) >= 0.75 and ev["id"] not in news:
                    news[ev["id"]] = {"status": akt, "hinweis": (f"{'Abgesagt' if akt == 'abgesagt' else 'Verschoben'} laut Meldung"
                                      + (f", neuer Termin: {nt}" if nt else "") + f": {zus}"),
                                      "quelle": x["link"], "erkannt": HEUTE.isoformat()}
                    issue(f"Kalender automatisch geändert: {ev['titel']} – {akt.upper()}",
                          f"**Termin:** {ev['titel']} ({ev['datum']}), id `{ev['id']}`\n\n{kopf}"
                          + (f"\n\n**Neuer Termin laut Meldung:** {nt} – bitte den Termin von Hand anpassen." if nt else "") + RUECKGAENGIG)
                elif akt in ("abgesagt", "verschoben", "hinweis"):
                    issue(f"Bitte prüfen ({build.GROUPS[g][0]}): {zus or x['titel']}",
                          (f"**Möglicher Termin:** {ev['titel']} ({ev['datum']})\n\n" if ev else "") + kopf
                          + "\n\nDer Kalender wurde **nicht** geändert. Falls nötig, Termin in `data/` von Hand anpassen.")
            time.sleep(5)
        elif kal:
            # Ohne KI: markante Wörter aus den Termintiteln in der Schlagzeile suchen
            for x in items:
                if not re.search(r"cancel|postpone|reschedul|called off|abgesagt|absage|verschoben|verleg", f"{x['titel']} {x['text']}", re.I):
                    continue   # ohne KI nur klare Absage-/Verschiebungsmeldungen melden
                voll = norm(f"{x['titel']} {x['text']}")
                for t in kal:
                    worte = [w for w in norm(t["titel"]).split() if len(w) >= 5 and w not in STOPP]
                    if worte and any(f" {w} " in f" {voll} " for w in worte):
                        issue(f"Bitte prüfen ({build.GROUPS[g][0]}): {x['titel'][:120]}",
                              f"**Möglicher Termin:** {t['titel']} ({t['datum']})\n\n**Meldung:** [{x['titel']}]({x['link']}) ({x['quelle']})"
                              "\n\nAutomatischer Stichworttreffer ohne KI – der Kalender wurde **nicht** geändert.")
                        break
        if ok:
            for x in items: gesehen[x["guid"]] = HEUTE.isoformat()
    grenze = (HEUTE - dt.timedelta(days=60)).isoformat()
    gesehen = {k: v for k, v in gesehen.items() if v >= grenze or k == "_ki_erstlauf"}
    if NACHHOLEN and not KI_FEHLER: gesehen["_ki_erstlauf"] = "9999"   # Nachholen erst abhaken, wenn die KI wirklich lief
    json.dump(gesehen, open(GESEHEN, "w", encoding="utf-8"), indent=0)
    json.dump(news, open(NEWS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
