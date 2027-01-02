#!/usr/bin/env python3
"""Build a local SQLite copy of the D1 database from the committed site data.

    python3 -I scripts/d1_load.py --sqlite /tmp/alerty.sqlite
    python3 -I scripts/d1_load.py --sql /tmp/alerty.sql     # wrangler d1 execute file

The Worker renders history pages from these rows. Shelter pages read shard files, not D1.
A SQL dump whose estimated D1 writes exceed 50 000 is refused. Python 3, stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


build_historia = _load("build_historia")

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


WRITE_BUDGET = 50_000
INDEX_WRITES = {
    "alerts": 4,
    "subs": 2,
}


def estimate_writes(db: sqlite3.Connection) -> int:
    """Rows written by INSERT OR REPLACE, including index rows. REPLACE counts as delete plus insert."""
    total = 0
    tables = [r[0] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'",
    )]
    for table in tables:
        n = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        per = 1 + INDEX_WRITES.get(table, 0)
        total += n * per * 2
    return total


def refuse_over_budget(db: sqlite3.Connection) -> None:
    n = estimate_writes(db)
    print(f"estimated D1 writes {n}")
    if n > WRITE_BUDGET:
        raise SystemExit(f"estimated D1 writes {n} exceed the {WRITE_BUDGET} write budget")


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
    db.commit()
    refuse_over_budget(db)
    n = db.execute("SELECT count(*) FROM alerts").fetchone()[0]
    print(f"wrote {a.sqlite} ({n} alerts, shelter rows stay out of D1)")
    if a.sql:
        write_sql(db, a.sql)
        print(f"wrote {a.sql}")
    db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
