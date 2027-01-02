#!/usr/bin/env python3
"""Programmatic alert-history pages from docs/data/archive.json.

Day pages exist only for days that had at least one alert. Empty days are not built.
The archive record dated 2005-09-26 is the Trzcianka water alert: gov.pl itself
prints 26.09.2005, but the alert was issued on 2025-09-26 (Onet, Radio ZET, the
Trzcianka town hall). History pages use 2025-09-26 and do not create a 2005 hub.

    python3 -I scripts/build_historia.py
    python3 -I scripts/build_historia.py --check
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pl_text import komunikaty

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
OUT = DOCS / "historia"
ARCHIVE = DOCS / "data" / "archive.json"
SITE = "https://alerty.klioba.com"
MANIFEST = OUT / "manifest.json"

# gov.pl date typo: the live page still says 26.09.2005.
DATE_FIX = {
    "alert-rcb---woda-w-gminie-trzcianka-zdatna-do-spozycia-po-przegotowaniu-2609": "2025-09-26",
}

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https://services.arcgisonline.com https://wayback.maptiles.arcgis.com "
    "https://gibs.earthdata.nasa.gov https://planetarycomputer.microsoft.com; "
    "connect-src 'self' https://alerty-pl-cao.polandcentral.cloudapp.azure.com "
    "https://nominatim.openstreetmap.org https://s3-us-west-2.amazonaws.com "
    "https://wayback.maptiles.arcgis.com https://planetarycomputer.microsoft.com "
    "http://127.0.0.1:8090"
)
ICON = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Crect x='3' y='3' width='26' height='26' rx='6' fill='%23c4122f'/%3E"
    "%3Crect x='11' y='11' width='10' height='10' rx='2' fill='white'/%3E%3C/svg%3E"
)

MONTHS = ["", "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca",
          "lipca", "sierpnia", "września", "października", "listopada", "grudnia"]
MONTHS_NOM = ["", "styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec",
              "lipiec", "sierpień", "wrzesień", "październik", "listopad", "grudzień"]
WOJ = [
    "dolnośląskie", "kujawsko-pomorskie", "lubelskie", "lubuskie", "łódzkie",
    "małopolskie", "mazowieckie", "opolskie", "podkarpackie", "podlaskie",
    "pomorskie", "śląskie", "świętokrzyskie", "warmińsko-mazurskie",
    "wielkopolskie", "zachodniopomorskie",
]
WOJ_SLUG = {
    "dolnośląskie": "dolnoslaskie", "kujawsko-pomorskie": "kujawsko-pomorskie",
    "lubelskie": "lubelskie", "lubuskie": "lubuskie", "łódzkie": "lodzkie",
    "małopolskie": "malopolskie", "mazowieckie": "mazowieckie", "opolskie": "opolskie",
    "podkarpackie": "podkarpackie", "podlaskie": "podlaskie", "pomorskie": "pomorskie",
    "śląskie": "slaskie", "świętokrzyskie": "swietokrzyskie",
    "warmińsko-mazurskie": "warminsko-mazurskie", "wielkopolskie": "wielkopolskie",
    "zachodniopomorskie": "zachodniopomorskie",
}
TYPE_META = {
    "pogoda": ("pogoda", "Alerty pogodowe RCB"),
    "smog": ("smog", "Alert RCB smog"),
    "powodz": ("powódź", "Alert RCB powódź"),
    "zagrozenie-z-powietrza": ("zagrożenie z powietrza", "Alert RCB: zagrożenie z powietrza"),
    "cwiczenia": ("ćwiczenia", "Alert RCB: ćwiczenia"),
    "woda": ("woda", "Alert RCB: woda"),
    "pozar": ("pożar", "Alert RCB: pożar"),
    "niewybuchy": ("niewybuchy", "Alert RCB: niewybuchy"),
    "inne": ("inne", "Inne alerty RCB"),
}
SMOG = re.compile(r"smog|jakoś[cć] powietrza|pył(?:u|em)?\s*pm|zanieczyszczen", re.I)
FLOOD = re.compile(r"pow[oó]d[zź]|podtop|wezbra", re.I)


def esc(text: str) -> str:
    return html.escape(text or "", quote=True)


def public_type(alert: dict) -> str:
    cat = alert.get("category") or "other"
    blob = f"{alert.get('title') or ''} {alert.get('message') or ''}"
    if cat == "weather":
        if SMOG.search(blob):
            return "smog"
        if FLOOD.search(blob):
            return "powodz"
        return "pogoda"
    return {
        "air": "zagrozenie-z-powietrza", "drill": "cwiczenia", "water": "woda",
        "fire": "pozar", "ordnance": "niewybuchy", "chemical": "inne", "other": "inne",
    }.get(cat, "inne")


def alert_date(alert: dict) -> str:
    return DATE_FIX.get(alert.get("id") or "", alert.get("date") or "")


def n_komunikaty(n: int) -> str:
    return komunikaty(n)


def month_nom(month: str) -> str:
    y, m = month.split("-")
    return f"{MONTHS_NOM[int(m)]} {y}"


def pl_day(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{int(d)} {MONTHS[int(m)]} {y}"


def depth_root(path: str) -> str:
    return "../" * len([p for p in path.strip("/").split("/") if p])


def page_shell(*, path: str, title: str, desc: str, body: str, jsonld: dict) -> str:
    root = depth_root(path)
    canonical = SITE + path
    ld = json.dumps(jsonld, ensure_ascii=False, separators=(",", ":"))
    return f"""<!doctype html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Alerty RCB">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{SITE}/og.png">
