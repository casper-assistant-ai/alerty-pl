#!/usr/bin/env python3
"""Build the blog of alerty.klioba.com from Markdown posts.

A content writer adds a file under blog/posts/ (and optional images under blog/images/).
This script writes the list page, one article page per post, copies the images, and
rebuilds docs/sitemap.xml so every article is listed. GitHub Pages has no build step:
commit the generated files under docs/. The Update data workflow deploys docs/.

    python3 -I scripts/build_blog.py           # write docs/blog/ and docs/sitemap.xml
    python3 -I scripts/build_blog.py --check   # fail when the committed output is stale

Python 3, stdlib only.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "blog" / "posts"
IMAGES = ROOT / "blog" / "images"
OUT = ROOT / "docs" / "blog"
SITEMAP = ROOT / "docs" / "sitemap-pages.xml"
SITE = "https://alerty.klioba.com"
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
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
FRONT = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n(.*)\Z", re.S)
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https://services.arcgisonline.com https://wayback.maptiles.arcgis.com "
    "https://gibs.earthdata.nasa.gov https://planetarycomputer.microsoft.com; "
    "connect-src 'self' https://alerty-pl-cao.polandcentral.cloudapp.azure.com "
    "https://nominatim.openstreetmap.org https://s3-us-west-2.amazonaws.com "
    "https://wayback.maptiles.arcgis.com https://planetarycomputer.microsoft.com "
    "http://127.0.0.1:8090"
)
ICON = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Crect x='3' y='3' width='26' height='26' rx='6' fill='%23c4122f'/%3E"
    "%3Crect x='11' y='11' width='10' height='10' rx='2' fill='white'/%3E%3C/svg%3E"
)
OG_IMAGE = f"{SITE}/og.png"
# zmiany.html is a technical changelog: noindex, and left out of the sitemap.
SITE_PAGES = [
    ("/", "docs/index.html"),
    ("/historia.html", "docs/historia.html"),
    ("/analityka.html", "docs/analityka.html"),
    ("/schrony.html", "docs/schrony.html"),
    ("/powiadomienia.html", "docs/powiadomienia.html"),
    ("/porownaj.html", "docs/porownaj.html"),
    ("/blog/", "docs/blog/index.html"),
]
# Ukrainian and English copies of the indexable pages (scripts/build_i18n.py).
I18N_LANGS = ("uk", "en")


def lang_url(lang: str, path: str) -> str:
    if lang == "pl":
        return SITE + path
    if path == "/":
        return f"{SITE}/{lang}/"
    return f"{SITE}/{lang}{path}"


def hreflang_links(path: str, *, cluster: bool = True) -> str:
    if cluster:
        lines = [
            f'<link rel="alternate" hreflang="{code}" href="{html.escape(lang_url(code, path), quote=True)}">'
            for code in ("pl", "uk", "en")
        ]
    else:
        lines = [f'<link rel="alternate" hreflang="pl" href="{html.escape(lang_url("pl", path), quote=True)}">']
    lines.append(
        f'<link rel="alternate" hreflang="x-default" href="{html.escape(lang_url("pl", path), quote=True)}">'
    )
    return "\n".join(lines)


def lang_switcher(path: str, *, current: str = "pl", cluster: bool = True) -> str:
    labels = {"pl": ("PL", "Polski"), "en": ("EN", "English"), "uk": ("UK", "Українська")}
    links = []
    for code in ("pl", "en", "uk"):
        if cluster:
            href = lang_url(code, path).removeprefix(SITE) or "/"
        elif code == "pl":
            href = path
        else:
            href = f"/{code}/blog/"
        mark = ' aria-current="true"' if code == current else ""
        short, aria = labels[code]
        links.append(
            f'<a href="{html.escape(href, quote=True)}" hreflang="{code}" lang="{code}" '
            f'data-lang="{code}" aria-label="{aria}" data-i18n-aria="lang.{code}"{mark}>{short}</a>'
        )
    return (
        '<nav class="langs" aria-label="Język" data-i18n-aria="nav.langs">'
        + "".join(links)
        + "</nav>"
    )
LD = ROOT / "docs" / "ld"


def ld_script(payload: str) -> str:
    """Inline JSON-LD. Escape </ so a string cannot close the script tag."""
    body = payload.strip().replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{body}\n</script>'


class BlogError(Exception):
    """A post the writer must fix."""


def parse_front(text: str, path: Path) -> tuple[dict[str, str], str]:
    m = FRONT.match(text)
    if not m:
        raise BlogError(f"{path}: missing YAML front matter between --- lines")
    meta: dict[str, str] = {}
    for raw in m.group(1).splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            raise BlogError(f"{path}: front matter line is not key: value: {raw!r}")
        key, val = line.split(":", 1)
        key, val = key.strip(), val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        meta[key] = val
    return meta, m.group(2)


def slug_of(meta: dict[str, str], path: Path) -> str:
    slug = meta.get("slug") or path.stem
    slug = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", slug)
    if not SLUG.match(slug):
        raise BlogError(f"{path}: slug {slug!r} must be lowercase letters, digits and hyphens")
    return slug


def format_date(iso: str, lang: str = "pl") -> str:
    """A calendar date for the page: 1 stycznia 2027, 1 January 2027, 1 січня 2027."""
    year, month, day = (int(part) for part in iso.split("-"))
    return f"{day} {MONTHS[lang][month - 1]} {year}"


def reading_minutes(body: str) -> int:
    words = re.findall(r"\w+", body, flags=re.U)
    return max(1, round(len(words) / 200))


def time_html(iso: str, lang: str = "pl") -> str:
    stamp = html.escape(iso, quote=True)
    return f'<time class="blog-date" datetime="{stamp}">{html.escape(format_date(iso, lang))}</time>'


def load_posts(posts_dir: Path = POSTS) -> list[dict[str, str]]:
    if not posts_dir.is_dir():
        raise BlogError(f"no posts directory: {posts_dir}")
    posts = []
    seen: dict[str, Path] = {}
    for path in sorted(posts_dir.glob("*.md")):
        meta, body = parse_front(path.read_text(encoding="utf-8"), path)
        for field in ("title", "description", "date"):
            if not meta.get(field):
                raise BlogError(f"{path}: front matter needs {field}")
        if not DATE.match(meta["date"]):
            raise BlogError(f"{path}: date must be YYYY-MM-DD")
        slug = slug_of(meta, path)
        if slug in seen:
            raise BlogError(f"{path}: slug {slug!r} already used by {seen[slug].name}")
        seen[slug] = path
        posts.append({
            "slug": slug,
            "title": meta["title"],
            "h1": meta.get("h1") or meta["title"],
            "description": meta["description"],
            "date": meta["date"],
            "body": body,
            "source": path.name,
        })
    if not posts:
        raise BlogError(f"{posts_dir}: no Markdown posts")
    posts.sort(key=lambda p: (p["date"], p["slug"]), reverse=True)
    return posts


def inline(text: str) -> str:
    """Escape HTML, then apply a small subset of Markdown inline markup."""
    parts: list[str] = []
    i = 0
    token = re.compile(
        r"!\[([^\]]*)\]\(([^)]+)\)"  # image
        r"|\[([^\]]+)\]\(([^)]+)\)"  # link
        r"|`([^`]+)`"  # code
        r"|\*\*([^*]+)\*\*"  # bold
        r"|\*([^*]+)\*"  # italic
    )
    for m in token.finditer(text):
        parts.append(html.escape(text[i:m.start()]))
        if m.group(1) is not None:
            alt, src = m.group(1), m.group(2).strip()
            parts.append(f'<img src="{html.escape(src, quote=True)}" alt="{html.escape(alt, quote=True)}">')
        elif m.group(3) is not None:
            label, href = m.group(3), m.group(4).strip()
            parts.append(f'<a href="{html.escape(href, quote=True)}">{html.escape(label)}</a>')
        elif m.group(5) is not None:
            parts.append(f"<code>{html.escape(m.group(5))}</code>")
        elif m.group(6) is not None:
            parts.append(f"<strong>{html.escape(m.group(6))}</strong>")
        else:
            parts.append(f"<em>{html.escape(m.group(7))}</em>")
        i = m.end()
    parts.append(html.escape(text[i:]))
    return "".join(parts)


def table_cells(line: str) -> list[str] | None:
    """Cells of a Markdown table row, or None when the line is not a row."""
    s = line.strip()
    if not (s.startswith("|") and s.endswith("|") and len(s) >= 2):
        return None
    return [c.strip() for c in s[1:-1].split("|")]


def table_separator(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", c.replace(" ", "")) for c in cells)


def markdown_table(header: list[str], rows: list[list[str]]) -> str:
    """A real HTML table: header cells in thead, body cells in tbody."""
    head = "".join(f"<th>{inline(c)}</th>" for c in header)
    body = "".join(
        "<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>"
        for row in rows
    )
    return (
        '<div class="blog-table"><table><thead><tr>' + head + "</tr></thead>"
        "<tbody>" + body + "</tbody></table></div>"
    )


def markdown(src: str) -> str:
    """A small Markdown subset: headings, paragraphs, lists, quotes, tables, fenced code, images."""
    lines = src.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    i = 0
    para: list[str] = []

    def flush_para() -> None:
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para.clear()

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            flush_para()
            i += 1
            block: list[str] = []
            while i < len(lines) and not lines[i].startswith("```"):
                block.append(lines[i])
                i += 1
            out.append("<pre><code>" + html.escape("\n".join(block)) + "</code></pre>")
            i += 1
            continue
        if line.strip() in ("---", "***"):
            flush_para()
            out.append("<hr>")
            i += 1
            continue
        if re.match(r"^#{1,3} ", line):
            flush_para()
            level = len(line) - len(line.lstrip("#"))
            out.append(f"<h{level}>{inline(line[level + 1:].strip())}</h{level}>")
            i += 1
            continue
        if re.match(r"^\*\*[^*]+\*\*$", line.strip()):
            flush_para()
            out.append("<p>" + inline(line.strip()) + "</p>")
            i += 1
            continue
        if re.match(r"^[-*] ", line):
            flush_para()
            items = []
            while i < len(lines) and re.match(r"^[-*] ", lines[i]):
                items.append("<li>" + inline(lines[i][2:].strip()) + "</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        if re.match(r"^\d+\. ", line):
            flush_para()
            items = []
            while i < len(lines) and re.match(r"^\d+\. ", lines[i]):
                items.append("<li>" + inline(re.sub(r"^\d+\. ", "", lines[i]).strip()) + "</li>")
                i += 1
            out.append("<ol>" + "".join(items) + "</ol>")
            continue
        if line.startswith("> "):
            flush_para()
            quote = []
            while i < len(lines) and lines[i].startswith("> "):
                quote.append(lines[i][2:])
                i += 1
            out.append("<blockquote><p>" + inline(" ".join(quote)) + "</p></blockquote>")
            continue
        header = table_cells(line)
        sep = table_cells(lines[i + 1]) if i + 1 < len(lines) else None
        if header is not None and sep is not None and table_separator(sep) and len(sep) == len(header):
            flush_para()
            i += 2
            rows: list[list[str]] = []
            while i < len(lines):
                cells = table_cells(lines[i])
                if cells is None:
                    break
                if len(cells) < len(header):
                    cells = cells + [""] * (len(header) - len(cells))
                rows.append(cells[:len(header)])
                i += 1
            out.append(markdown_table(header, rows))
            continue
        if not line.strip():
            flush_para()
            i += 1
            continue
        para.append(line.strip())
        i += 1
    flush_para()
    return "\n".join(out)


def rewrite_asset(src: str, prefix: str) -> str:
    """Point a Markdown image at the published copy under docs/blog/images/."""
    if re.match(r"^[a-z]+:", src, re.I) or src.startswith("/"):
        return src
    name = Path(src).name
    return f"{prefix}images/{name}"


def rewrite_images(html_body: str, prefix: str) -> str:
    def repl(m: re.Match[str]) -> str:
        src = html.unescape(m.group(1))
        return f'<img src="{html.escape(rewrite_asset(src, prefix), quote=True)}"'
    return re.sub(r'<img src="([^"]+)"', repl, html_body)


def rewrite_links(html_body: str, prefix: str) -> str:
    """A post names site pages as historia.html or ./ for the map; the article sits two folders down."""
    def repl(m: re.Match[str]) -> str:
        href = html.unescape(m.group(1))
        if re.match(r"^[a-z]+:", href, re.I) or href.startswith(("#", "/", "../")):
            return m.group(0)
        if href in ("./", ".", ""):
            href = prefix
        else:
            href = prefix + (href[2:] if href.startswith("./") else href)
        return f'<a href="{html.escape(href, quote=True)}"'
    return re.sub(r'<a href="([^"]+)"', repl, html_body)


def chrome(prefix: str, current: str, switcher: str) -> str:
    tabs = [
        (f"{prefix}", "tab.map", "Mapa", False),
        (f"{prefix}schrony.html", "tab.shelters", "Schrony", False),
        (f"{prefix}historia.html", "tab.history", "Historia", False),
        (f"{prefix}analityka.html", "tab.analytics", "Analityka", False),
        (f"{prefix}powiadomienia.html", "tab.notify", "Powiadomienia", False),
        (f"{prefix}blog/", "tab.blog", "Blog", current == "blog"),
        (f"{prefix}zmiany.html", "tab.changes", "Zmiany", False),
    ]
    links = []
    for href, key, label, on in tabs:
        cur = ' aria-current="page"' if on else ""
        links.append(f'    <a href="{href}"{cur} data-i18n="{key}">{label}</a>')
    nav = "\n".join(links)
    return f"""<header class="top">
  <a class="skip" href="#main" data-i18n="nav.skip">Przejdź do treści</a>
  <a class="logo" href="{prefix}"><span class="mark" aria-hidden="true"></span>Alerty RCB</a>
  <nav class="tabs" aria-label="Strony" data-i18n-aria="nav.tabs">
{nav}
  </nav>
  <a class="src mono" href="https://www.gov.pl/web/rcb/komunikaty" data-i18n="src" data-i18n-param-name="src.gov">źródło: gov.pl/web/rcb</a>
  {switcher}
