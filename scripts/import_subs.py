#!/usr/bin/env python3
"""Import the Azure live-service subscriber SQLite into D1 SQL.

The old service stores /var/lib/alerty/alerty.db with tables subs, tg_links, seen, sent.

    python3 -I scripts/import_subs.py --db alerty.db --sql /tmp/subs.sql
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path


def q(value) -> str:
    if value is None:
        return "NULL"
    return "'" + str(value).replace("'", "''") + "'"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--sql", required=True)
    a = ap.parse_args()
    src = sqlite3.connect(a.db)
    # D1 rejects BEGIN/COMMIT. Each statement is applied on its own.
    lines = []
    for row in src.execute("SELECT channel, address, data, prefs, token, confirmed, created FROM subs"):
        channel, address, data, prefs, token, confirmed, created = row
        lines.append(
            "INSERT OR REPLACE INTO subs(channel,address,data,prefs,token,confirmed,created) VALUES ("
            f"{q(channel)},{q(address)},{q(data)},{q(prefs)},{q(token)},{int(confirmed)},{q(created)});"
        )
    try:
        for code, prefs, created in src.execute("SELECT code, prefs, created FROM tg_links"):
            lines.append(
                f"INSERT OR REPLACE INTO tg_links(code,prefs,created) VALUES ({q(code)},{q(prefs)},{float(created)});"
            )
    except sqlite3.OperationalError:
        pass
    Path(a.sql).write_text("\n".join(lines) + "\n", encoding="utf-8")
    n = src.execute("SELECT count(*) FROM subs").fetchone()[0]
    print(f"wrote {a.sql} ({n} subscribers)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
