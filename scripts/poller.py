#!/usr/bin/env python3
"""Poll gov.pl every 20 s from the pl-home host and POST changes to the Worker.

    INGEST_URL=https://alerty.klioba.com/internal/ingest INGEST_SECRET=… python3 -I scripts/poller.py

Python 3.12, stdlib only. systemd --user unit: deploy/alerty-poller.service
"""
from __future__ import annotations

import hashlib
import hmac
import importlib.util
import json
import os
import sys
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, folder):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, folder, f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


core = _load("core", "server")
rcb = _load("rcb", "scripts")

POLL = max(10, int(os.environ.get("POLL_SECONDS", "20")))
INGEST_URL = os.environ.get("INGEST_URL", "https://alerty.klioba.com/internal/ingest")
SECRET = os.environ.get("INGEST_SECRET", "")
STATE = os.environ.get("STATE_DIR", os.path.expanduser("~/.local/state/alerty-poller"))
TZ = ZoneInfo("Europe/Warsaw")


def sign(body: bytes) -> str:
    return hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()


def post(payload: dict) -> None:
    raw = json.dumps(payload, ensure_ascii=False).encode()
    req = urllib.request.Request(
        INGEST_URL, data=raw, method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Alerty-Signature": sign(raw),
            "User-Agent": "alerty-poller/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        r.read()


def load_seen() -> dict:
    path = os.path.join(STATE, "seen.json")
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return {}


def save_seen(seen: dict) -> None:
    os.makedirs(STATE, exist_ok=True)
    tmp = os.path.join(STATE, "seen.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(seen, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(STATE, "seen.json"))


def poll_once(seen: dict, gaz, first: bool) -> tuple[dict, list]:
    now = datetime.now(TZ)
    items = rcb.parse_list(rcb.fetch(rcb.LIST_URL.format(page=1)))
    if not items:
        raise RuntimeError("list page 1 has no items")
    events = []
    alerts = []
    for it in items:
        if not it["title"].lower().startswith(("alert rcb", "komunikat")):
            continue
        old = seen.get(it["slug"])
        try:
            a = rcb.build_alert(it, rcb.fetch_detail(it["url"]), gaz, now)
        except Exception as e:
            print("skip", it["slug"], e, flush=True)
            continue
        a["parser"] = rcb.PARSER_VERSION
        if core.regressed(old, a):
            a = old
        kind = core.diff(old, a)
        seen[a["id"]] = a
        alerts.append(a)
        if kind and not first:
            events.append({"kind": kind, "alert": a})
    alerts.sort(key=lambda a: (a["date"], a.get("last_at") or ""), reverse=True)
    checked = now.isoformat(timespec="seconds")
    snapshot = {
        "source": rcb.BASE + "/web/rcb/komunikaty",
        "parser": rcb.PARSER_VERSION,
        "alerts": alerts[:400],
    }
    meta = {
        "checked_at": checked,
        "count": len(alerts),
        "active": sum(a.get("status") == "active" for a in alerts),
        "live": True,
    }
    raw = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(raw.encode()).hexdigest()
    prev = ""
    try:
        prev = open(os.path.join(STATE, "alerts.sha256"), encoding="utf-8").read().strip()
    except Exception:
        prev = ""
    payload = {"meta": meta, "events": events, "alerts_hash": digest}
    if digest != prev or events:
        payload["alerts"] = snapshot
    post(payload)
    os.makedirs(STATE, exist_ok=True)
    tmp = os.path.join(STATE, "alerts.sha256.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(digest)
    os.replace(tmp, os.path.join(STATE, "alerts.sha256"))
    return seen, events


def main() -> int:
    if not SECRET:
        print("INGEST_SECRET is required", file=sys.stderr)
        return 2
    geo = json.load(open(os.path.join(ROOT, "docs/geo/poland.json"), encoding="utf-8"))
    gaz = rcb.Gazetteer(geo)
    seen = load_seen()
    first = not seen
    while True:
        try:
            seen, events = poll_once(seen, gaz, first)
            save_seen(seen)
            first = False
            for ev in events:
                print(ev["kind"], ev["alert"]["id"], flush=True)
        except Exception as e:
            print("poll failed:", e, flush=True)
        time.sleep(POLL)


if __name__ == "__main__":
    sys.exit(main())
