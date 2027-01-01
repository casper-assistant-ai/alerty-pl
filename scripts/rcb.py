#!/usr/bin/env python3
"""Fetch RCB komunikaty from gov.pl and write docs/data/alerts.json.

Standard library only. The parser is pure (parse_list, parse_detail, build_alert) so the tests
run on saved HTML in tests/fixtures without the network.

Usage:
  rcb.py update [--pages N] [--out docs/data]   fetch, parse, write alerts.json + unmatched.json
                                                and add every alert to archive.json (the history)
  rcb.py update --pages 120 --keep-going        one-off backfill of the whole komunikaty archive
  rcb.py parse FILE.html                        print the parsed detail page (debugging)
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

BASE = "https://www.gov.pl"
LIST_URL = BASE + "/web/rcb/komunikaty?page={page}&size=10"
TZ = ZoneInfo("Europe/Warsaw")
UA = "alerty-pl/1.0 (+https://github.com/casper-assistant-ai/alerty-pl)"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# voivodeship id -> stem that matches every grammatical case ("lubelskie", "lubelskiego", ...)
VOIVODESHIPS = {
    "dolnoslaskie": "dolnośląsk", "kujawsko-pomorskie": "kujawsko-pomorsk",
    "lubelskie": "lubelsk", "lubuskie": "lubusk", "lodzkie": "łódzk",
    "malopolskie": "małopolsk", "mazowieckie": "mazowieck", "opolskie": "opolsk",
    "podkarpackie": "podkarpack", "podlaskie": "podlask", "pomorskie": "pomorsk",
    "slaskie": "śląsk", "swietokrzyskie": "świętokrzysk",
    "warminsko-mazurskie": "warmińsko-mazursk", "wielkopolskie": "wielkopolsk",
    "zachodniopomorskie": "zachodniopomorsk",
}
ENDINGS = r"(?:ie|iego|iem|im|a|iej|ich|ą)"
NOT_WORD_BEFORE = r"(?<![\w-])"
NOT_WORD_AFTER = r"(?![\w-])"
# city names that contain a voivodeship stem: Biała Podlaska, Ruda Śląska, Piekary Śląskie
CITY_GUARD = r"(?<!Biała )(?<!Białej )(?<!Ruda )(?<!Rudzie )(?<!Rudy )(?<!Piekary )(?<!Piekarach )"

# towns (any case) that are not powiat names -> powiat id; matched capitalised, whole word
TOWNS = {
    r"Warszaw(?:a|ie|y|ę|ą)": "mazowieckie/warszawa",
    r"Marki|Markach": "mazowieckie/wolominski",
    r"Zielonk(?:a|i|ę|ą|ie)|Zielonce": "mazowieckie/wolominski",
    r"Kobyłk(?:a|i|ę|ą|ie)|Kobyłce": "mazowieckie/wolominski",
    r"Wołomin(?:ie|a|owi|em)?": "mazowieckie/wolominski",
    r"Legionow(?:o|a|ie|em)": "mazowieckie/legionowski",
}

CATEGORIES = [
    ("air", r"atak\w* z powietrza|zagrożeni\w* z powietrza|atak\w* powietrzn|obron\w* powietrzn|dron"),
    ("drill", r"trening|ćwiczeni|test\w* syren|próbn"),
    ("water", r"wod\w* niezdatn|nie nadaje się do (?:celów )?spożyc|wodociąg"),
    ("ordnance", r"niewybuch|niewypał|ewakuacj"),
    # an air-quality message (the Komunikat of 02.12.2026, the Alert RCB of 03.12) need not say «smog»:
    # its own words name it, whatever its title. category() lowercases the text, so PM10 is pm10 here
    ("weather", r"burz|wiatr|upał|opad|powodzi|powódź|śnieg|oblodzen|mróz|zawiej|smog|meteo|ulew|przymroz|jakość powietrza|jakości powietrza|pył(?:u|em)? zawieszon|pm10|pm2,5"),
    ("fire", r"pożar"),
    ("chemical", r"chemiczn|skażen|substancj"),
]
# 'nadaje się do spożycia' ends a water alert unless the word 'nie' stands before it («woda nie
# nadaje się do spożycia», 17.10.2026) or the same sentence qualifies it with «po przegotowaniu»
# («nadaje się do spożycia tylko po przegotowaniu», 22.09.2026; «… i mycia po przegotowaniu»,
# 05.08.2026 — boil-water notices, not all-clears). The \b before 'nie' lets words ending in «nie»
# (ponownie, w gminie) pass, and stopping at sentence punctuation keeps a later sentence mentioning
# «po przegotowaniu» from blocking an all-clear.
ENDED = (r"odwołan\w*|zakończył\w*|zakończon\w*|brak zagrożenia"
         r"|(?<!\bnie\s)nadaje się do spożycia(?![^.!\n;]{0,60}\bpo\s+(?:\w+\s+)?przegotowan)"
         r"|przywrócon\w*|zniesion\w*")
# how long an alert counts as current after its last update, by category (hours)
TTL = {"air": 12, "drill": 12, "water": 168, "ordnance": 24, "weather": 24, "fire": 24,
       "chemical": 48, "other": 24}


def _is_ssl_error(e):
    """Return True if e is an ssl.SSLError or a URLError caused by an ssl.SSLError.
    Also catches SSL handshake timeouts (TimeoutError with _ssl.c in message)."""
    if isinstance(e, ssl.SSLError):
        return True
    if isinstance(e, urllib.error.URLError):
        reason = e.reason
        if isinstance(reason, ssl.SSLError):
            return True
        # SSL handshake timeout appears as TimeoutError with _ssl.c in message
        if isinstance(reason, OSError) and "_ssl.c" in str(reason):
            return True
    return False


def fetch(url, tries=3):
    last = None
    for i in range(tries):
        # First tries with default context; on SSL errors, retry with a permissive context
        permissive = i >= 1 and _is_ssl_error(last)
        ctx = None
        if permissive:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pl"})
            kwargs = {"timeout": 30}
            if ctx is not None:
                kwargs["context"] = ctx
            with urllib.request.urlopen(req, **kwargs) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # network trouble: retry, then give up loudly
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"fetch failed: {url}: {last}")


def is_alert_page(page_html, url):
    """Is this the page of that alert? gov.pl now and then answers an alert's URL with its home page
    (24.11.2026: «Portal Gov.pl», no article); the real page names its own slug in its links."""
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    return bool(slug) and slug in page_html


def fetch_detail(url, tries=3):
    """An alert's own page, retried when gov.pl hands back another page instead. From the second
    try on, the same address with a trailing slash is asked alternately (28.11.2026: gov.pl answered
    the list's href of a new alert with 301 to its home page for an hour, while the address with the
    slash had the alert; other alerts answer both addresses alike)."""
    answered = ""
    for i in range(tries):
        page = fetch(url if i % 2 == 0 else url + "/")
        if is_alert_page(page, url):
            return page
        answered = page_title(page) or "a page without a title"
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"not the alert page: {url}: gov.pl answered «{answered}» {tries} times")


def text(fragment):
    t = re.sub(r"<br\s*/?>|</p>|</li>|</h\d>", "\n", fragment, flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = t.replace("\xa0", " ")
    return "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in t.splitlines() if line.strip())


def page_title(page_html):
    """The <title> of a page, for the error that says which page gov.pl answered instead."""
    m = re.search(r"<title[^>]*>(.*?)</title>", page_html, re.S | re.I)
    return text(m.group(1)) if m else ""


def parse_list(page_html):
    """Items of one komunikaty list page: slug, url, title, date (ISO), intro."""
    items = []
    for m in re.finditer(
            r'<span class="date">\s*(\d{2})\.(\d{2})\.(\d{4})\s*</span>.*?'
            r'<div class="title">\s*<a href="(/web/rcb/[^"]+)">(.*?)</a>\s*</div>\s*'
            r'(?:<div class="intro">(.*?)</div>)?', page_html, re.S):
        d, mo, y, href, title, intro = m.groups()
        items.append({
            "slug": href.rsplit("/", 1)[-1], "url": BASE + href, "title": text(title),
            "date": f"{y}-{mo}-{d}", "intro": text(intro or ""),
        })
    return items


def article_text(page_html):
    m = re.search(r'<article[^>]*>(.*?)</article>', page_html, re.S)
    body = m.group(1) if m else page_html
    body = re.sub(r"<(script|style|nav|picture)[^>]*>.*?</\1>", " ", body, flags=re.S | re.I)
    return text(body)


def category(title, body):
    t = (title + " " + body[:400]).lower()
    for cat, rx in CATEGORIES:
        if re.search(rx, t):
            return cat
    return "other"


def split_updates(body):
    """[(time 'HH:MM' or None, chunk)] in page order. The page starts with the first message,
    then 'Aktualizacja - g. HH:MM' blocks, usually newest first. The heading also comes as
    'Aktualizacja! - g.19:20' and 'Aktualizacja! - godzina: 16:18' (the air alerts of 10.11 to 24.11.2026):
    with those three kept in the first chunk the alert read as one update, ended, at midnight."""
    parts = re.split(r"(?:Aktualizacja\s*!?\s*[-–—]?\s*(?:godzina\s*:|g(?:odz)?\.?)?\s*|^|\n|-{3,}\s*)"
                     r"(\d{1,2}[:.]\d{2})(?=\s*(?:\n|„|\"|$))",
                     body)
    out = [(None, parts[0])]
    for i in range(1, len(parts) - 1, 2):
        out.append((parts[i].replace(".", ":").zfill(5), parts[i + 1]))
    return [(t, c.strip(" -–—\n")) for t, c in out if c.strip(" -–—\n")]


def quotes(chunk):
    return [re.sub(r"\s+", " ", q).strip() for q in re.findall(r"[„\"“](.+?)[”\"“]", chunk, re.S)]


GMINA_WORD = re.compile(r"(?<![\w-])(?:gm\.|gmin(?:a|y|ie|ę|ą|ach|ami|om)?)(?![\w-])\s*:?\s*", re.I)
# where the list of gmina names after "gminy ..." ends
GMINA_END = re.compile(r"[.;()\n„\"”]|(?<![\w-])(?:pow|powiat\w*|woj|wojew\w*|miejscowoś\w*|w miejsc\w*)(?![\w])", re.I)
# the words that introduce a powiat and a voivodeship: a powiat's adjective in a case that is the
# voivodeship's too ("lubelskiego", "lubuskim") is the powiat's only inside a powiat list (Gazetteer.regions)
POWIAT_WORD = re.compile(NOT_WORD_BEFORE + r"pow(?:iat\w*|iecie\w*|\.)?(?![\w-])", re.I)
VOIV_WORD = re.compile(r"województw\w*|woj\.", re.I)
# a street, an avenue, a square or a housing estate right before a name (ul., ulicy, ulicą, al., alei,
# aleją, pl., placu, os., osiedlu): the oblique case of a city after one of them is the street's name
# ("ul. Gdańska" in Szczecin, 02.09.2026; "ul. Płocka w Warszawie"), not the city (Gazetteer.regions)
PLACE_WORD = re.compile(NOT_WORD_BEFORE + r"(?:ul|ulic\w*|al|ale[ij]\w*|pl|plac\w*|os|osiedl\w*)\.?\s*$", re.I)


def last_end(rx, s):
    """Where the last match of `rx` in `s` ends, or -1 when there is none."""
    end = -1
    for m in rx.finditer(s):
        end = m.end()
    return end


def in_powiat_list(s, pos):
    """Whether the adjective at `pos` stands in a powiat list, not in a voivodeship's name: the last
    powiat word before it ("powiatu", "powiaty", "pow.", "powiecie") is nearer than the last voivodeship
    word ("województwa", "woj."). The "lubelskiego" of "województwa lubelskiego - powiaty: ..." is the
    voivodeship, although a powiat word stands in the copy of the sentence before it."""
    p = last_end(POWIAT_WORD, s[:pos])
    return p >= 0 and p > last_end(VOIV_WORD, s[:pos])


class Gazetteer:
    def __init__(self, geo, gminy=()):
        self.powiaty = geo["powiaty"]
        self.city = {p["id"]: p["name"] for p in self.powiaty if p["city"]}
        self.gminy_by_p = {}
        for g in gminy:
            self.gminy_by_p.setdefault(g["powiat"], []).append(g)
        self.gmina_rx = {}
        self.by_v = {}
        for p in self.powiaty:
            self.by_v.setdefault(p["voivodeship"], []).append(p)
        self.patterns = {}
        self.city_cases = {}  # a city powiat's oblique cases, read unless a place word stands before them
        for p in self.powiaty:
            n = p["name"]
            if p["city"]:
                # the city in the cases that keep its stem: "na terenie Gdańska (woj. pomorskie)"
                # (23.11.2026), "w Gdańsku"; a name whose stem changes ("Katowic", "w Krakowie")
                # is still known by its nominative alone. The nominative is read anywhere, the
                # oblique cases not right after a place word, where "Gdańska" is a street of Szczecin
                rx = re.escape(n)
                self.city_cases[p["id"]] = re.compile(
                    NOT_WORD_BEFORE + re.escape(n) + r"(?:a|u|owi|em|iem)" + NOT_WORD_AFTER)
            else:  # "ząbkowicki" matches ząbkowicki/ząbkowickiego/ząbkowickim; "-y" names too
                stem = re.sub(r"(ki|ski|cki|dzki|ny|ty|wy)$", lambda m: m.group(0)[:-1], n)
                rx = re.escape(stem) + r"(?:i|iego|im|y|ego|ym)"
            self.patterns[p["id"]] = re.compile(NOT_WORD_BEFORE + rx + NOT_WORD_AFTER)

    def voivodeships(self, s):
        hits = []
        for vid, stem in VOIVODESHIPS.items():
            # a hyphen may follow the name ("- podlaskiego- powiaty: Suwałki, ...", 09.11.2026)
            for m in re.finditer(CITY_GUARD + NOT_WORD_BEFORE + re.escape(stem) + ENDINGS + r"(?!\w)", s, re.I):
                hits.append((m.start(), vid))
        return sorted(hits)

    def regions(self, s):
        """Voivodeships and powiaty named in a region sentence. A powiat named in a list goes to
        the nearest voivodeship named before it (or after it, for 'powiatu X (woj. Y)')."""
        vh = self.voivodeships(s)
        vids = [v for _, v in vh]
        cands = [p for v in dict.fromkeys(vids) for p in self.by_v[v]] if vids else self.powiaty
        found = {}
        for p in cands:
            hits = list(self.patterns[p["id"]].finditer(s))
            if p["city"]:
                # "ul. Gdańska" in Szczecin (02.09.2026), "ul. Płocka w Warszawie", "ul. Słupska w
                # Gdyni": the genitive of a city is a street's name right after a place word
                cases = self.city_cases[p["id"]]
                hits += [m for m in cases.finditer(s) if not PLACE_WORD.search(s[:m.start()])]
            for m in hits:
                if not p["city"] and not re.search(r"pow|powiat", s[max(0, m.start() - 400):m.start()], re.I):
                    continue  # an adjective outside a powiat list ("opolski" in a street name)
                # "województwa lubelskiego - powiaty: ..." (three times on the page of 24.11.2026) names
                # the voivodeship, not powiat lubelski: an adjective that the voivodeship pattern matched
                # too counts only inside a powiat list, where the nearest word before it is "powiatu",
                # "pow.", "powiecie" ("powiatu lubelskiego", "pow. chełmskiego i opolskiego"), not a
                # voivodeship's name
                if any(pos == m.start() for pos, _ in vh) and not in_powiat_list(s, m.start()):
                    continue
                prev = [pos for pos, v in vh if v == p["voivodeship"] and pos <= m.start()]
                nxt = [pos for pos, v in vh if v == p["voivodeship"] and pos > m.start()]
                dist = (m.start() - prev[-1]) if prev else ((nxt[0] - m.start()) + 10_000 if nxt else 20_000)
                key = p["name"] + "@" + str(m.start())
                if key not in found or dist < found[key][0]:
                    found[key] = (dist, p["id"])
        pw = {pid for _, pid in found.values()}
        for rx, pid in TOWNS.items():
            if re.search(NOT_WORD_BEFORE + r"(?:" + rx + r")" + NOT_WORD_AFTER, s):
                pw.add(pid)
        pw = sorted(pw)
        vs = sorted(set(vids) | {pid.split("/")[0] for pid in pw})
        # a whole voivodeship is alerted when it is named without a powiat list
        whole = [v for v in vs if not any(pid.startswith(v + "/") for pid in pw)]
        return {"voivodeships": vs, "powiaty": pw, "whole": whole}

    def gminy(self, s, voivodeships, powiaty):
        """Names of the gminas an alert names: any gmina of its voivodeships listed after "gm.",
        "gmina", "gminy" ..., and a gmina of its powiaty named on its own (a town that is also a
        gmina, "Złoty Stok"). A city powiat is not repeated as its own gmina."""
        if not self.gminy_by_p:
            return []
        near = [g for pid in powiaty for g in self.gminy_by_p.get(pid, [])]
        wide = [g for pid, gs in self.gminy_by_p.items() if pid.split("/")[0] in voivodeships for g in gs]
        found = set()
        for m in GMINA_WORD.finditer(s):
            span = s[m.end():m.end() + 200]
            end = GMINA_END.search(span)
            span = span[:end.start()] if end else span
            for g in (wide or near):
                if self._rx(g["name"]).search(span):
                    found.add(g["name"])
        for g in near:
            if self._rx(g["name"]).search(s):
                found.add(g["name"])
        # "Góra" found only inside "Kamienna Góra" is not a gmina of its own
        for name in list(found):
            longer = [o for o in found if o != name and self._rx(name).search(o)]
            rest = s
            for o in longer:
                rest = rest.replace(o, " ")
            if longer and not self._rx(name).search(rest):
                found.discard(name)
        cities = {self.city[pid] for pid in powiaty if pid in self.city}
        return sorted(found - cities)

    def _rx(self, name):
        rx = self.gmina_rx.get(name)
        if rx is None:
            rx = self.gmina_rx[name] = re.compile(NOT_WORD_BEFORE + re.escape(name) + NOT_WORD_AFTER)
        return rx


def region_sentences(chunk):
    out = re.findall(r"(?:został\w* wysłan\w*|wysłan\w*|na terenie|dotyczy|w miejscowości|w gminie|gmin\w)"
                     r"[^„\"”]*?(?=\n\s*[-]{3,}|Aktualizacja|$)", chunk, re.S)
    return " ".join(out) if out else chunk


def parse_detail(page_html, gaz, title="", date=None):
    body = article_text(page_html)
    if not title:
        m = re.search(r"<h2[^>]*>(.*?)</h2>", page_html, re.S)
        title = text(m.group(1)) if m else ""
    if date is None:
        m = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", body)
        date = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None
    body = body.replace(title, "", 1) if title else body
    body = re.sub(r"^\s*\d{2}\.\d{2}\.\d{4}\s*", "", body)
    updates, all_regions = [], {"voivodeships": set(), "powiaty": set(), "whole": set(), "gminy": set()}
    for t, chunk in split_updates(body):
        rg = gaz.regions(region_sentences(chunk))
        rg["gminy"] = gaz.gminy(chunk, rg["voivodeships"], rg["powiaty"])
        msgs = quotes(chunk) or [chunk.split("\n")[0][:500]]
        ended = any(re.search(ENDED, q, re.I) for q in msgs)
        updates.append({"time": t, "message": msgs[0], "ended": ended,
                        "regions": rg, "region_text": region_sentences(chunk)[:600]})
        for k in all_regions:
            all_regions[k] |= set(rg[k])
    # newest first: timed updates by time, the untimed first message last
    timed = sorted((u for u in updates if u["time"]), key=lambda u: u["time"], reverse=True)
    untimed = [u for u in updates if not u["time"]]
    updates = timed + untimed
    return {"title": title, "date": date, "category": category(title, body), "updates": updates,
            "regions": {k: sorted(v) for k, v in all_regions.items()}}


# the window of a drill in its message, «w godz. 7.00-19.00», with the day the message names before it
WINDOW = re.compile(r"(?:(\d{1,2})\.(\d{2})\)?\s*)?w godz\.?\s*(\d{1,2})[:.](\d{2})\s*[-–]\s*(\d{1,2})[:.](\d{2})")


def status(alert, now):
    """active / ended / expired, with started_at and last_at in ISO time (Warsaw)."""
    day = dt.date.fromisoformat(alert["date"])
    times = sorted(u["time"] for u in alert["updates"] if u["time"])

    def at(hhmm):
        h, m = map(int, hhmm.split(":"))
        return dt.datetime.combine(day, dt.time(min(h, 23), min(m, 59)), TZ)

    start = at(times[0]) if times else dt.datetime.combine(day, dt.time(0, 0), TZ)
    last = at(times[-1]) if times else start
    m = WINDOW.search(json.dumps(alert, ensure_ascii=False))
    end_planned = None
    if m and alert["category"] == "drill":
        wday = day
        if m.group(1):  # the message names the day of the window: «Jutro (21.07) w godz. 7.00-19.00» (20.07.2026)
            try:
                wday = dt.date(day.year, int(m.group(2)), int(m.group(1)))
            except ValueError:  # no such day in that year
                wday = day
            if wday < day - dt.timedelta(days=300):  # announced at the end of a year, held in the next
                wday = dt.date(day.year + 1, int(m.group(2)), int(m.group(1)))
        start = dt.datetime.combine(wday, dt.time(int(m.group(3)), int(m.group(4))), TZ)
        end_planned = dt.datetime.combine(wday, dt.time(int(m.group(5)), int(m.group(6))), TZ)
    latest = alert["updates"][0] if alert["updates"] else {"ended": False}
    if latest["ended"]:
        st = "ended"
    elif end_planned:
        st = "active" if start <= now <= end_planned else ("planned" if now < start else "ended")
    elif now - last > dt.timedelta(hours=TTL[alert["category"]]):
        st = "expired"
    else:
        st = "active"
    return st, start.isoformat(), last.isoformat()


def build_alert(item, detail, gaz, now):
    a = parse_detail(detail, gaz, title=item["title"], date=item["date"])
    a.update({"id": item["slug"], "url": item["url"], "intro": item["intro"]})
    a["status"], a["started_at"], a["last_at"] = status(a, now)
    return a


def compact(a):
    """The archive record of an alert: what the history and analytics pages need."""
    first = a["updates"][-1]["message"] if a["updates"] else a.get("intro", "")
    return {"id": a["id"], "url": a["url"], "title": a["title"], "date": a["date"],
            "category": a["category"], "status": a["status"],
            "started_at": a["started_at"], "last_at": a["last_at"],
            "voivodeships": a["regions"]["voivodeships"], "powiaty": a["regions"]["powiaty"],
            "whole": a["regions"]["whole"], "gminy": a["regions"].get("gminy", []),
            "updates": len(a["updates"]),
            "message": (first or "")[:400]}


def add_gminy(a, gaz):
    """Fill regions.gminy of an alert parsed before gminas were named, from its saved text."""
    rg = a["regions"]
    if "gminy" in rg:
        return a
    found = set()
    for u in a["updates"]:
        u["regions"]["gminy"] = gaz.gminy(u["message"] + "\n" + u.get("region_text", ""),
                                          u["regions"]["voivodeships"], u["regions"]["powiaty"])
        found |= set(u["regions"]["gminy"])
    rg["gminy"] = sorted(found)
    return a


def update_archive(out_dir, alerts, gaz=None):
    """archive.json keeps every alert ever seen, newest first; it is never trimmed."""
    path = os.path.join(out_dir, "archive.json")
    arch = {}
    if os.path.exists(path):
        arch = {a["id"]: a for a in json.load(open(path, encoding="utf-8")).get("alerts", [])}
    if gaz:  # records written before gminas were named get them from their message
        for r in arch.values():
            if "gminy" not in r:
                r["gminy"] = gaz.gminy(r.get("message", ""), r["voivodeships"], r["powiaty"])
    for a in alerts:
        arch[a["id"]] = compact(a)
    rows = sorted(arch.values(), key=lambda a: (a["date"], a["started_at"]), reverse=True)
    write_if_changed(path, {"source": BASE + "/web/rcb/komunikaty", "parser": PARSER_VERSION,
                            "count": len(rows), "alerts": rows}, indent=None)
    return len(rows)


def update(pages, out_dir, keep_going=False):
    gaz = load_gazetteer()
    path = os.path.join(out_dir, "alerts.json")
    old = {}
    if os.path.exists(path):
        old = {a["id"]: a for a in json.load(open(path, encoding="utf-8")).get("alerts", [])}
    now = dt.datetime.now(TZ)
    items, listed = [], set()
    for page in range(1, pages + 1):
        got = parse_list(fetch(LIST_URL.format(page=page)))
        if not got:
            if page == 1:
                raise RuntimeError("list page 1 has no items: the gov.pl layout may have changed")
            break
        for it in got:
            # gov.pl's list now and then carries an alert twice (25.11.2026: the 19.11 water alert):
            # one record per alert, or the map shows it twice and meta.json counts it twice
            if it["slug"] in listed:
                print(f"::warning::listed twice on gov.pl, kept once: {it['slug']}", file=sys.stderr)
                continue
            listed.add(it["slug"])
            items.append(it)
    alerts, unmatched = [], []
    parsed, skipped = 0, []  # detail pages read this run; new alerts whose page gov.pl got wrong
    for it in items:
        if not it["title"].lower().startswith(("alert rcb", "komunikat")):
            continue
        prev = old.get(it["slug"])
        recent = (now.date() - dt.date.fromisoformat(it["date"])).days <= 2
        if prev and not recent and prev.get("parser") == PARSER_VERSION:
            a = prev
            a["status"], a["started_at"], a["last_at"] = status(a, now)
        else:
            try:
                a = build_alert(it, fetch_detail(it["url"]), gaz, now)
            except Exception as e:  # a backfill skips a broken page; a normal run keeps a saved copy or skips a new alert
                if prev and len(prev.get("updates") or []) and not keep_going:
                    # gov.pl failed this page now: keep what we parsed before rather than fail the whole run
                    print(f"::warning::kept the saved {it['slug']}: {e}", file=sys.stderr)
                    a = prev
                    a["status"], a["started_at"], a["last_at"] = status(a, now)
                    alerts.append(add_gminy(a, gaz))
                    continue
                if not keep_going:
                    # no saved copy (a new alert, 28.11.2026): the next run reads it, unless this run
                    # reads no detail page at all: a changed layout breaks every page, a bad answer one
                    skipped.append((it["slug"], e))
                    continue
                print(f"skip {it['url']}: {e}", file=sys.stderr)
                continue
            parsed += 1
            if prev and len(a["updates"]) < len(prev.get("updates") or []):
                # updates on gov.pl only grow: fewer means a bad page, so keep the richer saved copy
                print(f"::warning::{it['slug']}: {len(a['updates'])} updates now, "
                      f"{len(prev['updates'])} before; kept the saved copy", file=sys.stderr)
                a = prev
                a["status"], a["started_at"], a["last_at"] = status(a, now)
            else:
                a["parser"] = PARSER_VERSION
        alerts.append(add_gminy(a, gaz))
        blob = json.dumps(a, ensure_ascii=False).lower()
        # an alert across the whole country («cała polska», «całego kraju») is matched
        # everywhere by definition: it is not an unmatched place
        if a["category"] != "other" and not a["regions"]["voivodeships"] \
                and "cała polska" not in blob and "całego kraju" not in blob:
            unmatched.append({"id": a["id"], "title": a["title"], "url": a["url"],
                              "region_text": [u["region_text"] for u in a["updates"]][:3]})
    if skipped and not parsed:
        raise skipped[0][1]
    for slug, e in skipped:
        print(f"::warning::skipped the new {slug}: {e}; the next run fetches it", file=sys.stderr)
    # keep older alerts that fell off the fetched pages
    seen = {a["id"] for a in alerts}
    for a in old.values():
        if a["id"] not in seen:
            a["status"], a["started_at"], a["last_at"] = status(a, now)
            alerts.append(add_gminy(a, gaz))
    alerts.sort(key=lambda a: (a["date"], a["last_at"]), reverse=True)
    os.makedirs(out_dir, exist_ok=True)
    total = update_archive(out_dir, alerts, gaz)
    # the live map needs only recent alerts; the history lives in archive.json
    cutoff = (now.date() - dt.timedelta(days=RECENT_DAYS)).isoformat()
    alerts = [a for a in alerts if a["date"] >= cutoff or a["status"] in ("active", "planned")][:400]
    os.makedirs(out_dir, exist_ok=True)
    data = {"source": BASE + "/web/rcb/komunikaty", "parser": PARSER_VERSION, "alerts": alerts}
    write_if_changed(path, data)
    write_if_changed(os.path.join(out_dir, "unmatched.json"), {"items": unmatched})
    meta = {"checked_at": now.isoformat(timespec="seconds"), "count": len(alerts),
            "active": sum(a["status"] == "active" for a in alerts), "archive": total}
    with open(os.path.join(out_dir, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1)
    print(json.dumps(meta, ensure_ascii=False))


def load_gazetteer():
    geo = json.load(open(os.path.join(ROOT, "docs/geo/poland.json"), encoding="utf-8"))
    gm = json.load(open(os.path.join(ROOT, "docs/geo/gminy.json"), encoding="utf-8"))["gminy"]
    return Gazetteer(geo, gm)


def write_if_changed(path, data, indent=1):
    new = json.dumps(data, ensure_ascii=False, indent=indent) + "\n"
    if os.path.exists(path) and open(path, encoding="utf-8").read() == new:
        return False
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(new)
    return True


PARSER_VERSION = 8  # 2: TOWNS rules for the Warsaw area (komunikat-1811); 4: «zła jakość powietrza» is weather
# (#339); 5: a city in any case, a voivodeship before a hyphen and the voivodeship's name is not a powiat
# (#309); 6: «nie nadaje się do spożycia» does not end a water alert (the pinned case of PR #287);
# 7: «Aktualizacja! - g.19:20» and «godzina: 16:18» split the updates (the air alerts of 10.11 to 24.11.2026)
# and the day before «w godz.» is the day of a drill's window; 8: «nadaje się do spożycia … po przegotowaniu»
# (a boil-water notice) does not end a water alert
# — re-parse cached alerts. Two parser changes open at once take different numbers: the one that lands
# second conflicts here and keeps the higher, to re-parse too
RECENT_DAYS = 60  # alerts.json keeps this many days; archive.json keeps everything


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("update")
    u.add_argument("--pages", type=int, default=3)
    u.add_argument("--out", default=os.path.join(ROOT, "docs/data"))
    u.add_argument("--keep-going", action="store_true", help="skip detail pages that fail (backfill)")
    p = sub.add_parser("parse")
    p.add_argument("file")
    a = ap.parse_args()
    if a.cmd == "update":
        update(a.pages, a.out, a.keep_going)
    else:
        r = parse_detail(open(a.file, encoding="utf-8").read(), load_gazetteer())
        json.dump(r, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
