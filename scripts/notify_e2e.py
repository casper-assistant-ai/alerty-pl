#!/usr/bin/env python3
"""After cutover: subscribe a test Telegram chat and e-mail, then send a marked TEST alert.

    SITE=https://alerty.klioba.com ADMIN_TOKEN=… TEST_EMAIL=… python3 -I scripts/notify_e2e.py

Does not run in CI. The TEST alert title starts with TEST.
"""
from __future__ import annotations

import json
import os
import urllib.request

SITE = os.environ.get("SITE", "https://alerty.klioba.com").rstrip("/")
ADMIN = os.environ.get("ADMIN_TOKEN", "")
EMAIL = os.environ.get("TEST_EMAIL", "")


def call(path, data=None, token=None):
    body = None if data is None else json.dumps(data).encode()
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(SITE + path, data=body, headers=headers, method="GET" if data is None else "POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def main() -> int:
    cfg = call("/api/v1/notify/config")
    print("config", {k: cfg.get(k) for k in ("telegram_bot", "email", "vapid_public_key")})
    if EMAIL:
        print("email", call("/api/v1/notify/email/subscribe", {"email": EMAIL, "prefs": {"voivodeships": [], "drills": True}}))
        print("confirm the letter, then re-run with SEND_TEST=1")
    if os.environ.get("SEND_TEST") == "1":
        if not ADMIN:
            raise SystemExit("ADMIN_TOKEN required")
        targets = {
            "email": [EMAIL] if EMAIL else [],
            "telegram": [os.environ["TEST_TELEGRAM"]] if os.environ.get("TEST_TELEGRAM") else [],
            "push": [],
        }
        if not targets["email"] and not targets["telegram"]:
            raise SystemExit("SEND_TEST needs TEST_EMAIL or TEST_TELEGRAM; refusing to notify every subscriber")
        print("test", call("/api/v1/notify/admin/test", targets, token=ADMIN))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