</header>
<div class="strip" id="strip"><span class="state" role="status" data-i18n="strip.loading">Ładowanie…</span><span class="others"></span><span class="checked mono"></span></div>"""


def footer(prefix: str) -> str:
    return f"""<footer>
  <div class="in">
    <p><span data-i18n="foot.unofficial">Strona nieoficjalna.</span> <span data-i18n="foot.dataFrom">Dane z</span> <a href="https://www.gov.pl/web/rcb/komunikaty" data-i18n="foot.rcb">komunikatów Rządowego Centrum Bezpieczeństwa</a><span data-i18n="foot.checked">, odświeżane około co 30 minut; gdy gov.pl jest niedostępne, strona pokazuje ostatnią zapisaną kopię. Czas odczytu jest nad mapą. Nowe alerty można też dostać jako</span> <a href="{prefix}powiadomienia.html" data-i18n="foot.notify">powiadomienia</a><span data-i18n="foot.listen">. W razie zagrożenia słuchaj komunikatów służb i stosuj się do Alertów RCB w telefonie.</span></p>
    <p><span data-i18n="foot.builtBy">Stronę rozwijają i utrzymują agenci</span> <a href="https://github.github.com/gh-aw/">GitHub Agentic Workflows</a>: <a href="https://github.com/casper-assistant-ai/alerty-pl" data-i18n="foot.codeHistory">kod i historia ich pracy</a><span data-i18n="foot.mapColon">. Mapa:</span> <a href="https://github.com/ppatrzyk/polska-geojson">polska-geojson</a><span data-i18n="foot.font">, krój: IBM Plex.</span>
    <a class="mono" id="ver" href="{prefix}zmiany.html"></a></p>
  </div>
