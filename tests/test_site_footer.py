"""scripts/site_footer.py: one structured footer on every HTML page."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import site_footer

DOCS = ROOT / "docs"


class SiteFooter(unittest.TestCase):
    def test_polish_footer_has_the_new_parts(self):
        html = site_footer.footer_html("")
        self.assertIn("Strona nieoficjalna.", html)
        self.assertIn("około co 5 minut", html)
        self.assertIn("powiadomienia.html", html)
        self.assertIn("OpenStreetMap", html)
        self.assertIn("Copernicus Sentinel", html)
        self.assertIn("NASA FIRMS", html)
        self.assertIn("Kod i historia zmian", html)
        self.assertNotIn("mono", html)
        self.assertNotIn("30 minut", html)
        self.assertNotIn("zapisaną kopię", html)

    def test_committed_pages_use_the_shared_footer(self):
        samples = [
            DOCS / "index.html",
            DOCS / "en/index.html",
            DOCS / "uk/index.html",
            DOCS / "schrony.html",
            DOCS / "blog/index.html",
            DOCS / "schrony/warszawa/index.html",
            DOCS / "historia/smog/index.html",
        ]
        for path in samples:
            html = path.read_text(encoding="utf-8")
            foot = html[html.index("<footer>"):html.index("</footer>")]
            self.assertIn('class="foot-lead"', foot, path)
            self.assertIn('class="foot-credits"', foot, path)
            self.assertIn("openstreetmap.org/copyright", foot, path)
            self.assertNotIn('id="ver" class="mono"', foot, path)
            self.assertNotIn('class="mono" id="ver"', foot, path)
            self.assertNotIn("ostatnią zapisaną kopię", foot, path)
            self.assertNotIn("last saved copy", foot, path)
            self.assertNotIn("30 minut", foot, path)


if __name__ == "__main__":
    unittest.main()
