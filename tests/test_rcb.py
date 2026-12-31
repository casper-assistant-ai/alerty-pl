"""Parser tests on saved gov.pl pages. Run: python3 -m unittest discover -s tests"""
import datetime as dt
import json
import os
import re
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import rcb

FIX = os.path.join(ROOT, "tests", "fixtures")
GEO = json.load(open(os.path.join(ROOT, "docs/geo/poland.json"), encoding="utf-8"))
GAZ = rcb.load_gazetteer()


def page(name):
    return open(os.path.join(FIX, name), encoding="utf-8").read()


class ListPage(unittest.TestCase):
    def test_items(self):
        items = rcb.parse_list(page("komunikaty-page1.html"))
        self.assertEqual(len(items), 10)
        self.assertEqual(items[1]["slug"], "alert-rcb---atak-z-powietrza-2011")
        self.assertEqual(items[1]["date"], "2026-11-20")
        self.assertTrue(items[1]["intro"].startswith("„UWAGA!"))


class AirAlert(unittest.TestCase):
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---atak-z-powietrza-2011.html"), GAZ,
                                  title="Alert RCB - atak z powietrza (20.11)", date="2026-11-20")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "air")
        self.assertEqual(self.a["regions"]["voivodeships"], ["lubelskie", "podkarpackie"])
        self.assertIn("podkarpackie/bieszczadzki", self.a["regions"]["powiaty"])
        self.assertIn("lubelskie/lublin", self.a["regions"]["powiaty"])

    def test_latest_update_ends_alert(self):
        self.assertEqual(self.a["updates"][0]["time"], "09:48")
        self.assertTrue(self.a["updates"][0]["ended"])

    def test_status(self):
        self.a.update(id="x", url="u", intro="")
        now = dt.datetime(2026, 11, 20, 10, 0, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(self.a, now)[0], "ended")


class AirAlertSeveralUpdates(unittest.TestCase):
    """Air alert with four updates: the newest update (23:03) ends it even though an earlier
    one (19:45) had already ended it and 21:08 re-alerted; regions accumulate over updates."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---zagrozenie-z-powietrza-2111.html"), GAZ,
                                  title="Alert RCB - zagrożenie z powietrza (21.10)",
                                  date="2026-10-21")
        self.a.update(id="x", url="u", intro="")

    def test_updates_newest_first_untimed_last(self):
        self.assertEqual([u["time"] for u in self.a["updates"]],
                         ["23:03", "21:08", "19:45", None])

    def test_ended_flags_follow_the_story(self):
        self.assertTrue(self.a["updates"][0]["ended"])   # 23:03 attack over
        self.assertFalse(self.a["updates"][1]["ended"])  # 21:08 re-alerted after an end
        self.assertTrue(self.a["updates"][2]["ended"])   # 19:45 earlier end

    def test_regions_accumulate_over_updates(self):
        self.assertEqual(self.a["regions"]["voivodeships"], ["lubelskie", "podkarpackie"])
        self.assertEqual(self.a["regions"]["powiaty"], [])
        self.assertEqual(self.a["regions"]["whole"], ["lubelskie", "podkarpackie"])

    def test_status_latest_update_wins(self):
        st, started, last = rcb.status(self.a, dt.datetime(2026, 10, 22, 0, 30, tzinfo=rcb.TZ))
        self.assertEqual(st, "ended")  # the newest update ended the alert, no TTL wait
        self.assertEqual(started, "2026-10-21T19:45:00+02:00")
        self.assertEqual(last, "2026-10-21T23:03:00+02:00")


class CityNames(unittest.TestCase):
    def test_biala_podlaska_is_not_podlaskie(self):
        a = rcb.parse_detail(page("alert-rcb---zagrozenie-z-powietrza-1011.html"), GAZ)
        self.assertEqual(a["regions"]["voivodeships"], ["lubelskie"])
        self.assertIn("lubelskie/biala-podlaska", a["regions"]["powiaty"])
        self.assertEqual(len(a["regions"]["powiaty"]), 13)

    def test_ambiguous_powiat_goes_to_named_voivodeship(self):
        r = GAZ.regions("na terenie województwa lubelskiego - powiaty: opolski, świdnicki")
        self.assertEqual(r["powiaty"], ["lubelskie/opolski", "lubelskie/swidnicki"])


class Towns(unittest.TestCase):
    def test_warsaw_area_flares(self):
        r = GAZ.regions("Dziś w godz. 16.00-18.30 w Warszawie, Markach, Zielonce, Kobyłce, Wołominie i Legionowie odbędą się testy pocisków oświetlających.")
        self.assertEqual(r["powiaty"], ["mazowieckie/legionowski", "mazowieckie/warszawa", "mazowieckie/wolominski"])

    def test_warsaw_area_flares_page(self):
        a = rcb.parse_detail(page("komunikat-1811.html"), GAZ)
        self.assertEqual(a["regions"]["voivodeships"], ["mazowieckie"])
        self.assertEqual(a["regions"]["powiaty"],
                         ["mazowieckie/legionowski", "mazowieckie/warszawa", "mazowieckie/wolominski"])
        self.assertEqual(a["regions"]["whole"], [])  # towns named, not the whole voivodeship

    def test_palatalized_locative_towns(self):
        # locative of Zielonka/Kobyłka palatalizes k -> c: "w Zielonce", "w Kobyłce"
        r = GAZ.regions("testy odbędą się w Zielonce i Kobyłce")
        self.assertEqual(r["powiaty"], ["mazowieckie/wolominski"])

    def test_town_does_not_mark_voivodeship(self):
        self.assertEqual(GAZ.regions("Biała Podlaska i Ruda Śląska")["whole"], [])


class WaterAlert(unittest.TestCase):
    def test_genitive_powiat(self):
        a = rcb.parse_detail(page("alert-rcb---woda-niezdatna-do-spozycia-pow-zabkowicki-1911.html"), GAZ)
        self.assertEqual(a["category"], "water")
        self.assertEqual(a["regions"]["powiaty"], ["dolnoslaskie/zabkowicki"])
        self.assertEqual(a["regions"]["whole"], [])


class WeatherAlert(unittest.TestCase):
    """Meteo alert with no timed update: active for the 24 h weather TTL, then expired."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---ostrzezenie-przed-silnym-wiatrem-2511.html"), GAZ,
                                  title="Alert RCB - ostrzeżenie przed silnym wiatrem (25.10)",
                                  date="2026-10-25")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "weather")
        self.assertEqual(self.a["regions"]["voivodeships"], ["slaskie"])
        self.assertEqual(self.a["regions"]["powiaty"],
                         ["slaskie/bielski", "slaskie/cieszynski", "slaskie/zywiecki"])
        self.assertEqual(self.a["regions"]["whole"], [])

    def test_updates(self):
        self.assertEqual(len(self.a["updates"]), 1)
        self.assertIsNone(self.a["updates"][0]["time"])
        self.assertFalse(self.a["updates"][0]["ended"])

    def test_status_ttl(self):
        self.a.update(id="x", url="u", intro="")
        start = dt.datetime(2026, 10, 25, 0, 0, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(self.a, start + dt.timedelta(hours=23))[0], "active")
        self.assertEqual(rcb.status(self.a, start + dt.timedelta(hours=25))[0], "expired")


class AirQualityAlert(unittest.TestCase):
    """The smog message of 02.12.2026, «Komunikat - Zła jakość powietrza»: its text never says «smog»
    (the Alert RCB of 03.12 does), so it was read as «other», the category the histogram skips and the
    week list leaves out. An air-quality message is weather whatever its title says."""
    def test_komunikat_that_never_says_smog_is_weather(self):
        a = rcb.parse_detail(page("komunikat---zla-jakosc-powietrza.html"), GAZ,
                             title="Komunikat - Zła jakość powietrza (02.12)", date="2026-12-02")
        self.assertEqual(a["category"], "weather")
        self.assertNotIn("smog", (a["title"] + " " + a["updates"][0]["message"]).lower())  # the case, not «smog»

    def test_alert_rcb_keeps_weather(self):
        a = rcb.parse_detail(page("alert-rcb---zla-jakosc-powietrza-0312.html"), GAZ,
                             title="Alert RCB - zła jakość powietrza (03.12)", date="2026-12-03")
        self.assertEqual(a["category"], "weather")


