#!/usr/bin/env python3
"""Copy the static Worker assets: docs/ without generated shelter and history HTML.

    python3 -I scripts/pack_assets.py [--dest worker-assets]
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SKIP_DIRS = {"schrony", "historia"}


def pack(dest: Path) -> int:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    n = 0
    for src in DOCS.rglob("*"):
        if not src.is_file():
            continue
        rel = src.relative_to(DOCS)
        if rel.parts[0] in SKIP_DIRS:
            continue
        # live JSON is served from D1, not from the asset bundle
        if rel.parts[0] == "data" and rel.suffix == ".json" and "shelters" not in rel.parts:
            continue
        if rel.as_posix() == "events/incursions.json":
            continue
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, out)
        n += 1
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", type=Path, default=ROOT / "worker-assets")
    a = ap.parse_args()
    n = pack(a.dest)
    print(f"packed {n} static files into {a.dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