</footer>
<script src="{prefix}i18n.js" defer></script>
<script src="{prefix}i18n-blog.js" defer></script>
<script src="{prefix}common.js" defer></script>
<script src="{prefix}blog.js" defer></script>"""


def git_lastmod(rel: str) -> str:
    """The date of the last commit that touched the file; today while the file is still uncommitted."""
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", rel], cwd=ROOT, check=False, capture_output=True, text=True,
    ).stdout.strip()
    if dirty:
        return datetime.now(UTC).date().isoformat()
    logged = subprocess.run(
        ["git", "log", "-1", "--format=%cs", "--", rel], cwd=ROOT, check=False, capture_output=True, text=True,
    ).stdout.strip()
    return logged or datetime.now(UTC).date().isoformat()


def head(*, title: str, description: str, canonical: str, prefix: str, i18n_title: str | None,
         og_type: str, ld_json: str, path: str, cluster: bool = True,
         markdown_href: str | None = None) -> str:
    title_attr = f' data-i18n-title="{i18n_title}"' if i18n_title else ""
    t = html.escape(title, quote=True)
    d = html.escape(description, quote=True)
    c = html.escape(canonical, quote=True)
    alts = hreflang_links(path, cluster=cluster)
    md = ""
    if markdown_href:
        md = (
            f'<link rel="alternate" type="text/markdown" '
            f'href="{html.escape(markdown_href, quote=True)}">\n'
        )
    return f"""<!doctype html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title{title_attr}>{html.escape(title)}</title>