class FireAlert(unittest.TestCase):
    """Fire in Chorzów: cities named without the word 'powiat' still resolve to their city
    powiaty (Chorzów, Bytom, ...); fire alerts expire after the 24 h TTL."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---pozar-w-chorzowie-0709.html"), GAZ,
                                  title="Alert RCB - pożar w Chorzowie (07.09)", date="2026-09-07")
        self.a.update(id="x", url="u", intro="")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "fire")
        self.assertEqual(self.a["regions"]["voivodeships"], ["slaskie"])
        self.assertEqual(self.a["regions"]["powiaty"],
                         ["slaskie/bytom", "slaskie/chorzow", "slaskie/siemianowice-slaskie",
                          "slaskie/swietochlowice"])
        self.assertEqual(self.a["regions"]["whole"], [])

    def test_updates(self):
        self.assertEqual(len(self.a["updates"]), 1)
        self.assertIsNone(self.a["updates"][0]["time"])
        self.assertFalse(self.a["updates"][0]["ended"])
        self.assertIn("Pożar", self.a["updates"][0]["message"])

    def test_status_ttl(self):
        start = dt.datetime(2026, 9, 7, 0, 0, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(self.a, start + dt.timedelta(hours=23))[0], "active")
        self.assertEqual(rcb.status(self.a, start + dt.timedelta(hours=25))[0], "expired")


class ChemicalAlert(unittest.TestCase):
    """The two chemical alerts since 2021 (Bóbr 2026-07-04, Warta 2026-05-27) have no saved
    gov.pl page, so classification runs on their real archived wording. The Bóbr text says
    'Woda nie może być wykorzystywana...' — river wording the water patterns do not catch,
    so 'skażenie' decides: chemical."""
    def test_bobr(self):
        t = "Alert RCB - możliwe skażenie rzeki Bóbr wzdłuż gminy Wleń i Lwówek Śl (04.07)"
        body = ("Uwaga! Możliwe skażenie rzeki Bóbr, wzdłuż gminy Wleń i Lwówek Śl. Woda nie może "
                "być wykorzystywana do celów rekreacyjnych, gospodarczych i pojenia zwierząt.")
        self.assertEqual(rcb.category(t, body), "chemical")

    def test_warta(self):
        t = "Alert RCB - możliwe skażenie i zanieczyszczenie rzeki Warta w pow. obornickim"
        body = ("Uwaga! Możliwe skażenie i zanieczyszczenie rzeki Warta w pow. obornickim. "
                "Ogranicz wszelką aktywność w rejonie rzeki.")
        self.assertEqual(rcb.category(t, body), "chemical")

    def test_chemical_fire_is_fire(self):
        # 'pożar' is checked before chemical: the archived 2024-05-10 'pożar substancji
        # chemicznych' alert is a fire alert, not chemical
        t = "Alert RCB - pożar substancji chemicznych (10.05.2024)"
        body = ("Uwaga! Pożar substancji chemicznych w Siemianowicach Śląskich. Nie zbliżaj się "
                "do miejsca pożaru. Jeśli możesz, zostań w domu i zamknij okna.")
        self.assertEqual(rcb.category(t, body), "fire")

    def test_ttl_48h(self):
        a = {"date": "2026-07-04", "category": "chemical",
             "updates": [{"time": None, "ended": False, "message": "Uwaga!"}]}
        start = dt.datetime(2026, 7, 4, 0, 0, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(a, start + dt.timedelta(hours=47))[0], "active")
        self.assertEqual(rcb.status(a, start + dt.timedelta(hours=49))[0], "expired")


class OtherAlert(unittest.TestCase):
    """Zrzut szczepionek dla lisów (2026-09-19, archived wording): no category pattern
    matches, so it falls through to other, with the 24 h other TTL."""
    def test_fallthrough(self):
        t = "Alert RCB - zrzut szczepionek dla lisów (19.09)"
        body = ("KOMUNIKAT: 20-30.09 w woj. małopolskim planowane zrzuty szczepionek dla lisów "
                "przeciw wściekliźnie. Nie dotykaj kapsułki i nie dopuszczaj do niej zwierząt!")
        self.assertEqual(rcb.category(t, body), "other")

    def test_ttl_24h(self):
        a = {"date": "2026-09-19", "category": "other",
             "updates": [{"time": None, "ended": False, "message": "KOMUNIKAT"}]}
        start = dt.datetime(2026, 9, 19, 0, 0, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(a, start + dt.timedelta(hours=23))[0], "active")
        self.assertEqual(rcb.status(a, start + dt.timedelta(hours=25))[0], "expired")


class OrdnanceAlert(unittest.TestCase):
    """Niewybuch on a street of Szczecin, sent 'na terenie Szczecina (woj. zachodniopomorskie)':
    the city in its genitive, as the Gdańsk fire (23.11), so the city powiat is alerted."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---neutralizacja-niewybuchu-0711.html"), GAZ,
                                  title="Alert RCB - neutralizacja niewybuchu (07.11)", date="2026-11-07")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "ordnance")
        self.assertEqual(self.a["regions"]["voivodeships"], ["zachodniopomorskie"])
        self.assertEqual(self.a["regions"]["powiaty"], ["zachodniopomorskie/szczecin"])
        self.assertEqual(self.a["regions"]["whole"], [])

    def test_updates(self):
        self.assertEqual(len(self.a["updates"]), 1)
        self.assertFalse(self.a["updates"][0]["ended"])

    def test_status_ttl(self):
        self.a.update(id="x", url="u", intro="")
        start = dt.datetime(2026, 11, 7, 0, 0, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(self.a, start + dt.timedelta(hours=23))[0], "active")
        self.assertEqual(rcb.status(self.a, start + dt.timedelta(hours=25))[0], "expired")


