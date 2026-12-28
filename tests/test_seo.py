"""Technical SEO files and tags: robots.txt, sitemap lastmod, canonical URLs, 404."""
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

    def test_sitemap_has_lastmod_and_skips_the_changelog(self):
        xml = (DOCS / "sitemap.xml").read_text(encoding="utf-8")
        self.assertNotIn("zmiany.html", xml)
        self.assertIn(f"<loc>{SITE}/</loc>", xml)
        self.assertIn("<lastmod>", xml)
        for loc in (
            f"{SITE}/",
            f"{SITE}/historia.html",
            f"{SITE}/schrony.html",
            f"{SITE}/analityka.html",
            f"{SITE}/powiadomienia.html",
            f"{SITE}/porownaj.html",
            f"{SITE}/blog/",
            f"{SITE}/blog/jak-korzystac-z-mapy-alertow/",
        ):
            self.assertIn(f"<loc>{loc}</loc><lastmod>", xml)

    def test_every_page_has_canonical_og_twitter_and_manifest(self):
        pages = sorted([*DOCS.glob("*.html"), *DOCS.glob("blog/**/*.html")])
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
        for page in [DOCS / "blog/index.html", DOCS / "blog/jak-korzystac-z-mapy-alertow/index.html"]:
            html = page.read_text(encoding="utf-8")
            self.assertNotIn("leaflet", html.lower())

    def test_og_image_is_1200_by_630(self):
        data = (DOCS / "og.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        w = int.from_bytes(data[16:20], "big")
        h = int.from_bytes(data[20:24], "big")
        self.assertEqual((w, h), (1200, 630))


if __name__ == "__main__":
    unittest.main()