<meta property="og:locale" content="pl_PL">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{SITE}/og.png">
<meta name="color-scheme" content="light dark">
<link rel="stylesheet" href="{root}style.css">
<link rel="stylesheet" href="{root}schrony-pages.css">
<link rel="manifest" href="{root}manifest.webmanifest">
<link rel="icon" href="{ICON}">
<script type="application/ld+json">{ld}</script>
</head>
<body>
<header class="top">
  <a class="skip" href="#main">Przejdź do treści</a>
  <a class="logo" href="{root}"><span class="mark" aria-hidden="true"></span>Alerty RCB</a>
  <nav class="tabs" aria-label="Strony">
    <a href="{root}">Mapa</a>
    <a href="{root}schrony.html">Schrony</a>
    <a href="{root}historia.html">Historia</a>
    <a href="{root}blog/">Blog</a>
  </nav>
</header>
<main id="main" class="seo-page" tabindex="-1">
{body}
</main>
<footer>
  <div class="in">
    <p>Źródło: <a href="https://www.gov.pl/web/rcb/komunikaty">komunikaty RCB na gov.pl</a>.
    Strona nieoficjalna. <a href="{root}historia.html">Archiwum z wyszukiwaniem</a>.</p>
  </div>
</footer>
</body>
</html>
"""


def crumbs(items: list[tuple[str, str]]) -> str:
    bits = [f'<a href="{esc(h)}">{esc(n)}</a>' if h else esc(n) for n, h in items]
    return '<p class="crumbs">' + " → ".join(bits) + "</p>"


def breadcrumb_ld(items: list[tuple[str, str]]) -> dict:
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": u}
        for i, (n, u) in enumerate(items)
    ]}


def alert_block(a: dict) -> str:
    t = public_type(a)
    started = a.get("started_at") or ""
    time = ""
    if "T" in started and not started.endswith("T00:00:00+01:00") and "T00:00:00" not in started:
        time = started[11:16]
    regions = ", ".join(a.get("voivodeships") or []) or ("cała Polska" if a.get("whole") else "")
    powiaty = ", ".join(a.get("powiaty") or [])
    status = "zakończony" if a.get("status") in {"ended", "expired"} else (a.get("status") or "")
    return (
        f'<article class="alert">'
        f"<h2>{esc(a.get('title') or 'Alert RCB')}</h2>"
        f'<p class="meta-line">{esc(TYPE_META.get(t, (t, t))[0])}'
        f"{(' · ' + time) if time else ''} · {esc(status)}</p>"
        f"<p>{esc(a.get('message') or '')}</p>"
        f"<p>Województwa: {esc(regions) or '—'}"
        f"{(' · powiaty: ' + esc(powiaty)) if powiaty else ''}</p>"
        f'<p><a href="{esc(a.get("url") or "https://www.gov.pl/web/rcb/komunikaty")}">Oryginał na gov.pl</a></p>'
        f"</article>"
    )


def load_alerts() -> list[dict]:
    data = json.loads(ARCHIVE.read_text(encoding="utf-8"))
    alerts = []
    for a in data.get("alerts") or []:
        row = dict(a)
        row["date"] = alert_date(a)
        row["ptype"] = public_type(a)
        if row["date"]:
            alerts.append(row)
    alerts.sort(key=lambda x: (x["date"], x.get("started_at") or "", x.get("id") or ""))
    return alerts


class Hist:
    def __init__(self, alerts: list[dict]):
        self.alerts = alerts
        self.files: dict[str, str] = {}
        self.counts: dict[str, int] = defaultdict(int)
        self.by_day: dict[str, list] = defaultdict(list)
        for a in alerts:
            self.by_day[a["date"]].append(a)
        self.days = sorted(self.by_day)

    def add(self, rel: str, text: str) -> None:
        self.files[rel] = text

    def build(self) -> None:
        months = sorted({d[:7] for d in self.days})
        years = sorted({d[:4] for d in self.days})
        by_type: dict[str, list] = defaultdict(list)
        by_type_month: dict[tuple, list] = defaultdict(list)
        by_woj: dict[str, list] = defaultdict(list)
        for a in self.alerts:
            by_type[a["ptype"]].append(a)
            by_type_month[(a["ptype"], a["date"][:7])].append(a)
            voivs = a.get("voivodeships") or []
            if a.get("whole") or not voivs:
                for w in WOJ:
                    by_woj[w].append(a)
            else:
                for w in voivs:
                    if w in WOJ_SLUG:
                        by_woj[w].append(a)
        for year in years:
            self.page_year(year, months)
        for month in months:
            self.page_month(month)
        for i, day in enumerate(self.days):
            prev_d = self.days[i - 1] if i else ""
            next_d = self.days[i + 1] if i + 1 < len(self.days) else ""
            self.page_day(day, prev_d, next_d)
            types = sorted({a["ptype"] for a in self.by_day[day]})
            if len(types) >= 2:
                for t in types:
                    self.page_type_day(t, day)
        for t, recs in by_type.items():
            if t == "inne" or len(recs) >= 3:
                if t in TYPE_META:
                    self.page_type(t, recs, months)
        # chemical has 2 alerts and is folded into inne; inne always gets a page
        if "inne" not in {k for k in by_type if k in TYPE_META and (k == "inne" or len(by_type[k]) >= 3)}:
            pass
        for (t, month), recs in by_type_month.items():
            if t in TYPE_META and len(recs) >= 2:
                self.page_type_month(t, month, recs)
        for w in WOJ:
            self.page_woj(w, by_woj.get(w) or [])
        self.write_sitemap()
        self.files["historia/manifest.json"] = json.dumps({
            "alerts": len(self.alerts), "days": len(self.days), "counts": dict(self.counts),
            "date_fix": DATE_FIX,
        }, ensure_ascii=False, indent=2) + "\n"

    def page_year(self, year: str, months: list[str]) -> None:
        self.counts["year"] += 1
        ms = [m for m in months if m.startswith(year)]
        n = sum(len(self.by_day[d]) for d in self.days if d.startswith(year))
        lis = "".join(
            f'<li><a href="/historia/{m[:4]}/{m[5:]}/">{MONTHS_NOM[int(m[5:])]} {m[:4]}</a></li>'
            for m in ms
        )
        path = f"/historia/{year}/"
        body = (
            crumbs([("Alerty RCB", "/"), ("Historia", "/historia.html"), (year, "")])
            + f"<h1>Alerty RCB w {year} roku</h1>"
            + f'<p class="lead">W {year} roku archiwum obejmuje {n_komunikaty(n)} w {len(ms)} miesiącach z alertami.</p>'
            + f"<ul>{lis}</ul>"
        )
        ld = {"@context": "https://schema.org", "@graph": [
            breadcrumb_ld([("Alerty RCB", SITE + "/"), ("Historia", SITE + "/historia.html"),
                           (year, SITE + path)]),
            {"@type": "CollectionPage", "name": f"Alerty RCB {year}", "url": SITE + path, "inLanguage": "pl"},
        ]}
        self.add(f"historia/{year}/index.html", page_shell(
            path=path, title=f"Alerty RCB {year}: {n_komunikaty(n)} | Alerty RCB",
            desc=f"Historia alertów RCB z {year} roku: {n_komunikaty(n)}, miesiące i dni z alertami.",
            body=body, jsonld=ld,
        ))

    def page_month(self, month: str) -> None:
        self.counts["month"] += 1
        y, m = month.split("-")
        days = [d for d in self.days if d.startswith(month)]
        recs = [a for d in days for a in self.by_day[d]]
        # calendar
        import calendar
        cal = calendar.Calendar(0)
        cells = []
        dayset = {int(d[8:]) for d in days}
        for week in cal.monthdayscalendar(int(y), int(m)):
            for dd in week:
                if dd == 0:
                    cells.append("<span class=\"off\"></span>")
                elif dd in dayset:
                    iso = f"{month}-{dd:02d}"
                    cells.append(f'<a href="/historia/{iso}/">{dd}</a>')
                else:
                    cells.append(f'<span class="off">{dd}</span>')
        types = defaultdict(int)
        for a in recs:
            types[a["ptype"]] += 1
        type_lis = "".join(
            f'<li><a href="/historia/{t}/">{esc(TYPE_META[t][0])}</a> — {n}</li>'
            for t, n in sorted(types.items()) if t in TYPE_META
        )
        items = "".join(
            f'<li><a href="/historia/{a["date"]}/">{esc(a.get("title") or "")}</a></li>' for a in recs
        )
        path = f"/historia/{y}/{m}/"
        body = (
            crumbs([("Alerty RCB", "/"), ("Historia", "/historia.html"),
                    (y, f"/historia/{y}/"), (MONTHS_NOM[int(m)], "")])
            + f"<h1>Alerty RCB – {MONTHS_NOM[int(m)]} {y}</h1>"
            + f'<p class="lead">W tym miesiącu: {n_komunikaty(len(recs))} w {len(days)} dniach. '
            "Dni bez alertów nie mają własnej strony.</p>"
            + '<div class="cal">' + "".join(cells) + "</div>"
            + "<h2>Rodzaje</h2><ul>" + type_lis + "</ul>"
            + "<h2>Komunikaty</h2><ul>" + items + "</ul>"
        )
        ld = {"@context": "https://schema.org", "@graph": [
            breadcrumb_ld([("Alerty RCB", SITE + "/"), ("Historia", SITE + "/historia.html"),
                           (month, SITE + path)]),
            {"@type": "ItemList", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "url": f"{SITE}/historia/{d}/", "name": d}
                for i, d in enumerate(days)
            ]},
        ]}
        self.add(f"historia/{y}/{m}/index.html", page_shell(
            path=path, title=f"Alerty RCB {MONTHS_NOM[int(m)]} {y}: {n_komunikaty(len(recs))}",
            desc=f"Alerty RCB w miesiącu {MONTHS_NOM[int(m)]} {y}: {n_komunikaty(len(recs))} i kalendarz dni z alertami.",
            body=body, jsonld=ld,
        ))

    def page_day(self, day: str, prev_d: str, next_d: str) -> None:
        self.counts["day"] += 1
        recs = self.by_day[day]
        types = sorted({a["ptype"] for a in recs})
        voivs = sorted({v for a in recs for v in (a.get("voivodeships") or [])})
        nav = []
        if prev_d:
            nav.append(f'<a href="/historia/{prev_d}/">← {pl_day(prev_d)}</a>')
        nav.append(f'<a href="/historia/{day[:4]}/{day[5:7]}/">miesiąc</a>')
        if next_d:
            nav.append(f'<a href="/historia/{next_d}/">{pl_day(next_d)} →</a>')
        type_links = []
        for t in types:
            if len(types) >= 2:
                type_links.append(f'<a href="/historia/{t}/{day}/">{esc(TYPE_META.get(t, (t, t))[0])}</a>')
            else:
                type_links.append(f'<a href="/historia/{t}/">{esc(TYPE_META.get(t, (t, t))[0])}</a>')
        woj_links = " · ".join(
            f'<a href="/historia/wojewodztwo/{WOJ_SLUG[v]}/">{esc(v)}</a>' for v in voivs if v in WOJ_SLUG
        )
        path = f"/historia/{day}/"
        body = (
            crumbs([("Alerty RCB", "/"), ("Historia", "/historia.html"),
                    (day[:4], f"/historia/{day[:4]}/"),
                    (MONTHS_NOM[int(day[5:7])], f"/historia/{day[:4]}/{day[5:7]}/"), (pl_day(day), "")])
            + f"<h1>Alerty RCB – {esc(pl_day(day))}</h1>"
            + f'<p class="lead">{n_komunikaty(len(recs))} tego dnia.</p>'
            + "<p>" + " · ".join(nav) + "</p>"
            + "<p>Rodzaje: " + " · ".join(type_links) + "</p>"
            + (f"<p>Województwa: {woj_links}</p>" if woj_links else "")
            + "".join(alert_block(a) for a in recs)
        )
        ld = {"@context": "https://schema.org", "@graph": [
            breadcrumb_ld([("Alerty RCB", SITE + "/"), ("Historia", SITE + "/historia.html"),
                           (pl_day(day), SITE + path)]),
            {"@type": "ItemList", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": a.get("title") or "",
                 "url": a.get("url") or ""}
                for i, a in enumerate(recs)
            ]},
        ]}
        n = len(recs)
        self.add(f"historia/{day}/index.html", page_shell(
            path=path,
            title=f"Alerty RCB {pl_day(day)}: {n_komunikaty(n)}, treść i regiony",
            desc=f"Alerty RCB z {pl_day(day)}: {n_komunikaty(n)}, treść, regiony i odnośniki do gov.pl.",
            body=body, jsonld=ld,
        ))

    def page_type_day(self, t: str, day: str) -> None:
        self.counts["type_day"] += 1
        recs = [a for a in self.by_day[day] if a["ptype"] == t]
        path = f"/historia/{t}/{day}/"
        body = (
            crumbs([("Alerty RCB", "/"), ("Historia", "/historia.html"),
                    (TYPE_META[t][0], f"/historia/{t}/"), (pl_day(day), "")])
            + f"<h1>{esc(TYPE_META[t][1])} – {esc(pl_day(day))}</h1>"
            + f'<p class="lead">{n_komunikaty(len(recs))} tego rodzaju {esc(pl_day(day))}. '
            f'<a href="/historia/{day}/">Wszystkie alerty tego dnia</a>.</p>'
            + "".join(alert_block(a) for a in recs)
        )
        ld = {"@context": "https://schema.org", "@graph": [
            breadcrumb_ld([("Alerty RCB", SITE + "/"), ("Historia", SITE + "/historia.html"),
                           (TYPE_META[t][0], f"{SITE}/historia/{t}/"), (day, SITE + path)]),
        ]}
        self.add(f"historia/{t}/{day}/index.html", page_shell(
            path=path, title=f"{TYPE_META[t][1]} {pl_day(day)}: {n_komunikaty(len(recs))}",
            desc=f"{TYPE_META[t][1]} z {pl_day(day)}: {n_komunikaty(len(recs))} RCB.",
            body=body, jsonld=ld,
        ))

    def page_type(self, t: str, recs: list[dict], months: list[str]) -> None:
        self.counts["type"] += 1
        recs = sorted(recs, key=lambda a: a["date"], reverse=True)
        by_m = defaultdict(list)
        for a in recs:
            by_m[a["date"][:7]].append(a)
        month_lis = []
        for m in sorted(by_m, reverse=True):
            n = len(by_m[m])
            if n >= 2:
                month_lis.append(f'<li><a href="/historia/{t}/{m}/">{m}</a> — {n}</li>')
            else:
                a = by_m[m][0]
                month_lis.append(f'<li><a href="/historia/{a["date"]}/">{m}</a> — {esc(a.get("title") or "")}</li>')
        latest = "".join(
            f'<li><a href="/historia/{a["date"]}/">{esc(a.get("title") or "")}</a> ({a["date"]})</li>'
            for a in recs[:30]
        )
        extra = ""
        if t == "smog":
            extra = '<p>Wyjaśnienie alertu smogowego: <a href="/blog/alert-rcb-smog/">Alert RCB smog</a>.</p>'
        path = f"/historia/{t}/"
        body = (
            crumbs([("Alerty RCB", "/"), ("Historia", "/historia.html"), (TYPE_META[t][0], "")])
            + f"<h1>{esc(TYPE_META[t][1])}</h1>"
            + f'<p class="lead">Archiwum: {n_komunikaty(len(recs))} tego rodzaju od 2021 roku.</p>'
            + extra
            + "<h2>Miesiące</h2><ul>" + "".join(month_lis) + "</ul>"
            + "<h2>Ostatnie alerty</h2><ul>" + latest + "</ul>"
        )
        ld = {"@context": "https://schema.org", "@graph": [
            breadcrumb_ld([("Alerty RCB", SITE + "/"), ("Historia", SITE + "/historia.html"),
                           (TYPE_META[t][0], SITE + path)]),
            {"@type": "ItemList", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": a.get("title") or "",
                 "url": f"{SITE}/historia/{a['date']}/"}
                for i, a in enumerate(recs[:50])
            ]},
        ]}
        self.add(f"historia/{t}/index.html", page_shell(
            path=path, title=f"{TYPE_META[t][1]} – historia alertów: {n_komunikaty(len(recs))} od 2021",
            desc=f"{TYPE_META[t][1]}: {n_komunikaty(len(recs))} RCB od 2021 roku, według miesięcy.",
            body=body, jsonld=ld,
        ))

    def page_type_month(self, t: str, month: str, recs: list[dict]) -> None:
        self.counts["type_month"] += 1
        path = f"/historia/{t}/{month}/"
        label = month_nom(month)
        year = month[:4]
        type_year = [a for a in self.alerts if a["ptype"] == t and a["date"].startswith(year)]
        months_with = {a["date"][:7] for a in type_year}
        avg = (len(type_year) / len(months_with)) if months_with else 0
        regions = sorted({v for a in recs for v in (a.get("voivodeships") or [])})
        days = sorted({a["date"] for a in recs})
        day_links = ", ".join(f'<a href="/historia/{d}/">{esc(pl_day(d))}</a>' for d in days[:8])
        if len(recs) > avg:
            vs = f"więcej niż średnia {avg:.1f} na miesiąc z alertami tego rodzaju w {year} roku"
        elif len(recs) < avg:
            vs = f"mniej niż średnia {avg:.1f} na miesiąc z alertami tego rodzaju w {year} roku"
        else:
            vs = f"tyle samo co średnia {avg:.1f} na miesiąc z alertami tego rodzaju w {year} roku"
        region_txt = ", ".join(regions) if regions else "brak wskazanego województwa"
        context = (
            f"W {label} było {n_komunikaty(len(recs))} rodzaju {TYPE_META[t][0]}: {vs}. "
            f"Województwa w treści komunikatów: {esc(region_txt)}. "
            f"Dni: {day_links}."
        )
        items = "".join(
            f'<li><a href="/historia/{a["date"]}/">{esc(a.get("title") or "")}</a></li>' for a in recs
        )
        body = (
            crumbs([("Alerty RCB", "/"), ("Historia", "/historia.html"),
                    (TYPE_META[t][0], f"/historia/{t}/"), (label, "")])
            + f"<h1>{esc(TYPE_META[t][1])} – {esc(label)}</h1>"
            + f'<p class="lead">{context}</p>'
            + f"<ul>{items}</ul>"
        )
        ld = {"@context": "https://schema.org", "@graph": [
            breadcrumb_ld([("Alerty RCB", SITE + "/"), ("Historia", SITE + "/historia.html"),
                           (TYPE_META[t][0], f"{SITE}/historia/{t}/"), (label, SITE + path)]),
        ]}
        self.add(f"historia/{t}/{month}/index.html", page_shell(
            path=path, title=f"Alerty RCB: {TYPE_META[t][0]} — {label}: {n_komunikaty(len(recs))}",
            desc=f"{TYPE_META[t][1]}, {label}: {n_komunikaty(len(recs))} RCB.",
            body=body, jsonld=ld,
        ))

    def page_woj(self, woj: str, recs: list[dict]) -> None:
        self.counts["woj"] += 1
        slug = WOJ_SLUG[woj]
        recs = sorted(recs, key=lambda a: a["date"], reverse=True)
        by_m = defaultdict(list)
        for a in recs:
            by_m[a["date"][:7]].append(a)
        blocks = []
        for m in sorted(by_m, reverse=True):
            lis = []
            for a in by_m[m]:
                whole = " (cała Polska)" if a.get("whole") or not a.get("voivodeships") else ""
                lis.append(f'<li><a href="/historia/{a["date"]}/">{esc(a.get("title") or "")}</a>{whole}</li>')
            blocks.append(f"<h2>{m}</h2><ul>" + "".join(lis) + "</ul>")
        path = f"/historia/wojewodztwo/{slug}/"
        body = (
            crumbs([("Alerty RCB", "/"), ("Historia", "/historia.html"), (woj, "")])
            + f"<h1>Alerty RCB – {esc(woj)}</h1>"
            + f'<p class="lead">{n_komunikaty(len(recs))} dotyczyło województwa {esc(woj)} '
            "(w tym alerty ogólnopolskie).</p>"
            + "".join(blocks)
        )
        ld = {"@context": "https://schema.org", "@graph": [
            breadcrumb_ld([("Alerty RCB", SITE + "/"), ("Historia", SITE + "/historia.html"),
                           (woj, SITE + path)]),
            {"@type": "CollectionPage", "name": f"Alerty RCB {woj}", "url": SITE + path, "inLanguage": "pl"},
        ]}
        self.add(f"historia/wojewodztwo/{slug}/index.html", page_shell(
            path=path, title=f"Alerty RCB {woj}: {n_komunikaty(len(recs))} | Alerty RCB",
            desc=f"Historia alertów RCB dla województwa {woj}: {n_komunikaty(len(recs))}.",
            body=body, jsonld=ld,
        ))

    def write_sitemap(self) -> None:
        urls = []
        for rel in self.files:
            if rel.endswith("index.html"):
                urls.append("/" + rel[: -len("index.html")])
        lines = ['<?xml version="1.0" encoding="UTF-8"?>',
                 '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        last = max((a["date"] for a in self.alerts), default="2026-12-30")
        for u in sorted(urls):
            # lastmod: the day itself, or the newest alert on the page's period
            stamp = last
            m = re.search(r"/historia/(\d{4}-\d{2}-\d{2})/", u)
            if m:
                stamp = m.group(1)
            lines += ["  <url>", f"    <loc>{SITE}{u}</loc>", f"    <lastmod>{stamp}</lastmod>", "  </url>"]
        lines.append("</urlset>")
        self.files["sitemap-historia.xml"] = "\n".join(lines) + "\n"
        self.counts["sitemap"] = len(urls)


def planned() -> tuple[dict[str, str], dict]:
    h = Hist(load_alerts())
    h.build()
    return h.files, dict(h.counts)


def write() -> dict:
    files, counts = planned()
    if OUT.exists():
        shutil.rmtree(OUT)
    for rel, text in files.items():
        path = DOCS / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_sitemap
    build_sitemap.write()
    return counts


def check() -> list[str]:
    files, _ = planned()
    problems = []
    for rel, text in files.items():
        path = DOCS / rel
        if not path.is_file():
            problems.append(f"missing docs/{rel}")
        elif path.read_text(encoding="utf-8") != text:
            problems.append(f"stale docs/{rel}")
            if len(problems) > 20:
                break
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if a.check:
        problems = check()
        for line in problems:
            print(line)
        if problems:
            return 1
        print("historia pages are current")
        return 0
    counts = write()
    print("wrote historia pages:", json.dumps(counts, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
