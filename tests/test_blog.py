"""scripts/build_blog.py: Markdown posts become the blog pages and the sitemap."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_blog
import html_check

POST = """---
title: Przykład
description: Krótki opis wpisu do testu generatora.
date: 2026-12-01
slug: przyklad
---

Akapit z [historią](historia.html) i **wytłuszczeniem**.

## Nagłówek

- jeden
- dwa
"""


class BlogBuild(unittest.TestCase):
    def test_committed_output_matches_the_generator(self):
        self.assertEqual(build_blog.check(), [])

    def test_starter_article_is_on_the_list_and_in_the_sitemap(self):
        index = (ROOT / "docs/blog/index.html").read_text(encoding="utf-8")
        article = (ROOT / "docs/blog/jak-korzystac-z-mapy-alertow/index.html").read_text(encoding="utf-8")
        sitemap = (ROOT / "docs/sitemap-pages.xml").read_text(encoding="utf-8")
        home = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        self.assertIn('href="jak-korzystac-z-mapy-alertow/"', index)
        self.assertIn("Jak korzystać z mapy alertów RCB", article)
        self.assertIn("<link rel=\"canonical\" href=\"https://alerty.klioba.com/blog/\">", index)
        self.assertIn("<link rel=\"canonical\" href=\"https://alerty.klioba.com/blog/jak-korzystac-z-mapy-alertow/\">", article)
        self.assertIn('property="og:title"', index)
        self.assertIn('property="og:url"', article)
        self.assertIn("https://alerty.klioba.com/blog/</loc>", sitemap)
        self.assertIn("https://alerty.klioba.com/blog/jak-korzystac-z-mapy-alertow/</loc>", sitemap)
        self.assertIn('href="blog/"', home)
        self.assertEqual(html_check.check(index), [])
        self.assertEqual(html_check.check(article), [])

    def test_alert_rcb_article_seo(self):
        slug = "co-to-jest-alert-rcb"
        url = f"https://alerty.klioba.com/blog/{slug}/"
        index = (ROOT / "docs/blog/index.html").read_text(encoding="utf-8")
        article = (ROOT / f"docs/blog/{slug}/index.html").read_text(encoding="utf-8")
        sitemap = (ROOT / "docs/sitemap-pages.xml").read_text(encoding="utf-8")
        ld = json.loads((ROOT / f"docs/ld/blog-{slug}.jsonld").read_text(encoding="utf-8"))
        desc = (
            "Alert RCB to bezpłatny SMS od Rządowego Centrum Bezpieczeństwa o zagrożeniu życia "
            "lub zdrowia. Sprawdź, jak działa, kto go wysyła i co zrobić po otrzymaniu."
        )
        self.assertIn(f'href="{slug}/"', index)
        self.assertIn("<title>Co to jest Alert RCB? Jak działa i co oznacza SMS</title>", article)
        self.assertLessEqual(len("Co to jest Alert RCB? Jak działa i co oznacza SMS"), 60)
        self.assertIn(f'<meta name="description" content="{desc}">', article)
        self.assertIn("<h1>Co to jest Alert RCB? Jak działa i co oznacza komunikat</h1>", article)
        self.assertIn(f'<link rel="canonical" href="{url}">', article)
        self.assertIn(f'<link rel="alternate" hreflang="pl" href="{url}">', article)
        self.assertIn(f'<link rel="alternate" hreflang="x-default" href="{url}">', article)
        self.assertNotIn('<link rel="alternate" hreflang="uk"', article)
        self.assertNotIn('<link rel="alternate" hreflang="en"', article)
        self.assertIn(f"{url}</loc>", sitemap)
        self.assertIn(f'hreflang="pl" href="{url}"', sitemap)
        self.assertIn(f'hreflang="x-default" href="{url}"', sitemap)
        types = [node["@type"] for node in ld["@graph"]]
        self.assertIn("Article", types)
        self.assertIn("FAQPage", types)
        faq = next(node for node in ld["@graph"] if node["@type"] == "FAQPage")
        self.assertEqual(len(faq["mainEntity"]), 5)
        self.assertEqual(faq["mainEntity"][0]["name"], "Co to jest Alert RCB?")
        self.assertEqual(html_check.check(article), [])
        self.assertNotIn('application/ld+json" src=', article)
        inline = article.split('<script type="application/ld+json">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(json.loads(inline)["@graph"][0]["@type"], "Article")
        self.assertIn('href="/blog/alert-rcb-smog/"', article)
        self.assertNotIn("o tym przygotujemy osobny tekst", article)

    def test_smog_article_seo(self):
        slug = "alert-rcb-smog"
        url = f"https://alerty.klioba.com/blog/{slug}/"
        index = (ROOT / "docs/blog/index.html").read_text(encoding="utf-8")
        article = (ROOT / f"docs/blog/{slug}/index.html").read_text(encoding="utf-8")
        sitemap = (ROOT / "docs/sitemap-pages.xml").read_text(encoding="utf-8")
        ld = json.loads((ROOT / f"docs/ld/blog-{slug}.jsonld").read_text(encoding="utf-8"))
        title = "Alert RCB smog — co oznacza SMS i jak się chronić"
        desc = (
            "Alert RCB smog to SMS o prognozowanym przekroczeniu 150 µg/m³ pyłu PM10. "
            "Sprawdź, kiedy RCB go wysyła, co oznacza i jak się chronić przed smogiem."
        )
        h1 = "Alert RCB smog — co oznacza i jak się zachować"
        self.assertIn(f'href="{slug}/"', index)
        self.assertIn(f"<title>{title}</title>", article)
        self.assertLessEqual(len(title), 60)
        self.assertLessEqual(len(desc), 155)
        self.assertIn(f'<meta name="description" content="{desc}">', article)
        self.assertIn(f"<h1>{h1}</h1>", article)
        self.assertIn(f'<link rel="canonical" href="{url}">', article)
        self.assertIn(f'<link rel="alternate" hreflang="pl" href="{url}">', article)
        self.assertIn(f'<link rel="alternate" hreflang="x-default" href="{url}">', article)
        self.assertNotIn('<link rel="alternate" hreflang="uk"', article)
        self.assertNotIn('<link rel="alternate" hreflang="en"', article)
        self.assertIn(f"{url}</loc>", sitemap)
        self.assertIn(f'hreflang="pl" href="{url}"', sitemap)
        self.assertIn(f'hreflang="x-default" href="{url}"', sitemap)
        types = [node["@type"] for node in ld["@graph"]]
        self.assertEqual(types, ["Article", "BreadcrumbList", "FAQPage"])
        faq = next(node for node in ld["@graph"] if node["@type"] == "FAQPage")
        self.assertEqual(
            [q["name"] for q in faq["mainEntity"]],
            [
                "Co oznacza Alert RCB smog?",
                "Kto przygotowuje alerty smogowe?",
                "Jaki jest poziom alarmowy smogu w Polsce?",
                "Czy alert smogowy oznacza zakaz wychodzenia z domu?",
                "Dlaczego dostałem alert, skoro nie mieszkam w tym powiecie?",
            ],
        )
        self.assertEqual(
            faq["mainEntity"][0]["acceptedAnswer"]["text"],
            "To SMS od Rządowego Centrum Bezpieczeństwa informujący, że w Twoim powiecie "
            "danego dnia prognozowane jest przekroczenie poziomu alarmowego pyłu PM10 "
            "(150 µg/m³). Zalecenie: unikaj aktywności na zewnątrz.",
        )
        self.assertIn('<article class="blog-article sheet"', article)
        self.assertIn('<header class="blog-head">', article)
        self.assertIn('<time class="blog-date" datetime="2027-01-01">1 stycznia 2027</time>', article)
        self.assertNotIn('class="blog-date mono"', article)
        self.assertIn('<div class="blog-table"><table>', article)
        self.assertIn("<th>Poziom</th>", article)
        self.assertIn("m.in. miast Górnego Śląska", article)
        self.assertNotIn("http://m.in", article)
        self.assertNotIn("http://powietrze.gios.gov.pl", article)
        self.assertIn('href="https://powietrze.gios.gov.pl"', article)
        self.assertEqual(html_check.check(article), [])
        self.assertNotIn('application/ld+json" src=', article)
        inline = article.split('<script type="application/ld+json">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(json.loads(inline)["@graph"][0]["@type"], "Article")

    def test_ld_script_escapes_closing_tags(self):
        tag = build_blog.ld_script('{"text": "</script>"}')
        self.assertNotIn("</script>", tag.split(">", 1)[1].rsplit("</script>", 1)[0])
        self.assertEqual(json.loads(tag.split(">", 1)[1].rsplit("</script>", 1)[0])["text"], "</script>")

    def test_markdown_and_front_matter(self):
        html = build_blog.markdown("Akapit z [historią](historia.html) i **wytłuszczeniem**.\n\n## Nagłówek\n\n- jeden\n- dwa\n")
        self.assertIn("<strong>wytłuszczeniem</strong>", html)
        self.assertIn('<a href="historia.html">historią</a>', html)
        self.assertIn("<h2>Nagłówek</h2>", html)
        self.assertIn("<li>jeden</li>", html)
        rewritten = build_blog.rewrite_links(html, "../../")
        self.assertIn('<a href="../../historia.html">', rewritten)
        faq_html = build_blog.markdown("## FAQ — pytania\n\n**Pytanie?**\nOdpowiedź z [mapą](/).\n\n---\n")
        self.assertIn("<p><strong>Pytanie?</strong></p>", faq_html)
        self.assertIn("<p>Odpowiedź z <a href=\"/\">mapą</a>.</p>", faq_html)
        self.assertIn("<hr>", faq_html)
        pairs = build_blog.faq_from_body("## FAQ — pytania\n\n**Pytanie?**\nOdpowiedź z [mapą](/).\n")
        self.assertEqual(pairs, [("Pytanie?", "Odpowiedź z mapą.")])
        table = build_blog.markdown(
            "| Poziom | Stężenie |\n| --- | --- |\n| Alarmowy | 150 µg/m³ |\n"
        )
        self.assertIn('<div class="blog-table"><table>', table)
        self.assertIn("<th>Poziom</th>", table)
        self.assertIn("<td>150 µg/m³</td>", table)
        self.assertNotIn("| Alarmowy |", table)

    def test_a_new_post_lands_in_the_sitemap(self):
        with tempfile.TemporaryDirectory() as d:
            posts = Path(d)
            (posts / "przyklad.md").write_text(POST, encoding="utf-8")
            loaded = build_blog.load_posts(posts)
            xml = build_blog.sitemap(loaded)
            self.assertIn("https://alerty.klioba.com/blog/przyklad/</loc>", xml)
            page = build_blog.article_page(loaded[0])
            self.assertIn("<title>Przykład — Alerty RCB</title>", page)
            self.assertIn('href="../../historia.html"', page)
            self.assertIn('<time class="blog-date" datetime="2026-12-01">1 grudnia 2026</time>', page)
            self.assertEqual(build_blog.format_date("2027-01-01", "en"), "1 January 2027")
            self.assertEqual(build_blog.format_date("2027-01-01", "uk"), "1 січня 2027")

    def test_bad_slug_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            posts = Path(d)
            (posts / "zly.md").write_text(POST.replace("slug: przyklad", "slug: Zly Slug"), encoding="utf-8")
            with self.assertRaises(build_blog.BlogError):
                build_blog.load_posts(posts)


if __name__ == "__main__":
    unittest.main()