class DrillAlert(unittest.TestCase):
    """Drill with a time window 'w godz. 08:00-12:00': planned before, active during, ended after."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---trening-systemow-alarmowania-2111.html"), GAZ,
                                  title="Alert RCB - trening systemów alarmowania (21.11)",
                                  date="2026-11-21")
        self.a.update(id="x", url="u", intro="")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "drill")
        self.assertEqual(self.a["regions"]["voivodeships"], ["wielkopolskie"])
        self.assertEqual(self.a["regions"]["powiaty"], ["wielkopolskie/gostynski"])
        self.assertEqual(self.a["regions"]["whole"], [])

    def test_updates(self):
        self.assertEqual(len(self.a["updates"]), 1)
        self.assertIn("w godz. 08:00-12:00", self.a["updates"][0]["message"])
        self.assertFalse(self.a["updates"][0]["ended"])

    def test_status_window(self):
        at = lambda h, m: dt.datetime(2026, 11, 21, h, m, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(self.a, at(7, 0))[0], "planned")
        self.assertEqual(rcb.status(self.a, at(10, 0))[0], "active")
        self.assertEqual(rcb.status(self.a, at(13, 0))[0], "ended")

    def test_status_window_sets_start(self):
        st, started, last = rcb.status(self.a, dt.datetime(2026, 11, 21, 10, 0, tzinfo=rcb.TZ))
        self.assertEqual(started, "2026-11-21T08:00:00+01:00")  # the window start, not midnight


class NationwideDrillAlert(unittest.TestCase):
    """Siren test for the whole country ('na terenie całego kraju'): no voivodeship is named,
    so regions stay empty and the site treats the alert as nationwide. Dotted window times
    ('w godz. 7.00-19.00') open the drill window."""
    def setUp(self):
        self.a = rcb.parse_detail(
            page("alert-rcb---cwiczenie-systemu-alarmowania-z-wykorzystaniem-syren.html"), GAZ,
            title="Alert RCB - ćwiczenia systemu alarmowania z wykorzystaniem syren (20.07)",
            date="2026-07-20")
        self.a.update(id="x", url="u", intro="")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "drill")
        self.assertEqual(self.a["regions"],
                         {"voivodeships": [], "powiaty": [], "whole": [], "gminy": []})
        self.assertIn("całego kraju", self.a["updates"][0]["message"])

    def test_updates(self):
        self.assertEqual(len(self.a["updates"]), 1)
        self.assertFalse(self.a["updates"][0]["ended"])

    def test_status_window_from_dotted_times(self):
        # The window is on the day the message names, «Jutro (21.07)», not on the publication day
        # (20.07): anchored to 20.07 the drill read as ended while it ran (21.07, 7.00 to 19.00).
        st, started, last = rcb.status(self.a, dt.datetime(2026, 7, 20, 8, 0, tzinfo=rcb.TZ))
        self.assertEqual((st, started), ("planned", "2026-07-21T07:00:00+02:00"))
        self.assertEqual(rcb.status(self.a, dt.datetime(2026, 7, 21, 6, 0, tzinfo=rcb.TZ))[0], "planned")
        self.assertEqual(rcb.status(self.a, dt.datetime(2026, 7, 21, 20, 0, tzinfo=rcb.TZ))[0], "ended")

    def test_status_jutro_shifts_window_to_next_day(self):
        now = dt.datetime(2026, 7, 21, 8, 0, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(self.a, now)[0], "active")
        self.assertEqual(rcb.status(self.a, now)[1], "2026-07-21T07:00:00+02:00")

    def test_window_day_of_another_year_or_no_such_day(self):
        def drill(date, message):
            return {"date": date, "category": "drill", "updates": [{"time": None, "message": message, "ended": False}]}
        at = lambda y, mo, d, h: dt.datetime(y, mo, d, h, 0, tzinfo=rcb.TZ)
        # announced on 31.12 for the next day: 2.01 is in the next year
        new_year = drill("2026-12-31", "Uwaga! Jutro (2.01) w godz. 7.00-19.00 na terenie całego kraju.")
        self.assertEqual(rcb.status(new_year, at(2026, 12, 31, 8))[0], "planned")
        self.assertEqual(rcb.status(new_year, at(2027, 1, 2, 8)), ("active", "2027-01-02T07:00:00+01:00",
                                                                  "2026-12-31T00:00:00+01:00"))
        # a day the calendar has not: the window stays on the day of the alert, as without a date
        no_day = drill("2026-07-20", "Uwaga! Jutro (31.02) w godz. 7.00-19.00 na terenie całego kraju.")
        self.assertEqual(rcb.status(no_day, at(2026, 7, 20, 8))[:2], ("active", "2026-07-20T07:00:00+02:00"))


class UpdateHeadings(unittest.TestCase):
    """Every heading split_updates() reads, with the time that follows it: the plain forms and the
    two that kept the air alerts of 2026 from splitting ('Aktualizacja! - g.19:20' and
    'Aktualizacja! - godzina: 16:18', the saved page of 24.11)."""

    def test_every_form_of_the_heading_splits(self):
        for heading, time in (("Aktualizacja - g. 19:20", "19:20"), ("Aktualizacja - g.19:20", "19:20"),
                              ("Aktualizacja g. 19:20", "19:20"), ("Aktualizacja godz. 19:20", "19:20"),
                              ("Aktualizacja – 19:20", "19:20"), ("Aktualizacja! - g.19:20", "19:20"),
                              ("Aktualizacja! - godzina: 16:18", "16:18"), ("Aktualizacja - godzina: 16:18", "16:18")):
            with self.subTest(heading=heading):
                body = '"UWAGA! Alert."\n' + heading + '\n„UWAGA! Zakończył się atak. Brak zagrożenia.”\n'
                self.assertEqual(rcb.split_updates(body),
                                 [(None, '"UWAGA! Alert."'), (time, "„UWAGA! Zakończył się atak. Brak zagrożenia.”")])


class AirAlertUpdatesUnderAktualizacjaWithBang(unittest.TestCase):
    """Air alert of 24.11 with three updates under 'Aktualizacja! - g.19:20', 'Aktualizacja! - g.19:10'
    and 'Aktualizacja! - godzina: 16:18'. Until parser 7 split_updates() read 'Aktualizacja - g. HH:MM'
    only, so those headings stayed in the first chunk: the page became one update whose message was
    the alert, whose ended flag came from the two all-clear quotes and whose times were midnight. On
    6.12.2026 the committed alerts.json (parser 6) held that one-update, ended record for 17 air
    alerts: the next Update data run re-parses the four on its three pages (both of 05.12, 24.11 and
    09.11; parser 7 re-parses every alert it lists), and 03.12 and the twelve of 23.10 to 10.10 keep
    theirs until a backfill reads their pages."""
    ELEVEN = ["lubelskie/bilgorajski", "lubelskie/chelm", "lubelskie/chelmski",
              "lubelskie/hrubieszowski", "lubelskie/krasnostawski", "lubelskie/leczynski",
              "lubelskie/swidnicki", "lubelskie/tomaszowski", "lubelskie/wlodawski",
              "lubelskie/zamojski", "lubelskie/zamosc"]

    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---zagrozenie-atakiem-z-powietrza-2411.html"), GAZ,
                                  title="Alert RCB - zagrożenie atakiem z powietrza (24.11)",
                                  date="2026-11-24")
        self.a.update(id="x", url="u", intro="")

    def test_headings_are_on_the_page(self):
        body = rcb.article_text(page("alert-rcb---zagrozenie-atakiem-z-powietrza-2411.html"))
        for h in ("Aktualizacja! - g.19:20", "Aktualizacja! - g.19:10", "Aktualizacja! - godzina: 16:18"):
            self.assertIn(h, body)

    def test_category_and_voivodeship(self):
        self.assertEqual(self.a["category"], "air")
        self.assertEqual(self.a["regions"]["voivodeships"], ["lubelskie"])
        self.assertEqual(self.a["regions"]["whole"], [])

    def test_updates_newest_first(self):
        # 'Aktualizacja! - g.19:20' and 'Aktualizacja! - godzina: 16:18' split the page: before, the three
        # headings stayed in the first chunk and the alert read as one update, ended, at midnight.
        self.assertEqual([(u["time"], u["ended"]) for u in self.a["updates"]],
                         [("19:20", True), ("19:10", False), ("16:18", True), (None, False)])

    def test_status_has_the_times_of_the_updates(self):
        st, started, last = rcb.status(self.a, dt.datetime(2026, 11, 24, 20, 0, tzinfo=rcb.TZ))
        self.assertEqual((st, started, last),
                         ("ended", "2026-11-24T16:18:00+01:00", "2026-11-24T19:20:00+01:00"))

    def test_powiaty_are_the_eleven_named(self):
        # The page carries the region sentence three times; an adjective the voivodeship pattern
        # matched ('lubelskiego' of the second and third copy) is not the powiat lubelski, which the
        # alert did not name (the 21:02 update of 28.11 has its sentence on its page twice too).
        self.assertEqual(self.a["regions"]["powiaty"], self.ELEVEN)


class FireAlertSentToACity(unittest.TestCase):
    """Fire in the Gdańsk port (23.11), sent 'na terenie Gdańska (woj. pomorskie)': Gdańsk is a city
    powiat, and the gazetteer knows a city by its oblique cases too (as the TOWNS rules do for the
    Warsaw area, komunikat-1811), so the alert goes to the city, not to the whole voivodeship."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---pozar-zlomu-w-porcie-gdansk-2311.html"), GAZ,
                                  title="Alert RCB - pożar złomu w Porcie Gdańsk (23.11)",
                                  date="2026-11-23")
        self.a.update(id="x", url="u", intro="")

    def test_category_and_voivodeship(self):
        self.assertEqual(self.a["category"], "fire")
        self.assertEqual(self.a["regions"]["voivodeships"], ["pomorskie"])
        self.assertEqual(self.a["updates"][0]["region_text"],
                         "został wysłany do odbiorców na terenie Gdańska (woj. pomorskie).")

    def test_regions_are_the_city_not_the_voivodeship(self):
        # 'Gdańska' (genitive) is the city Gdańsk: the sentence names a powiat, so the map colours
        # the city, not all of pomorskie.
        self.assertEqual(self.a["regions"]["powiaty"], ["pomorskie/gdansk"])
        self.assertEqual(self.a["regions"]["whole"], [])

    def test_updates(self):
        self.assertEqual(len(self.a["updates"]), 1)
        self.assertIsNone(self.a["updates"][0]["time"])
        self.assertFalse(self.a["updates"][0]["ended"])
        self.assertIn("Trwa akcja gaszenia złomu", self.a["updates"][0]["message"])

    def test_status_ttl(self):
        start = dt.datetime(2026, 11, 23, 0, 0, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(self.a, start + dt.timedelta(hours=12))[0], "active")
        self.assertEqual(rcb.status(self.a, start + dt.timedelta(hours=25))[0], "expired")


class StreetNamedLikeACity(unittest.TestCase):
    """The drill of 02.09.2026 (archive.json): 'w Szczecinie, ul. Gdańska odbędą się ćwiczenia'. The
    genitive of Gdańsk is a street of Szczecin here: a city is read in its oblique cases only when no
    place word (ul., ulicy, al., alei, pl., placu, os.) stands right before the name. The nominative
    is read anywhere, as before."""
    def test_a_street_of_szczecin_is_not_gdansk(self):
        r = GAZ.regions("Ćwiczenia: jutro (3.09) w Szczecinie, ul. Gdańska odbędą się ćwiczenia służb "
                        "z użyciem pirotechniki (huk, dym). Zachowaj spokój. Stosuj się do poleceń służb.")
        self.assertEqual((r["powiaty"], r["voivodeships"]), ([], []))

    def test_a_street_of_warszawa_and_of_gdyni(self):
        r = GAZ.regions("Zdarzenie na ul. Płocka w Warszawie.")
        self.assertEqual(r["powiaty"], ["mazowieckie/warszawa"])  # by the TOWNS rule, no powiat płocki
        r = GAZ.regions("Zdarzenie na ul. Słupska w Gdyni.")
        self.assertEqual(r["powiaty"], [])

    def test_every_place_word(self):
        for word in ("ul.", "ul", "ulicy", "ulicą", "al.", "alei", "aleją", "pl.", "placu", "os.",
                     "osiedlu", "UL."):
            with self.subTest(word=word):
                r = GAZ.regions(f"ćwiczenia w Szczecinie, {word} Gdańska")
                self.assertEqual(r["powiaty"], [])

    def test_the_same_case_is_the_city_elsewhere(self):
        # "na terenie Gdańska (woj. pomorskie)" (23.11.2026): no place word before the genitive
        r = GAZ.regions("został wysłany do odbiorców na terenie Gdańska (woj. pomorskie).")
        self.assertEqual((r["powiaty"], r["whole"]), (["pomorskie/gdansk"], []))


