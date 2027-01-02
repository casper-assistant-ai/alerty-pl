#!/usr/bin/env python3
"""Write the small shelter JSON files the Worker reads, one page at a time.

    python3 -I scripts/build_shelter_shards.py --dest /tmp/shelter-shards

Each request reads one or two of these files. Nothing here goes into D1.
Python 3, stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import shutil
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
CELL = 0.05
# A page whose JSON would exceed this is stored as the committed HTML, so the
# Worker returns one small object and does not parse a multi-megabyte city file.
HTML_OVER = 48_000
POINT_CHUNK = 40_000


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


build_schrony = _load("build_schrony")


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def point_payload(r: dict) -> dict:
    return {
        "id": r["id"], "id8": r["id8"], "addr": r["addr"], "display": build_schrony.display_addr(r),
        "place": r["place"], "district": r.get("district") or "", "gmina": r.get("gmina") or "",
        "powiat": r["powiat"], "woj": r["woj"], "lat": r["lat"], "lon": r["lon"],
        "access": r["access"], "street": r.get("street") or "", "kind": r.get("kind") or "",
        "number": r.get("number") or "", "url": r["url"], "canonical": r.get("canonical") or r["url"],
        "indexed": bool(r.get("indexed", True)), "place_slug": r["place_slug"],
        "street_slug": r.get("street_slug") or "",
    }


def write(dest: Path, rel: str, obj) -> int:
    path = dest / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    text = obj if isinstance(obj, str) else dumps(obj)
    path.write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def cell_key(lat: float, lon: float) -> str:
    return f"{math.floor(lat / CELL)}_{math.floor(lon / CELL)}"


def copy_html(dest: Path, src: Path, rel: str) -> int:
    text = src.read_text(encoding="utf-8")
    return write(dest, rel, text)


def chunk_points(points: list) -> list[list]:
    chunks, cur, size = [], [], 2
    for p in points:
        piece = len(dumps(p).encode("utf-8")) + 1
        if cur and size + piece > POINT_CHUNK:
            chunks.append(cur)
            cur, size = [], 2
        cur.append(p)
        size += piece
    if cur:
        chunks.append(cur)
    return chunks


def build(dest: Path) -> dict:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    text, _ = build_schrony.load_csv(None)
    rows = build_schrony.parse_rows(text)
    b = build_schrony.Builder(rows, 2, 2, 2, True)
    b.build_urls()
    b.canon_groups()
    for r in rows:
        r["place_slug"] = b.slugs[r["place_key"]]
        if r["street"]:
            r["street_slug"] = f"{build_schrony.kind_prefix(r['kind'])}-{build_schrony.slugify(r['street'])}"
        else:
            r["street_slug"] = ""

    woj_n = {w: sum(len(b.places[k]) for k in keys) for w, keys in b.woj_places.items()}
    hub = {
        "points": len(rows),
        "data_date": build_schrony.DATA_DATE,
        "woj": [
            {"name": w, "slug": build_schrony.WOJ_SLUG[w], "n": woj_n[w]}
            for w in sorted(b.woj_places)
        ],
        "top": [],
    }
    for key, recs in sorted(b.places.items(), key=lambda kv: -len(kv[1]))[:20]:
        if len(recs) < b.min_place:
            continue
        hub["top"].append({"slug": b.slugs[key], "name": recs[0]["place"], "n": len(recs)})
    sizes = []
    sizes.append(write(dest, "index.json", hub))

    for woj in sorted(b.woj_places):
        keys = sorted(b.woj_places[woj], key=lambda k: (-len(b.places[k]), b.places[k][0]["place"]))
        places, singles = [], []
        for key in keys:
            recs = b.places[key]
            if len(recs) >= b.min_place:
                places.append({"slug": b.slugs[key], "name": recs[0]["place"], "n": len(recs)})
            else:
                r = recs[0]
                singles.append({
                    "url": r["url"], "label": build_schrony.display_addr(r), "place": recs[0]["place"],
                })
        payload = {
            "woj": woj, "slug": build_schrony.WOJ_SLUG[woj], "n": woj_n[woj],
            "places_n": len(keys), "places": places, "singles": singles,
            "data_date": build_schrony.DATA_DATE,
        }
        sizes.append(write(dest, f"woj/{build_schrony.WOJ_SLUG[woj]}.json", payload))

    cells: dict[str, list] = defaultdict(list)
    n_files = 1 + len(b.woj_places)
    for key, recs in b.places.items():
        recs = sorted(recs, key=lambda r: (r["street"].casefold(), r["number"], r["id"]))
        pslug = b.slugs[key]
        streets = b.street_groups(recs)
        place_ok = len(recs) >= b.min_place
        streets_ok = place_ok and len(recs) >= b.street_min_place
        street_pages = {
            sk: group for sk, group in streets.items() if streets_ok and len(group) >= b.min_street
        }
        districts: dict[str, list] = defaultdict(list)
        for r in recs:
            if r["district"]:
                districts[r["district"]].append(r)
        lat = sum(r["lat"] for r in recs) / len(recs)
        lon = sum(r["lon"] for r in recs) / len(recs)
        neighbors = []
        powiat = recs[0]["powiat"]
        for okey, orecs in b.places.items():
            if okey == key or orecs[0]["powiat"] != powiat:
                continue
            if len(orecs) >= b.min_place:
                neighbors.append({"href": f"/schrony/{b.slugs[okey]}/", "name": orecs[0]["place"]})
            else:
                neighbors.append({"href": orecs[0]["url"], "name": orecs[0]["place"]})
        payload = {
            "slug": pslug, "place": recs[0]["place"], "woj": recs[0]["woj"], "powiat": powiat,
            "n": len(recs), "place_ok": place_ok, "lat": lat, "lon": lon,
            "woj_n": woj_n[recs[0]["woj"]], "data_date": build_schrony.DATA_DATE,
            "streets": [
                {
                    "kind": g[0]["kind"], "name": g[0]["street"],
                    "slug": f"{build_schrony.kind_prefix(g[0]['kind'])}-{build_schrony.slugify(g[0]['street'])}",
                    "n": len(g),
                }
                for _, g in sorted(street_pages.items(), key=lambda kv: kv[1][0]["street"].casefold())
            ],
            "districts": [
                {"name": name, "slug": build_schrony.slugify(name), "n": len(drecs)}
                for name, drecs in sorted(districts.items(), key=lambda kv: -len(kv[1]))
                if recs[0]["place"] in build_schrony.DISTRICT_CITIES and len(drecs) >= 2
            ],
            "neighbors": neighbors[:20],
            "points": [
                point_payload(r) | {"paged": r["id"] in {x["id"] for g in street_pages.values() for x in g}}
                for r in recs
            ],
        }
        city_bytes = len(dumps(payload).encode("utf-8"))
        html_src = DOCS / "schrony" / pslug / "index.html"
        if city_bytes > HTML_OVER and html_src.is_file():
            slim = dict(payload)
            slim["points"] = []
            slim["points_chunks"] = 0
            chunks = chunk_points(payload["points"])
            slim["points_chunks"] = len(chunks)
            sizes.append(write(dest, f"city/{pslug}.json", slim))
            for i, chunk in enumerate(chunks):
                sizes.append(write(dest, f"city/{pslug}/points/{i}.json", chunk))
                n_files += 1
            sizes.append(copy_html(dest, html_src, f"html/city/{pslug}.html"))
            n_files += 1
        else:
            sizes.append(write(dest, f"city/{pslug}.json", payload))
        n_files += 1

        if place_ok:
            pts = [
                {
                    "lat": round(r["lat"], 5), "lon": round(r["lon"], 5),
                    "href": r["url"], "label": r["addr"], "main": False,
                }
                for r in recs
            ]
            sizes.append(write(dest, f"city/{pslug}.points.json", pts))
            n_files += 1

        if place_ok and recs[0]["place"] in build_schrony.DISTRICT_CITIES:
            for dname, drecs in districts.items():
                if len(drecs) < 2:
                    continue
                dslug = build_schrony.slugify(dname)
                d_streets = {
                    sk: [r for r in group if r["district"] == dname]
                    for sk, group in street_pages.items()
                }
                d_streets = {k: v for k, v in d_streets.items() if len(v) >= b.min_street}
                dlat = sum(r["lat"] for r in drecs) / len(drecs)
                dlon = sum(r["lon"] for r in drecs) / len(drecs)
                dc, dd, dn = b.access_counts(drecs)
                dp = {
                    "place": recs[0]["place"], "place_slug": pslug, "woj": recs[0]["woj"],
                    "name": dname, "slug": dslug, "n": len(drecs), "lat": dlat, "lon": dlon,
                    "access": [dc, dd, dn],
                    "data_date": build_schrony.DATA_DATE,
                    "streets": [
                        {
                            "kind": g[0]["kind"], "name": g[0]["street"],
                            "slug": f"{build_schrony.kind_prefix(g[0]['kind'])}-{build_schrony.slugify(g[0]['street'])}",
                            "n": len(g),
                        }
                        for _, g in sorted(d_streets.items(), key=lambda kv: kv[1][0]["street"].casefold())
                    ],
                    "others": [
                        point_payload(r) for r in drecs
                        if not (r["street"] and any(r["id"] == x["id"] for g in d_streets.values() for x in g))
                    ],
                    "neighbors": sorted({
                        r["district"] for r in recs if r["district"] and r["district"] != dname
                    }),
                    "points_json": [
                        {
                            "lat": round(r["lat"], 5), "lon": round(r["lon"], 5),
                            "href": r["url"], "label": r["addr"], "main": False,
                        }
                        for r in drecs
                    ],
                }
                dist_bytes = len(dumps(dp).encode("utf-8"))
                dist_html = DOCS / "schrony" / pslug / f"dzielnica-{dslug}" / "index.html"
                sizes.append(write(dest, f"district/{pslug}/{dslug}.json", dp))
                n_files += 1
                if dist_bytes > HTML_OVER and dist_html.is_file():
                    sizes.append(copy_html(dest, dist_html, f"html/district/{pslug}/{dslug}.html"))
                    n_files += 1

        for group in street_pages.values():
            group = sorted(group, key=lambda r: (r["number"], r["id"]))
            r0 = group[0]
            sslug = f"{build_schrony.kind_prefix(r0['kind'])}-{build_schrony.slugify(r0['street'])}"
            slat = sum(r["lat"] for r in group) / len(group)
            slon = sum(r["lon"] for r in group) / len(group)
            cents = []
            for sk, grecs in streets.items():
                if len(grecs) < b.min_street or sk == (r0["kind"], r0["street"].casefold()):
                    continue
                clat = sum(x["lat"] for x in grecs) / len(grecs)
                clon = sum(x["lon"] for x in grecs) / len(grecs)
                dist = build_schrony.haversine_m({"lat": slat, "lon": slon}, {"lat": clat, "lon": clon})
                cents.append((dist, grecs[0]))
            cents.sort(key=lambda x: x[0])
            sp = {
                "place": r0["place"], "place_slug": pslug, "woj": r0["woj"],
                "kind": r0["kind"], "street": r0["street"], "slug": sslug,
                "n": len(group), "lat": slat, "lon": slon, "data_date": build_schrony.DATA_DATE,
                "points": [point_payload(r) for r in group],
                "neighbors": [
                    {
                        "slug": f"{build_schrony.kind_prefix(o['kind'])}-{build_schrony.slugify(o['street'])}",
                        "kind": o["kind"], "street": o["street"], "dist": dist,
                    }
                    for dist, o in cents[:8]
                ],
                "near3": [
                    {
                        "slug": f"{build_schrony.kind_prefix(o['kind'])}-{build_schrony.slugify(o['street'])}",
                        "kind": o["kind"], "street": o["street"], "dist": dist,
                    }
                    for dist, o in cents[:3]
                ],
                "districts": sorted({r["district"] for r in group if r["district"]}),
                "points_json": [
                    {
                        "lat": round(r["lat"], 5), "lon": round(r["lon"], 5),
                        "href": r["url"], "label": r["addr"], "main": False,
                    }
                    for r in group
                ],
            }
            street_bytes = len(dumps(sp).encode("utf-8"))
            street_html = DOCS / "schrony" / pslug / sslug / "index.html"
            sizes.append(write(dest, f"street/{pslug}/{sslug}.json", sp))
            n_files += 1
            if street_bytes > HTML_OVER and street_html.is_file():
                sizes.append(copy_html(dest, street_html, f"html/street/{pslug}/{sslug}.html"))
                n_files += 1

        grid = build_schrony.place_grid(recs)
        street_page_keys = set(street_pages)
        for r in recs:
            near = build_schrony.nearest(r, recs, 8, grid)
            pp = point_payload(r)
            pp["place_ok"] = place_ok
            pp["data_date"] = build_schrony.DATA_DATE
            pp["near"] = [
                {"url": p["url"], "addr": p["addr"], "dist": dist} for dist, p in near
            ]
            sk = (r["kind"], r["street"].casefold()) if r["street"] else None
            pp["street_page"] = bool(sk and sk in street_page_keys)
            pp["dup_addr"] = sum(1 for x in recs if x["addr"].casefold() == r["addr"].casefold()) > 1
            leaf = r["url"].rstrip("/").rsplit("/", 1)[-1]
            sizes.append(write(dest, f"point/{pslug}/{leaf}.json", pp))
            n_files += 1
            cells[cell_key(r["lat"], r["lon"])].append({
                "id": r["id"], "url": r["url"], "addr": r["addr"],
                "lat": r["lat"], "lon": r["lon"], "access": r["access"],
                "place_slug": pslug, "street_slug": r.get("street_slug") or "",
                "place": r["place"],
            })

    for key, pts in cells.items():
        body = dumps(pts)
        if len(body.encode("utf-8")) <= HTML_OVER:
            sizes.append(write(dest, f"cell/{key}.json", body))
            n_files += 1
            continue
        chunks = chunk_points(pts)
        sizes.append(write(dest, f"cell/{key}.json", {"parts": len(chunks)}))
        n_files += 1
        for i, chunk in enumerate(chunks):
            sizes.append(write(dest, f"cell/{key}/{i}.json", chunk))
            n_files += 1

    manifest = {
        "files": n_files,
        "points": len(rows),
        "data_date": build_schrony.DATA_DATE,
        "max_bytes": max(sizes) if sizes else 0,
        "cell": CELL,
        "html_over": HTML_OVER,
        "sha256_index": sha((dest / "index.json").read_text(encoding="utf-8")),
    }
    write(dest, "manifest.json", manifest)
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dest", type=Path, default=Path("/tmp/shelter-shards"))
    a = ap.parse_args()
    manifest = build(a.dest)
    print(
        f"shards {manifest['files']} points {manifest['points']} "
        f"max_bytes {manifest['max_bytes']} dest {a.dest}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
