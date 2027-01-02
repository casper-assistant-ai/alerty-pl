#!/usr/bin/env python3
"""Write docs/sitemap.xml as a sitemap index of the site's urlsets.

    python3 -I scripts/build_sitemap.py
    python3 -I scripts/build_sitemap.py --check
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SITE = "https://alerty.klioba.com"
INDEX = DOCS / "sitemap.xml"

def child_lastmod(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    dates = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("<lastmod>") and line.endswith("</lastmod>"):
            dates.append(line[9:-10])
    return max(dates) if dates else "2026-12-28"


def index_xml() -> str:
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    ordered = []
    if (DOCS / "sitemap-pages.xml").is_file():
        ordered.append("sitemap-pages.xml")
    if (DOCS / "sitemap-schrony-hubs.xml").is_file():
        ordered.append("sitemap-schrony-hubs.xml")
    streets = DOCS / "sitemap-schrony-streets.xml"
    if streets.is_file():
        ordered.append(streets.name)
    ordered.extend(sorted(p.name for p in DOCS.glob("sitemap-schrony-streets-*.xml")))
    points = DOCS / "sitemap-schrony-points.xml"
    if points.is_file():
        ordered.append(points.name)
    ordered.extend(sorted(p.name for p in DOCS.glob("sitemap-schrony-points-*.xml")))
    if (DOCS / "sitemap-historia.xml").is_file():
        ordered.append("sitemap-historia.xml")
    for name in ordered:
        path = DOCS / name
        parts.append("  <sitemap>")
        parts.append(f"    <loc>{SITE}/{name}</loc>")
        parts.append(f"    <lastmod>{child_lastmod(path)}</lastmod>")
        parts.append("  </sitemap>")
    parts.append("</sitemapindex>")
    return "\n".join(parts) + "\n"


def write() -> None:
    INDEX.write_text(index_xml(), encoding="utf-8")


def check() -> list[str]:
    want = index_xml()
    if not INDEX.is_file():
        return ["missing docs/sitemap.xml"]
    if INDEX.read_text(encoding="utf-8") != want:
        return ["stale docs/sitemap.xml; run python3 -I scripts/build_sitemap.py"]
    return []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if a.check:
        problems = check()
        for line in problems:
            print(line)
        if problems:
            return 1
        print("sitemap index is current")
        return 0
    write()
    print("wrote docs/sitemap.xml")
    return 0


if __name__ == "__main__":
    sys.exit(main())