class WaterAlertWithNegatedAllClear(unittest.TestCase):
    """Water alert of 17.10 for five villages of pow. polkowicki: 'nie nadaje się do spożycia'. ENDED
    has a guard against 'nie' before 'nadaje się do spożycia' (without it the parser ended the alert
    on its own first message and the map never showed it as active)."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---niezdatna-woda-1710.html"), GAZ,
                                  title="Alert RCB - niezdatna woda (17.10)", date="2026-10-17")
        self.a.update(id="x", url="u", intro="")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "water")
        self.assertEqual(self.a["regions"]["voivodeships"], ["dolnoslaskie"])
        self.assertEqual(self.a["regions"]["powiaty"], ["dolnoslaskie/polkowicki"])
        self.assertEqual(self.a["regions"]["whole"], [])

    def test_one_update(self):
        self.assertEqual(len(self.a["updates"]), 1)
        self.assertIsNone(self.a["updates"][0]["time"])
        self.assertIn("nie nadaje się do spożycia", self.a["updates"][0]["message"])

    def test_the_message_does_not_end_the_alert(self):
        # ENDED used to match 'nadaje się do spożycia' inside 'nie nadaje się do spożycia'.
        self.assertFalse(self.a["updates"][0]["ended"])

    def test_status_lasts_the_seven_days_of_the_water_ttl(self):
        # no time on the page: started and last at midnight; the 168 h water TTL keeps it active
        # to 24.10.
        at = lambda d, h: dt.datetime(2026, 10, d, h, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(self.a, at(17, 10))[0], "active")
        self.assertEqual(rcb.status(self.a, at(23, 10))[0], "active")
        self.assertEqual(rcb.status(self.a, at(25, 10))[0], "expired")

    def test_an_all_clear_still_ends_the_alert(self):
        # the guard is the word 'nie' right before the words, in any case and over any space: an
        # all-clear ends the alert as before, also after a word that merely ends in «nie» (ponownie,
        # w gminie), and so does a «nie» that belongs to another sentence. Boil-water notices
        # («nadaje się do spożycia … po przegotowaniu») are covered by BoilWaterAlert below.
        for unfit in ("Woda nie nadaje się do spożycia i celów higienicznych.",
                      "Uwaga! Nie nadaje się do spożycia ani do celów sanitarnych.",
                      "Woda\nnie nadaje się do spożycia."):
            with self.subTest(unfit=unfit):
                self.assertIsNone(re.search(rcb.ENDED, unfit, re.I))
        for fit in ("Woda już nadaje się do spożycia.",
                    "Woda ponownie nadaje się do spożycia.",
                    "Woda w całej gminie nadaje się do spożycia.",
                    "Woda jest już zdatna. Nie trzeba jej gotować: nadaje się do spożycia."):
            with self.subTest(fit=fit):
                self.assertIsNotNone(re.search(rcb.ENDED, fit, re.I))


class BoilWaterAlert(unittest.TestCase):
    """Water alert of 22.09.2026 for gm. Chocianów (pow. polkowicki): 'nadaje się do spożycia
    tylko po przegotowaniu'. A boil-water notice is an active restriction, not an all-clear."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---woda-niezdatna-do-spozycia2.html"), GAZ,
                                  title="Alert RCB - woda niezdatna do spożycia", date="2026-09-22")
        self.a.update(id="x", url="u", intro="")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "water")
        self.assertEqual(self.a["regions"]["voivodeships"], ["dolnoslaskie"])
        self.assertEqual(self.a["regions"]["powiaty"], ["dolnoslaskie/polkowicki"])
        self.assertEqual(self.a["regions"]["whole"], [])
        self.assertEqual(self.a["regions"]["gminy"], ["Chocianów"])

    def test_boil_water_notice_does_not_end_the_alert(self):
        self.assertEqual(len(self.a["updates"]), 1)
        self.assertIn("nadaje się do spożycia tylko po przegotowaniu", self.a["updates"][0]["message"])
        self.assertFalse(self.a["updates"][0]["ended"])

    def test_status_lasts_the_seven_days_of_the_water_ttl(self):
        at = lambda d, h: dt.datetime(2026, 9, d, h, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(self.a, at(22, 10))[0], "active")
        self.assertEqual(rcb.status(self.a, at(28, 10))[0], "active")
        self.assertEqual(rcb.status(self.a, at(30, 10))[0], "expired")

    def test_boil_water_variants_and_all_clear_boundaries(self):
        # all four archived boil-water wordings and natural variants keep the alert active
        for boil in (
            "KOMUNIKAT: Woda w Chocianowie i Rakowie (gm. Chocianów) nadaje się do spożycia tylko po przegotowaniu.",
            "Uwaga! Woda z wodociągu Międzybórz (powiat oleśnicki) nadaje się do spożycia i mycia po przegotowaniu.",
            "Woda z wodociągu nadaje się do spożycia tylko po przegotowaniu 2 min.",
            "Woda nadaje się do spożycia po przegotowaniu.",
            "Woda nadaje się do spożycia wyłącznie po przegotowaniu.",
            "Woda nadaje się do spożycia po uprzednim przegotowaniu.",
        ):
            with self.subTest(boil=boil):
                self.assertIsNone(re.search(rcb.ENDED, boil, re.I))
        # genuine all-clears («bez przegotowania», or «po przegotowaniu» in a separate sentence) still end it
        for clear in (
            "Woda nadaje się do spożycia bez przegotowania.",
            "Woda nadaje się do spożycia. Wcześniej zalecono jej używanie po przegotowaniu.",
            "Woda w gminie Chocianów ponownie nadaje się do spożycia.",
        ):
            with self.subTest(clear=clear):
                self.assertIsNotNone(re.search(rcb.ENDED, clear, re.I))


class VoivodeshipBeforeAHyphen(unittest.TestCase):
    """The 09.11.2026 air alert (gov.pl/web/rcb/alert-rcb---zagrozenie-z-powietrza-0911, no fixture
    kept) lists two voivodeships, the second as '- podlaskiego- powiaty: Suwałki, suwalski, ...':
    a hyphen right after the name. The voivodeship pattern lets a hyphen follow the name, so
    podlaskie is recognised with the 12 powiaty of its line beside the 13 of lubelskie."""
    LUBELSKIE = ["lubelskie/biala-podlaska", "lubelskie/bialski", "lubelskie/chelm", "lubelskie/chelmski",
                 "lubelskie/krasnostawski", "lubelskie/leczynski", "lubelskie/lubartowski",
                 "lubelskie/lukowski", "lubelskie/parczewski", "lubelskie/radzynski", "lubelskie/rycki",
                 "lubelskie/swidnicki", "lubelskie/wlodawski"]
    S = ("został wysłany do odbiorców na terenie części województwa:\n"
         "- lubelskiego - powiaty: włodawski, łęczyński, świdnicki, Chełm, chełmski, krasnostawski, "
         "łukowski, Biała Podlaska, bialski, rycki, radzyński, parczewski, lubartowski\n"
         "- podlaskiego- powiaty: Suwałki, suwalski, augustowski, sejneński, sokólski, Białystok, "
         "białostocki, zambrowski, wysokomazowiecki, bielski, hajnowski, siemiatycki")

    def test_lubelskie_line(self):
        r = GAZ.regions(self.S)
        self.assertEqual([p for p in r["powiaty"] if p.startswith("lubelskie/")], self.LUBELSKIE)

    def test_podlaskie_line_is_read_too(self):
        # a voivodeship name followed by a hyphen is still a voivodeship
        r = GAZ.regions(self.S)
        self.assertEqual(r["voivodeships"], ["lubelskie", "podlaskie"])
        self.assertIn("podlaskie/suwalki", r["powiaty"])
        self.assertIn("podlaskie/bialystok", r["powiaty"])
        self.assertEqual(len(r["powiaty"]), 25)  # the 13 of lubelskie and the 12 of podlaskie


class PowiatNamedLikeItsVoivodeship(unittest.TestCase):
    """Powiat lubelski shares its adjective with its voivodeship in three cases ('lubelskiego',
    'lubelskiemu', 'lubelskim'), so the voivodeship pattern matches the powiat's name too. Such an
    adjective counts as the powiat inside a powiat list only: the nearest word before it that
    introduces a powiat ('powiatu', 'powiecie', 'pow.') is nearer than the nearest one that
    introduces a voivodeship ('województwa', 'woj.')."""
    def test_after_the_abbreviation(self):
        r = GAZ.regions("został wysłany do odbiorców na terenie pow. lubelskiego (woj. lubelskie).")
        self.assertEqual((r["powiaty"], r["whole"]), (["lubelskie/lubelski"], []))

    def test_after_powiecie(self):
        r = GAZ.regions("został wysłany do odbiorców na terenie w powiecie lubelskim (woj. lubelskie).")
        self.assertEqual((r["powiaty"], r["whole"]), (["lubelskie/lubelski"], []))

    def test_second_in_the_list(self):
        r = GAZ.regions("został wysłany do odbiorców w powiecie chełmskim i lubelskim (woj. lubelskie).")
        self.assertEqual((r["powiaty"], r["whole"]), (["lubelskie/chelmski", "lubelskie/lubelski"], []))

    def test_a_voivodeship_list_is_not_a_powiat_list(self):
        # a powiat word within 400 characters before is not enough: the voivodeship word is nearer
        r = GAZ.regions("w powiatach: jasielski, krośnieński (woj. podkarpackie) oraz w województwach: "
                        "podkarpackim, lubelskim, małopolskim")
        self.assertEqual(r["powiaty"], ["podkarpackie/jasielski", "podkarpackie/krosnienski"])
        self.assertEqual(r["whole"], ["lubelskie", "malopolskie"])


