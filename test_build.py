import csv
from datetime import datetime
from unittest import TestCase
from pathlib import Path

import yaml

from build import validate_sources
from catalog import DETAILS, enrich_catalog

CONFIG = yaml.safe_load(Path(__file__).with_name("places.yaml").read_text())
TODAY = "2026-12-29T10:00:00+00:00"
SARB = "untappd_checkins:sarb-supermercado"


class TestSources(TestCase):
    def setUp(self):
        self.ok = dict(baseline_done=True, last_ok=TODAY, fail_streak=0)
        self.sources = {f"{s}:{p['id']}": self.ok for p in CONFIG["places"] for s in p["sources"]}
        self.sources.update({f"untappd_brewery:{b['brewery_id']}": self.ok for b in CONFIG["breweries"]})
        self.state = dict(sources=self.sources, untappd=dict(pages_date=TODAY[:10], pages_today=40, last_attempt=TODAY))

    def test_every_required_source(self):
        validate_sources(CONFIG, self.state, TODAY)
        for key in list(self.sources):
            for bad in [dict(fail_streak=1), dict(last_ok=None), dict(baseline_done=False), None]:
                with self.subTest(key=key, bad=bad):
                    if bad:
                        self.sources[key] = self.ok | bad
                    else:
                        del self.sources[key]
                    with self.assertRaisesRegex(SystemExit, key):
                        validate_sources(CONFIG, self.state, "2026-12-29T23:00:00+00:00" if not bad and key == SARB else TODAY)
                    self.sources[key] = self.ok

    def test_sarb_only_on_launch_day_after_the_budget_was_spent(self):
        del self.sources[SARB]
        validate_sources(CONFIG, self.state, TODAY)
        for change in [dict(pages_today=39), dict(pages_date="2026-12-28"), dict(last_attempt=None)]:
            with self.assertRaisesRegex(SystemExit, SARB):
                validate_sources(CONFIG, dict(self.state, untappd=self.state["untappd"] | change), TODAY)

    def test_failed_browser_start_blocks_old_baselines(self):
        self.state["alerts"] = {"untappd:browser": "failure"}
        with self.assertRaisesRegex(SystemExit, "браузер"):
            validate_sources(CONFIG, self.state, TODAY)

    def test_rejected_list_is_allowed_only_with_a_dated_and_marked_previous_full_result(self):
        for key in ("estucerveza:estucerveza", "cervezasonline:cervezasonline", "untappd_menu:valhalla-valencia"):
            source, _, place = key.partition(":")
            self.sources[key] = self.ok | dict(last_full=TODAY, fail_streak=1)
            saved = dict(place_id=place, source=source, checked_at=TODAY, check_failed=True)
            validate_sources(CONFIG, self.state, TODAY, [saved])
            for bad in [[], [saved, saved | dict(check_failed=False)], [saved | dict(checked_at=None)],
                        [saved | dict(place_id="elsewhere")], [saved | dict(source="other")]]:
                with self.assertRaisesRegex(SystemExit, key):
                    validate_sources(CONFIG, self.state, TODAY, bad)
            self.sources[key] = self.ok | dict(last_full=None, fail_streak=1)
            with self.assertRaisesRegex(SystemExit, key):
                validate_sources(CONFIG, self.state, TODAY, [saved])
            self.sources[key] = self.ok


class TestCatalog(TestCase):
    def setUp(self):
        self.row = dict(
            badge="shop", source="cervezasonline", beer_key="n:duvel", group_key="n:duvel",
            name="Duvel", volume_ml=330, container="bottle", price_amd=2.5,
            shop_url="https://www.cervezasonline.com/ale/1537-duvel-33cl-5411681014005.html",
        )
        self.row["url"] = self.row["shop_url"]

    def test_rating_is_traceable_and_does_not_merge_beers(self):
        row = self.row.copy()
        enrich_catalog([row])
        self.assertEqual(row["brewery"], "Duvel Moortgat")
        self.assertEqual(row["abv"], 8.5)
        self.assertEqual(row["rating_url"], "https://untappd.com/beer/6868")
        self.assertTrue(row["rating_at"])
        self.assertGreater(row["rating"], 0)
        self.assertEqual(row | self.row, row)
        once = row.copy()
        enrich_catalog([row])
        self.assertEqual(row, once)

    def test_no_transfer_across_variants_or_existing_matches(self):
        for change in [
            dict(name="Duvel Tripel Hop"), dict(shop_url=self.row["shop_url"] + "#new"),
            dict(volume_ml=750), dict(volume_ml=None), dict(container="can"), dict(container=None),
            dict(badge="menu"), dict(source="untappd_menu"), dict(match_via="manual"),
            dict(untappd_blocked=True), dict(group_key="u:123"), dict(abv=6.66),
            dict(brewery="Other"), dict(style="IPA"), dict(url="https://untappd.com/beer/123"),
        ]:
            with self.subTest(change=change):
                row = self.row | change
                enrich_catalog([row])
                self.assertEqual(row, self.row | change)

    def test_all_sizes_must_agree(self):
        second = dict(shop_url="https://www.cervezasonline.com/ale/4682-duvel-75cl-5411681014050.html",
                      volume_ml=750, container="bottle")
        row = self.row | dict(servings=[self.row, second])
        enrich_catalog([row])
        self.assertEqual(row["abv"], 8.5)
        for change in [dict(shop_url="other"), dict(volume_ml=330), dict(container="can")]:
            row = self.row | dict(servings=[self.row, second | change])
            enrich_catalog([row])
            self.assertNotIn("abv", row)

    def test_similar_name_different_recipe_has_no_borrowed_rating(self):
        url = "https://www.cervezasonline.com/ale/9211-duvel-666-33cl-5411681408002.html"
        row = self.row | dict(name="Duvel 666", shop_url=url, url=url)
        enrich_catalog([row])
        self.assertEqual(row["abv"], 6.66)
        self.assertNotIn("rating", row)

    def test_specific_style_replaces_only_inference(self):
        row = self.row | dict(style="IPA", style_inferred=True, style_group="IPA", rating=4.0)
        enrich_catalog([row])
        self.assertEqual(row["style"], "Belgian Strong Golden Ale")
        self.assertEqual(row["style_group"], row["style"])
        self.assertNotIn("style_inferred", row)
        self.assertEqual(row["rating"], 4.0)
        self.assertNotIn("rating_url", row)

    def test_only_product_specific_sources_and_unique_urls(self):
        with DETAILS.open(encoding="utf-8", newline="") as file:
            products = list(csv.DictReader(file))
        self.assertEqual(len(products), len({p["shop_url"] for p in products}))
        for p in products:
            with self.subTest(url=p["shop_url"]):
                self.assertTrue(p["name"])
                self.assertIn(p["container"], ("", "bottle", "can"))
                self.assertTrue(p["volume_ml"] == "" or 100 <= int(p["volume_ml"]) <= 2000)
                self.assertEqual(bool(p["style"]), bool(p["style_group"]))
                self.assertTrue(p["abv"] == "" or 0 < float(p["abv"]) < 100)
                self.assertRegex(p["shop_url"], r"^https://www\.(cervezasonline|estucerveza)\.com/")
                self.assertTrue(p["source"].startswith("https://"))
                if p["rating"]:
                    self.assertRegex(p["source"], r"^https://untappd\.com/beer/\d+$")
                    self.assertTrue(0 < float(p["rating"]) <= 5)
                    self.assertIsNotNone(datetime.fromisoformat(p["rating_at"]).tzinfo)