<meta name="description" content="{d}">
<meta name="author" content="Alerty RCB">
<link rel="canonical" href="{c}">
{alts}
<link rel="describedby" href="/llms.txt" type="text/markdown">
{md}<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
<meta property="og:url" content="{c}">
<meta property="og:image" content="{OG_IMAGE}">
<meta property="og:locale" content="pl_PL">
<meta property="og:site_name" content="Alerty RCB">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{t}">
<meta name="twitter:description" content="{d}">
<meta name="twitter:image" content="{OG_IMAGE}">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#f4f4f2" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#111213" media="(prefers-color-scheme: dark)">
<link rel="preload" href="{prefix}fonts/ibm-plex-sans-latin-400.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{prefix}style.css">
<link rel="manifest" href="{prefix}manifest.webmanifest">
<link rel="icon" href="{ICON}">
{ld_script(ld_json)}
</head>"""


def index_page(posts: list[dict[str, str]]) -> str:
    items = []
    for p in posts:
        items.append(
            f'<li lang="pl"><a href="{html.escape(p["slug"], quote=True)}/">'
            f'{time_html(p["date"])}'
            f'<span class="blog-title">{html.escape(p["h1"])}</span>'
            f'<span class="blog-desc">{html.escape(p["description"])}</span></a></li>'
        )
    listing = "\n      ".join(items)
    title = "Blog — Alerty RCB"
    desc = "Teksty o mapie Alerty RCB: czym jest strona, skąd bierze komunikaty i jak z niej korzystać."
    canonical = f"{SITE}/blog/"
    return (
        head(title=title, description=desc, canonical=canonical, prefix="../",
             i18n_title="title.blog", og_type="website", ld_json=blog_index_ld(),
             path="/blog/")
        + "\n<body>\n"
        + chrome("../", "blog", lang_switcher("/blog/"))
        + f"""
