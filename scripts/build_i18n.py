#!/usr/bin/env python3
"""Pre-render the Ukrainian and English pages of alerty.klioba.com.

Polish stays at the site root. This script reads those HTML pages and the same
i18n dictionaries the JS switcher uses, then writes crawlable copies under
docs/uk/ and docs/en/ with the translated text already in the HTML. It also
puts hreflang links and language-switcher URLs on the Polish pages, writes
JSON-LD with inLanguage, and rebuilds docs/sitemap.xml.

    python3 -I scripts/build_i18n.py           # write docs/uk/, docs/en/ and the Polish SEO tags
    python3 -I scripts/build_i18n.py --check   # fail when the committed output is stale

Python 3, stdlib only. Dictionaries are read with node, which CI already has.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
LD = DOCS / "ld"
SITEMAP = DOCS / "sitemap-pages.xml"
SITE = "https://alerty.klioba.com"
LANGS = ("pl", "uk", "en")
OG_LOCALE = {"pl": "pl_PL", "uk": "uk_UA", "en": "en_GB"}
HTML_LANG = {"pl": "pl", "uk": "uk", "en": "en"}

# Indexable pages: Polish path relative to docs/, public URL path, description key.
PAGES = [
    ("index.html", "/", "title.map", "map.desc", True),
    ("historia.html", "/historia.html", "title.history", "hist.desc", True),
    ("analityka.html", "/analityka.html", "title.analytics", "ana.desc", True),
    ("schrony.html", "/schrony.html", "title.shelters", "shel.meta", True),
    ("powiadomienia.html", "/powiadomienia.html", "title.notify", "notif.meta", True),
    ("porownaj.html", "/porownaj.html", "title.compare", "cmp.desc", True),
    ("blog/index.html", "/blog/", "title.blog", "blog.lead", True),
    ("zmiany.html", "/zmiany.html", "title.changes", None, False),
    ("404.html", "/404.html", "title.missing", None, False),
]
PLACEHOLDERS = {
    "np. Gostyń, burze, syreny": "hist.qPh",
    "lub wpisz adres, np. Puławska 1, Piaseczno": "shel.addr.ph",
    "adres@przyklad.pl": "notif.mail.ph",
}
ASSET = re.compile(
    r"^(?:\.\./)*(?:fonts/|vendor/|ld/|style\.css$|manifest\.webmanifest$|"
    r"i18n(?:-[\w-]+)?\.js$|common\.js$|[\w.-]+\.js$)"
)
HREF_SRC = re.compile(r'\b(href|src)="([^"]*)"')
LD_SCRIPT = re.compile(r'<script type="application/ld\+json"(?:\s[^>]*)?>.*?</script>', re.S)
SWITCHER = re.compile(r'<nav class="langs"[^>]*>.*?</nav>', re.S)
HREFLANG_LINE = re.compile(r'\n<link rel="alternate" hreflang="[^"]+" href="[^"]+">')
CANONICAL = re.compile(r'<link rel="canonical" href="[^"]+">')
MARKED = re.compile(
    r"<([a-z0-9]+)(\s[^<>]*data-i18n=\"([^\"]+)\"[^<>]*)>([^<]*)</\1>",
)
ARIA = re.compile(r'(aria-label=")([^"]*)("([^>]*\s)?data-i18n-aria="([^"]+)")')
ARIA2 = re.compile(r'(data-i18n-aria="([^"]+)"([^>]*?)aria-label=")([^"]*)(")')
TIP = re.compile(r'(title=")([^"]*)("([^>]*\s)?data-i18n-tip="([^"]+)")')
TIP2 = re.compile(r'(data-i18n-tip="([^"]+)"([^>]*?)title=")([^"]*)(")')
PARAM = re.compile(r'data-i18n-param-(\w+)="([^"]+)"')


class I18nError(Exception):
    """A page or dictionary the generator cannot use."""


def load_i18n() -> dict[str, dict[str, str]]:
    files = ["i18n.js", *sorted(p.name for p in DOCS.glob("i18n-*.js"))]
    blob = "\n".join((DOCS / name).read_text(encoding="utf-8") for name in files)
    script = (
        "let dicts = '';\n"
        "process.stdin.setEncoding('utf8');\n"
        "process.stdin.on('data', (c) => { dicts += c; });\n"
        "process.stdin.on('end', () => {\n"
        "  const I18N = new Function(dicts + '\\n;return I18N;')();\n"
        "  process.stdout.write(JSON.stringify(I18N));\n"
        "});\n"
    )
    out = subprocess.run(
        ["node", "-e", script], input=blob, check=False, capture_output=True, text=True,
    )
    if out.returncode:
        raise I18nError(out.stderr.strip() or "node could not read the i18n dictionaries")
    data = json.loads(out.stdout)
    for code in LANGS:
        if code not in data:
            raise I18nError(f"dictionary has no {code}")
    return data


def t(dicts: dict[str, dict[str, str]], code: str, key: str, params: dict[str, str] | None = None) -> str:
    text = dicts[code].get(key) or dicts["pl"].get(key)
    if text is None:
        raise I18nError(f"{code} has no {key}")
    for name, value in (params or {}).items():
        text = text.replace("{" + name + "}", value)
    return text


def public_url(lang: str, path: str) -> str:
    if lang == "pl":
        return SITE + path
    if path == "/":
        return f"{SITE}/{lang}/"
    return f"{SITE}/{lang}{path}"


def switcher(lang: str, path: str, dicts: dict[str, dict[str, str]]) -> str:
    labels = {"pl": "PL", "en": "EN", "uk": "UK"}
    order = ("pl", "en", "uk")
    links = []
    switch_path = "/" if path == "/404.html" else path
    for code in order:
        href = public_url(code, switch_path).removeprefix(SITE) or "/"
        current = ' aria-current="true"' if code == lang else ""
        aria = html.escape(t(dicts, lang, f"lang.{code}"), quote=True)
        links.append(
            f'<a href="{html.escape(href, quote=True)}" hreflang="{code}" lang="{code}" '
            f'data-lang="{code}" aria-label="{aria}" data-i18n-aria="lang.{code}"{current}>'
            f"{labels[code]}</a>"
        )
    nav_aria = html.escape(t(dicts, lang, "nav.langs"), quote=True)
    return (
        f'<nav class="langs" aria-label="{nav_aria}" data-i18n-aria="nav.langs">'
        + "".join(links)
        + "</nav>"
    )


def hreflang_block(path: str, *, cluster: bool = True) -> str:
    codes = LANGS if cluster else ("pl",)
    lines = [
        f'<link rel="alternate" hreflang="{code}" href="{html.escape(public_url(code, path), quote=True)}">'
        for code in codes
    ]
    lines.append(
        f'<link rel="alternate" hreflang="x-default" href="{html.escape(public_url("pl", path), quote=True)}">'
    )
    return "\n".join(lines)


def set_hreflang(page: str, path: str, *, cluster: bool = True) -> str:
    page = HREFLANG_LINE.sub("", page)
    block = hreflang_block(path, cluster=cluster)
    if not CANONICAL.search(page):
        raise I18nError("page has no canonical link")
    return CANONICAL.sub(lambda m: m.group(0) + "\n" + block, page, count=1)


def set_switcher(page: str, lang: str, path: str, dicts: dict[str, dict[str, str]]) -> str:
    if not SWITCHER.search(page):
        raise I18nError("page has no language switcher")
    return SWITCHER.sub(switcher(lang, path, dicts), page, count=1)


def translate_marked(page: str, lang: str, dicts: dict[str, dict[str, str]]) -> str:
    def marked(m: re.Match[str]) -> str:
        tag, attrs, key, _old = m.group(1), m.group(2), m.group(3), m.group(4)
        params = {}
        for name, pkey in PARAM.findall(attrs):
            params[name] = t(dicts, lang, pkey)
        text = html.escape(t(dicts, lang, key, params))
        return f"<{tag}{attrs}>{text}</{tag}>"

    page = MARKED.sub(marked, page)

    def aria(m: re.Match[str]) -> str:
        return m.group(1) + html.escape(t(dicts, lang, m.group(5)), quote=True) + m.group(3)

    def aria2(m: re.Match[str]) -> str:
        return m.group(1) + html.escape(t(dicts, lang, m.group(2)), quote=True) + m.group(5)

    def tip(m: re.Match[str]) -> str:
        return m.group(1) + html.escape(t(dicts, lang, m.group(5)), quote=True) + m.group(3)

    def tip2(m: re.Match[str]) -> str:
        return m.group(1) + html.escape(t(dicts, lang, m.group(2)), quote=True) + m.group(5)

    page = ARIA.sub(aria, page)
    page = ARIA2.sub(aria2, page)
    page = TIP.sub(tip, page)
    page = TIP2.sub(tip2, page)
    for polish, key in PLACEHOLDERS.items():
        page = page.replace(f'placeholder="{polish}"', f'placeholder="{html.escape(t(dicts, lang, key), quote=True)}"')
        page = page.replace(
            f'placeholder="{html.escape(t(dicts, "pl", key), quote=True)}"',
            f'placeholder="{html.escape(t(dicts, lang, key), quote=True)}"',
        )
    return page


def ld_script(payload: str) -> str:
    """Inline JSON-LD. Escape </ so a string cannot close the script tag."""
    body = payload.strip().replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{body}\n</script>'


def set_ld(page: str, payload: str) -> str:
    tag = ld_script(payload)
    if not LD_SCRIPT.search(page):
        raise I18nError("page has no JSON-LD script")
    return LD_SCRIPT.sub(tag, page, count=1)


def deepen_assets(page: str, lang: str, *, blog: bool) -> str:
    extra = "../"

    def repl(m: re.Match[str]) -> str:
        attr, url = m.group(1), m.group(2)
        if not url or url.startswith(("http://", "https://", "data:", "/", "#", "?")):
            return m.group(0)
        path = url.split("?", 1)[0]
        if path.startswith("ld/") or path.startswith("../ld/"):
            name = path.rsplit("/", 1)[-1]
            prefix = "../../" if blog else "../"
            return f'{attr}="{prefix}ld/{lang}/{name}"'
        if ASSET.match(path):
            return f'{attr}="{extra}{url}"'
        return m.group(0)

    return HREF_SRC.sub(repl, page)


def rewrite_blog_posts(page: str) -> str:
    """Polish articles stay at /blog/<slug>/; the language index links there."""
    def repl(m: re.Match[str]) -> str:
        href = m.group(1)
        if href.endswith("/") and href not in ("./", "../", "../../") and not href.startswith(("http", "/", ".")):
            return f'href="/blog/{href}"'
        return m.group(0)

    return re.sub(r'href="([^"]+)"', repl, page)


BLOG_TIME = re.compile(
    r'(<time class="blog-date" datetime=")(\d{4}-\d{2}-\d{2})("[^>]*>)([^<]*)(</time>)'
)


def localize_blog_dates(page: str, lang: str) -> str:
    """Show the list dates in the language of the index."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_blog

    def repl(m: re.Match[str]) -> str:
        shown = html.escape(build_blog.format_date(m.group(2), lang))
        return m.group(1) + m.group(2) + m.group(3) + shown + m.group(5)

    return BLOG_TIME.sub(repl, page)


