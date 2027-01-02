#!/usr/bin/env python3
"""Upload shelter shards to the R2 bucket. Does not touch D1.

    CLOUDFLARE_API_TOKEN=… CLOUDFLARE_ACCOUNT_ID=… python3 -I scripts/upload_shards.py --src /tmp/shelter-shards
"""
from __future__ import annotations

import argparse
import os
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BUCKET = "alerty-klioba-shards"


def put(account: str, token: str, key: str, body: bytes, content_type: str) -> None:
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{account}"
        f"/r2/buckets/{BUCKET}/objects/{key}"
    )
    req = urllib.request.Request(url, data=body, method="PUT", headers={
        "Authorization": "Bearer " + token,
        "Content-Type": content_type,
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        r.read()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=16)
    a = ap.parse_args()
    account = os.environ.get("CLOUDFLARE_ACCOUNT_ID") or ""
    token = os.environ.get("CLOUDFLARE_API_TOKEN") or ""
    if not account or not token:
        print("CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN are required", file=sys.stderr)
        return 2
    files = [p for p in a.src.rglob("*") if p.is_file()]
    print(f"upload {len(files)} shards")
    failed = 0

    def one(path: Path) -> None:
        key = path.relative_to(a.src).as_posix()
        ctype = "text/html; charset=utf-8" if path.suffix == ".html" else "application/json"
        put(account, token, key, path.read_bytes(), ctype)

    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        futs = [pool.submit(one, p) for p in files]
        done = 0
        for fut in as_completed(futs):
            try:
                fut.result()
            except (urllib.error.URLError, TimeoutError) as e:
                failed += 1
                if failed <= 5:
                    print("upload failed", e, file=sys.stderr)
            done += 1
            if done % 5000 == 0:
                print(f"uploaded {done}/{len(files)}", flush=True)
    if failed:
        print(f"failed {failed}", file=sys.stderr)
        return 1
    print(f"uploaded {len(files)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
