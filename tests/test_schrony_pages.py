"""Programmatic shelter pages: parser, thin-content rules, sitemap, lazy map."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_schrony
import html_check
import pl_text

DOCS = ROOT / "docs"


class PolishCounts(unittest.TestCase):
    def test_punkt_and_komunikat_agreement(self):
        cases = {
            1: ("punkt", "komunikat"),
            2: ("punkty", "komunikaty"),
            4: ("punkty", "komunikaty"),
            5: ("punktów", "komunikatów"),
            12: ("punktów", "komunikatów"),
            14: ("punktów", "komunikatów"),
            22: ("punkty", "komunikaty"),
            24: ("punkty", "komunikaty"),
            25: ("punktów", "komunikatów"),
            112: ("punktów", "komunikatów"),
        }
        for n, (punkt, komunikat) in cases.items():
            self.assertEqual(pl_text.plural_pl(n, "punkt", "punkty", "punktów"), punkt, n)
            self.assertEqual(pl_text.plural_pl(n, "komunikat", "komunikaty", "komunikatów"), komunikat, n)
        self.assertEqual(pl_text.punkty(2), "2 punkty")
        self.assertEqual(pl_text.komunikaty(4), "4 komunikaty")
        self.assertEqual(pl_text.komunikaty(24), "24 komunikaty")


class AddressParse(unittest.TestCase):
    def test_street_names_with_numbers(self):
        cases = {
            "ul. Maja 1 7, Brzeg": ("Brzeg", "Maja 1", "7"),
            "ul. 3 Maja 6A, Gozdnica": ("Gozdnica", "3 Maja", "6A"),
            "ul. Lipca 22 35A, Nowe Miasteczko": ("Nowe Miasteczko", "Lipca 22", "35A"),
            "os. Osiedle Konstytucji 3 Maja 22, Nowa Sól": ("Nowa Sól", "Konstytucji 3 Maja", "22"),
            "pl. Wolności 24, 25, Lubomierz": ("Lubomierz", "Wolności", "24, 25"),
            "ul. Bielska 3,5,7, Opole": ("Opole", "Bielska", "3, 5, 7"),
            "53, Piotrowice Nyskie": ("Piotrowice Nyskie", "", "53"),
            "Bielsko-Biała": ("Bielsko-Biała", "", ""),
            "ul.Ibn Siny Awicenny 30, Wrocław": ("Wrocław", "Ibn Siny Awicenny", "30"),
        }
        for addr, (loc, street, num) in cases.items():
            got = build_schrony.parse_address(addr)
            self.assertEqual((got[0], got[1], got[3]), (loc, street, num), addr)

    def test_slug_ascii(self):
        self.assertEqual(build_schrony.slugify("Łódź"), "lodz")
        self.assertEqual(build_schrony.slugify("Śródmieście"), "srodmiescie")


class GeneratedPages(unittest.TestCase):
    def test_hub_and_warsaw_exist_with_inline_jsonld_and_lazy_map(self):
        hub = (DOCS / "schrony/index.html").read_text(encoding="utf-8")
        city = (DOCS / "schrony/warszawa/index.html").read_text(encoding="utf-8")
        street = (DOCS / "schrony/warszawa/ul-marszalkowska/index.html").read_text(encoding="utf-8")
        self.assertEqual(html_check.check(hub), [])
        self.assertEqual(html_check.check(city), [])
        self.assertEqual(html_check.check(street), [])
        for page in (hub, city, street):
            self.assertIn('lang="pl"', page)
            self.assertIn('rel="canonical"', page)
            self.assertIn('<script type="application/ld+json">', page)
            self.assertNotIn("leaflet.js", page)
            self.assertNotIn("leaflet.css", page)
            self.assertIn("CC BY 4.0", page)
        for page in (city, street):
            self.assertIn("schrony-map.js", page)
            self.assertIn("Pokaż mapę", page)
        self.assertIn("Schrony i punkty schronienia – Warszawa", city)
        self.assertIn("Schrony – Warszawa:", city)
        self.assertIn("/schrony/warszawa/dzielnica-mokotow/", city)

    def test_map_pages_have_points_and_the_labels_pane(self):
        # Place, district and street maps load points.json; a shelter page marks its own lat/lon.
        # schrony-map.js puts the reference tiles on pane "labels", which Leaflet only has after createPane.
        script = (DOCS / "schrony-map.js").read_text(encoding="utf-8")
        self.assertIn('createPane("labels")', script)
        self.assertIn('pane: "labels"', script)
        self.assertLess(script.index('createPane("labels")'), script.index('pane: "labels"'))
        pages = {
            "place": DOCS / "schrony/warszawa/index.html",
            "district": DOCS / "schrony/warszawa/dzielnica-mokotow/index.html",
            "street": DOCS / "schrony/warszawa/ul-marszalkowska/index.html",
        }
        for kind, path in pages.items():
            html = path.read_text(encoding="utf-8")
            self.assertIn('data-points="points.json"', html, kind)
            pts = path.with_name("points.json")
            self.assertTrue(pts.is_file(), kind)
            data = json.loads(pts.read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(data), 2, kind)
            self.assertTrue(all("lat" in p and "lon" in p for p in data), kind)
        shelter = (DOCS / "schrony/warszawa/pulawska-43-73aafb1f/index.html").read_text(encoding="utf-8")
        self.assertIn('data-points=""', shelter)
        self.assertRegex(shelter, r'data-lat="52\.\d+"')
        self.assertRegex(shelter, r'data-lon="21\.\d+"')

    def test_single_shelter_place_has_no_place_page(self):
        # a place page exists only from 2 shelters; the hub lists voivodeships
        manifest = (DOCS / "schrony/manifest.json").read_text(encoding="utf-8")
        self.assertIn('"min_place": 2', manifest)
        self.assertTrue((DOCS / "schrony/urls.json").is_file())

    def test_sitemap_index_lists_shelter_sitemaps(self):
        index = (DOCS / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("sitemap-schrony-hubs.xml", index)
        self.assertIn("sitemap-schrony-streets.xml", index)
        self.assertIn("sitemap-schrony-points-1.xml", index)
        hubs = (DOCS / "sitemap-schrony-hubs.xml").read_text(encoding="utf-8")
        self.assertIn("https://alerty.klioba.com/schrony/</loc>", hubs)
        self.assertIn("https://alerty.klioba.com/schrony/warszawa/</loc>", hubs)
        streets = (DOCS / "sitemap-schrony-streets.xml").read_text(encoding="utf-8")
        self.assertNotIn("os-chemikow-1-", streets)


class HistoryPages(unittest.TestCase):
    def test_day_pages_only_when_alerts_exist(self):
        self.assertTrue((DOCS / "historia/2026-12-30/index.html").is_file())
        self.assertFalse((DOCS / "historia/2005").exists())
        self.assertFalse((DOCS / "historia/2026-12-31").exists())
        day = (DOCS / "historia/2025-09-26/index.html").read_text(encoding="utf-8")
        self.assertIn("Trzcianka", day)
        self.assertIn("26 września 2025", day)
        self.assertEqual(html_check.check(day), [])
        self.assertIn('<script type="application/ld+json">', day)

    def test_type_day_only_on_mixed_days(self):
        # 2025-09-26 has only the Trzcianka water alert, so type+day would duplicate the day page
        self.assertFalse((DOCS / "historia/woda/2025-09-26/index.html").is_file())
        # 2026-12-30 had both drills and an air alert, so type+day pages exist
        self.assertTrue((DOCS / "historia/cwiczenia/2026-12-30/index.html").is_file())
        self.assertTrue((DOCS / "sitemap-historia.xml").is_file())
        self.assertNotIn("/historia/2005-09-26/", (DOCS / "sitemap-historia.xml").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