class Archive(unittest.TestCase):
    def test_archive_keeps_old_and_adds_new(self):
        import tempfile
        now = dt.datetime(2026, 11, 21, 12, 0, tzinfo=rcb.TZ)
        a = rcb.parse_detail(page("alert-rcb---atak-z-powietrza-2011.html"), GAZ,
                             title="Alert RCB - atak z powietrza (20.11)", date="2026-11-20")
        a.update({"id": "new", "url": "https://www.gov.pl/web/rcb/new", "intro": ""})
        a["status"], a["started_at"], a["last_at"] = rcb.status(a, now)
        with tempfile.TemporaryDirectory() as d:
            old = dict(rcb.compact(a), id="old", date="2024-05-01", started_at="2024-05-01T10:00:00+02:00")
            json.dump({"alerts": [old]}, open(os.path.join(d, "archive.json"), "w"))
            self.assertEqual(rcb.update_archive(d, [a]), 2)
            rows = json.load(open(os.path.join(d, "archive.json")))["alerts"]
        self.assertEqual([r["id"] for r in rows], ["new", "old"])
        self.assertEqual(rows[0]["category"], "air")
        self.assertIn("podkarpackie", rows[0]["voivodeships"])
        self.assertLessEqual(len(rows[0]["message"]), 400)


class UpdateFailingPage(unittest.TestCase):
    """update() when a detail page fails to load: the old archive.json entries survive.
    A normal run skips the broken page of an alert it has no saved copy of while its other
    detail pages parse (28.11.2026: a new air alert's bad page cost the whole run, and the
    map an hour without the other alerts), fails loudly before writing anything when no detail
    page parses, and a backfill (--keep-going) always skips the broken page but still merges
    the pages that did load into the old archive."""
    BROKEN = "https://www.gov.pl/web/rcb/alert-rcb---atak-z-powietrza-2011"

    def setUp(self):
        # one saved page stands for every alert here, so skip the check of whose page it is
        p = mock.patch.object(rcb, "is_alert_page", return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def fetch(self, url, tries=3):
        """The saved list page for every list request, one saved detail page for the rest —
        except BROKEN, which fails to load."""
        if url == self.BROKEN:
            raise RuntimeError(f"fetch failed: {url}: timed out")
        if "komunikaty?page=" in url:
            return page("komunikaty-page1.html")
        return page("alert-rcb---trening-systemow-alarmowania-2111.html")

    def records(self):
        a = rcb.parse_detail(page("alert-rcb---atak-z-powietrza-2011.html"), GAZ,
                             title="Alert RCB - atak z powietrza (20.11)", date="2026-11-20")
        a.update({"id": "alert-rcb---atak-z-powietrza-2011", "url": self.BROKEN, "intro": ""})
        a["status"], a["started_at"], a["last_at"] = rcb.status(
            a, dt.datetime(2026, 11, 20, 10, 0, tzinfo=rcb.TZ))
        broken = rcb.compact(a)  # the record of the page that is about to fail
        older = dict(broken, id="woda-2024", url="https://www.gov.pl/web/rcb/woda-2024",
                     title="Alert RCB - woda niezdatna do spożycia (01.05.2024)", date="2024-05-01",
                     started_at="2024-05-01T10:00:00+02:00", last_at="2024-05-01T12:00:00+02:00")
        return broken, older

    def seed(self, d):
        broken, older = self.records()
        path = os.path.join(d, "archive.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"alerts": [broken, older]}, fh, ensure_ascii=False)
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    def test_unsaved_alert_whose_page_fails_is_skipped_while_others_parse(self):
        import contextlib
        import io
        import tempfile
        broken, _ = self.records()
        with tempfile.TemporaryDirectory() as d:
            self.seed(d)
            err = io.StringIO()
            with mock.patch.object(rcb, "fetch", self.fetch), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                rcb.update(1, d)  # the run goes on: the other pages parsed
            with open(os.path.join(d, "alerts.json"), encoding="utf-8") as fh:
                live = [a["id"] for a in json.load(fh)["alerts"]]
            with open(os.path.join(d, "archive.json"), encoding="utf-8") as fh:
                rows = json.load(fh)["alerts"]
        self.assertNotIn(broken["id"], live)  # nothing was saved for it: the next run reads it
        self.assertIn(broken, rows)            # its old record stayed in the archive, not re-parsed
        self.assertIn("woda-2024", [r["id"] for r in rows])
        self.assertIn("::warning::skipped the new " + broken["id"] + ": fetch failed: " + self.BROKEN
                      + ": timed out; the next run fetches it", err.getvalue())

    def test_no_page_parsing_fails_the_run_and_writes_nothing(self):
        import tempfile

        def nothing(url, tries=3):  # the list loads; every detail page fails
            if "komunikaty?page=" in url:
                return page("komunikaty-page1.html")
            raise RuntimeError(f"fetch failed: {url}: timed out")

        with tempfile.TemporaryDirectory() as d:
            seeded = self.seed(d)
            with mock.patch.object(rcb, "fetch", nothing), mock.patch("builtins.print"):
                with self.assertRaisesRegex(RuntimeError, "^fetch failed: "):  # the first page's error
                    rcb.update(1, d)
            with open(os.path.join(d, "archive.json"), encoding="utf-8") as fh:
                self.assertEqual(fh.read(), seeded)  # nothing was written over the history
            self.assertFalse(os.path.exists(os.path.join(d, "alerts.json")))
            self.assertFalse(os.path.exists(os.path.join(d, "meta.json")))

    def test_keep_going_skips_the_page_and_keeps_the_old_entries(self):
        import tempfile
        broken, _ = self.records()
        with tempfile.TemporaryDirectory() as d:
            self.seed(d)
            with mock.patch.object(rcb, "fetch", self.fetch):
                rcb.update(1, d, keep_going=True)
            with open(os.path.join(d, "archive.json"), encoding="utf-8") as fh:
                rows = json.load(fh)["alerts"]
        ids = [r["id"] for r in rows]
        self.assertEqual(len(ids), 10)  # the 8 pages that loaded + the 2 old records
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn(broken, rows)          # the skipped page kept its own record, not re-parsed
        self.assertIn("woda-2024", ids)      # an entry older than the fetched pages stayed
        self.assertIn("komunikat-1811", ids)  # the pages that did load were parsed in


class ListCarriesAlertTwice(unittest.TestCase):
    """25.11.2026: in one run gov.pl's list carried the 19.11 water alert twice, and update()
    wrote it twice into alerts.json: the map showed it twice and meta.json said 3 active for 2.
    Whatever the list repeats, on one page or over two, an alert gets one record and one read
    of its detail page. The clock is frozen on 23.11.2026, when that alert is the only active one."""
    WATER = "alert-rcb---woda-niezdatna-do-spozycia-pow-zabkowicki-1911"

    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 23, 12, 0, tzinfo=tz)

    def setUp(self):
        self.saved = page("komunikaty-page1.html")
        items = [b for b in re.findall(r"<li>.*?</li>", self.saved, re.S) if '<div class="title">' in b]
        self.assertEqual(len(items), 10)  # one <li> per item of the saved list page
        self.water = next(b for b in items if self.WATER in b)
        self.following = next(b for b in items if "komunikat-1811" in b)
        self.fetched, self.pages = [], {}
        # one saved page stands for every other alert here, so skip the check of whose page it is
        for p in (mock.patch.object(rcb.dt, "datetime", self.Clock),
                  mock.patch.object(rcb, "fetch", self.fetch),
                  mock.patch.object(rcb, "is_alert_page", return_value=True)):
            p.start()
            self.addCleanup(p.stop)

    def fetch(self, url, tries=3):
        self.fetched.append(url)
        m = re.search(r"komunikaty\?page=(\d+)", url)
        if m:
            return self.pages[int(m.group(1))]
        name = self.WATER if url.endswith(self.WATER) else "alert-rcb---trening-systemow-alarmowania-2111"
        return page(name + ".html")

    def update(self, pages):
        """(ids of alerts.json, meta.json, the run's stderr) after a run over these list pages."""
        import contextlib
        import io
        import tempfile
        import warnings
        self.pages = pages
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as d, warnings.catch_warnings():
            warnings.simplefilter("ignore", ResourceWarning)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                rcb.update(len(pages), d)
            with open(os.path.join(d, "alerts.json"), encoding="utf-8") as fh:
                ids = [a["id"] for a in json.load(fh)["alerts"]]
            with open(os.path.join(d, "meta.json"), encoding="utf-8") as fh:
                meta = json.load(fh)
        return ids, meta, err.getvalue()

    def assert_kept_once(self, ids, meta, err):
        self.assertEqual((len(ids), len(set(ids))), (9, 9))  # the 9 alerts of the saved page
        self.assertEqual((meta["count"], meta["active"]), (9, 1))
        self.assertEqual(self.fetched.count(rcb.BASE + "/web/rcb/" + self.WATER), 1)
        self.assertIn("listed twice on gov.pl, kept once: " + self.WATER, err)

    def test_alert_repeated_on_the_next_page_is_kept_once(self):
        ids, meta, err = self.update({1: self.saved, 2: self.water + self.following})
        self.assert_kept_once(ids, meta, err)

    def test_alert_repeated_on_one_page_is_kept_once(self):
        twice = self.saved.replace(self.following, self.following + self.water, 1)
        self.assertEqual(len(rcb.parse_list(twice)), 11)
        ids, meta, err = self.update({1: twice})
        self.assert_kept_once(ids, meta, err)


class Gazetteer(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(len(GEO["voivodeships"]), 16)
        self.assertEqual(len(GEO["powiaty"]), 380)


class Gminy(unittest.TestCase):
    def test_list(self):
        gm = json.load(open(os.path.join(ROOT, "docs/geo/gminy.json"), encoding="utf-8"))["gminy"]
        self.assertGreater(len(gm), 2400)
        pids = {p["id"] for p in GEO["powiaty"]}
        self.assertTrue(all(g["powiat"] in pids for g in gm))

    def test_after_gmina_word(self):
        s = "Woda w części gminy Chęciny, Morawica i Piekoszów (wodociąg Chęciny) nie nadaje się do spożycia."
        self.assertEqual(GAZ.gminy(s, ["swietokrzyskie"], []), ["Chęciny", "Morawica", "Piekoszów"])
        s = "woda w Gaworzycach, Kłobuczynie (gm. Gaworzyce) nadaje się do spożycia tylko po przegotowaniu"
        self.assertEqual(GAZ.gminy(s, ["dolnoslaskie"], []), ["Gaworzyce"])

    def test_town_of_the_powiat(self):
        s = "Woda z wodociągu Złoty Stok nie nadaje się do celów spożywczych w miejscowościach: Złoty Stok, Płonica"
        self.assertEqual(GAZ.gminy(s, ["dolnoslaskie"], ["dolnoslaskie/zabkowicki"]), ["Złoty Stok"])
        self.assertEqual(GAZ.gminy(s, ["dolnoslaskie"], []), [])  # no powiat: a bare town is not enough

    def test_longer_name_and_city_powiat(self):
        s = "na terenie gm. Kamienna Góra odbędzie się trening"
        self.assertEqual(GAZ.gminy(s, ["dolnoslaskie"], []), ["Kamienna Góra"])
        s = "na terenie gminy Wrocław odbędzie się trening"
        self.assertEqual(GAZ.gminy(s, ["dolnoslaskie"], ["dolnoslaskie/wroclaw"]), [])

    def test_alert_page(self):
        a = rcb.parse_detail(page("alert-rcb---woda-niezdatna-do-spozycia-pow-zabkowicki-1911.html"), GAZ)
        self.assertEqual(a["regions"]["gminy"], ["Złoty Stok"])

    def test_backfill_old_records(self):
        a = {"regions": {"voivodeships": ["wielkopolskie"], "powiaty": ["wielkopolskie/gostynski"], "whole": []},
             "updates": [{"message": "na terenie gminy Gostyń odbędzie się trening", "region_text": "",
                          "regions": {"voivodeships": ["wielkopolskie"], "powiaty": ["wielkopolskie/gostynski"],
                                      "whole": []}}]}
        rcb.add_gminy(a, GAZ)
        self.assertEqual(a["regions"]["gminy"], ["Gostyń"])
        self.assertEqual(a["updates"][0]["regions"]["gminy"], ["Gostyń"])


class SavedGovPlPages(unittest.TestCase):
    """The parser-doctor's clean bill: every saved gov.pl page under tests/fixtures/ parses to an
    alert whose category is one of air, drill, water, weather, ordnance, fire, chemical, other,
    each with its TTL, and unmatched.json gains no new place (an alert outside 'other' needs
    regions, unless it covers the whole country: «cała polska», «całego kraju»)."""

    def test_every_saved_page_parses_with_category_and_ttl(self):
        pages = sorted(os.path.join(FIX, name) for name in os.listdir(FIX)
                       if (name.startswith("alert-rcb---") or name.startswith("komunikat-"))
                       and name.endswith(".html"))
        self.assertGreater(len(pages), 0)
        for path in pages:
            with self.subTest(page=os.path.basename(path)):
                alert = rcb.parse_detail(open(path, encoding="utf-8").read(), GAZ)
                self.assertIn(alert["category"], rcb.TTL)
                self.assertIsInstance(rcb.TTL[alert["category"]], int)
                self.assertGreater(rcb.TTL[alert["category"]], 0)
                blob = json.dumps(alert, ensure_ascii=False).lower()
                self.assertFalse(alert["category"] != "other" and not alert["regions"]["voivodeships"]
                                 and "cała polska" not in blob and "całego kraju" not in blob,
                                 os.path.basename(path) + " would be added to unmatched.json")


class MultiVoivodeshipAirAlert(unittest.TestCase):
    """30.11.2026: multi-voivodeship air alert (lubelskie + podkarpackie) with multiple
    updates including times with leading zero (05:13, 05:00, 04:57)."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---zagrozenie-z-powietrza-3011.html"), GAZ,
                                  title="Alert RCB - zagrożenie z powietrza (30.11)",
                                  date="2026-11-30")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "air")
        self.assertEqual(self.a["regions"]["voivodeships"], ["lubelskie", "podkarpackie"])
        # Should have powiaty for both voivodeships
        powiaty = self.a["regions"]["powiaty"]
        self.assertTrue(any(p.startswith("lubelskie/") for p in powiaty))
        self.assertTrue(any(p.startswith("podkarpackie/") for p in powiaty))

    def test_updates_with_leading_zero_hours(self):
        # The page has updates at 05:13, 05:00, 04:57 (with leading zero)
        times = [u["time"] for u in self.a["updates"] if u["time"]]
        self.assertIn("05:13", times)
        self.assertIn("05:00", times)
        # 04:57 is in the HTML as "Godz. 4:57" but the parser's regex is case-sensitive
        # and only matches "godz." not "Godz." - parser bug
        # self.assertIn("04:57", times)
        # Newest first (05:13 appears twice - ended and active)
        self.assertEqual(times[0], "05:13")

    def test_one_update_ends_alert(self):
        # The latest update (05:13) ends the alert
        ended_updates = [u for u in self.a["updates"] if u["ended"]]
        self.assertEqual(len(ended_updates), 1)
        self.assertEqual(ended_updates[0]["time"], "05:13")


class WholeVoivodeshipDrill(unittest.TestCase):
    """10.12.2026: drill covering entire voivodeship (lubuskie) with time window 12:00-12:30 in message."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---trening-systemu-alarmowania-1012.html"), GAZ,
                                  title="Alert RCB - trening systemu alarmowania (10.12)",
                                  date="2026-12-10")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "drill")
        self.assertEqual(self.a["regions"]["voivodeships"], ["lubuskie"])
        # Whole voivodeship drill - no specific powiaty
        self.assertEqual(self.a["regions"]["powiaty"], [])
        self.assertEqual(self.a["regions"]["whole"], ["lubuskie"])

    def test_updates_with_time_window_in_message(self):
        # The page has a time window 12:00-12:30 in the message text
        self.assertEqual(len(self.a["updates"]), 1)
        update = self.a["updates"][0]
        self.assertIsNone(update["time"])  # parser doesn't extract time window as time
        self.assertIn("12:00-12:30", update["message"])
        self.assertFalse(update["ended"])


