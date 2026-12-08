import tempfile
import unittest
from pathlib import Path

from gamenow import config, griddb


def fake_api(responses):
    """get(url, key) that answers by URL prefix and records what was asked."""
    calls = []

    def get(url, key):
        calls.append(url)
        for prefix, data in responses.items():
            if prefix in url:
                return data
        return []
    get.calls = calls
    return get


class GridDBTests(unittest.TestCase):
    def test_choose_grid_prefers_square_then_score(self):
        items = [
            {"url": "p", "width": 600, "height": 900, "score": 50},
            {"url": "s1", "width": 512, "height": 512, "score": 1},
            {"url": "s2", "width": 1024, "height": 1024, "score": 3},
            {"url": "w", "width": 920, "height": 430, "score": 99},
        ]
        self.assertEqual(griddb.choose_grid(items)["url"], "s2")
        self.assertEqual(griddb.choose_grid(items[:1] + items[3:])["url"], "p")
        self.assertIsNone(griddb.choose_grid([{"width": 1}]))

    def test_choose_hero_by_score(self):
        self.assertEqual(griddb.choose_hero([{"url": "a", "score": 1}, {"url": "b", "score": 5}])["url"], "b")

    def test_steam_tiles_use_app_id(self):
        tile = config.Tile(kind=config.STEAM, name="Game", target="1245620")
        get = fake_api({"/grids/steam/1245620": [{"url": "https://cdn/g.png", "width": 512, "height": 512}],
                        "/heroes/steam/1245620": [{"url": "https://cdn/h.jpg"}]})
        grid, hero = griddb.lookup(tile, "k", get)
        self.assertEqual(grid["url"], "https://cdn/g.png")
        self.assertEqual(hero["url"], "https://cdn/h.jpg")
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

    def test_fetch_saves_with_right_extension_and_replaces_old(self):
        tile = config.Tile(kind=config.STEAM, name="Game", target="10", id="t1")
        get = fake_api({"/grids/steam/10": [{"url": "https://cdn/g.jpg", "mime": "image/jpeg",
                                             "width": 512, "height": 512}],
                        "/heroes/steam/10": []})
        saved = []

        def download(url, dest):
            saved.append((url, dest.name))
            dest.write_bytes(b"img")

        with tempfile.TemporaryDirectory() as d:
            art = Path(d)
            (art / "t1.grid.png").write_bytes(b"old")
            got = griddb.fetch(tile, "k", art, get, download)
            self.assertEqual(got, (True, False))
            self.assertEqual(saved, [("https://cdn/g.jpg", "t1.grid.jpg")])
            self.assertEqual(griddb.art_path("t1", "grid", art).name, "t1.grid.jpg")
            self.assertFalse((art / "t1.grid.png").exists())
            griddb.remove_art("t1", art)
            self.assertIsNone(griddb.art_path("t1", "grid", art))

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
