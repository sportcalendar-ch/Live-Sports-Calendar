"""Gemeinsame Stichwort-Erkennung: Welche Sportart steckt in einem Text?
Wird vom TV-Programm-Abgleich (fetch_tv.py) und vom Nachrichtenwächter (fetch_news.py) benutzt.
Rückgabe: (sportart, emoji) oder None. Bei Motorsport bestimmt das Emoji den Unterkalender."""
import re

def _r(p): return re.compile(p, re.I)

# Reihenfolge zählt: das erste passende Muster gewinnt.
REGELN = [
    ("biathlon",   "🎯",  _r(r"biathlon"), None),
    ("langlauf",   "🎿",  _r(r"langlauf|cross-country skiing|tour de ski|\bskiathlon"),
                          _r(r"kombination|kombinierer|biathlon")),
    ("ski-alpin",  "⛷️",  _r(r"ski alpin|alpine ski|alpiner ski|ski-weltcup|\babfahrt\b|super-g|riesenslalom|\bslalom|kombination der (damen|herren)"),
                          _r(r"skisprung|skispring|skiflug|snowboard|freestyle|skicross|ski cross|parallel.?slalom.*snowboard|kombinierer|nordische")),
    # Freestyle: das Emoji bestimmt den Unterkalender (Freeski, Skicross, Buckelpiste & Aerials)
    ("freestyle",  "🏁",  _r(r"ski ?cross"), _r(r"snowboard|boardercross|\bsbx\b")),
    ("freestyle",  "〽️",  _r(r"buckelpiste|moguls"), _r(r"snowboard")),
    ("freestyle",  "🌀",  _r(r"aerials|freestyle.{0,25}springen|springen.{0,25}freestyle"), _r(r"snowboard")),
    ("freestyle",  "🤸",  _r(r"freeski|ski.?freestyle|freestyle.?ski|freestyle.?(welt|world).?cup|big air|slopestyle|halfpipe|laax open"),
                          _r(r"snowboard|langlauf|cross.?country|nordisch|nordic|\bsprint\b|skating|kite|motocross|\bfmx\b|\bbmx\b|\bmtb\b|bike|wakeboard|skateboard|monster")),
    ("freeride",   "🏔️", _r(r"freeride world tour|freeride-world-tour|\bfwt\b|xtreme verbier|freeride.?(wm|world championships?)"),
                          _r(r"\bmtb\b|bike|mountainbike|motocross|snowmobile")),
    ("nfl",        "🏈",  _r(r"\bnfl\b|super bowl"), None),
    ("motorsport", "🏜️", _r(r"\bdakar\b|\bw2rc\b|rally-raid|rallye-raid|abu dhabi desert challenge|rallye du maroc|baja"), None),
    ("motorsport", "🚗",  _r(r"\bwrc\b|rallye-wm|rally-wm|world rally|rallye|\brally\b|\brally (finland|sweden|italia|japan|portugal|monte)|rallye monte"),
                          _r(r"\berc\b(?!.*wrc)|rallycross|rally cross|paris.?dakar")),
    ("motorsport", "🏍️",  _r(r"hard.?enduro|erzberg|romaniacs|sea to sky|red bull outliers|xross|getzenrodeo|tennessee knockout|abestone|hixpania|red bull 111"), None),
    ("motorsport", "🏁",  _r(r"\bwec\b|le mans|langstrecken-wm|endurance championship|24h.?n(ü|u)rburgring|24.?stunden.?(rennen|von).*n(ü|u)rburgring|n(ü|u)rburgring.*24|\b24h\b.*rennen"),
                          _r(r"\belms\b|european le mans|asian le mans|le mans classic|film|spielfilm")),
    ("triathlon",  "🏊",  _r(r"triathlon|ironman|\bt100\b|challenge roth"), None),
    ("klettern",   "🧗",  _r(r"klettern|kletter-|bouldern|boulder-|\bboulder\b|sportklettern|climbing|ifsc"), _r(r"\bspeed\b|eisklettern|ice climbing")),
    ("mtb",        "🚵",  _r(r"mountainbike|mountain bike|\bmtb\b|crankworx|rampage|enduro world|\bxco\b|\bxcc\b|downhill.*(bike|mtb|world cup|weltcup)|bike.*downhill|joyride|hardline|darkfest|audi nines"),
                          _r(r"\bski\b|snowboard|freeski|motocross")),
    ("rennrad",    "🚴",  _r(r"radsport|strassenrad|straßenrad|tour de france|giro d.?italia|\bgiro\b|vuelta|tour de suisse|tour de romandie|paris.?roubaix|flandern|ronde van|mailand.?sanremo|milano.?sanremo|lombardei|il lombardia|l.?tch|li[eè]ge|amstel gold|fl[eè]che wallonne|strade bianche|uci world ?tour|women.?s world ?tour|radrennen|rad-wm|strassen-wm|road world championships|tour de france femmes|grand prix cycliste"),
                          _r(r"bahnrad|track cycling|cyclocross|querfeldein|mountainbike|\bmtb\b|e-sport|gravel")),
]

def erkenne(text):
    for cat, emo, pos, neg in REGELN:
        if pos.search(text) and not (neg and neg.search(text)):
            return cat, emo
    return None

GESCHLECHT_D = _r(r"\b(frauen|damen|women|ladies|femmes|weiblich)\b")
GESCHLECHT_H = _r(r"\b(männer|herren|men|hommes)\b")

def geschlecht(text):
    d, h = bool(GESCHLECHT_D.search(text)), bool(GESCHLECHT_H.search(text))
    return "Damen" if d and not h else "Herren" if h and not d else None