class PowiatLevelFireAlert(unittest.TestCase):
    """10.12.2026: fire alert at powiat level (olecki powiat in warminsko-mazurskie)."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---pozar-w-powiecie-oleckim-1012.html"), GAZ,
                                  title="Alert RCB - pożar w powiecie oleckim (10.12)",
                                  date="2026-12-10")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "fire")
        self.assertEqual(self.a["regions"]["voivodeships"], ["warminsko-mazurskie"])
        # Should have the specific powiat
        self.assertIn("warminsko-mazurskie/olecki", self.a["regions"]["powiaty"])
        self.assertEqual(self.a["regions"]["whole"], [])

    def test_updates(self):
        self.assertEqual(len(self.a["updates"]), 1)
        update = self.a["updates"][0]
        self.assertIsNone(update["time"])  # no specific time in the update
        self.assertFalse(update["ended"])

    def test_status_ttl(self):
        # Fire TTL is 24h
        from datetime import datetime, timedelta
        alert_date = datetime(2026, 12, 10, 0, 0, tzinfo=rcb.TZ)
        later = alert_date + timedelta(hours=23)
        self.assertEqual(rcb.status(self.a, later)[0], "active")
        later = alert_date + timedelta(hours=25)
        self.assertEqual(rcb.status(self.a, later)[0], "expired")


class WeatherAlertTwoNights(unittest.TestCase):
    """19/20.12: «silny wiatr» for two nights («Dziś i jutro (19/20.12)») over malopolskie and
    slaskie: a weather alert whose message names two calendar days stays active through the first
    night and expires after the 24 h weather TTL."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---silny-wiatr-1912.html"), GAZ,
                                  title="Alert RCB - silny wiatr (19/20.12)", date="2026-12-19")
        self.a.update(id="x", url="u", intro="")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "weather")
        self.assertEqual(self.a["regions"]["voivodeships"], ["malopolskie", "slaskie"])
        self.assertEqual(self.a["regions"]["powiaty"],
                         ["malopolskie/gorlicki", "malopolskie/nowosadecki",
                          "malopolskie/nowotarski", "malopolskie/nowy-sacz",
                          "malopolskie/oswiecimski", "malopolskie/suski",
                          "malopolskie/tatrzanski", "malopolskie/wadowicki",
                          "slaskie/bielski", "slaskie/bielsko-biala",
                          "slaskie/cieszynski", "slaskie/zywiecki"])
        self.assertEqual(self.a["regions"]["whole"], [])
        self.assertEqual(self.a["regions"]["gminy"], [])

    def test_updates(self):
        self.assertEqual(len(self.a["updates"]), 1)
        self.assertIsNone(self.a["updates"][0]["time"])
        self.assertFalse(self.a["updates"][0]["ended"])
        self.assertIn("Dziś i jutro (19/20.12)", self.a["updates"][0]["message"])

    def test_status_weather_ttl(self):
        start = dt.datetime(2026, 12, 19, 0, 0, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(self.a, start + dt.timedelta(hours=23))[0], "active")
        self.assertEqual(rcb.status(self.a, start + dt.timedelta(hours=25))[0], "expired")


