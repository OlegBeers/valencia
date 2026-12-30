from unittest import TestCase
from pathlib import Path

import yaml

from build import validate_sources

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