<main id="main" tabindex="-1">
  <div class="blog-index">
    <div class="page-head">
      <div>
        <h1 data-i18n="blog.h1">Blog</h1>
        <p data-i18n="blog.lead">Teksty o mapie Alerty RCB: czym jest strona, skąd bierze komunikaty i jak z niej korzystać.</p>
      </div>
    </div>
    <ol class="blog-list sheet">
      {listing}
    </ol>
  </div>
</main>
<noscript>
  <p lang="pl">Blog Alerty RCB: teksty o mapie alertów. Lista wpisów jest w HTML; do pełnego działania strony potrzebny jest JavaScript.</p>
</noscript>
"""
        + footer("../")
        + "\n</body>\n</html>\n"
    )


def article_body(post: dict[str, str]) -> str:
    """Drop a leading Markdown H1: the page already prints the heading from front matter."""
    lines = post["body"].replace("\r\n", "\n").split("\n")
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].startswith("# "):
        i += 1
        while i < len(lines) and not lines[i].strip():
            i += 1
        return "\n".join(lines[i:])
    return post["body"]


def page_title(post: dict[str, str]) -> str:
    """SEO title: a post with its own h1 already carries the full document title."""
    if post["h1"] != post["title"]:
        return post["title"]
    return f'{post["title"]} — Alerty RCB'


def article_page(post: dict[str, str]) -> str:
    prefix = "../../"
    source = article_body(post)
    body = rewrite_links(rewrite_images(markdown(source), prefix), prefix)
    minutes = reading_minutes(source)
    title = page_title(post)
    canonical = f'{SITE}/blog/{post["slug"]}/'
    return (
        head(title=title, description=post["description"], canonical=canonical, prefix=prefix,
             i18n_title=None, og_type="article", ld_json=article_ld(post),
             path=f'/blog/{post["slug"]}/', cluster=False,
             markdown_href=f'/blog/{post["slug"]}.md')
        + "\n<body>\n"
        + chrome(prefix, "blog", lang_switcher(f'/blog/{post["slug"]}/', cluster=False))
        + f"""
