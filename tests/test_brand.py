"""Unit tests for Obsidian Brutalist brand logo and icon preferences (D-89)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import brandprefs, config, safeio
from gamenow.api import Api
from gamenow.services.facades import PageApi


class BrandPrefsTests(unittest.TestCase):
    def test_defaults_and_invalid_fallbacks(self):
        self.assertEqual(brandprefs.brand_prefs(None), {"logo": "precision", "icon": "ring"})
        self.assertEqual(brandprefs.brand_prefs({}), {"logo": "precision", "icon": "ring"})
        self.assertEqual(
            brandprefs.brand_prefs({"logo": "tokyo", "icon": "bogus"}),
            {"logo": "tokyo", "icon": "ring"},
        )
        self.assertEqual(
            brandprefs.brand_prefs({"logo": "unknown", "icon": "reticle"}),
            {"logo": "precision", "icon": "reticle"},
        )

    def test_valid_pair_and_summary(self):
        self.assertTrue(brandprefs.is_valid_pair("plate", "signal"))
        self.assertTrue(brandprefs.is_valid_pair("tokyo", "archival"))
        self.assertFalse(brandprefs.is_valid_pair("plate", "nope"))
        self.assertFalse(brandprefs.is_valid_pair("nope", "ring"))
        self.assertEqual(brandprefs.brand_summary({"logo": "tokyo", "icon": "reticle"}),
                         "Tokyo Masthead \u00B7 Target Reticle")

    def test_config_settings_from_validates_brand(self):
        loaded = config.settings_from({"settings": {"brand": {"logo": "plate", "icon": "archival"}}})
        self.assertEqual(loaded["brand"], {"logo": "plate", "icon": "archival"})
        fallback = config.settings_from({"settings": {"brand": "bad"}})
        self.assertEqual(fallback["brand"], {"logo": "precision", "icon": "ring"})


class BrandApiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)
        self.page = PageApi(self.api)

    def test_brand_state_card_open_apply_and_persist(self):
        st = self.page.state()
        self.assertEqual(st["brand"], {"logo": "precision", "icon": "ring"})
        card = next(it for it in st["items"]["settings"] if it["id"] == "action:brand")
        self.assertEqual(card["name"], "Logo & Icon")
        self.assertEqual(card["subtitle"], "Precision \u00B7 Obsidian Ring")

        opened = self.page.activate("action:brand")
        self.assertEqual(opened["open"], "brand")
        self.assertEqual([x["id"] for x in opened["brand"]["logo"]], ["precision", "plate", "tokyo", "compact"])
        self.assertEqual([x["id"] for x in opened["brand"]["icon"]], ["ring", "signal", "archival", "reticle"])

        saved = self.page.activate("action:brand-apply:tokyo:reticle")
        self.assertTrue(saved["ok"])
        self.assertEqual(saved["brand"], {"logo": "tokyo", "icon": "reticle"})

        reloaded = Api(config_path=self.path, start_threads=False)
        self.assertEqual(reloaded.state()["brand"], {"logo": "tokyo", "icon": "reticle"})

    def test_brand_apply_rejects_invalid_and_rolls_back_on_save_failure(self):
        for bad in ("action:brand-apply:", "action:brand-apply:tokyo", "action:brand-apply:bogus:ring",
                    "action:brand-apply:plate:bogus", "action:brand-apply:plate:ring:extra"):
            res = self.page.activate(bad)
            self.assertFalse(res["ok"])
        self.assertEqual(self.api.settings["brand"], {"logo": "precision", "icon": "ring"})

        with mock.patch.object(safeio, "write_text", side_effect=OSError("disk full")):
            failed = self.page.activate("action:brand-apply:plate:signal")
        self.assertFalse(failed["ok"])
        self.assertEqual(self.api.settings["brand"], {"logo": "precision", "icon": "ring"})


if __name__ == "__main__":
    unittest.main()


class BootSplashImageTests(unittest.TestCase):
    """The boot splash is the owner's 4A Precision artwork (D-91)."""

    def test_image_ships_with_the_page_and_the_build_self_test_checks_it(self):
        from gamenow import web_app
        from gamenow.services.common import WEB_DIR
        art = WEB_DIR / "boot-logo.jpg"
        self.assertTrue(art.is_file())
        self.assertEqual(art.read_bytes()[:2], b"\xff\xd8")   # a JPEG
        self.assertGreater(art.stat().st_size, 10_000)
        source = Path(web_app.__file__).read_text(encoding="utf-8")
        self.assertIn('"boot-logo.jpg"', source[source.index("def self_test"):])

    def test_index_page_shows_the_image_before_any_script(self):
        from gamenow.services.common import INDEX_HTML
        html = INDEX_HTML.read_text(encoding="utf-8")
        boot = html[html.index('<div class="boot hidden" id="boot">'):html.index('<div class="modal hidden"')]
        self.assertIn('<img src="boot-logo.jpg"', boot)
        self.assertIn('<video id="bootVideo"', boot)
        self.assertLess(html.index('<img src="boot-logo.jpg"'), html.index("<script"))