def set_head_lang(
    page: str, lang: str, path: str, title: str, desc: str, dicts: dict[str, dict[str, str]],
) -> str:
    url = public_url(lang, path)
    page = re.sub(r'<html lang="[^"]*">', f'<html lang="{HTML_LANG[lang]}">', page, count=1)
    page = re.sub(
        r"<title([^>]*)>.*?</title>",
        lambda m: f"<title{m.group(1)}>{html.escape(title)}</title>",
        page,
        count=1,
        flags=re.S,
    )
    esc_title = html.escape(title, quote=True)
    esc_desc = html.escape(desc, quote=True)
    esc_url = html.escape(url, quote=True)
    page = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{esc_desc}">', page, count=1)
    page = CANONICAL.sub(f'<link rel="canonical" href="{esc_url}">', page, count=1)
    page = set_hreflang(page, path, cluster=path != "/404.html")
    page = re.sub(r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="{esc_title}">', page, count=1)
    page = re.sub(r'<meta property="og:description" content="[^"]*">', f'<meta property="og:description" content="{esc_desc}">', page, count=1)
    page = re.sub(r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{esc_url}">', page, count=1)
    page = re.sub(
        r'<meta property="og:locale" content="[^"]*">',
        f'<meta property="og:locale" content="{OG_LOCALE[lang]}">',
        page,
        count=1,
    )
    site_name = {"pl": "Alerty RCB", "en": "RCB Alerts", "uk": "Алерти RCB"}[lang]
    if 'property="og:site_name"' in page:
        page = re.sub(
            r'<meta property="og:site_name" content="[^"]*">',
            f'<meta property="og:site_name" content="{html.escape(site_name, quote=True)}">',
            page,
            count=1,
        )
    md_href = {"pl": "/index.md", "en": "/en/index.md", "uk": "/uk/index.md"}[lang]
    if path == "/" and 'type="text/markdown"' in page:
        page = re.sub(
            r'<link rel="alternate" type="text/markdown" href="[^"]*">',
            f'<link rel="alternate" type="text/markdown" href="{md_href}">',
            page,
            count=1,
        )
    page = re.sub(r'<meta name="twitter:title" content="[^"]*">', f'<meta name="twitter:title" content="{esc_title}">', page, count=1)
    page = re.sub(
        r'<meta name="twitter:description" content="[^"]*">',
        f'<meta name="twitter:description" content="{esc_desc}">',
        page,
        count=1,
    )
    return set_switcher(page, lang, path, dicts)


def polish_page(src: str, path: str, title_key: str, desc_key: str | None, dicts: dict[str, dict[str, str]]) -> str:
    title = t(dicts, "pl", title_key)
    desc_m = re.search(r'<meta name="description" content="([^"]*)">', src)
    desc = t(dicts, "pl", desc_key) if desc_key else (html.unescape(desc_m.group(1)) if desc_m else title)
    page = set_head_lang(src, "pl", path, title, desc, dicts)
    return page


def language_page(
    src: str, lang: str, rel: str, path: str, title_key: str, desc_key: str | None,
    dicts: dict[str, dict[str, str]],
) -> str:
    title = t(dicts, lang, title_key)
    desc_m = re.search(r'<meta name="description" content="([^"]*)">', src)
    desc = t(dicts, lang, desc_key) if desc_key else (html.unescape(desc_m.group(1)) if desc_m else title)
    page = translate_marked(src, lang, dicts)
    page = set_head_lang(page, lang, path, title, desc, dicts)
    page = deepen_assets(page, lang, blog=rel == "blog/index.html")
    if rel == "blog/index.html":
        page = rewrite_blog_posts(page)
        page = localize_blog_dates(page, lang)
    return page


def ld_for(lang: str, name: str, path: str, dicts: dict[str, dict[str, str]]) -> str:
    src = LD / name
    data = json.loads(src.read_text(encoding="utf-8"))
    url = public_url(lang, path)
    home = public_url(lang, "/")
    nodes = data["@graph"] if isinstance(data.get("@graph"), list) else [data]
    if "@graph" not in data:
        data["inLanguage"] = lang
    site_name = {"pl": "Alerty RCB", "uk": "Алерти RCB", "en": "RCB Alerts"}[lang]
    for node in nodes:
        if node.get("@type") == "WebSite":
            node["url"] = url
            node["description"] = t(dicts, lang, "map.desc")
            node["name"] = site_name
            node["inLanguage"] = lang
            if "@id" in node:
                node["@id"] = f"{SITE}/#website" if lang == "pl" else f"{url}#website"
        if node.get("@type") == "Organization":
            node["name"] = "Alerty RCB"
            node["@id"] = f"{SITE}/#organization"
    items = data.get("itemListElement")
    if isinstance(items, list) and items:
        names = {
            "/historia.html": t(dicts, lang, "hist.h1") if "hist.h1" in dicts[lang] else t(dicts, lang, "tab.history"),
            "/analityka.html": t(dicts, lang, "ana.h1") if "ana.h1" in dicts[lang] else t(dicts, lang, "tab.analytics"),
            "/schrony.html": t(dicts, lang, "tab.shelters"),
            "/powiadomienia.html": t(dicts, lang, "notif.h1") if "notif.h1" in dicts[lang] else t(dicts, lang, "tab.notify"),
            "/porownaj.html": t(dicts, lang, "cmp.h1") if "cmp.h1" in dicts[lang] else t(dicts, lang, "title.compare"),
            "/blog/": t(dicts, lang, "blog.h1"),
            "/zmiany.html": t(dicts, lang, "chg.h1") if "chg.h1" in dicts[lang] else t(dicts, lang, "tab.changes"),
        }
        if items[0].get("position") == 1:
            items[0]["name"] = t(dicts, lang, "map.h1") if lang != "pl" else items[0]["name"]
            items[0]["item"] = home
        if len(items) > 1:
            items[1]["item"] = url
            if path in names:
                items[1]["name"] = names[path]
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


LD_FILES = {
    "index.html": ("home.jsonld", "/"),
    "historia.html": ("historia.jsonld", "/historia.html"),
    "analityka.html": ("analityka.jsonld", "/analityka.html"),
    "schrony.html": ("schrony.jsonld", "/schrony.html"),
    "powiadomienia.html": ("powiadomienia.jsonld", "/powiadomienia.html"),
    "porownaj.html": ("porownaj.jsonld", "/porownaj.html"),
    "blog/index.html": ("blog.jsonld", "/blog/"),
    "zmiany.html": ("zmiany.jsonld", "/zmiany.html"),
}


def git_lastmod(rel: str) -> str:
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_blog
    return build_blog.git_lastmod(rel)


def sitemap_xml() -> str:
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_blog
    return build_blog.sitemap(build_blog.load_posts())


def planned(dicts: dict[str, dict[str, str]] | None = None) -> dict[Path, str]:
    dicts = dicts or load_i18n()
    files: dict[Path, str] = {}
    for rel, path, title_key, desc_key, _indexable in PAGES:
        src = (DOCS / rel).read_text(encoding="utf-8")
        # The Polish blog index is written by scripts/build_blog.py.
        if rel != "blog/index.html":
            files[DOCS / rel] = polish_page(src, path, title_key, desc_key, dicts)
        if rel != "404.html":
            for lang in ("uk", "en"):
                files[DOCS / lang / rel] = language_page(src, lang, rel, path, title_key, desc_key, dicts)
        if rel not in LD_FILES:
            continue
        ld_name, ld_path = LD_FILES[rel]
        if ld_name != "blog.jsonld":
            pl_ld = ld_for("pl", ld_name, ld_path, dicts)
            files[LD / ld_name] = pl_ld
            files[DOCS / rel] = set_ld(files[DOCS / rel], pl_ld)
        for lang in ("uk", "en"):
            lang_ld = ld_for(lang, ld_name, ld_path, dicts)
            files[LD / lang / ld_name] = lang_ld
            files[DOCS / lang / rel] = set_ld(files[DOCS / lang / rel], lang_ld)
    files[SITEMAP] = sitemap_xml()
    sys.path.insert(0, str(ROOT / "scripts"))
    import site_ai
    stamp = site_ai.checked_at()
    for path, text in list(files.items()):
        if path.suffix in {".html", ".jsonld"}:
            files[path] = site_ai.stamp_html(text, stamp) if path.suffix == ".html" else site_ai.stamp_jsonld(text, stamp)
    return files


def refresh_index() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_sitemap
    build_sitemap.write()


def write() -> None:
    files = planned()
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    sys.path.insert(0, str(ROOT / "scripts"))
    import site_ai
    site_ai.write()
    refresh_index()


def check() -> list[str]:
    problems = []
    try:
        files = planned()
    except (I18nError, OSError, json.JSONDecodeError) as e:
        return [str(e)]
    for path, text in files.items():
        if not path.is_file():
            problems.append(f"missing {path.relative_to(ROOT)}")
        elif path.read_text(encoding="utf-8") != text:
            sys.path.insert(0, str(ROOT / "scripts"))
            import site_ai
            got = path.read_text(encoding="utf-8")
            if site_ai.freeze_freshness(got) != site_ai.freeze_freshness(text):
                problems.append(f"stale {path.relative_to(ROOT)}; run python3 -I scripts/build_i18n.py")
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_sitemap
    problems.extend(build_sitemap.check())
    for lang in ("uk", "en"):
        root = DOCS / lang
        if not root.is_dir():
            continue
        expected = {Path(rel) for rel, *_ in PAGES}
        for child in root.rglob("*.html"):
            if child.relative_to(root) not in expected:
                problems.append(f"extra {child.relative_to(ROOT)}")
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
            print("i18n pages are current")
            return 0
        write()
        sys.path.insert(0, str(ROOT / "scripts"))
        import build_sitemap
        build_sitemap.write()
        print("wrote docs/uk/, docs/en/, Polish hreflang tags and the sitemap index")
        return 0
    except I18nError as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