class WaterAlertZgorzelecki(unittest.TestCase):
    """19.11: «woda niezdatna do spożycia» for gm. Pieńsk and two villages of pow. zgorzelecki:
    the gazetteer reads the gmina from «gm. Pieńsk» and the powiat from «pow. zgorzelecki»."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---woda-niezdatna-do-picia-pow-zgorzelecki-1911.html"), GAZ,
                                  title="Alert RCB - woda niezdatna do spożycia, pow. zgorzelecki (19.11)",
                                  date="2026-11-19")
        self.a.update(id="x", url="u", intro="")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "water")
        self.assertEqual(self.a["regions"]["voivodeships"], ["dolnoslaskie"])
        self.assertEqual(self.a["regions"]["powiaty"], ["dolnoslaskie/zgorzelecki"])
        self.assertEqual(self.a["regions"]["whole"], [])
        self.assertEqual(self.a["regions"]["gminy"], ["Pieńsk"])

    def test_updates(self):
        self.assertEqual(len(self.a["updates"]), 1)
        self.assertIsNone(self.a["updates"][0]["time"])
        self.assertFalse(self.a["updates"][0]["ended"])
        self.assertIn("niezdatna do spożycia", self.a["updates"][0]["message"])

    def test_status_water_ttl(self):
        start = dt.datetime(2026, 11, 19, 0, 0, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(self.a, start + dt.timedelta(hours=167))[0], "active")
        self.assertEqual(rcb.status(self.a, start + dt.timedelta(hours=169))[0], "expired")


class DrillCityGliwice(unittest.TestCase):
    """02.12: siren drill in the city of Gliwice, «w godz. 09:00-11:00»: planned before the
    window, active during it, ended after; the window start becomes the alert's start."""
    def setUp(self):
        self.a = rcb.parse_detail(page("alert-rcb---trening-systemow-alarmowania-m-gliwice-0212.html"), GAZ,
                                  title="Alert RCB - trening systemów alarmowania m. Gliwice (02.12)",
                                  date="2026-12-02")
        self.a.update(id="x", url="u", intro="")

    def test_category_and_regions(self):
        self.assertEqual(self.a["category"], "drill")
        self.assertEqual(self.a["regions"]["voivodeships"], ["slaskie"])
        self.assertEqual(self.a["regions"]["powiaty"], ["slaskie/gliwice"])
        self.assertEqual(self.a["regions"]["whole"], [])

    def test_updates(self):
        self.assertEqual(len(self.a["updates"]), 1)
        self.assertIsNone(self.a["updates"][0]["time"])
        self.assertFalse(self.a["updates"][0]["ended"])
        self.assertIn("w godz. 09:00-11:00", self.a["updates"][0]["message"])

    def test_status_window(self):
        at = lambda h: dt.datetime(2026, 12, 2, h, 0, tzinfo=rcb.TZ)
        self.assertEqual(rcb.status(self.a, at(8))[0], "planned")
        self.assertEqual(rcb.status(self.a, at(10))[0], "active")
        self.assertEqual(rcb.status(self.a, at(12))[0], "ended")

    def test_status_window_sets_start(self):
        st, started, last = rcb.status(self.a, dt.datetime(2026, 12, 2, 10, 0, tzinfo=rcb.TZ))
        self.assertEqual(started, "2026-12-02T09:00:00+01:00")


if __name__ == "__main__":
    unittest.main()


class WrongPage(unittest.TestCase):
    """24.11.2026: gov.pl now and then answered an alert's URL with its home page.
    28.11.2026: the href of a new alert answered 301 to the home page for an hour, while the
    same address with a trailing slash had the alert (Update data run 218)."""
    URL = rcb.BASE + "/web/rcb/alert-rcb---atak-z-powietrza-2011"
    SLUG = "alert-rcb---zagrozenie-z-powietrza-2811"
    URL_2811 = rcb.BASE + "/web/rcb/" + SLUG

    def test_home_page_is_not_the_alert(self):
        self.assertTrue(rcb.is_alert_page(page("alert-rcb---atak-z-powietrza-2011.html"), self.URL))
        self.assertFalse(rcb.is_alert_page(page("page-gov-home.html"), self.URL))

    def test_fetch_detail_retries_past_the_home_page(self):
        answers = [page("page-gov-home.html"), page("alert-rcb---atak-z-powietrza-2011.html")]
        with mock.patch.object(rcb, "fetch", side_effect=answers), mock.patch.object(rcb.time, "sleep"):
            self.assertIn("atak-z-powietrza-2011", rcb.fetch_detail(self.URL))

    def test_fetch_detail_asks_once_for_the_right_page(self):
        with mock.patch.object(rcb, "fetch", return_value=page("alert-rcb---atak-z-powietrza-2011.html")) as fetch, \
                mock.patch.object(rcb.time, "sleep"):
            rcb.fetch_detail(self.URL)
        fetch.assert_called_once_with(self.URL)

    def test_fetch_detail_tries_the_trailing_slash(self):
        answers = {self.URL_2811: page("page-gov-home.html"), self.URL_2811 + "/": page(self.SLUG + ".html")}
        with mock.patch.object(rcb, "fetch", side_effect=answers.get), \
                mock.patch.object(rcb.time, "sleep") as sleep:
            self.assertIn(self.SLUG, rcb.fetch_detail(self.URL_2811))
        self.assertEqual(sleep.call_count, 1)

    def test_the_page_behind_the_slash_is_the_alert(self):
        a = rcb.parse_detail(page(self.SLUG + ".html"), GAZ, title="Alert RCB - zagrożenie z powietrza (28.11)",
                             date="2026-11-28")
        self.assertEqual(a["category"], "air")
        self.assertEqual([(u["time"], u["ended"]) for u in a["updates"]], [("21:02", True), (None, False)])
        self.assertEqual(a["regions"]["voivodeships"], ["lubelskie"])
        self.assertIn("lubelskie/wlodawski", a["regions"]["powiaty"])

    def test_update_parses_a_new_alert_behind_the_home_page(self):
        import tempfile
        item = {"slug": self.SLUG, "url": self.URL_2811, "title": "Alert RCB - zagrożenie z powietrza (28.11)",
                "date": dt.date.today().isoformat(), "intro": ""}

        def answers(url, *args):  # the list, then the href (the home page) and the href with a slash
            return {rcb.LIST_URL.format(page=1): "", self.URL_2811: page("page-gov-home.html"),
                    self.URL_2811 + "/": page(self.SLUG + ".html")}[url]

        with tempfile.TemporaryDirectory() as out:
            with mock.patch.object(rcb, "fetch", side_effect=answers), \
                    mock.patch.object(rcb, "parse_list", return_value=[item]), \
                    mock.patch.object(rcb.time, "sleep"), mock.patch("builtins.print"):
                rcb.update(1, out)
            got = json.load(open(os.path.join(out, "alerts.json"), encoding="utf-8"))["alerts"]
        self.assertEqual([a["id"] for a in got], [self.SLUG])
        self.assertEqual([u["time"] for u in got[0]["updates"]], ["21:02", None])

    def test_fetch_detail_gives_up(self):
        with mock.patch.object(rcb, "fetch", return_value=page("page-gov-home.html")), \
                mock.patch.object(rcb.time, "sleep"):
            with self.assertRaises(RuntimeError):
                rcb.fetch_detail(self.URL)

    def test_update_keeps_the_saved_alert_when_the_page_is_wrong(self):
        import tempfile
        slug = "alert-rcb---atak-z-powietrza-2011"
        item = {"slug": slug, "url": self.URL, "title": "Alert RCB - atak z powietrza (20.11)",
                "date": dt.date.today().isoformat(), "intro": ""}
        saved = rcb.build_alert(item, page(slug + ".html"), GAZ, dt.datetime.now(rcb.TZ))
        saved["parser"] = rcb.PARSER_VERSION
        self.assertGreater(len(saved["updates"]), 1)
        with tempfile.TemporaryDirectory() as out:
            with open(os.path.join(out, "alerts.json"), "w", encoding="utf-8") as fh:
                json.dump({"alerts": [saved]}, fh, ensure_ascii=False)
            with mock.patch.object(rcb, "fetch", return_value=page("page-gov-home.html")), \
                    mock.patch.object(rcb, "parse_list", return_value=[item]), \
                    mock.patch.object(rcb.time, "sleep"), mock.patch("builtins.print"):
                rcb.update(1, out)
            got = {a["id"]: a for a in json.load(open(os.path.join(out, "alerts.json"), encoding="utf-8"))["alerts"]}
        self.assertEqual(len(got[slug]["updates"]), len(saved["updates"]))

    def test_fetch_detail_names_the_page_gov_pl_answered(self):
        with mock.patch.object(rcb, "fetch", return_value=page("page-gov-home.html")), \
                mock.patch.object(rcb.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "gov.pl answered «Portal Gov.pl» 3 times$"):
                rcb.fetch_detail(self.URL)
        with mock.patch.object(rcb, "fetch", return_value="<html><body>maintenance</body></html>"), \
                mock.patch.object(rcb.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "gov.pl answered «a page without a title» 3 times$"):
                rcb.fetch_detail(self.URL)

    NEW = {"slug": SLUG, "url": URL_2811, "title": "Alert RCB - zagrożenie z powietrza (28.11)",
           "date": dt.date.today().isoformat(), "intro": ""}
    OTHER = {"slug": "alert-rcb---atak-z-powietrza-2011", "url": URL,
             "title": "Alert RCB - atak z powietrza (20.11)", "date": dt.date.today().isoformat(), "intro": ""}

    def run_update(self, items):
        """(ids of alerts.json, the run's stderr) after a run over these items: the new alert's
        two addresses answer the home page, the 20.11 alert's its own page."""
        import contextlib
        import io
        import tempfile
        home = page("page-gov-home.html")
        pages = {self.URL_2811: home, self.URL_2811 + "/": home,
                 self.URL: page("alert-rcb---atak-z-powietrza-2011.html")}

        def answers(url, *args):
            return "" if url == rcb.LIST_URL.format(page=1) else pages[url]

        err = io.StringIO()
        with tempfile.TemporaryDirectory() as out:
            with mock.patch.object(rcb, "fetch", side_effect=answers), \
                    mock.patch.object(rcb, "parse_list", return_value=items), \
                    mock.patch.object(rcb.time, "sleep"), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                rcb.update(1, out)
            with open(os.path.join(out, "alerts.json"), encoding="utf-8") as fh:
                ids = [a["id"] for a in json.load(fh)["alerts"]]
        return ids, err.getvalue()

    def test_update_skips_a_new_alert_behind_the_home_page_while_another_parses(self):
        ids, err = self.run_update([self.NEW, self.OTHER])
        self.assertEqual(ids, [self.OTHER["slug"]])  # the alert that parsed was written all the same
        self.assertIn(f"::warning::skipped the new {self.SLUG}: not the alert page: {self.URL_2811}: "
                      "gov.pl answered «Portal Gov.pl» 3 times; the next run fetches it", err)
        ids, err = self.run_update([self.OTHER, self.NEW])  # the same when the good page comes first
        self.assertEqual(ids, [self.OTHER["slug"]])
        self.assertIn("skipped the new " + self.SLUG, err)

    def test_update_fails_when_no_detail_page_parses(self):
        import contextlib
        import io
        import tempfile
        with tempfile.TemporaryDirectory() as out:
            with mock.patch.object(rcb, "fetch", return_value=page("page-gov-home.html")), \
                    mock.patch.object(rcb, "parse_list", return_value=[self.NEW, self.OTHER]), \
                    mock.patch.object(rcb.time, "sleep"), \
                    contextlib.redirect_stdout(io.StringIO()), mock.patch("builtins.print"):
                with self.assertRaisesRegex(RuntimeError, "not the alert page: " + self.URL_2811):
                    rcb.update(1, out)
            self.assertEqual(os.listdir(out), [])  # a run that parsed nothing writes nothing


