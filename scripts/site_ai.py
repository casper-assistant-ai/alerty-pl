#!/usr/bin/env python3
"""AI-readiness files of alerty.klioba.com: llms.txt, Markdown copies, data freshness.

GitHub Pages cannot content-negotiate Markdown or send a Link header. This module
writes the static equivalents and stamps the homepage with the RCB data time from
docs/data/meta.json (checked_at), not the build clock.

    python3 -I scripts/site_ai.py           # write llms.txt, Markdown copies, freshness stamps
    python3 -I scripts/site_ai.py --check   # fail when the committed output is stale
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
POSTS = ROOT / "blog" / "posts"
SITE = "https://alerty.klioba.com"
ORG_ID = f"{SITE}/#organization"
SITE_ID = f"{SITE}/#website"
ORG_NAME = "Alerty RCB"
LOGO = f"{SITE}/icon.svg"
SAME_AS = (
    "https://github.com/casper-assistant-ai/alerty-pl",
    "https://www.klioba.com/",
)
SITE_NAMES = {"pl": "Alerty RCB", "en": "RCB Alerts", "uk": "Алерти RCB"}
MD_HOME = {"pl": "/index.md", "en": "/en/index.md", "uk": "/uk/index.md"}
TIME_RE = re.compile(
    r'(<time\b[^>]*\bdata-freshness\b[^>]*\bdatetime=")([^"]*)(")([^>]*>)([^<]*)(</time>)',
)
TIME_RE_FLIP = re.compile(
    r'(<time\b[^>]*\bdatetime=")([^"]*)("[^>]*\bdata-freshness\b[^>]*>)([^<]*)(</time>)',
)
DATE_MOD_RE = re.compile(r'("dateModified": ")([^"]*)(")')
MD_FRESH_RE = re.compile(r"(Data as of / Dane z: )([^\n]+)")
WARSAW = ZoneInfo("Europe/Warsaw")
PAGE_LANG = {"index.html": "pl", "en/index.html": "en", "uk/index.html": "uk"}
MONTHS = {
    "pl": (
        "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca",
        "lipca", "sierpnia", "września", "października", "listopada", "grudnia",
    ),
    "en": (
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ),
    "uk": (
        "січня", "лютого", "березня", "квітня", "травня", "червня",
        "липня", "серпня", "вересня", "жовтня", "листопада", "грудня",
    ),
}


def checked_at() -> str:
    meta = json.loads((DOCS / "data" / "meta.json").read_text(encoding="utf-8"))
    stamp = meta.get("checked_at")
    if not stamp:
        raise SystemExit("docs/data/meta.json has no checked_at")
    return stamp


def human_stamp(stamp: str, lang: str) -> str:
    """Visible homepage time: '2 stycznia 2027, 16:37' in Europe/Warsaw."""
    try:
        when = datetime.fromisoformat(stamp)
    except ValueError:
        return stamp
    if when.tzinfo is None:
        when = when.replace(tzinfo=WARSAW)
    local = when.astimezone(WARSAW)
    months = MONTHS.get(lang, MONTHS["pl"])
    clock = f"{local.hour:02d}:{local.minute:02d}"
    return f"{local.day} {months[local.month - 1]} {local.year}, {clock}"


def freeze_freshness(text: str) -> str:
    """Drop the live RCB timestamp so --check stays green after a data-only commit."""
    text = TIME_RE.sub(r"\1FRESH\3\4FRESH\6", text)
    text = TIME_RE_FLIP.sub(r"\1FRESH\3FRESH\5", text)
    text = DATE_MOD_RE.sub(r"\1FRESH\3", text)
    text = MD_FRESH_RE.sub(r"\1FRESH", text)
    return text


def stamp_html(page: str, stamp: str, lang: str = "pl") -> str:
    esc = html.escape(stamp, quote=True)
    shown = html.escape(human_stamp(stamp, lang))

    def time_sub(m: re.Match[str]) -> str:
        return f"{m.group(1)}{esc}{m.group(3)}{m.group(4)}{shown}{m.group(6)}"

    def time_flip(m: re.Match[str]) -> str:
        return f"{m.group(1)}{esc}{m.group(3)}{shown}{m.group(5)}"

    page = TIME_RE.sub(time_sub, page)
    page = TIME_RE_FLIP.sub(time_flip, page)
    page = DATE_MOD_RE.sub(rf"\g<1>{stamp}\g<3>", page)
    return page


def stamp_jsonld(payload: str, stamp: str) -> str:
    data = json.loads(payload)
    nodes = data["@graph"] if isinstance(data.get("@graph"), list) else [data]
    for node in nodes:
        if node.get("@type") in ("WebSite", "WebPage"):
            node["dateModified"] = stamp
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


class _VisibleText(HTMLParser):
    """Collect text nodes; skip script and style, including upper-case tags."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def visible_text(fragment: str) -> str:
    parser = _VisibleText()
    parser.feed(fragment)
    parser.close()
    return re.sub(r"[ \t]+", " ", " ".join(parser.parts)).strip()


