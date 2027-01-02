"""scripts/site_ai.py: llms.txt, Markdown copies, homepage freshness from meta.json."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import site_ai

DOCS = ROOT / "docs"
SITE = "https://alerty.klioba.com"


class SiteAi(unittest.TestCase):
    def test_committed_output_matches_the_generator(self):
        self.assertEqual(site_ai.check(), [])

    def test_llms_txt_lists_the_site_blog_and_languages(self):
        text = (DOCS / "llms.txt").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Alerty RCB\n"))
        self.assertIn("\n> ", text)
        self.assertIn(f"{SITE}/", text)
        self.assertIn(f"{SITE}/en/", text)
        self.assertIn(f"{SITE}/uk/", text)
        self.assertIn(f"{SITE}/blog/co-to-jest-alert-rcb/", text)
        self.assertIn(f"{SITE}/blog/alert-rcb-smog/", text)
        self.assertIn(f"{SITE}/index.md", text)
        self.assertIn("https://github.com/casper-assistant-ai/alerty-pl", text)

    def test_markdown_copies_exist(self):
        home = (DOCS / "index.md").read_text(encoding="utf-8")
        self.assertIn("# Alerty RCB", home)
        self.assertIn("Data as of / Dane z:", home)
        self.assertTrue((DOCS / "en/index.md").is_file())
        self.assertTrue((DOCS / "uk/index.md").is_file())
        article = (DOCS / "blog/co-to-jest-alert-rcb.md").read_text(encoding="utf-8")
        self.assertIn("title: Co to jest Alert RCB?", article)

    def test_visible_text_drops_script_and_style_in_any_case(self):
        self.assertEqual(site_ai.visible_text("A <SCRIPT>alert(1)</SCRIPT> B"), "A B")
        self.assertEqual(site_ai.visible_text("A <ScRiPt type='x'>x</ScRiPt> B"), "A B")
        self.assertEqual(site_ai.visible_text("A <STYLE>p{}</STYLE> B"), "A B")
        self.assertNotIn("alert", site_ai.visible_text("<script>alert(1)</script>ok"))

    def test_homepage_time_comes_from_meta_checked_at(self):
        stamp = json.loads((DOCS / "data/meta.json").read_text(encoding="utf-8"))["checked_at"]
        html = (DOCS / "index.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'<time datetime="[^"]+" data-freshness>')
        ld = json.loads((DOCS / "ld/home.jsonld").read_text(encoding="utf-8"))
        site = next(n for n in ld["@graph"] if n["@type"] == "WebSite")
        self.assertRegex(site["dateModified"], r"^\d{4}-\d{2}-\d{2}T")
        stamped = site_ai.stamp_html(html, stamp)
        self.assertIn(f'datetime="{stamp}"', stamped)


if __name__ == "__main__":
    unittest.main()
