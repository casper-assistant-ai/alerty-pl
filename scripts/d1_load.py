#!/usr/bin/env python3
"""Build a local SQLite copy of the D1 database from the committed site data.

    python3 -I scripts/d1_load.py --sqlite /tmp/alerty.sqlite
    python3 -I scripts/d1_load.py --sql /tmp/alerty.sql     # wrangler d1 execute file

The Worker renders shelter and history pages from these rows. Python 3, stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


build_historia = _load("build_historia")
build_schrony = _load("build_schrony")

DOCS = ROOT / "docs"
SCHEMA = ROOT / "worker" / "schema.sql"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


# D1 rejects a SQL statement longer than 100 KB. Keep each blob row well under that
# after quote-doubling in the dump.
BLOB_CHUNK = 40000


def put_blob(db: sqlite3.Connection, key: str, body: str) -> None:
    digest = sha(body)
    db.execute("DELETE FROM blobs WHERE key = ?", (key,))
    if body == "":
        db.execute("INSERT INTO blobs VALUES (?,?,?,?)", (key, 0, "", digest))
        return
    for seq, start in enumerate(range(0, len(body), BLOB_CHUNK)):
        db.execute(
            "INSERT INTO blobs VALUES (?,?,?,?)",
            (key, seq, body[start:start + BLOB_CHUNK], digest),
        )


def connect(path: Path) -> sqlite3.Connection:
    if path.exists():
        path.unlink()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.executescript(SCHEMA.read_text(encoding="utf-8"))
    return db


def load_alerts(db: sqlite3.Connection) -> None:
    current = json.loads((DOCS / "data" / "alerts.json").read_text(encoding="utf-8"))
    archive = json.loads((DOCS / "data" / "archive.json").read_text(encoding="utf-8"))
    meta = json.loads((DOCS / "data" / "meta.json").read_text(encoding="utf-8"))
    active_ids = {a["id"] for a in current.get("alerts") or [] if a.get("status") == "active"}
    by_id = {}
    for a in archive.get("alerts") or []:
        by_id[a["id"]] = a
    for a in current.get("alerts") or []:
        by_id[a["id"]] = {**by_id.get(a["id"], {}), **a}
    rows = []
    for a in by_id.values():
        row = dict(a)
        row["date"] = build_historia.alert_date(a)
        row["ptype"] = build_historia.public_type(row)
        payload = dumps(row)
        regions = a.get("regions") or {}
        voiv = a.get("voivodeships") or regions.get("voivodeships") or []
        powiaty = a.get("powiaty") or regions.get("powiaty") or []
        whole = 1 if a.get("whole") or regions.get("whole") else 0
        rows.append((
            a["id"], row.get("date") or "", a.get("status") or "", a.get("category") or "",
            row["ptype"], a.get("title") or "", a.get("message") or a.get("intro") or "",
            a.get("url") or "", a.get("started_at") or "", a.get("last_at") or "",
            whole, dumps(voiv), dumps(powiaty), 1 if a["id"] in active_ids else 0,
            payload, sha(payload),
        ))
    db.executemany(
        "INSERT INTO alerts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows,
    )
    for key, path in (
        ("alerts.json", DOCS / "data" / "alerts.json"),
        ("archive.json", DOCS / "data" / "archive.json"),
        ("meta.json", DOCS / "data" / "meta.json"),
        ("unmatched.json", DOCS / "data" / "unmatched.json"),
        ("changelog.json", DOCS / "data" / "changelog.json"),
        ("incursions.json", DOCS / "events" / "incursions.json"),
        ("shelters-index.json", DOCS / "data" / "shelters" / "index.json"),
    ):
        if path.is_file():
            body = path.read_text(encoding="utf-8")
            put_blob(db, key, body)
    inc = json.loads((DOCS / "events" / "incursions.json").read_text(encoding="utf-8"))
    for ev in inc.get("events") or []:
        payload = dumps(ev)
        db.execute(
            "INSERT INTO incursions VALUES (?,?,?,?)",
            (ev["id"], ev.get("date") or "", payload, sha(payload)),
        )
    db.execute("INSERT INTO meta VALUES (?,?)", ("checked_at", meta.get("checked_at") or ""))
    db.execute("INSERT INTO meta VALUES (?,?)", ("alerts_blob", "alerts.json"))


def load_shelter_cells(db: sqlite3.Connection) -> None:
    cells = DOCS / "data" / "shelters" / "t"
    if not cells.is_dir():
        return
    for p in sorted(cells.glob("*.json")):
        put_blob(db, "shelter:" + p.stem, p.read_text(encoding="utf-8"))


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


def load_shelters(db: sqlite3.Connection) -> None:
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
    db.execute("INSERT INTO meta VALUES (?,?)", ("schrony_hub", dumps(hub)))
    db.execute("INSERT INTO meta VALUES (?,?)", ("data_date", build_schrony.DATA_DATE))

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
        blob = dumps(payload)
        db.execute(
            "INSERT INTO woj_hubs VALUES (?,?,?,?)",
            (build_schrony.WOJ_SLUG[woj], woj, blob, sha(blob)),
        )

    place_index = []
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
            "points": [point_payload(r) | {"paged": r["id"] in {x["id"] for g in street_pages.values() for x in g}} for r in recs],
        }
        blob = dumps(payload)
        db.execute(
            "INSERT INTO places VALUES (?,?,?,?,?,?,?,?,?)",
            (pslug, recs[0]["place"], recs[0]["woj"], powiat, len(recs), lat, lon, blob, sha(blob)),
        )
        place_index.append(pslug)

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
                blob = dumps(dp)
                db.execute(
                    "INSERT INTO districts VALUES (?,?,?,?,?,?)",
                    (pslug, dslug, dname, len(drecs), blob, sha(blob)),
                )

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
            blob = dumps(sp)
            db.execute(
                "INSERT INTO streets VALUES (?,?,?,?,?,?,?)",
                (pslug, sslug, r0["kind"], r0["street"], len(group), blob, sha(blob)),
            )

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
            blob = dumps(pp)
            db.execute(
                "INSERT INTO points VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    r["id"], r["url"], pslug, r.get("street_slug") or None, r.get("district") or "",
                    r["addr"], pp["display"], r["lat"], r["lon"], r["access"], blob, sha(blob),
                ),
            )

    # place points.json for the lazy map
    for key, recs in b.places.items():
        if len(recs) < b.min_place:
            continue
        pslug = b.slugs[key]
        pts = [
            {
                "lat": round(r["lat"], 5), "lon": round(r["lon"], 5),
                "href": r["url"], "label": r["addr"], "main": False,
            }
            for r in recs
        ]
        body = dumps(pts)
        put_blob(db, f"points:{pslug}", body)

    urls = {r["id"]: r["url"] for r in rows}
    put_blob(db, "urls.json", dumps(urls) + "\n")
    db.execute("INSERT INTO meta VALUES (?,?)", ("place_count", str(len(place_index))))


def _sql_literal(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def _pk_where(db: sqlite3.Connection, table: str, row: tuple) -> str:
    cols = db.execute(f"PRAGMA table_info({table})").fetchall()
    parts = []
    for col, value in zip(cols, row, strict=True):
        if col[5]:
            parts.append(f"{col[1]} = {_sql_literal(value)}")
    if not parts:
        raise SystemExit(f"{table} has no primary key for a chunked write")
    return " AND ".join(parts)


def write_sql(db: sqlite3.Connection, dest: Path) -> None:
    """One INSERT per row, each under D1's 100 KB statement limit. Schema is applied separately.

    A text value that would push the INSERT over the limit is written empty, then
    appended in pieces with UPDATE … || ….
    """
    limit = 90_000
    piece = 30_000
    lines = []
    tables = [r[0] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name",
    )]
    for table in tables:
        colnames = [c[1] for c in db.execute(f"PRAGMA table_info({table})")]
        for row in db.execute(f"SELECT * FROM {table}"):
            values = list(row)
            pending = []
            stmt = f"INSERT OR REPLACE INTO {table} VALUES ({','.join(_sql_literal(v) for v in values)});"
            if len(stmt.encode("utf-8")) > limit:
                for i, value in enumerate(values):
                    if isinstance(value, str) and len(value) > piece:
                        pending.append((colnames[i], value))
                        values[i] = ""
                stmt = f"INSERT OR REPLACE INTO {table} VALUES ({','.join(_sql_literal(v) for v in values)});"
            if len(stmt.encode("utf-8")) > 100_000:
                raise SystemExit(f"{table} row exceeds D1's 100 KB statement limit")
            lines.append(stmt)
            if pending:
                where = _pk_where(db, table, row)
                for col, text in pending:
                    for start in range(0, len(text), piece):
                        chunk = text[start:start + piece]
                        upd = f"UPDATE {table} SET {col} = {col} || {_sql_literal(chunk)} WHERE {where};"
                        if len(upd.encode("utf-8")) > 100_000:
                            raise SystemExit(f"{table}.{col} chunk exceeds D1's 100 KB statement limit")
                        lines.append(upd)
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sqlite", type=Path, default=Path("/tmp/alerty.sqlite"))
    ap.add_argument("--sql", type=Path)
    ap.add_argument("--alerts-only", action="store_true",
                    help="skip shelter rows (enough for the MCP smoke test)")
    a = ap.parse_args(argv)
    db = connect(a.sqlite)
    load_alerts(db)
    if not a.alerts_only:
        load_shelter_cells(db)
        load_shelters(db)
    db.commit()
    n = db.execute("SELECT count(*) FROM points").fetchone()[0]
    print(f"wrote {a.sqlite} ({n} shelter points)")
    if a.sql:
        write_sql(db, a.sql)
        print(f"wrote {a.sql}")
    db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
