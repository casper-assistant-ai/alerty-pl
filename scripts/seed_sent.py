#!/usr/bin/env python3
"""Mark every current alert as already sent to every confirmed subscriber.

Used after the first D1 load and the subscriber import, so a fresh sender
does not treat the backlog as new. Prints counts only.

    python3 -I scripts/seed_sent.py --alerts docs/data/alerts.json --sql /tmp/sent.sql
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--alerts", required=True)
    ap.add_argument("--subscribers", type=int, required=True)
    ap.add_argument("--sql", required=True)
    a = ap.parse_args()
    alerts = json.load(open(a.alerts, encoding="utf-8"))
    rows = alerts["alerts"] if isinstance(alerts, dict) else alerts
    ids = [r["id"] for r in rows if r.get("id")]
    # The INSERT selects addresses inside D1. This file never contains an address.
    kinds = ("new", "update", "end", "test")
    lines = []
    for alert_id in ids:
        safe = alert_id.replace("'", "''")
        for kind in kinds:
            lines.append(
                "INSERT OR IGNORE INTO sent(alert,kind,channel,address,at) "
                f"SELECT '{safe}','{kind}',channel,address,datetime('now') FROM subs WHERE confirmed=1;"
            )
    Path(a.sql).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"seed alerts {len(ids)} subscribers {a.subscribers} kinds {len(kinds)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
