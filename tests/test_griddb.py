import tempfile
import unittest
from pathlib import Path

from gamenow import config, griddb


def fake_api(responses):
    """get(url, key) that answers by most specific matching URL key and records what was asked."""
    calls = []
    ordered = sorted(responses.items(), key=lambda kv: -len(kv[0]))

    def get(url, key):
        calls.append(url)
        for needle, data in ordered:
            if needle in url:
                return data
        return []
    get.calls = calls
    return get


class GridDBTests(unittest.TestCase):
    def test_choose_grid_prefers_portrait_for_games_and_wide_for_home(self):
        items = [
            {"url": "https://cdn/p_small.png", "width": 342, "height": 482, "score": 99},
            {"url": "https://cdn/p_hi.png", "width": 600, "height": 900, "score": 5},
            {"url": "https://cdn/p_hi_top.png", "width": 600, "height": 900, "score": 20},
            {"url": "https://cdn/s2.png", "width": 1024, "height": 1024, "score": 80},
            {"url": "https://cdn/w_small.png", "width": 460, "height": 215, "score": 99},
            {"url": "https://cdn/w_hi.png", "width": 920, "height": 430, "score": 12},
        ]
        self.assertEqual(griddb.choose_grid(items, shape="portrait")["url"], "https://cdn/p_hi_top.png")
        self.assertEqual(griddb.choose_grid(items, shape="wide")["url"], "https://cdn/w_hi.png")
        self.assertEqual(griddb.choose_grid(items, shape="square")["url"], "https://cdn/s2.png")
        self.assertIsNone(griddb.choose_grid([{"width": 1}]))

    def test_choose_hero_prefers_highest_resolution_tier_then_score(self):
        items = [
            {"url": "https://cdn/hd_hi.jpg", "width": 1920, "height": 620, "score": 90},
            {"url": "https://cdn/4k_a.jpg", "width": 3840, "height": 1240, "score": 5},
            {"url": "https://cdn/4k_b.jpg", "width": 3840, "height": 1240, "score": 12},
        ]
        self.assertEqual(griddb.choose_hero(items)["url"], "https://cdn/4k_b.jpg")
        self.assertEqual(griddb.choose_hero([{"url": "a", "score": 1}, {"url": "b", "score": 5}])["url"], "b")

    def test_steam_tiles_fetch_separate_portrait_wide_and_hero(self):
        tile = config.Tile(kind=config.STEAM, name="Game", target="1245620")
        get = fake_api({
            "/grids/steam/1245620?mimes=image%2Fpng%2Cimage%2Fjpeg&nsfw=false&humor=false&dimensions=600x900%2C342x482": [
                {"url": "https://cdn/portrait.png", "width": 600, "height": 900, "score": 10},
            ],
            "/grids/steam/1245620?mimes=image%2Fpng%2Cimage%2Fjpeg&nsfw=false&humor=false&dimensions=920x430%2C460x215": [
                {"url": "https://cdn/wide.png", "width": 920, "height": 430, "score": 8},
            ],
            "/heroes/steam/1245620": [
                {"url": "https://cdn/hero.jpg", "width": 3840, "height": 1240, "score": 7},
            ],
        })
        found = griddb.lookup_all(tile, "k", get)
        self.assertEqual(found["grid"]["url"], "https://cdn/portrait.png")
        self.assertEqual(found["wide"]["url"], "https://cdn/wide.png")
        self.assertEqual(found["hero"]["url"], "https://cdn/hero.jpg")
        self.assertFalse(any("/search/" in c for c in get.calls))
        self.assertTrue(all("nsfw=false" in c and "humor=false" in c for c in get.calls))

    def test_other_tiles_search_by_name(self):
        tile = config.Tile(kind=config.PROGRAM, name="Hades II", target=r"C:\\g\\h.exe")
        get = fake_api({"/search/autocomplete/Hades%20II": [{"id": 77, "name": "Hades II"}],
                        "/grids/game/77": [{"url": "https://cdn/g.png", "width": 600, "height": 900}]})
        grid, hero = griddb.lookup(tile, "k", get)
        self.assertEqual(grid["url"], "https://cdn/g.png")
        self.assertIsNone(hero)

    def test_no_search_match_gives_nothing(self):
        tile = config.Tile(kind=config.PROGRAM, name="Nothing", target=r"C:\\x.exe")
        self.assertEqual(griddb.lookup(tile, "k", fake_api({})), (None, None))
        self.assertEqual(griddb.list_candidates(tile, "grid", "k", fake_api({})), [])

    def test_list_candidates_filters_https_deduplicates_and_caps_limit(self):
        tile = config.Tile(kind=config.STEAM, name="Game", target="10")
        get = fake_api({
            "/grids/steam/10": [
                {"id": 1, "url": "http://insecure/a.png", "width": 600, "height": 900, "score": 99},
                {"id": 2, "url": "https://cdn/a.png", "thumb": "https://cdn/a_t.png", "width": 600, "height": 900, "score": 10},
                {"id": 3, "url": "https://cdn/a.png", "thumb": "https://cdn/a_t.png", "width": 600, "height": 900, "score": 9},
                {"id": 4, "url": "https://cdn/b.png", "thumb": "http://bad/t.png", "width": 600, "height": 900, "score": 20},
                {"id": 5, "url": "https://cdn/c.png", "width": 342, "height": 482, "score": 50},
            ],
        })
        got = griddb.list_candidates(tile, "grid", "k", get, limit=2)
        self.assertEqual(len(got), 2)
        self.assertEqual([g["url"] for g in got], ["https://cdn/b.png", "https://cdn/a.png"])
        # Non-https thumb falls back to the verified https url.
        self.assertEqual(got[0]["thumb"], "https://cdn/b.png")
        self.assertEqual(got[1]["thumb"], "https://cdn/a_t.png")

    def test_fetch_saves_three_slots_respects_skip_kinds_and_removes_art(self):
        tile = config.Tile(kind=config.STEAM, name="Game", target="10", id="t1")
        get = fake_api({
            "dimensions=600x900": [{"url": "https://cdn/g.jpg", "mime": "image/jpeg", "width": 600, "height": 900}],
            "dimensions=920x430": [{"url": "https://cdn/w.png", "mime": "image/png", "width": 920, "height": 430}],
            "/heroes/steam/10": [{"url": "https://cdn/h.jpg", "mime": "image/jpeg", "width": 3840, "height": 1240}],
        })
        saved = []

        def download(url, dest):
            saved.append((url, dest.name))
            dest.write_bytes(b"img")

        with tempfile.TemporaryDirectory() as d:
            art = Path(d)
            (art / "t1.grid.png").write_bytes(b"old")
            (art / "t1.hero.png").write_bytes(b"custom-hero")
            got = griddb.fetch(tile, "k", art, get, download, skip_kinds={"hero"})
            self.assertEqual(got, {"grid": True, "wide": True, "hero": False})
            self.assertEqual(saved, [
                ("https://cdn/g.jpg", "t1.grid.jpg"),
                ("https://cdn/w.png", "t1.wide.png"),
            ])
            self.assertEqual(griddb.art_path("t1", "grid", art).name, "t1.grid.jpg")
            self.assertEqual(griddb.art_path("t1", "wide", art).name, "t1.wide.png")
            self.assertEqual((art / "t1.hero.png").read_bytes(), b"custom-hero")
            self.assertFalse((art / "t1.grid.png").exists())
            griddb.remove_art("t1", art, kinds=("wide",))
            self.assertIsNone(griddb.art_path("t1", "wide", art))
            self.assertIsNotNone(griddb.art_path("t1", "grid", art))
            griddb.remove_art("t1", art)
            self.assertIsNone(griddb.art_path("t1", "grid", art))
            self.assertIsNone(griddb.art_path("t1", "hero", art))

    def test_download_refuses_plain_http(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(griddb.GridDBError):
                griddb._download("http://example.com/x.png", Path(d) / "x.png")

    def test_key_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "key.txt"
            self.assertEqual(griddb.read_key(path), "")
            griddb.save_key("  abc123 \n", path)
            self.assertEqual(griddb.read_key(path), "abc123")


if __name__ == "__main__":
    unittest.main()
