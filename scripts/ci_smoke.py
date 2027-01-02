#!/usr/bin/env python3
"""CI live smoke of gov.pl: parse the komunikaty list, or warn when the site cannot be reached.

    python3 -I scripts/ci_smoke.py [--out DIR]

Runs `rcb.update(1, out)` (the same live parse as `rcb.py update --pages 1`) and checks that
alerts.json holds at least one alert. When gov.pl is unreachable — a network error, timeout,
DNS failure, connection refused or reset, or an HTTP 403/5xx geo block — prints a GitHub
Actions warning (`::warning::`) and exits 0 so CI stays green. A real parsing failure still
exits 1: gov.pl answered, but the page does not parse or yields zero alerts.

Update data scrapes gov.pl on the self-hosted runner (`scripts/scrape_job.py`). A fetch
error there does not skip the Pages deploy of the saved docs/; the hosted job still
ends failed after that deploy. The parser doctor runs only when the failure is a parse
error, not when gov.pl is unreachable.
"""
import argparse
import json
import os
import re
import sys
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rcb

HTTP_STATUS = re.compile(r"HTTP Error (\d{3})\b", re.I)
# gov.pl answered with a page the parser cannot use: that is a parse failure, not an outage
PARSE_MARKERS = (
    "list page 1 has no items",
    "not the alert page",
    "no alerts",
)
NETWORK_MARKERS = (
    "network is unreachable",
    "network is down",
    "no route to host",
    "timed out",
    "timeout",
    "name or service not known",
    "nodename nor servname",
    "temporary failure in name resolution",
    "no address associated with hostname",
    "getaddrinfo failed",
    "connection refused",
    "connection reset",
    "connection aborted",
    "broken pipe",
    "urlopen error",
    "errno 101",  # ENETUNREACH
    "errno 110",  # ETIMEDOUT
    "errno 111",  # ECONNREFUSED
    "errno 104",  # ECONNRESET
    "errno -2",   # EAI_NONAME
    "errno -3",   # EAI_AGAIN
    "ssl",
    "eof occurred",
    "handshake",
)


def _chain(err):
    seen = []
    while err is not None and err not in seen:
        seen.append(err)
        yield err
        err = err.__cause__ or err.__context__


def is_unreachable(err):
    """True when `err` means gov.pl could not be reached, not that its HTML failed to parse."""
    texts = []
    for e in _chain(err):
        texts.append(f"{type(e).__name__}: {e}")
        if isinstance(e, TimeoutError | ConnectionError | BrokenPipeError):
            return True
        # URLError wraps DNS, refused, reset, unreachable; HTTPError is a URLError subclass
        if isinstance(e, urllib.error.HTTPError):
            return e.code == 403 or 500 <= e.code <= 599
        if isinstance(e, urllib.error.URLError):
            return True
        if isinstance(e, OSError) and e.errno in {101, 110, 111, 104, 113, -2, -3}:
            return True
    blob = "\n".join(texts)
    low = blob.lower()
    if any(m in low for m in PARSE_MARKERS):
        return False
    m = HTTP_STATUS.search(blob)
    if m:
        code = int(m.group(1))
        return code == 403 or 500 <= code <= 599
    if "fetch failed" in low or any(marker in low for marker in NETWORK_MARKERS):
        return True
    return False


def smoke(out_dir, update=None):
    """Run the live parse into `out_dir`. Return 0 on success or unreachable gov.pl, 1 on parse failure."""
    update = update or (lambda: rcb.update(1, out_dir))
    try:
        update()
    except Exception as e:
        if is_unreachable(e):
            print(f"::warning::gov.pl unreachable, live smoke skipped: {e}", flush=True)
            return 0
        raise
    path = os.path.join(out_dir, "alerts.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as e:
        print(f"alerts.json missing or unreadable: {e}", file=sys.stderr)
        return 1
    alerts = data.get("alerts") or []
    if not alerts:
        print("no alerts", file=sys.stderr)
        return 1
    print(len(alerts), "alerts")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default="/tmp/smoke")
    a = ap.parse_args(argv)
    return smoke(a.out)


if __name__ == "__main__":
    sys.exit(main())