<main id="main" tabindex="-1">
  <article class="blog-article sheet" lang="pl">
    <header class="blog-head">
      <p class="blog-back"><a href="../" data-i18n="blog.back">Wszystkie wpisy</a></p>
      <h1>{html.escape(post["h1"])}</h1>
      <p class="blog-meta">{time_html(post["date"])}<span class="blog-read">{minutes} min czytania</span></p>
    </header>
    <div class="blog-body">
{body}
    </div>
  </article>
</main>
<noscript>
  <p lang="pl">Artykuł bloga Alerty RCB. Treść jest w HTML; mapa alertów wymaga JavaScriptu.</p>
</noscript>
"""
        + footer(prefix)
        + "\n</body>\n</html>\n"
    )


def sitemap_alts(path: str, *, cluster: bool = True) -> str:
    codes = ("pl", "uk", "en") if cluster else ("pl",)
    links = [
        f'    <xhtml:link rel="alternate" hreflang="{code}" href="{lang_url(code, path)}"/>'
        for code in codes
    ]
    links.append(f'    <xhtml:link rel="alternate" hreflang="x-default" href="{lang_url("pl", path)}"/>')
    return "\n".join(links)


def sitemap_url(path: str, lastmod: str, *, cluster: bool = True) -> str:
    langs = ("pl", *I18N_LANGS) if cluster else ("pl",)
    blocks = []
    for lang in langs:
        loc = lang_url(lang, path) if cluster else lang_url("pl", path)
        blocks.append(
            f"  <url>\n    <loc>{loc}</loc>\n    <lastmod>{lastmod}</lastmod>\n"
            f"{sitemap_alts(path, cluster=cluster)}\n  </url>"
        )
        if not cluster:
            break
    return "\n".join(blocks)


def sitemap(posts: list[dict[str, str]]) -> str:
    urls = []
    for path, rel in SITE_PAGES:
        urls.append(sitemap_url(path, git_lastmod(rel)))
    for p in posts:
        urls.append(sitemap_url(f'/blog/{p["slug"]}/', p["date"], cluster=False))
    body = "\n".join(urls)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
        '        xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        f"{body}\n"
        "</urlset>\n"
    )


def blog_index_ld() -> str:
    data = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "inLanguage": "pl",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Mapa alertów RCB", "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": "Blog", "item": f"{SITE}/blog/"},
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def plain_md(text: str) -> str:
    """Visible text of a Markdown snippet, for JSON-LD answers."""
    text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    return text.strip()


def faq_from_body(body: str) -> list[tuple[str, str]]:
    """Question/answer pairs under a ## FAQ heading: **Question** then the following lines."""
    lines = body.replace("\r\n", "\n").split("\n")
    items: list[tuple[str, str]] = []
    in_faq = False
    question: str | None = None
    answer: list[str] = []

    def flush() -> None:
        nonlocal question, answer
        if question and answer:
            items.append((question, plain_md(" ".join(answer))))
        question, answer = None, []

    for line in lines:
        if re.match(r"^## FAQ\b", line):
            in_faq = True
            continue
        if not in_faq:
            continue
        if line.startswith("## ") or line.strip() in ("---", "***"):
            flush()
            break
        m = re.match(r"^\*\*(.+?)\*\*\s*$", line.strip())
        if m:
            flush()
            question = m.group(1).strip()
            continue
        if question and line.strip():
            answer.append(line.strip())
    flush()
    return items


def article_ld(post: dict[str, str]) -> str:
    url = f'{SITE}/blog/{post["slug"]}/'
    graph: list[dict] = [
        {
            "@type": "Article",
            "headline": post["h1"],
            "description": post["description"],
            "datePublished": post["date"],
            "inLanguage": "pl",
            "mainEntityOfPage": url,
            "image": OG_IMAGE,
            "author": {"@type": "Organization", "@id": "https://alerty.klioba.com/#organization", "name": "Alerty RCB"},
            "publisher": {"@type": "Organization", "@id": "https://alerty.klioba.com/#organization", "name": "Alerty RCB"},
        },
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Mapa alertów RCB", "item": f"{SITE}/"},
                {"@type": "ListItem", "position": 2, "name": "Blog", "item": f"{SITE}/blog/"},
                {"@type": "ListItem", "position": 3, "name": post["h1"], "item": url},
            ],
        },
    ]
    faq = faq_from_body(post["body"])
    if faq:
        graph.append({
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": q,
                    "acceptedAnswer": {"@type": "Answer", "text": a},
                }
                for q, a in faq
            ],
        })
    data = {"@context": "https://schema.org", "@graph": graph}
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def planned(posts: list[dict[str, str]] | None = None) -> dict[Path, str]:
    posts = posts if posts is not None else load_posts()
    files = {
        OUT / "index.html": index_page(posts),
        SITEMAP: sitemap(posts),
        LD / "blog.jsonld": blog_index_ld(),
    }
    for p in posts:
        files[OUT / p["slug"] / "index.html"] = article_page(p)
        files[LD / f'blog-{p["slug"]}.jsonld'] = article_ld(p)
    return files


