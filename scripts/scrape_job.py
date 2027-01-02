#!/usr/bin/env python3
"""Self-hosted scrape of gov.pl for the Update data workflow.

    python3 -I scripts/scrape_job.py [--pages 3] [--out docs/data] [--status FILE]

Runs `rcb.update` and writes a small status file the hosted job reads from the artifact:

    {"kind": "ok"}                         the parse wrote alerts.json
    {"kind": "unreachable", "error": "…"}  gov.pl could not be reached
    {"kind": "parse", "error": "…"}        gov.pl answered, but the parser failed

Exit 0 only for `ok`. The hosted job deploys the saved docs/ on any other kind, and
calls the parser doctor only for `parse`.
"""
import argparse
import json
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ci_smoke
import rcb


def classify(err):
    """`unreachable` when gov.pl could not be reached, else `parse`."""
    return "unreachable" if ci_smoke.is_unreachable(err) else "parse"


def write_status(path, kind, error=""):
    payload = {"kind": kind}
    if error:
        payload["error"] = error
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
        fh.write("\n")
    return payload


def run(pages, out_dir, status_path, update=None):
    update = update or (lambda: rcb.update(pages, out_dir))
    try:
        update()
    except Exception as e:
        kind = classify(e)
        write_status(status_path, kind, f"{type(e).__name__}: {e}")
        print(f"::error::scrape {kind}: {e}", flush=True)
        traceback.print_exc()
        return 1
    alerts_path = os.path.join(out_dir, "alerts.json")
    if not os.path.isfile(alerts_path):
        write_status(status_path, "parse", "alerts.json missing after a successful parse")
        print("::error::scrape parse: alerts.json missing after a successful parse", flush=True)
        return 1
    write_status(status_path, "ok")
    print("scrape ok", flush=True)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pages", type=int, default=3)
    ap.add_argument("--out", default=os.path.join(rcb.ROOT, "docs/data"))
    ap.add_argument("--status", default="/tmp/scrape-status.json")
    a = ap.parse_args(argv)
    return run(a.pages, a.out, a.status)


if __name__ == "__main__":
    sys.exit(main())