def homepage_markdown(lang: str, stamp: str) -> str:
    rel = "index.html" if lang == "pl" else f"{lang}/index.html"
    page = (DOCS / rel).read_text(encoding="utf-8")
    title_m = re.search(r"<title[^>]*>(.*?)</title>", page, re.S)
    h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    desc_m = re.search(r'<meta name="description" content="([^"]*)">', page)
    title = visible_text(title_m.group(1) if title_m else SITE_NAMES[lang])
    h1 = visible_text(h1_m.group(1) if h1_m else title)
    desc = html.unescape(desc_m.group(1)) if desc_m else ""
    about = re.search(r'<section class="seo-copy"[^>]*>([\s\S]*?)</section>', page)
    body_html = about.group(1) if about else ""
    chunks: list[str] = [f"# {h1}", "", f"> {desc}", "", f"Data as of / Dane z: {stamp}", ""]
    for m in re.finditer(r"<h2[^>]*>(.*?)</h2>|<p\b[^>]*>(.*?)</p>", body_html, re.S):
        if m.group(1) is not None:
            chunks.extend([f"## {visible_text(m.group(1))}", ""])
        else:
            para = visible_text(m.group(2) or "")
            if para:
                chunks.extend([para, ""])
    home = SITE + ("/" if lang == "pl" else f"/{lang}/")
    chunks.extend([
        "## Links",
        "",
        f"- HTML: {home}",
        f"- llms.txt: {SITE}/llms.txt",
        f"- Source data: {SITE}/data/meta.json",
        f"- MCP: {SITE}/mcp",
        f"- API: {SITE}/api/v1/openapi.json",
        "",
    ])
    return "\n".join(chunks)


