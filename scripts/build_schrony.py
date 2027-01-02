#!/usr/bin/env python3
"""Programmatic shelter pages of alerty.klioba.com from the full PSP CSV.

Source: Komenda Główna PSP, «Punkty schronienia w Polsce» (dane.gov.pl dataset 28058,
CC BY 4.0), CSV at gdziesieukryc.pl. The map cells in docs/data/shelters/ drop the
public ID, powiat and voivodeship, so this generator reads the full CSV.

    python3 -I scripts/build_schrony.py              # download the CSV and write the pages
    python3 -I scripts/build_schrony.py --src FILE   # a local CSV or .csv.gz
    python3 -I scripts/build_schrony.py --check      # fail when the committed output is stale
    python3 -I scripts/build_schrony.py --min-place 20 --min-street 2
    python3 -I scripts/build_schrony.py --no-shelter-pages --street-min-place 20

Place pages are written only for places with at least --min-place shelters (default 2:
the thin-content rule). Street pages need --min-street shelters (default 2) and a place
with at least --street-min-place shelters (default 2). --no-shelter-pages skips the
per-shelter HTML. Raise the thresholds to rebuild a smaller set. Python 3, stdlib only.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import html
import io
import json
import math
import os
import re
import shutil
import sys
import unicodedata
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
OUT = DOCS / "schrony"
SITE = "https://alerty.klioba.com"
CSV_URL = "https://gdziesieukryc.pl/PS_XML/punkty_schronienia.csv"
CSV_GZ = ROOT / "scripts" / "data" / "punkty_schronienia.csv.gz"
DATASET = "https://dane.gov.pl/pl/dataset/28058,punkty-schronienia-w-polsce"
DATA_DATE = "2026-12-28"  # dane.gov.pl resource data_date of the committed CSV
UA = "alerty-pl (+https://github.com/casper-assistant-ai/alerty-pl)"
MIN_SHARE = 0.7
URLS = OUT / "urls.json"
MANIFEST = OUT / "manifest.json"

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

WOJ_SLUG = {
    "dolnośląskie": "dolnoslaskie", "kujawsko-pomorskie": "kujawsko-pomorskie",
    "lubelskie": "lubelskie", "lubuskie": "lubuskie", "łódzkie": "lodzkie",
    "małopolskie": "malopolskie", "mazowieckie": "mazowieckie", "opolskie": "opolskie",
    "podkarpackie": "podkarpackie", "podlaskie": "podlaskie", "pomorskie": "pomorskie",
    "śląskie": "slaskie", "świętokrzyskie": "swietokrzyskie",
    "warmińsko-mazurskie": "warminsko-mazurskie", "wielkopolskie": "wielkopolskie",
    "zachodniopomorskie": "zachodniopomorskie",
}
WOJ_LOC = {
    "dolnośląskie": "dolnośląskim", "kujawsko-pomorskie": "kujawsko-pomorskim",
    "lubelskie": "lubelskim", "lubuskie": "lubuskim", "łódzkie": "łódzkim",
    "małopolskie": "małopolskim", "mazowieckie": "mazowieckim", "opolskie": "opolskim",
    "podkarpackie": "podkarpackim", "podlaskie": "podlaskim", "pomorskie": "pomorskim",
    "śląskie": "śląskim", "świętokrzyskie": "świętokrzyskim",
    "warmińsko-mazurskie": "warmińsko-mazurskim", "wielkopolskie": "wielkopolskim",
    "zachodniopomorskie": "zachodniopomorskim",
}
# Locative of the 66 cities with powiat rights, plus a few large towns.
CITY_LOC = {
    "Warszawa": "Warszawie", "Kraków": "Krakowie", "Łódź": "Łodzi", "Wrocław": "Wrocławiu",
    "Poznań": "Poznaniu", "Gdańsk": "Gdańsku", "Szczecin": "Szczecinie", "Bydgoszcz": "Bydgoszczy",
    "Lublin": "Lublinie", "Białystok": "Białymstoku", "Katowice": "Katowicach", "Gdynia": "Gdyni",
    "Częstochowa": "Częstochowie", "Radom": "Radomiu", "Sosnowiec": "Sosnowcu", "Toruń": "Toruniu",
    "Kielce": "Kielcach", "Rzeszów": "Rzeszowie", "Gliwice": "Gliwicach", "Zabrze": "Zabrzu",
    "Olsztyn": "Olsztynie", "Bielsko-Biała": "Bielsku-Białej", "Bytom": "Bytomiu",
    "Zielona Góra": "Zielonej Górze", "Rybnik": "Rybniku", "Ruda Śląska": "Rudzie Śląskiej",
    "Tychy": "Tychach", "Dąbrowa Górnicza": "Dąbrowie Górniczej", "Płock": "Płocku",
    "Elbląg": "Elblągu", "Opole": "Opolu", "Gorzów Wielkopolski": "Gorzowie Wielkopolskim",
    "Wałbrzych": "Wałbrzychu", "Włocławek": "Włocławku", "Tarnów": "Tarnowie",
    "Chorzów": "Chorzowie", "Koszalin": "Koszalinie", "Kalisz": "Kaliszu", "Legnica": "Legnicy",
    "Grudziądz": "Grudziądzu", "Słupsk": "Słupsku", "Jaworzno": "Jaworznie",
    "Jastrzębie-Zdrój": "Jastrzębiu-Zdroju", "Jelenia Góra": "Jeleniej Górze",
    "Nowy Sącz": "Nowym Sączu", "Konin": "Koninie", "Piotrków Trybunalski": "Piotrkowie Trybunalskim",
    "Siedlce": "Siedlcach", "Mysłowice": "Mysłowicach", "Piła": "Pile",
    "Siemianowice Śląskie": "Siemianowicach Śląskich", "Suwałki": "Suwałkach", "Chełm": "Chełmie",
    "Przemyśl": "Przemyślu", "Zamość": "Zamościu", "Leszno": "Lesznie", "Łomża": "Łomży",
    "Żory": "Żorach", "Tarnobrzeg": "Tarnobrzegu", "Biała Podlaska": "Białej Podlaskiej",
    "Krosno": "Krośnie", "Ostrołęka": "Ostrołęce", "Piekary Śląskie": "Piekarach Śląskich",
    "Skierniewice": "Skierniewicach", "Sopot": "Sopocie", "Świnoujście": "Świnoujściu",
    "Świętochłowice": "Świętochłowicach", "Stargard": "Stargardzie",
}
DISTRICT_CITIES = {"Warszawa", "Łódź", "Poznań", "Kraków"}
PREFIX = re.compile(
    r"^(ulica|ul\.|al\.|aleja|aleje|alei|pl\.|plac|placu|os\.|osiedle|osiedlu|rynek|rondo|bulwar|trakt|pasaż)\s*",
    re.I,
)
HOUSE = re.compile(
    r"^(?P<street>.*?)\s+(?P<num>\d+[A-Za-z]?(?:[/-]\d+[A-Za-z]?)?"
    r"(?:\s*,\s*\d+[A-Za-z]?(?:[/-]\d+[A-Za-z]?)?)*)$"
)
NUM_ONLY = re.compile(r"^\d+[A-Za-z]?(?:[/-]\d+[A-Za-z]?)?$")
ACCESS_PL = {
    "całodobowa": "całodobowa",
    "określone godziny": "określone godziny",
    "na żądanie": "na żądanie",
}


def fold(text: str) -> str:
    text = text.replace("ł", "l").replace("Ł", "L")
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def slugify(text: str) -> str:
    text = fold(text).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "x"


def title_case_place(name: str) -> str:
    name = " ".join(name.split())
    if name.isupper() and len(name) > 1:
        return name.title()
    return name


def locative(name: str) -> str:
    if name in CITY_LOC:
        return CITY_LOC[name]
    if name.endswith("a") and not name.endswith("ia"):
        return name[:-1] + "ie" if not name.endswith("ga") else name[:-1] + "dze"
    if name.endswith("ów"):
        return name[:-2] + "owie"
    if name.endswith("ń"):
        return name[:-1] + "niu"
    return name


def street_locative(name: str) -> str:
    low = name.lower()
    for src, dst in (("ska", "skiej"), ("cka", "ckiej"), ("dzka", "dzkiej"),
                     ("owa", "owej"), ("na", "nej")):
        if low.endswith(src) and len(name) > len(src) + 1:
            return name[: -len(src)] + dst
    return name


def fmt_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def read_csv_bytes(raw: bytes) -> str:
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8-sig")


def load_csv(src: str | None) -> tuple[str, str]:
    """Return (csv text, source label)."""
    if src:
        path = Path(src)
        return read_csv_bytes(path.read_bytes()), str(path)
    if CSV_GZ.is_file() and os.environ.get("SCHRONY_DOWNLOAD") != "1":
        # Default for local/CI builds: the committed snapshot. Pass --src or
        # SCHRONY_DOWNLOAD=1 to refresh from gdziesieukryc.pl.
        return read_csv_bytes(CSV_GZ.read_bytes()), str(CSV_GZ)
    req = urllib.request.Request(CSV_URL, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read().decode("utf-8-sig"), CSV_URL


def parse_address(addr: str) -> tuple[str, str, str, str]:
    """addr -> (locality, street_name, street_kind, house_number)."""
    addr = " ".join((addr or "").split())
    if not addr:
        return "", "", "", ""
    if "," not in addr:
        return title_case_place(addr), "", "", ""
    parts = [p.strip() for p in addr.split(",") if p.strip()]
    # Trailing numeric chunks belong to the house-number list, not the locality.
    while len(parts) >= 2 and NUM_ONLY.match(parts[-1].replace(" ", "")):
        parts[-2] = parts[-2] + ", " + parts[-1]
        parts.pop()
    locality = title_case_place(parts[-1])
    head = ", ".join(parts[:-1])
    # "24, 25" and "3,5,7" are one house-number list
    head = re.sub(r"(\d+[A-Za-z]?)\s*,\s*(?=\d)", r"\1, ", head)
    kind, street, number = split_street(head)
    return locality, street, kind, number


def split_street(head: str) -> tuple[str, str, str]:
    head = " ".join(head.split())
    if not head or head.lower() in {"brak", "-", "b.d.", "bd"}:
        return "", "", ""
    kind = "ul"
    m = PREFIX.match(head)
    rest = head
    if m:
        token = m.group(1).lower().rstrip(".")
        rest = head[m.end():].strip()
        if token in {"al", "aleja", "aleje", "alei"}:
            kind = "al"
        elif token in {"pl", "plac", "placu", "rynek"}:
            kind = "pl"
        elif token in {"os", "osiedle", "osiedlu"}:
            kind = "os"
        elif token in {"rondo", "bulwar", "trakt", "pasaż"}:
            kind = "ul"
        else:
            kind = "ul"
    if not rest:
        return kind, "", ""
    hm = HOUSE.match(rest)
    if hm:
        street, number = hm.group("street"), hm.group("num")
    else:
        street, number = rest, ""
    # "os. Osiedle Konstytucji 3 Maja 22" after prefix strip is already handled by HOUSE
    # taking the last number. Keep date-like street names intact.
    street = re.sub(r"^(osiedle|ulica)\s+", "", street, flags=re.I).strip()
    street = street.rstrip(" ,")
    if street.lower() in {"brak", "-"}:
        return "", "", number
    # a village address "53, Piotrowice Nyskie": the number is not a street name
    if NUM_ONLY.match(street.replace(" ", "")):
        return "", "", street
    if re.match(r"(?i)^(?:\d+\s*/\s*\d+|budynek\b)", street):
        return "", "", number or street
    return kind, street, number


def kind_prefix(kind: str) -> str:
    return {"al": "al", "pl": "pl", "os": "os"}.get(kind, "ul")


def kind_label(kind: str) -> str:
    return {"al": "al.", "pl": "pl.", "os": "os."}.get(kind, "ul.")


def parse_rows(text: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(text))
    need = {"Identyfikator publiczny", "Adres", "Powiat", "Wojewodztwo",
            "Szerokosc geograficzna", "Dlugosc geograficzna"}
    if not need <= set(reader.fieldnames or []):
        raise SystemExit(f"unexpected CSV columns: {reader.fieldnames}")
    rows = []
    for r in reader:
        pid = (r.get("Identyfikator publiczny") or "").strip()
        if not pid:
            continue
        try:
            lat = float((r.get("Szerokosc geograficzna") or "").replace(",", "."))
            lon = float((r.get("Dlugosc geograficzna") or "").replace(",", "."))
        except ValueError:
            continue
        addr = " ".join((r.get("Adres") or "").split())
        locality, street, kind, number = parse_address(addr)
        gmina = " ".join((r.get("Gmina") or "").split())
        powiat = " ".join((r.get("Powiat") or "").split())
        woj = " ".join((r.get("Wojewodztwo") or "").split()).lower()
        access = ACCESS_PL.get((r.get("Dostepnosc") or "").strip().lower(),
                               (r.get("Dostepnosc") or "").strip() or "na żądanie")
        rows.append({
            "id": pid, "id8": pid[-8:].lower(), "addr": addr, "locality": locality,
            "street": street, "kind": kind, "number": number, "gmina": gmina,
            "powiat": powiat, "woj": woj, "lat": lat, "lon": lon, "access": access,
        })
    return rows


def is_city_county(powiat: str) -> bool:
    return bool(powiat) and not powiat.lower().startswith("pow")


def assign_places(rows: list[dict]) -> None:
    for r in rows:
        city = r["locality"] or r["powiat"]
        district = ""
        powiat = r["powiat"]
        if is_city_county(powiat):
            prefix = powiat + "-"
            gmina = r["gmina"]
            loc = r["locality"]
            cond = (
                loc.casefold() == powiat.casefold()
                or loc.casefold().startswith(prefix.casefold())
                or gmina.casefold() in {"nieznana", powiat.casefold(), ""}
            )
            if cond:
                city = powiat
                if loc and loc.casefold() != powiat.casefold():
                    district = loc[len(prefix):] if loc.casefold().startswith(prefix.casefold()) else loc
        r["place"] = city
        r["district"] = district
        r["place_key"] = (city.casefold(), powiat.casefold(), r["woj"])


def place_slugs(places: dict) -> dict:
    by_slug: dict[str, list] = defaultdict(list)
    for key, recs in places.items():
        by_slug[slugify(recs[0]["place"])].append(key)
    out = {}
    for key, recs in places.items():
        base = slugify(recs[0]["place"])
        if len(by_slug[base]) > 1:
            powiat = recs[0]["powiat"]
            pow_slug = slugify(powiat[4:].strip() if powiat.lower().startswith("pow") else powiat)
            out[key] = f"{base}-{pow_slug}"
        else:
            out[key] = base
    # rare remaining collisions: add voivodeship
    seen: dict[str, list] = defaultdict(list)
    for key, slug in out.items():
        seen[slug].append(key)
    for slug, keys in seen.items():
        if len(keys) > 1:
            for key in keys:
                out[key] = f"{slug}-{slugify(places[key][0]['woj'])}"
    return out


def haversine_m(a: dict, b: dict) -> int:
    r = 6371000
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dp = math.radians(b["lat"] - a["lat"])
    dl = math.radians(b["lon"] - a["lon"])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return int(round(2 * r * math.asin(min(1, math.sqrt(h)))))


def nearest(target: dict, pool: list[dict], k: int, grid: dict | None = None) -> list[tuple[int, dict]]:
    cand = pool
    if grid is not None and len(pool) > 80:
        gx, gy = int(target["lat"] * 100), int(target["lon"] * 100)
        cand = []
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                cand.extend(grid.get((gx + dx, gy + dy), ()))
        if len(cand) < k + 1:
            cand = pool
    scored = []
    for p in cand:
        if p["id"] == target["id"]:
            continue
        scored.append((haversine_m(target, p), p))
    scored.sort(key=lambda x: (x[0], x[1]["id"]))
    return scored[:k]


def place_grid(pool: list[dict]) -> dict:
    grid: dict[tuple[int, int], list] = defaultdict(list)
    for p in pool:
        grid[(int(p["lat"] * 100), int(p["lon"] * 100))].append(p)
    return grid


def esc(text: str) -> str:
    return html.escape(text or "", quote=True)


def depth_root(path: str) -> str:
    parts = [p for p in path.strip("/").split("/") if p]
    return "../" * len(parts)


def page_shell(*, path: str, title: str, desc: str, canonical: str, body: str,
               jsonld: dict, robots: str = "index,follow") -> str:
    root = depth_root(path)
    ld = json.dumps(jsonld, ensure_ascii=False, separators=(",", ":"))
    robots_tag = f'<meta name="robots" content="{esc(robots)}">\n' if robots != "index,follow" else ""
    return f"""<!doctype html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
{robots_tag}<link rel="canonical" href="{esc(canonical)}">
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
    <a href="{root}analityka.html">Analityka</a>
    <a href="{root}blog/">Blog</a>
  </nav>
  <a class="src mono" href="{DATASET}">źródło: KG PSP, dane.gov.pl</a>
