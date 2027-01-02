#!/usr/bin/env python3
"""Mark every known alert as already sent to every confirmed subscriber.

Reads docs/data/alerts.json and docs/data/archive.json. The SQL selects
addresses inside D1, so this file never contains an address. Prints counts only.

    python3 -I scripts/seed_sent.py --alerts docs/data/alerts.json --archive docs/data/archive.json --subscribers 4 --sql /tmp/sent.sql
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

KINDS = ("new", "update", "end", "test")


def ids_from(path: Path) -> set[str]:
    data = json.load(open(path, encoding="utf-8"))
    rows = data["alerts"] if isinstance(data, dict) else data
    return {r["id"] for r in rows if r.get("id")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--alerts", required=True)
    ap.add_argument("--archive", required=True)
    ap.add_argument("--subscribers", type=int, required=True)
    ap.add_argument("--sql", required=True)
    a = ap.parse_args()
    ids = sorted(ids_from(Path(a.alerts)) | ids_from(Path(a.archive)))
    lines = []
    for alert_id in ids:
        safe = alert_id.replace("'", "''")
        for kind in KINDS:
            lines.append(
                "INSERT OR IGNORE INTO sent(alert,kind,channel,address,at) "
                f"SELECT '{safe}','{kind}',channel,address,datetime('now') FROM subs WHERE confirmed=1;"
            )
    Path(a.sql).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"seed alerts {len(ids)} subscribers {a.subscribers} kinds {len(KINDS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