def image_targets() -> dict[Path, Path]:
    if not IMAGES.is_dir():
        return {}
    out = {}
    for src in sorted(IMAGES.iterdir()):
        if src.is_file() and not src.name.startswith("."):
            out[OUT / "images" / src.name] = src
    return out


def write(posts: list[dict[str, str]] | None = None) -> None:
    files = planned(posts)
    sys.path.insert(0, str(ROOT / "scripts"))
    import site_ai
    keep_dirs = {OUT / p["slug"] for p in (posts or load_posts())}
    if OUT.exists():
        for child in OUT.iterdir():
            if child.name == "images":
                continue
            if child.is_dir() and child not in keep_dirs:
                shutil.rmtree(child)
            elif child.is_file() and child.name != "index.html" and child.suffix != ".md":
                child.unlink()
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    img_dir = OUT / "images"
    wanted = image_targets()
    if wanted:
        img_dir.mkdir(parents=True, exist_ok=True)
        for dest, src in wanted.items():
            shutil.copy2(src, dest)
        for extra in img_dir.iterdir():
            if extra not in wanted:
                extra.unlink()
    elif img_dir.exists():
        shutil.rmtree(img_dir)
    wanted_ld = {LD / "blog.jsonld", *(LD / f'blog-{p["slug"]}.jsonld' for p in (posts or load_posts()))}
    if LD.is_dir():
        for extra in LD.glob("blog*.jsonld"):
            if extra not in wanted_ld:
                extra.unlink()
    site_ai.write()
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_sitemap
    build_sitemap.write()


def check() -> list[str]:
    problems = []
    try:
        files = planned()
    except BlogError as e:
        return [str(e)]
    for path, text in files.items():
        if not path.is_file():
            problems.append(f"missing {path.relative_to(ROOT)}")
        elif path.read_text(encoding="utf-8") != text:
            problems.append(f"stale {path.relative_to(ROOT)}; run python3 -I scripts/build_blog.py")
    if OUT.is_dir():
        expected_dirs = {Path(p["slug"]) for p in load_posts()}
        for child in OUT.iterdir():
            if child.is_dir() and child.name != "images" and Path(child.name) not in expected_dirs:
                problems.append(f"extra {child.relative_to(ROOT)}")
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_sitemap
    problems.extend(build_sitemap.check())
    for dest, src in image_targets().items():
        if not dest.is_file() or dest.read_bytes() != src.read_bytes():
            problems.append(f"stale {dest.relative_to(ROOT)}; run python3 -I scripts/build_blog.py")
    wanted_ld = {LD / "blog.jsonld", *(LD / f'blog-{p["slug"]}.jsonld' for p in load_posts())}
    if LD.is_dir():
        for extra in LD.glob("blog*.jsonld"):
            if extra not in wanted_ld:
                problems.append(f"extra {extra.relative_to(ROOT)}")
    sys.path.insert(0, str(ROOT / "scripts"))
    import site_ai
    problems.extend(site_ai.check())
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="compare committed output with a fresh build")
    a = ap.parse_args(argv)
    try:
        if a.check:
            problems = check()
            for line in problems:
                print(line)
            if problems:
                return 1
            print("blog output is current")
            return 0
        write()
        sys.path.insert(0, str(ROOT / "scripts"))
        import build_sitemap
        build_sitemap.write()
        print(f"wrote {OUT.relative_to(ROOT)}/, {SITEMAP.relative_to(ROOT)} and docs/sitemap.xml")
        return 0
    except BlogError as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