</header>
<main id="main" class="seo-page" tabindex="-1">
{body}
</main>
<footer>
  <div class="in">
    <p>Źródło: Komenda Główna Państwowej Straży Pożarnej, „Punkty schronienia w Polsce”
    (<a href="{DATASET}">dane.gov.pl</a>), CC BY 4.0. Stan danych: {fmt_date(DATA_DATE)}.
    Strona nieoficjalna. Mapa: <a href="{root}schrony.html">punkty schronienia</a>,
    <a href="{root}">alerty RCB</a>.</p>
  </div>
</footer>
<script src="{root}schrony-map.js" defer></script>
</body>
</html>
"""


def crumbs(items: list[tuple[str, str]]) -> str:
    bits = []
    for name, href in items:
        bits.append(f'<a href="{esc(href)}">{esc(name)}</a>' if href else esc(name))
    return '<p class="crumbs">' + " → ".join(bits) + "</p>"


def map_block(root: str, lat: float, lon: float, zoom: int, points_href: str, label: str) -> str:
    return (
        f'<div class="map-ph" id="mapa" data-root="{esc(root)}" data-lat="{lat:.5f}" '
        f'data-lon="{lon:.5f}" data-zoom="{zoom}" data-points="{esc(points_href)}" '
        f'data-label="{esc(label)}">'
        f'<button type="button" class="btn" id="show-map">Pokaż mapę</button></div>'
    )


def breadcrumb_ld(items: list[tuple[str, str]]) -> dict:
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": url}
            for i, (name, url) in enumerate(items)
        ],
    }


class Builder:
    def __init__(self, rows: list[dict], min_place: int, min_street: int,
                 street_min_place: int = 2, shelter_pages: bool = True):
        self.rows = rows
        self.min_place = min_place
        self.min_street = min_street
        self.street_min_place = street_min_place
        self.shelter_pages = shelter_pages
        self.files: dict[str, str | bytes] = {}
        self.urls: dict[str, str] = {}
        self.counts: dict[str, int] = defaultdict(int)
        assign_places(rows)
        self.places: dict[tuple, list] = defaultdict(list)
        for r in rows:
            self.places[r["place_key"]].append(r)
        self.slugs = place_slugs(self.places)
        self.woj_places: dict[str, list] = defaultdict(list)
        for key, recs in self.places.items():
            self.woj_places[recs[0]["woj"]].append(key)

    def add(self, rel: str, text: str) -> None:
        self.files[rel] = text

    def shelter_url(self, r: dict) -> str:
        return self.urls[r["id"]]

    def point_href(self, r: dict, street_pages: dict | None = None) -> str:
        """Shelter page when those pages are built; otherwise the street page, or empty."""
        if self.shelter_pages:
            return r["url"]
        if street_pages and r["street"]:
            key = (r["kind"], r["street"].casefold())
            if key in street_pages:
                pslug = self.slugs[r["place_key"]]
                return f"/schrony/{pslug}/{kind_prefix(r['kind'])}-{slugify(r['street'])}/"
        return ""

    def point_link(self, r: dict, street_pages: dict | None = None) -> str:
        href = self.point_href(r, street_pages)
        label = esc(r["addr"])
        return f'<a href="{esc(href)}">{label}</a>' if href else label

    def build_urls(self) -> None:
        old = {}
        if URLS.is_file():
            old = json.loads(URLS.read_text(encoding="utf-8"))
        for key, recs in self.places.items():
            pslug = self.slugs[key]
            for r in recs:
                street_bit = slugify(r["street"]) if r["street"] else slugify(r["locality"] or "punkt")
                num_bit = slugify(r["number"]) if r["number"] else ""
                mid = "-".join(x for x in (street_bit, num_bit, r["id8"]) if x)
                url = f"/schrony/{pslug}/{mid}/"
                prev = old.get(r["id"])
                r["url"] = url
                r["prev_url"] = prev if prev and prev != url else ""
                self.urls[r["id"]] = url

    def canon_groups(self) -> dict[str, str]:
        """Duplicate address+coords+access -> canonical URL of the first ID."""
        groups: dict[tuple, list] = defaultdict(list)
        for r in self.rows:
            key = (r["addr"].casefold(), round(r["lat"], 5), round(r["lon"], 5), r["access"], r["powiat"])
            groups[key].append(r)
        canon = {}
        for recs in groups.values():
            recs.sort(key=lambda x: x["id"])
            primary = recs[0]["url"]
            for r in recs:
                canon[r["id"]] = primary
                r["canonical"] = primary
                r["indexed"] = r["url"] == primary
        return canon

    def street_groups(self, recs: list[dict]) -> dict[tuple, list]:
        streets: dict[tuple, list] = defaultdict(list)
        for r in recs:
            if r["street"]:
                streets[(r["kind"], r["street"].casefold())].append(r)
        return streets

    def write_points(self, rel: str, recs: list[dict], main_id: str | None = None) -> None:
        pts = []
        for r in recs:
            pts.append({
                "lat": round(r["lat"], 5), "lon": round(r["lon"], 5),
                "href": self.point_href(r), "label": r["addr"], "main": r["id"] == main_id,
            })
        self.files[rel] = json.dumps(pts, ensure_ascii=False, separators=(",", ":"))

    def access_counts(self, recs: list[dict]) -> tuple[int, int, int]:
        c = d = n = 0
        for r in recs:
            if r["access"] == "całodobowa":
                c += 1
            elif r["access"] == "określone godziny":
                d += 1
            else:
                n += 1
        return c, d, n

    def build(self) -> None:
        self.build_urls()
        self.canon_groups()
        self.page_hub()
        for woj in sorted(self.woj_places):
            self.page_woj(woj)
        for key, recs in self.places.items():
            recs.sort(key=lambda r: (r["street"].casefold(), r["number"], r["id"]))
            streets = self.street_groups(recs)
            street_pages = {
                sk: group for sk, group in streets.items() if len(group) >= self.min_street
            }
            districts: dict[str, list] = defaultdict(list)
            for r in recs:
                if r["district"]:
                    districts[r["district"]].append(r)
            place_ok = len(recs) >= self.min_place
            streets_ok = place_ok and len(recs) >= self.street_min_place
            if not streets_ok:
                street_pages = {}
            if place_ok:
                self.page_place(key, recs, street_pages, districts)
                self.counts["place"] += 1
                if recs[0]["place"] in DISTRICT_CITIES:
                    for dname, drecs in districts.items():
                        if len(drecs) >= 2:
                            self.page_district(key, dname, drecs, street_pages)
                            self.counts["district"] += 1
                for group in street_pages.values():
                    self.page_street(key, group)
                    self.counts["street"] += 1
            if self.shelter_pages:
                grid = place_grid(recs)
                for r in recs:
                    self.page_shelter(r, place_ok, street_pages, grid)
                    self.counts["shelter"] += 1
                    if r.get("prev_url"):
                        self.page_redirect(r["prev_url"], r["url"])
                        self.counts["redirect"] += 1
        self.files["schrony/urls.json"] = json.dumps(self.urls, ensure_ascii=False, indent=0, sort_keys=True) + "\n"
        self.write_sitemaps()
        self.files["schrony/manifest.json"] = json.dumps({
            "data_date": DATA_DATE, "points": len(self.rows),
            "min_place": self.min_place, "min_street": self.min_street,
            "street_min_place": self.street_min_place, "shelter_pages": self.shelter_pages,
            "counts": dict(self.counts),
        }, ensure_ascii=False, indent=2) + "\n"

    def page_hub(self) -> None:
        self.counts["hub"] += 1
        items = []
        for woj in sorted(self.woj_places):
            slug = WOJ_SLUG[woj]
            n = sum(len(self.places[k]) for k in self.woj_places[woj])
            items.append(f'<li><a href="/schrony/{slug}/">{esc(woj)}</a> — {fmt_int(n)}</li>')
        top = sorted(self.places.items(), key=lambda kv: -len(kv[1]))[:20]
        cities = []
        for key, recs in top:
            if len(recs) < self.min_place:
                continue
            cities.append(
                f'<li><a href="/schrony/{self.slugs[key]}/">{esc(recs[0]["place"])}</a>'
                f" — {fmt_int(len(recs))}</li>"
            )
        body = (
            crumbs([("Alerty RCB", "/"), ("Schrony", "")])
            + "<h1>Punkty schronienia w Polsce</h1>"
            + f'<p class="lead">Rejestr Państwowej Straży Pożarnej obejmuje {fmt_int(len(self.rows))} '
            "punktów schronienia. Poniżej województwa i największe miejscowości. "
            'Interaktywna mapa całego kraju: <a href="/schrony.html">schrony na mapie</a>.</p>'
            + f'<p class="meta-line">Stan danych: {fmt_date(DATA_DATE)}.</p>'
            + "<h2>Województwa</h2><ul>" + "".join(items) + "</ul>"
            + "<h2>Największe miejscowości</h2><ul>" + "".join(cities) + "</ul>"
            + '<p class="note">Rejestr PSP nie podaje rodzaju obiektu ani nie potwierdza, '
            "że wejście jest otwarte. To punkty schronienia / miejsca ochronne, niekoniecznie schrony.</p>"
        )
        ld = {"@context": "https://schema.org", "@graph": [
            breadcrumb_ld([("Alerty RCB", SITE + "/"), ("Schrony", SITE + "/schrony/")]),
            {"@type": "CollectionPage", "name": "Punkty schronienia w Polsce",
             "url": SITE + "/schrony/", "inLanguage": "pl"},
        ]}
        html_page = page_shell(
            path="/schrony/", title="Punkty schronienia w Polsce — miasta i adresy | Alerty RCB",
            desc=f"Punkty schronienia w Polsce według rejestru PSP: {fmt_int(len(self.rows))} miejsc. "
                 f"Województwa, miasta i adresy. Stan na {fmt_date(DATA_DATE)}.",
            canonical=SITE + "/schrony/", body=body, jsonld=ld,
        )
        self.add("schrony/index.html", html_page)

    def page_woj(self, woj: str) -> None:
        self.counts["woj"] += 1
        slug = WOJ_SLUG[woj]
        keys = sorted(self.woj_places[woj], key=lambda k: (-len(self.places[k]), self.places[k][0]["place"]))
        n = sum(len(self.places[k]) for k in keys)
        lis = []
        singles = []
        for key in keys:
            recs = self.places[key]
            name = recs[0]["place"]
            if len(recs) >= self.min_place:
                lis.append(
                    f'<li><a href="/schrony/{self.slugs[key]}/">{esc(name)}</a>'
                    f" — {fmt_int(len(recs))}</li>"
                )
            else:
                r = recs[0]
                singles.append(
                    f'<li>{self.point_link(r)}'
                    f" — {esc(name)}</li>"
                )
        body = (
            crumbs([("Alerty RCB", "/"), ("Schrony", "/schrony/"), (woj, "")])
            + f"<h1>Punkty schronienia w województwie {esc(WOJ_LOC.get(woj, woj))}</h1>"
            + f'<p class="lead">W województwie {esc(WOJ_LOC.get(woj, woj))} rejestr PSP podaje '
            f"{fmt_int(n)} punktów schronienia w {fmt_int(len(keys))} miejscowościach.</p>"
            + f'<p class="meta-line">Stan danych: {fmt_date(DATA_DATE)}.</p>'
            + "<h2>Miejscowości</h2><ul class=\"cols\">" + "".join(lis) + "</ul>"
        )
        if singles:
            body += "<h2>Miejscowości z jednym punktem</h2><ul>" + "".join(singles) + "</ul>"
        ld = {"@context": "https://schema.org", "@graph": [
            breadcrumb_ld([
                ("Alerty RCB", SITE + "/"), ("Schrony", SITE + "/schrony/"),
                (woj, f"{SITE}/schrony/{slug}/"),
            ]),
            {"@type": "CollectionPage", "name": f"Punkty schronienia — {woj}",
             "url": f"{SITE}/schrony/{slug}/", "inLanguage": "pl"},
        ]}
        self.add(f"schrony/{slug}/index.html", page_shell(
            path=f"/schrony/{slug}/",
            title=f"Punkty schronienia: {woj} | Alerty RCB",
            desc=f"Punkty schronienia w województwie {WOJ_LOC.get(woj, woj)}: {fmt_int(n)} miejsc. "
                 f"Stan na {fmt_date(DATA_DATE)}.",
            canonical=f"{SITE}/schrony/{slug}/", body=body, jsonld=ld,
        ))

    def page_place(self, key, recs, street_pages, districts) -> None:
        place = recs[0]["place"]
        pslug = self.slugs[key]
        woj = recs[0]["woj"]
        powiat = recs[0]["powiat"]
        n = len(recs)
        c, d, req = self.access_counts(recs)
        woj_n = sum(len(self.places[k]) for k in self.woj_places[woj])
        share = (100 * n / woj_n) if woj_n else 0
        lat = sum(r["lat"] for r in recs) / n
        lon = sum(r["lon"] for r in recs) / n
        loc = locative(place)
        intro = (
            f"W {loc} rejestr PSP podaje {fmt_int(n)} punktów schronienia: "
            f"{fmt_int(c)} całodobowych, {fmt_int(d)} w określonych godzinach i "
            f"{fmt_int(req)} na żądanie. Na stronach ulic jest {fmt_int(len(street_pages))} "
            f"ulic z co najmniej dwoma punktami. To {share:.1f}% punktów województwa "
            f"{WOJ_LOC.get(woj, woj)}."
        )
        if districts:
            intro += " Punkty są też pogrupowane według dzielnic."
        dist_html = ""
        if place in DISTRICT_CITIES and districts:
            bits = []
            for name, drecs in sorted(districts.items(), key=lambda kv: -len(kv[1])):
                if len(drecs) < 2:
                    continue
                bits.append(
                    f'<li><a href="/schrony/{pslug}/dzielnica-{slugify(name)}/">{esc(name)}</a>'
                    f" — {fmt_int(len(drecs))}</li>"
                )
            if bits:
                dist_html = "<h2>Dzielnice</h2><ul>" + "".join(bits) + "</ul>"
        street_html = []
        for (kind, _), group in sorted(street_pages.items(), key=lambda kv: kv[1][0]["street"].casefold()):
            st = group[0]["street"]
            street_html.append(
                f'<li><a href="/schrony/{pslug}/{kind_prefix(kind)}-{slugify(st)}/">'
                f"{esc(kind_label(kind))} {esc(st)}</a> — {fmt_int(len(group))}</li>"
            )
        singles = []
        paged_ids = {r["id"] for g in street_pages.values() for r in g}
        by_letter: dict[str, list] = defaultdict(list)
        for r in recs:
            if r["id"] in paged_ids:
                continue
            letter = (r["street"] or r["addr"] or "?")[0].upper()
            by_letter[letter].append(r)
        for letter in sorted(by_letter):
            links = ", ".join(
                self.point_link(r, street_pages) for r in by_letter[letter]
            )
            singles.append(f"<p><strong>{esc(letter)}</strong> {links}</p>")
        rows_html = []
        for r in recs:
            rows_html.append(
                "<tr>"
                f'<td>{self.point_link(r, street_pages)}</td>'
                f'<td>{esc(r["access"])}</td>'
                f'<td>{esc(r["district"])}</td>'
                "</tr>"
            )
        neighbors = []
        for okey, orecs in self.places.items():
            if okey == key or orecs[0]["powiat"] != powiat:
                continue
            if len(orecs) >= self.min_place:
                neighbors.append(
                    f'<li><a href="/schrony/{self.slugs[okey]}/">{esc(orecs[0]["place"])}</a></li>'
                )
            else:
                href = self.point_href(orecs[0])
                label = esc(orecs[0]["place"])
                neighbors.append(f'<li><a href="{esc(href)}">{label}</a></li>' if href else f"<li>{label}</li>")
        self.write_points(f"schrony/{pslug}/points.json", recs)
        root = depth_root(f"/schrony/{pslug}/")
        body = (
            crumbs([
                ("Alerty RCB", "/"), ("Schrony", "/schrony/"),
                (woj, f"/schrony/{WOJ_SLUG[woj]}/"), (place, ""),
            ])
            + f"<h1>Schrony i punkty schronienia w {esc(loc)}</h1>"
            + f'<p class="lead">{esc(intro)}</p>'
            + f'<p class="meta-line">Stan danych: {fmt_date(DATA_DATE)}. '
            f'<a href="/schrony.html?lat={lat:.5f}&lon={lon:.5f}">Mapa schronów</a> · '
            f'<a href="/">mapa alertów</a></p>'
            + map_block(root, lat, lon, 12, "points.json", place)
            + dist_html
            + "<h2>Ulice</h2><ul class=\"cols\">" + "".join(street_html) + "</ul>"
            + ("<h2>Pozostałe adresy</h2>" + "".join(singles) if singles else "")
            + "<h2>Lista punktów</h2><table><thead><tr><th>Adres</th><th>Dostępność</th>"
            "<th>Dzielnica</th></tr></thead><tbody>" + "".join(rows_html) + "</tbody></table>"
            + "<h2>Jak korzystać</h2><p>Punkt schronienia to miejsce ochronne z rejestru PSP. "
            'Oficjalna mapa: <a href="https://gdziesieukryc.pl">gdziesieukryc.pl</a>. '
            "Rejestr nie podaje rodzaju obiektu ani nie potwierdza, że wejście jest otwarte.</p>"
            + (("<h2>Sąsiednie miejscowości</h2><ul>" + "".join(neighbors[:20]) + "</ul>") if neighbors else "")
        )
        item_list = [
            {"@type": "ListItem", "position": i + 1,
             "url": SITE + f"/schrony/{pslug}/{kind_prefix(g[0]['kind'])}-{slugify(g[0]['street'])}/",
             "name": g[0]["street"]}
            for i, g in enumerate(street_pages.values())
        ]
        ld = {"@context": "https://schema.org", "@graph": [
            breadcrumb_ld([
                ("Alerty RCB", SITE + "/"), ("Schrony", SITE + "/schrony/"),
                (woj, f"{SITE}/schrony/{WOJ_SLUG[woj]}/"),
                (place, f"{SITE}/schrony/{pslug}/"),
            ]),
            {"@type": "CollectionPage", "name": f"Punkty schronienia w {loc}",
             "url": f"{SITE}/schrony/{pslug}/", "inLanguage": "pl"},
            {"@type": "ItemList", "itemListElement": item_list[:100]},
        ]}
        title = f"Schrony w {loc}: {fmt_int(n)} punktów schronienia, adresy i mapa | Alerty RCB"
        desc = (
            f"Punkty schronienia w {loc} według rejestru PSP: {fmt_int(n)} miejsc, w tym "
            f"{fmt_int(c)} całodobowych. Lista ulic z adresami, mapa i najbliższe punkty. "
            f"Stan na {fmt_date(DATA_DATE)}."
        )
        self.add(f"schrony/{pslug}/index.html", page_shell(
            path=f"/schrony/{pslug}/", title=title, desc=desc,
            canonical=f"{SITE}/schrony/{pslug}/", body=body, jsonld=ld,
        ))

    def page_district(self, key, dname, drecs, street_pages) -> None:
        place = drecs[0]["place"]
        pslug = self.slugs[key]
        dslug = slugify(dname)
        woj = drecs[0]["woj"]
        n = len(drecs)
        c, d, req = self.access_counts(drecs)
        lat = sum(r["lat"] for r in drecs) / n
        lon = sum(r["lon"] for r in drecs) / n
        d_streets = {
            sk: [r for r in group if r["district"] == dname]
            for sk, group in street_pages.items()
        }
        d_streets = {k: v for k, v in d_streets.items() if len(v) >= self.min_street}
        street_html = []
        for (kind, _), group in sorted(d_streets.items(), key=lambda kv: kv[1][0]["street"].casefold()):
            st = group[0]["street"]
            street_html.append(
                f'<li><a href="/schrony/{pslug}/{kind_prefix(kind)}-{slugify(st)}/">'
                f"{esc(kind_label(kind))} {esc(st)}</a> — {fmt_int(len(group))}</li>"
            )
        others = []
        for r in drecs:
            if r["street"] and any(r in g for g in d_streets.values()):
                continue
            others.append(f'<li>{self.point_link(r, street_pages)} — {esc(r["access"])}</li>')
        neigh = []
        districts = sorted({r["district"] for r in self.places[key] if r["district"] and r["district"] != dname})
        for name in districts:
            neigh.append(f'<li><a href="/schrony/{pslug}/dzielnica-{slugify(name)}/">{esc(name)}</a></li>')
        self.write_points(f"schrony/{pslug}/dzielnica-{dslug}/points.json", drecs)
        root = depth_root(f"/schrony/{pslug}/dzielnica-{dslug}/")
        intro = (
            f"W dzielnicy {dname} w {locative(place)} rejestr PSP podaje {fmt_int(n)} punktów "
            f"schronienia: {fmt_int(c)} całodobowych, {fmt_int(d)} w określonych godzinach i "
            f"{fmt_int(req)} na żądanie."
        )
        body = (
            crumbs([
                ("Alerty RCB", "/"), ("Schrony", "/schrony/"),
                (woj, f"/schrony/{WOJ_SLUG[woj]}/"),
                (place, f"/schrony/{pslug}/"), (dname, ""),
            ])
            + f"<h1>Punkty schronienia: {esc(dname)}, {esc(place)}</h1>"
            + f'<p class="lead">{esc(intro)}</p>'
            + f'<p class="meta-line">Stan danych: {fmt_date(DATA_DATE)}.</p>'
            + map_block(root, lat, lon, 13, "points.json", dname)
            + "<h2>Ulice</h2><ul>" + "".join(street_html) + "</ul>"
            + (("<h2>Pozostałe adresy</h2><ul>" + "".join(others) + "</ul>") if others else "")
            + (("<h2>Sąsiednie dzielnice</h2><ul>" + "".join(neigh) + "</ul>") if neigh else "")
        )
        path = f"/schrony/{pslug}/dzielnica-{dslug}/"
        ld = {"@context": "https://schema.org", "@graph": [
            breadcrumb_ld([
                ("Alerty RCB", SITE + "/"), ("Schrony", SITE + "/schrony/"),
                (place, f"{SITE}/schrony/{pslug}/"),
                (dname, SITE + path),
            ]),
            {"@type": "CollectionPage", "name": f"{dname}, {place}", "url": SITE + path, "inLanguage": "pl"},
        ]}
        self.add(f"schrony/{pslug}/dzielnica-{dslug}/index.html", page_shell(
            path=path,
            title=f"Schrony {place} {dname}: {fmt_int(n)} punktów schronienia | Alerty RCB",
            desc=f"Punkty schronienia w dzielnicy {dname}, {place}: {fmt_int(n)} miejsc. Stan na {fmt_date(DATA_DATE)}.",
            canonical=SITE + path, body=body, jsonld=ld,
        ))

    def page_street(self, key, group) -> None:
        group = sorted(group, key=lambda r: (r["number"], r["id"]))
        r0 = group[0]
        street_pages = {(r0["kind"], r0["street"].casefold()): group}
        place = r0["place"]
        pslug = self.slugs[key]
        kind, street = r0["kind"], r0["street"]
        sslug = f"{kind_prefix(kind)}-{slugify(street)}"
        n = len(group)
        c, d, req = self.access_counts(group)
        numbers = ", ".join(r["number"] for r in group if r["number"]) or "bez numerów"
        lat = sum(r["lat"] for r in group) / n
        lon = sum(r["lon"] for r in group) / n
        items = "".join(
            f'<li>{self.point_link(r, street_pages)} — {esc(r["access"])}</li>'
            for r in group
        )
        # neighbouring streets in the same place
        streets = self.street_groups(self.places[key])
        cents = []
        for sk, grecs in streets.items():
            if len(grecs) < self.min_street or sk == (kind, street.casefold()):
                continue
            clat = sum(x["lat"] for x in grecs) / len(grecs)
            clon = sum(x["lon"] for x in grecs) / len(grecs)
            dist = haversine_m({"lat": lat, "lon": lon}, {"lat": clat, "lon": clon})
            cents.append((dist, grecs[0]))
        cents.sort(key=lambda x: x[0])
        neigh = []
        for _, o in cents[:8]:
            neigh.append(
                f'<li><a href="/schrony/{pslug}/{kind_prefix(o["kind"])}-{slugify(o["street"])}/">'
                f"{esc(kind_label(o['kind']))} {esc(o['street'])}</a></li>"
            )
        self.write_points(f"schrony/{pslug}/{sslug}/points.json", group)
        path = f"/schrony/{pslug}/{sslug}/"
        root = depth_root(path)
        loc_street = street_locative(street)
        intro = (
            f"Przy {kind_label(kind)} {street} w {locative(place)} rejestr PSP podaje {fmt_int(n)} "
            f"punktów schronienia (numery: {numbers}). Całodobowych: {fmt_int(c)}, "
            f"w określonych godzinach: {fmt_int(d)}, na żądanie: {fmt_int(req)}."
        )
        body = (
            crumbs([
                ("Alerty RCB", "/"), ("Schrony", "/schrony/"),
                (r0["woj"], f"/schrony/{WOJ_SLUG[r0['woj']]}/"),
                (place, f"/schrony/{pslug}/"), (f"{kind_label(kind)} {street}", ""),
            ])
            + f"<h1>Punkty schronienia: {esc(kind_label(kind))} {esc(street)}, {esc(place)}</h1>"
            + f'<p class="lead">{esc(intro)}</p>'
            + f'<p class="meta-line">Stan danych: {fmt_date(DATA_DATE)}.</p>'
            + map_block(root, lat, lon, 15, "points.json", street)
            + "<h2>Punkty na ulicy</h2><ul>" + items + "</ul>"
            + (("<h2>Sąsiednie ulice</h2><ul>" + "".join(neigh) + "</ul>") if neigh else "")
        )
        ld = {"@context": "https://schema.org", "@graph": [
            breadcrumb_ld([
                ("Alerty RCB", SITE + "/"), ("Schrony", SITE + "/schrony/"),
                (place, f"{SITE}/schrony/{pslug}/"),
                (street, SITE + path),
            ]),
            {"@type": "ItemList", "itemListElement": [
                {"@type": "ListItem", "position": i + 1,
                 "url": SITE + (self.point_href(r, street_pages) or r["url"]), "name": r["addr"]}
                for i, r in enumerate(group)
            ]},
        ]}
        self.add(f"schrony/{pslug}/{sslug}/index.html", page_shell(
            path=path,
            title=f"Schrony przy {kind_label(kind)} {loc_street}, {place}: {fmt_int(n)} punktów schronienia",
            desc=f"Punkty schronienia przy {kind_label(kind)} {street}, {place}: {fmt_int(n)} miejsc. "
                 f"Stan na {fmt_date(DATA_DATE)}.",
            canonical=SITE + path, body=body, jsonld=ld,
        ))

    def page_shelter(self, r: dict, place_ok: bool, street_pages: dict, grid: dict) -> None:
        pslug = self.slugs[r["place_key"]]
        path = r["url"]
        root = depth_root(path)
        pool = self.places[r["place_key"]]
        near = nearest(r, pool, 8, grid)
        near_html = "".join(
            f'<li><a href="{esc(p["url"])}">{esc(p["addr"])}</a> — {dist} m</li>'
            for dist, p in near
        )
        street_link = ""
        sk = (r["kind"], r["street"].casefold()) if r["street"] else None
        if sk and sk in street_pages:
            street_link = (
                f'<a href="/schrony/{pslug}/{kind_prefix(r["kind"])}-{slugify(r["street"])}/">'
                f"{esc(kind_label(r['kind']))} {esc(r['street'])}</a>"
            )
        dist_link = ""
        if r["district"] and r["place"] in DISTRICT_CITIES:
            dist_link = (
                f'<a href="/schrony/{pslug}/dzielnica-{slugify(r["district"])}/">{esc(r["district"])}</a>'
            )
        up = []
        if street_link:
            up.append(street_link)
        if dist_link:
            up.append(dist_link)
        if place_ok:
            up.append(f'<a href="/schrony/{pslug}/">{esc(r["place"])}</a>')
        up.append(f'<a href="/schrony/{WOJ_SLUG[r["woj"]]}/">{esc(r["woj"])}</a>')
        dup = ""
        title_extra = ""
        if not r["indexed"]:
            dup = f'<p class="note">Ten sam adres ma kilka wpisów w rejestrze. Strona kanoniczna: <a href="{esc(r["canonical"])}">{esc(r["canonical"])}</a>.</p>'
        elif sum(1 for x in pool if x["addr"].casefold() == r["addr"].casefold()) > 1:
            title_extra = f" (nr ID {r['id8']})"
        crumb_items = [("Alerty RCB", "/"), ("Schrony", "/schrony/"),
                       (r["woj"], f"/schrony/{WOJ_SLUG[r['woj']]}/")]
        if place_ok:
            crumb_items.append((r["place"], f"/schrony/{pslug}/"))
        else:
            crumb_items.append((r["place"], ""))
        if place_ok:
            crumb_items.append((r["addr"], ""))
        h1_place = r["place"]
        body = (
            crumbs(crumb_items)
            + f"<h1>Punkt schronienia: {esc(r['addr'])}</h1>"
            + f'<p class="lead">Miejsce ochronne w {esc(locative(h1_place))}, {esc(r["woj"])}. '
            f"Dostępność według rejestru: {esc(r['access'])}.</p>"
            + dup
            + "<table><tbody>"
            + f"<tr><th>Adres</th><td>{esc(r['addr'])}</td></tr>"
            + f"<tr><th>Miejscowość</th><td>{esc(r['place'])}</td></tr>"
            + (f"<tr><th>Dzielnica</th><td>{esc(r['district'])}</td></tr>" if r["district"] else "")
            + f"<tr><th>Gmina</th><td>{esc(r['gmina'] or '—')}</td></tr>"
            + f"<tr><th>Powiat</th><td>{esc(r['powiat'])}</td></tr>"
            + f"<tr><th>Województwo</th><td>{esc(r['woj'])}</td></tr>"
            + f"<tr><th>Dostępność</th><td>{esc(r['access'])}</td></tr>"
            + f"<tr><th>Współrzędne</th><td>{r['lat']:.5f}, {r['lon']:.5f}</td></tr>"
            + f"<tr><th>ID punktu</th><td>{esc(r['id'])}</td></tr>"
            + f"<tr><th>Stan danych</th><td>{fmt_date(DATA_DATE)}</td></tr>"
            + "</tbody></table>"
            + map_block(root, r["lat"], r["lon"], 16, "", r["addr"])
            + (("<h2>Najbliższe punkty schronienia</h2><ul>" + near_html + "</ul>") if near_html else "")
            + "<p>W górę: " + " · ".join(up) + "</p>"
            + f'<p><a href="/schrony.html?lat={r["lat"]:.5f}&lon={r["lon"]:.5f}">Mapa schronów w tej okolicy</a>'
            + ' · <a href="/">mapa alertów RCB</a></p>'
            + '<p class="note">Rejestr PSP nie podaje rodzaju obiektu ani nie potwierdza, że wejście jest otwarte.</p>'
        )
        # nearby markers: this point + neighbours
        pts = [{"lat": round(r["lat"], 5), "lon": round(r["lon"], 5), "href": r["url"],
                "label": r["addr"], "main": True}]
        for _, p in near:
            pts.append({"lat": round(p["lat"], 5), "lon": round(p["lon"], 5),
                        "href": p["url"], "label": p["addr"], "main": False})
        # embed via a tiny json next to the page would multiply files; keep inline fetch skipped
        # and pass no data-points so the map shows the single marker. Neighbours stay in the list.
        canon = SITE + r["canonical"]
        robots = "index,follow" if r["indexed"] else "noindex,follow"
        ld = {"@context": "https://schema.org", "@graph": [
            breadcrumb_ld([
                ("Alerty RCB", SITE + "/"), ("Schrony", SITE + "/schrony/"),
                (r["place"], f"{SITE}/schrony/{pslug}/" if place_ok else SITE + r["url"]),
                (r["addr"], SITE + r["url"]),
            ]),
            {"@type": "CivicStructure", "name": f"Punkt schronienia: {r['addr']}",
             "identifier": r["id"],
             "address": {"@type": "PostalAddress", "streetAddress": r["addr"],
                         "addressLocality": r["place"], "addressRegion": r["woj"],
                         "addressCountry": "PL"},
             "geo": {"@type": "GeoCoordinates", "latitude": r["lat"], "longitude": r["lon"]}},
        ]}
        title = f"Punkt schronienia: {r['addr']}{title_extra} | Alerty RCB"
        desc = (
            f"Punkt schronienia {r['addr']}, {r['place']}. Dostępność: {r['access']}. "
            f"ID {r['id']}. Stan na {fmt_date(DATA_DATE)}."
        )
        rel = path.strip("/") + "/index.html"
        self.add(rel, page_shell(
            path=path, title=title, desc=desc, canonical=canon, body=body, jsonld=ld, robots=robots,
        ))

    def page_redirect(self, old: str, new: str) -> None:
        path = old if old.endswith("/") else old + "/"
        html_page = page_shell(
            path=path, title="Przekierowanie punktu schronienia | Alerty RCB",
            desc="Adres strony punktu schronienia został zaktualizowany.",
            canonical=SITE + new, body=f'<p>Adres punktu schronienia zmienił się. Nowa strona: <a href="{esc(new)}">{esc(new)}</a>.</p>',
            jsonld={"@context": "https://schema.org", "@type": "WebPage", "url": SITE + new},
            robots="noindex,follow",
        ).replace("</head>", f'<meta http-equiv="refresh" content="0; url={esc(new)}">\n</head>')
        self.add(path.strip("/") + "/index.html", html_page)

    def write_sitemaps(self) -> None:
        hubs, streets, points = [], [], []
        for rel, text in self.files.items():
            if not rel.endswith("index.html") or not isinstance(text, str):
                continue
            if 'content="noindex' in text:
                continue
            url = "/" + rel[: -len("index.html")]
            parts = [p for p in url.strip("/").split("/") if p]
            # /schrony/  /schrony/<hub>/  /schrony/<city>/dzielnica-x/
            if len(parts) <= 2 or (len(parts) == 3 and parts[2].startswith("dzielnica-")):
                hubs.append(url)
            elif len(parts) == 3 and re.search(r"-[0-9a-f]{8}$", parts[2]):
                # shelter pages keep the 8-char id suffix; street names can start with os-
                points.append(url)
            elif len(parts) == 3 and parts[2].startswith(("ul-", "al-", "pl-", "os-")):
                streets.append(url)
            else:
                hubs.append(url)
        def urlset(urls: list[str]) -> str:
            lines = ['<?xml version="1.0" encoding="UTF-8"?>',
                     '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
            for u in sorted(set(urls)):
                lines.append("  <url>")
                lines.append(f"    <loc>{SITE}{u}</loc>")
                lines.append(f"    <lastmod>{DATA_DATE}</lastmod>")
                lines.append("  </url>")
            lines.append("</urlset>")
            return "\n".join(lines) + "\n"
        self.files["sitemap-schrony-hubs.xml"] = urlset(hubs)
        def split_write(prefix: str, urls: list[str]) -> None:
            urls = sorted(set(urls))
            if len(urls) <= 45000:
                self.files[f"{prefix}.xml"] = urlset(urls)
                return
            for i in range(0, len(urls), 45000):
                self.files[f"{prefix}-{i // 45000 + 1}.xml"] = urlset(urls[i:i + 45000])
        split_write("sitemap-schrony-streets", streets)
        split_write("sitemap-schrony-points", points)
        self.counts["sitemap_hubs"] = len(set(hubs))
        self.counts["sitemap_streets"] = len(set(streets))
        self.counts["sitemap_points"] = len(set(points))


def write_tree(files: dict[str, str | bytes], dest_docs: Path) -> None:
    sch = dest_docs / "schrony"
    if sch.exists():
        shutil.rmtree(sch)
    for rel, text in files.items():
        path = dest_docs / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            path.write_bytes(text)
        else:
            path.write_text(text, encoding="utf-8")


def planned(src: str | None, min_place: int, min_street: int,
            street_min_place: int = 2, shelter_pages: bool = True) -> tuple[dict, dict]:
    text, _ = load_csv(src)
    rows = parse_rows(text)
    if URLS.is_file():
        prev_n = len(json.loads(URLS.read_text(encoding="utf-8")))
        if prev_n and len(rows) < MIN_SHARE * prev_n:
            raise SystemExit(f"only {len(rows)} points, last map had {prev_n}: not written")
    b = Builder(rows, min_place, min_street, street_min_place, shelter_pages)
    b.build()
    return b.files, dict(b.counts)


def check(src: str | None, min_place: int, min_street: int,
          street_min_place: int = 2, shelter_pages: bool = True) -> list[str]:
    files, _ = planned(src, min_place, min_street, street_min_place, shelter_pages)
    problems = []
    for rel, text in files.items():
        path = DOCS / rel
        if not path.is_file():
            problems.append(f"missing docs/{rel}")
            continue
        got = path.read_text(encoding="utf-8")
        if got != text:
            problems.append(f"stale docs/{rel}")
            if len(problems) > 20:
                problems.append("…")
                break
    if OUT.is_dir():
        expected = {rel[len("schrony/"):] for rel in files if rel.startswith("schrony/")}
        for p in OUT.rglob("*"):
            if p.is_file():
                rel = str(p.relative_to(OUT))
                if rel not in expected:
                    problems.append(f"extra docs/schrony/{rel}")
                    if len(problems) > 30:
                        break
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--src", help="local CSV or csv.gz; default is the committed snapshot")
    ap.add_argument("--min-place", type=int, default=2)
    ap.add_argument("--min-street", type=int, default=2)
    ap.add_argument("--street-min-place", type=int, default=2,
                    help="write street pages only for places with at least this many shelters")
    ap.add_argument("--shelter-pages", action=argparse.BooleanOptionalAction, default=True,
                    help="write one page per shelter (default); --no-shelter-pages skips them")
    ap.add_argument("--download", action="store_true", help="refresh the CSV from gdziesieukryc.pl")
    a = ap.parse_args(argv)
    if a.download:
        os.environ["SCHRONY_DOWNLOAD"] = "1"
    try:
        if a.check:
            problems = check(a.src, a.min_place, a.min_street, a.street_min_place, a.shelter_pages)
            for line in problems:
                print(line)
            if problems:
                return 1
            print("schrony pages are current")
            return 0
        files, counts = planned(a.src, a.min_place, a.min_street, a.street_min_place, a.shelter_pages)
        write_tree(files, DOCS)
        sys.path.insert(0, str(ROOT / "scripts"))
        import build_sitemap
        build_sitemap.write()
        print("wrote schrony pages:", json.dumps(counts, ensure_ascii=False))
        return 0
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
