"""scripts/build_i18n.py: Ukrainian and English pages are pre-rendered from the Polish HTML."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_i18n
import html_check

SITE = "https://alerty.klioba.com"


class I18nBuild(unittest.TestCase):
    def test_committed_output_matches_the_generator(self):
        self.assertEqual(build_i18n.check(), [])

    def test_uk_and_en_copies_exist_for_every_indexable_page(self):
        for lang in ("uk", "en"):
            for rel in (
                "index.html", "historia.html", "analityka.html", "schrony.html",
                "powiadomienia.html", "porownaj.html", "blog/index.html",
            ):
                path = ROOT / "docs" / lang / rel
                with self.subTest(page=f"{lang}/{rel}"):
                    self.assertTrue(path.is_file(), path)
                    html = path.read_text(encoding="utf-8")
                    self.assertIn(f'<html lang="{lang}">', html)
                    self.assertEqual(html_check.check(html), [])

    def test_uk_home_head_and_switcher(self):
        html = (ROOT / "docs/uk/index.html").read_text(encoding="utf-8")
        self.assertIn(f'<link rel="canonical" href="{SITE}/uk/">', html)
        self.assertIn(f'<link rel="alternate" hreflang="pl" href="{SITE}/">', html)
        self.assertIn(f'<link rel="alternate" hreflang="en" href="{SITE}/en/">', html)
        self.assertIn('hreflang="x-default"', html)
        self.assertIn('href="/"', html)
        self.assertIn('href="/en/"', html)
        self.assertIn('src="../common.js"', html)
        self.assertNotIn("?lang=", html)
        self.assertNotIn('application/ld+json" src=', html)
        self.assertIn('"inLanguage": "uk"', html)

    def test_language_blog_lists_polish_posts(self):
        html = (ROOT / "docs/uk/blog/index.html").read_text(encoding="utf-8")
        self.assertIn('href="/blog/jak-korzystac-z-mapy-alertow/"', html)
        self.assertIn('href="/blog/co-to-jest-alert-rcb/"', html)
        self.assertIn('href="/blog/alert-rcb-smog/"', html)
        self.assertIn('src="../../common.js"', html)
        self.assertIn("Блог", html)
        self.assertIn('<time class="blog-date" datetime="2027-01-01">1 січня 2027</time>', html)
        en = (ROOT / "docs/en/blog/index.html").read_text(encoding="utf-8")
        self.assertIn('href="/blog/co-to-jest-alert-rcb/"', en)
        self.assertIn('href="/blog/alert-rcb-smog/"', en)
        self.assertIn('<time class="blog-date" datetime="2027-01-01">1 January 2027</time>', en)

    def test_uk_and_en_home_descriptions_are_short(self):
        uk = (ROOT / "docs/uk/index.html").read_text(encoding="utf-8")
        en = (ROOT / "docs/en/index.html").read_text(encoding="utf-8")
        uk_desc = uk.split('<meta name="description" content="', 1)[1].split('"', 1)[0]
        en_desc = en.split('<meta name="description" content="', 1)[1].split('"', 1)[0]
        self.assertLessEqual(len(uk_desc), 155)
        self.assertLessEqual(len(en_desc), 155)
        self.assertIn("алерти RCB", uk_desc)
        self.assertIn("мапа алертів у Польщі", uk_desc)
        self.assertIn("RCB alert map Poland", en_desc)


if __name__ == "__main__":
    unittest.main()
