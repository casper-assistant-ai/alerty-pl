"""Technical SEO files and tags: robots.txt, sitemap lastmod, canonical URLs, 404."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SITE = "https://alerty.klioba.com"


class SeoFiles(unittest.TestCase):
    def test_robots_txt(self):
        text = (DOCS / "robots.txt").read_text(encoding="utf-8")
        self.assertIn("User-agent: *", text)
        self.assertIn("Allow: /", text)
        self.assertIn("Sitemap: https://alerty.klioba.com/sitemap.xml", text)
        self.assertIn("Content-Signal: search=yes, ai-input=yes, ai-train=no", text)

    def test_sitemap_has_lastmod_and_skips_the_changelog(self):
        index = (DOCS / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("<sitemapindex", index)
        self.assertIn(f"{SITE}/sitemap-pages.xml", index)
        xml = (DOCS / "sitemap-pages.xml").read_text(encoding="utf-8")
        self.assertNotIn("zmiany.html", xml)
        self.assertIn(f"<loc>{SITE}/</loc>", xml)
        self.assertIn("<lastmod>", xml)
        self.assertIn('xmlns:xhtml="http://www.w3.org/1999/xhtml"', xml)
        self.assertIn('hreflang="x-default"', xml)
        for loc in (
            f"{SITE}/",
            f"{SITE}/uk/",
            f"{SITE}/en/",
            f"{SITE}/historia.html",
            f"{SITE}/uk/historia.html",
            f"{SITE}/en/historia.html",
            f"{SITE}/schrony.html",
            f"{SITE}/analityka.html",
            f"{SITE}/powiadomienia.html",
            f"{SITE}/porownaj.html",
            f"{SITE}/blog/",
            f"{SITE}/uk/blog/",
            f"{SITE}/en/blog/",
            f"{SITE}/blog/jak-korzystac-z-mapy-alertow/",
            f"{SITE}/blog/co-to-jest-alert-rcb/",
            f"{SITE}/blog/alert-rcb-smog/",
        ):
            self.assertIn(f"<loc>{loc}</loc>", xml)

    def test_every_page_has_canonical_og_twitter_and_manifest(self):
        pages = sorted([
            *DOCS.glob("*.html"), *DOCS.glob("blog/**/*.html"),
            *DOCS.glob("uk/**/*.html"), *DOCS.glob("en/**/*.html"),
        ])
        self.assertTrue(pages)
        for page in pages:
            html = page.read_text(encoding="utf-8")
            with self.subTest(page=str(page.relative_to(DOCS))):
                self.assertIn('rel="canonical"', html)
                self.assertIn('property="og:image"', html)
                self.assertIn('name="twitter:card"', html)
                self.assertIn('rel="manifest"', html)
                self.assertNotIn("?lang=", html.split('rel="canonical"', 1)[1][:120])

    def test_home_canonical_and_h1(self):
        html = (DOCS / "index.html").read_text(encoding="utf-8")
        self.assertIn('<link rel="canonical" href="https://alerty.klioba.com/">', html)
        self.assertIn("Alerty RCB — mapa alertów w Polsce dziś", html)
        self.assertIn("<h1", html)
        self.assertIn('type="application/ld+json"', html)
        self.assertNotIn('application/ld+json" src=', html)
        self.assertIn('hreflang="uk"', html)
        self.assertIn('hreflang="en"', html)
        self.assertIn('hreflang="x-default"', html)
        self.assertIn('<meta name="author" content="Alerty RCB">', html)
        self.assertIn('<meta property="og:site_name" content="Alerty RCB">', html)
        self.assertIn("<title data-i18n-title=\"title.map\">Alerty RCB — mapa alertów w Polsce dziś</title>", html)
        self.assertIn('rel="describedby" href="/llms.txt"', html)
        self.assertIn('rel="alternate" type="text/markdown" href="/index.md"', html)
        self.assertIn("<time datetime=", html)
        self.assertIn("data-freshness", html)
        ld = json.loads((DOCS / "ld/home.jsonld").read_text(encoding="utf-8"))
        types = [n["@type"] for n in ld["@graph"]]
        self.assertEqual(types, ["Organization", "WebSite"])
        org, site = ld["@graph"]
        self.assertEqual(org["name"], "Alerty RCB")
        self.assertEqual(site["name"], "Alerty RCB")
        self.assertEqual(site["publisher"]["@id"], org["@id"])
        self.assertGreaterEqual(len(org["sameAs"]), 2)
        self.assertIn("dateModified", site)
        text = re.sub(r"<[^>]+>", " ", html)
        words = re.findall(r"[A-Za-zĄąĆćĘęŁłŃńÓóŚśŹźŻż0-9]+", text)
        self.assertGreaterEqual(len(words), 300)

    def test_uk_home_is_pre_rendered(self):
        html = (DOCS / "uk/index.html").read_text(encoding="utf-8")
        self.assertIn('<html lang="uk">', html)
        self.assertIn('<link rel="canonical" href="https://alerty.klioba.com/uk/">', html)
        self.assertIn("Алерти RCB — мапа алертів у Польщі сьогодні", html)
        self.assertIn('hreflang="pl"', html)
        self.assertIn('property="og:locale" content="uk_UA"', html)
        ld = (DOCS / "ld/uk/home.jsonld").read_text(encoding="utf-8")
        self.assertIn('"inLanguage": "uk"', ld)
        self.assertIn('"@type": "Organization"', ld)

    def test_404_uses_a_root_base_so_nested_missing_urls_keep_assets(self):
        html = (DOCS / "404.html").read_text(encoding="utf-8")
        self.assertIn('<base href="/">', html)
        self.assertIn('href="./"', html)
        self.assertIn('href="historia.html"', html)
        self.assertIn('href="schrony.html"', html)
        self.assertIn('href="blog/"', html)

    def test_changelog_is_noindex(self):
        html = (DOCS / "zmiany.html").read_text(encoding="utf-8")
        self.assertIn('content="noindex, follow"', html)

    def test_blog_pages_do_not_load_leaflet(self):
        for page in [
            DOCS / "blog/index.html",
            DOCS / "blog/jak-korzystac-z-mapy-alertow/index.html",
            DOCS / "blog/co-to-jest-alert-rcb/index.html",
            DOCS / "blog/alert-rcb-smog/index.html",
        ]:
            html = page.read_text(encoding="utf-8")
            self.assertNotIn("leaflet.js", html.lower())
            self.assertNotIn("leaflet.css", html.lower())
            self.assertNotIn("vendor/leaflet", html.lower())

    def test_jsonld_is_inline_and_valid(self):
        pages = sorted([
            *DOCS.glob("*.html"), *DOCS.glob("blog/**/*.html"),
            *DOCS.glob("uk/**/*.html"), *DOCS.glob("en/**/*.html"),
        ])
        script = re.compile(
            r'<script type="application/ld\+json"(?P<attrs>[^>]*)>(?P<body>.*?)</script>',
            re.S,
        )
        found = 0
        for page in pages:
            html = page.read_text(encoding="utf-8")
            blocks = list(script.finditer(html))
            with self.subTest(page=str(page.relative_to(DOCS))):
                if page.name == "404.html":
                    self.assertEqual(blocks, [])
                    continue
                self.assertTrue(blocks, "page has no JSON-LD")
                for block in blocks:
                    self.assertNotIn("src=", block.group("attrs"))
                    data = json.loads(block.group("body"))
                    self.assertTrue(data.get("@type") or data.get("@graph"))
                    found += 1
        self.assertGreaterEqual(found, 26)

    def test_og_image_is_1200_by_630(self):
        data = (DOCS / "og.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        w = int.from_bytes(data[16:20], "big")
        h = int.from_bytes(data[20:24], "big")
        self.assertEqual((w, h), (1200, 630))


if __name__ == "__main__":
    unittest.main()