def post_markdown(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if not text.endswith("\n"):
        text += "\n"
    return text


def load_post_index() -> list[dict[str, str]]:
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_blog
    return build_blog.load_posts()


def llms_txt() -> str:
    posts = load_post_index()
    lines = [
        f"# {ORG_NAME}",
        "",
        "> Unofficial map of RCB alerts in Poland (Alert RCB). It shows which counties a",
        "> Government Centre for Security announcement covers, with history from 2021.",
        "> Alert texts stay as published on gov.pl. The site is not an official RCB service.",
        "> The copy of the data is checked about every 5 minutes, when gov.pl can be read.",
        "",
        "The pages are in Polish, English and Ukrainian. Interface language versions:",
        f"[Polish]({SITE}/), [English]({SITE}/en/), [Ukrainian]({SITE}/uk/).",
        "",
        "Markdown copies of the homepage and of each blog article are published at stable URLs",
        "because GitHub Pages cannot negotiate `Accept: text/markdown`.",
        "",
        "## Pages",
        "",
        f"- [Map of RCB alerts]({SITE}/): current and historical alerts on a map of Poland",
        f"- [Alert history]({SITE}/historia.html): archive of announcements since 2021",
        f"- [Analytics]({SITE}/analityka.html): counts by time, voivodeship, county and category",
        f"- [Shelters]({SITE}/schrony.html): shelter points from the State Fire Service open data",
        f"- [Notifications]({SITE}/powiadomienia.html): Telegram, e-mail and browser notices",
        f"- [Compare satellite dates]({SITE}/porownaj.html): two Wayback maps side by side",
        f"- [Blog]({SITE}/blog/): how to read the map and what an RCB alert is",
        "",
        "## Language versions",
        "",
        f"- [Polish home]({SITE}/)",
        f"- [English home]({SITE}/en/)",
        f"- [Ukrainian home]({SITE}/uk/)",
        f"- [English history]({SITE}/en/historia.html)",
        f"- [Ukrainian history]({SITE}/uk/historia.html)",
        f"- [English analytics]({SITE}/en/analityka.html)",
        f"- [Ukrainian analytics]({SITE}/uk/analityka.html)",
        f"- [English shelters]({SITE}/en/schrony.html)",
        f"- [Ukrainian shelters]({SITE}/uk/schrony.html)",
        f"- [English notifications]({SITE}/en/powiadomienia.html)",
        f"- [Ukrainian notifications]({SITE}/uk/powiadomienia.html)",
        f"- [English compare]({SITE}/en/porownaj.html)",
        f"- [Ukrainian compare]({SITE}/uk/porownaj.html)",
        f"- [English blog]({SITE}/en/blog/)",
        f"- [Ukrainian blog]({SITE}/uk/blog/)",
        "",
        "## Blog",
        "",
    ]
    for p in posts:
        lines.append(f"- [{p['h1']}]({SITE}/blog/{p['slug']}/): {p['description']}")
    lines.extend(["", "## Markdown", ""])
    lines.append(f"- [Homepage (Polish)]({SITE}/index.md)")
    lines.append(f"- [Homepage (English)]({SITE}/en/index.md)")
    lines.append(f"- [Homepage (Ukrainian)]({SITE}/uk/index.md)")
    for p in posts:
        lines.append(f"- [{p['h1']}]({SITE}/blog/{p['slug']}.md)")
    lines.extend([
        "",
        "## API",
        "",
        f"- [OpenAPI]({SITE}/api/v1/openapi.json)",
        f"- [API catalog]({SITE}/.well-known/api-catalog)",
        f"- [Current alerts]({SITE}/api/v1/alerts)",
        f"- [Archive]({SITE}/api/v1/archive)",
        f"- [Incursions]({SITE}/api/v1/incursions)",
        f"- [Shelters by city]({SITE}/api/v1/shelters?city=warszawa)",
        f"- [Nearest shelters]({SITE}/api/v1/shelters/nearest?lat=52.23&lon=21.01)",
        f"- [MCP server]({SITE}/mcp) (Streamable HTTP, read-only)",
        f"- [MCP discovery]({SITE}/.well-known/mcp.json)",
        "",
        "## Optional",
        "",
        f"- [Source repository]({SAME_AS[0]})",
        f"- [Owner site]({SAME_AS[1]})",
        "- [Official RCB announcements](https://www.gov.pl/web/rcb/komunikaty)",
        f"- [Sitemap]({SITE}/sitemap.xml)",
        "",
    ])
    return "\n".join(lines)


def planned() -> dict[Path, str]:
    stamp = checked_at()
    files: dict[Path, str] = {
        DOCS / "llms.txt": llms_txt(),
        DOCS / "index.md": homepage_markdown("pl", stamp),
        DOCS / "en" / "index.md": homepage_markdown("en", stamp),
        DOCS / "uk" / "index.md": homepage_markdown("uk", stamp),
    }
    for p in load_post_index():
        src = POSTS / p["source"]
        files[DOCS / "blog" / f"{p['slug']}.md"] = post_markdown(src)
    return files


def stamp_pages() -> dict[Path, str]:
    stamp = checked_at()
    out: dict[Path, str] = {}
    for rel in ("index.html", "uk/index.html", "en/index.html"):
        path = DOCS / rel
        out[path] = stamp_html(path.read_text(encoding="utf-8"), stamp, PAGE_LANG[rel])
    for rel in ("ld/home.jsonld", "ld/uk/home.jsonld", "ld/en/home.jsonld"):
        path = DOCS / rel
        if path.is_file():
            out[path] = stamp_jsonld(path.read_text(encoding="utf-8"), stamp)
    return out


def write() -> None:
    for path, text in stamp_pages().items():
        path.write_text(text, encoding="utf-8")
    for path, text in planned().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    wanted_md = {DOCS / "blog" / f"{p['slug']}.md" for p in load_post_index()}
    blog = DOCS / "blog"
    if blog.is_dir():
        for extra in blog.glob("*.md"):
            if extra not in wanted_md:
                extra.unlink()


def check() -> list[str]:
    problems = []
    try:
        files = planned()
        stamped = stamp_pages()
    except (OSError, json.JSONDecodeError, SystemExit) as e:
        return [str(e)]
    for path, text in {**files, **stamped}.items():
        if not path.is_file():
            problems.append(f"missing {path.relative_to(ROOT)}")
            continue
        got = path.read_text(encoding="utf-8")
        if freeze_freshness(got) != freeze_freshness(text):
            problems.append(f"stale {path.relative_to(ROOT)}; run python3 -I scripts/site_ai.py")
    wanted_md = {f"{p['slug']}.md" for p in load_post_index()}
    blog = DOCS / "blog"
    if blog.is_dir():
        for extra in blog.glob("*.md"):
            if extra.name not in wanted_md:
                problems.append(f"extra {extra.relative_to(ROOT)}")
    return problems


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
        print("llms.txt, markdown copies and freshness stamps are current")
        return 0
    write()
    print("wrote docs/llms.txt, Markdown copies and homepage freshness stamps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