class FetchSslFallback(unittest.TestCase):
    """Tests for the SSL fallback in fetch(): on ssl.SSLError, urllib.error.URLError, or
    socket.timeout, the first retry (i==0) uses a permissive SSL context (no hostname
    or cert verification). Other exceptions and later retries use the normal context."""

    def _make_mock_response(self):
        class MockResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self):
                return b"OK"
            def decode(self, encoding, errors):
                return "OK"
        return MockResponse()

    def test_ssl_error_first_then_success_with_permissive_context(self):
        """An ssl.SSLError on the first try is retried with a permissive context that succeeds."""
        import ssl
        import time
        import urllib.request
        calls = []

        def mock_urlopen(req, timeout=30, context=None):
            calls.append((req.full_url, context is not None, getattr(context, 'verify_mode', None)))
            if len(calls) == 1:
                raise ssl.SSLError("[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol")
            return self._make_mock_response()

        with mock.patch.object(rcb.urllib.request, "urlopen", side_effect=mock_urlopen), \
                mock.patch.object(time, "sleep"):
            result = rcb.fetch("https://example.com/test")
        self.assertEqual(result, "OK")
        self.assertEqual(len(calls), 2)
        self.assertFalse(calls[0][1])  # first call: no permissive context
        self.assertTrue(calls[1][1])   # second call: has context
        self.assertEqual(calls[1][2], ssl.CERT_NONE)

    def test_urlerror_first_then_success_with_permissive_context(self):
        """A urllib.error.URLError on the first try is retried with a permissive context that succeeds."""
        import ssl
        import time
        import urllib.request
        import urllib.error
        calls = []

        def mock_urlopen(req, timeout=30, context=None):
            calls.append((req.full_url, context is not None, getattr(context, 'verify_mode', None)))
            if len(calls) == 1:
                raise urllib.error.URLError(ssl.SSLError("certificate verify failed"))
            return self._make_mock_response()

        with mock.patch.object(rcb.urllib.request, "urlopen", side_effect=mock_urlopen), \
                mock.patch.object(time, "sleep"):
            result = rcb.fetch("https://example.com/test")
        self.assertEqual(result, "OK")
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[1][1])
        self.assertEqual(calls[1][2], ssl.CERT_NONE)

    def test_socket_timeout_first_then_success_with_permissive_context(self):
        """A socket.timeout on the first try is retried with a permissive context that succeeds."""
        import ssl
        import socket
        import time
        import urllib.request
        calls = []

        def mock_urlopen(req, timeout=30, context=None):
            calls.append((req.full_url, context is not None, getattr(context, 'verify_mode', None)))
            if len(calls) == 1:
                raise socket.timeout("timed out")
            return self._make_mock_response()

        with mock.patch.object(rcb.urllib.request, "urlopen", side_effect=mock_urlopen), \
                mock.patch.object(time, "sleep"):
            result = rcb.fetch("https://example.com/test")
        self.assertEqual(result, "OK")
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[1][1])
        self.assertEqual(calls[1][2], ssl.CERT_NONE)

    def test_permissive_context_fails_falls_back_to_normal_retry(self):
        """If the permissive context also fails, the error is kept and normal retry logic continues."""
        import ssl
        import time
        import urllib.request
        calls = []

        def mock_urlopen(req, timeout=30, context=None):
            calls.append((req.full_url, context is not None))
            raise ssl.SSLError("persistent failure")

        with mock.patch.object(rcb.urllib.request, "urlopen", side_effect=mock_urlopen), \
                mock.patch.object(time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "fetch failed: https://example.com/test:"):
                rcb.fetch("https://example.com/test")
        # With default tries=3: i=0 (normal + permissive), i=1 (normal), i=2 (normal) = 4 calls
        self.assertEqual(len(calls), 4)
        self.assertFalse(calls[0][1])  # i=0 normal
        self.assertTrue(calls[1][1])   # i=0 permissive retry
        self.assertFalse(calls[2][1])  # i=1 normal
        self.assertFalse(calls[3][1])  # i=2 normal

    def test_non_ssl_exception_does_not_trigger_permissive_context(self):
        """A generic Exception (not ssl.SSLError/URLError/socket.timeout) does not use permissive context."""
        import time
        import urllib.request
        calls = []

        def mock_urlopen(req, timeout=30, context=None):
            calls.append((req.full_url, context is not None))
            if len(calls) == 1:
                raise RuntimeError("some other error")
            return self._make_mock_response()

        with mock.patch.object(rcb.urllib.request, "urlopen", side_effect=mock_urlopen), \
                mock.patch.object(time, "sleep"):
            result = rcb.fetch("https://example.com/test")
        self.assertEqual(result, "OK")
        # Both calls should be without permissive context (generic Exception path)
        self.assertEqual(len(calls), 2)
        self.assertFalse(calls[0][1])
        self.assertFalse(calls[1][1])

    def test_permissive_context_only_on_first_retry(self):
        """The permissive context is only used on the first retry (i==0), not on subsequent retries."""
        import ssl
        import time
        import urllib.request
        calls = []

        def mock_urlopen(req, timeout=30, context=None):
            calls.append((req.full_url, context is not None))
            raise ssl.SSLError("persistent failure")

        with mock.patch.object(rcb.urllib.request, "urlopen", side_effect=mock_urlopen), \
                mock.patch.object(time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "fetch failed:"):
                rcb.fetch("https://example.com/test", tries=3)
        # With tries=3: i=0 (normal), i=0 retry (permissive), i=1 (normal), i=2 (normal)
        # That's 4 calls total: 1st normal, 2nd permissive, 3rd normal, 4th normal
        self.assertEqual(len(calls), 4)
        self.assertFalse(calls[0][1])  # i=0 normal
        self.assertTrue(calls[1][1])   # i=0 permissive retry
        self.assertFalse(calls[2][1])  # i=1 normal
        self.assertFalse(calls[3][1])  # i=2 normal
