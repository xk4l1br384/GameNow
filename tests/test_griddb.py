import struct
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from gamenow import config, griddb, safeio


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


def make_png(width: int, height: int, tag: bytes = b"") -> bytes:
    """Minimal valid PNG signature + IHDR chunk (plus optional trailing tag bytes for assertions)."""
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr_data + b"\x00\x00\x00\x00" + tag


class GridDBTests(unittest.TestCase):
    def test_image_dimensions_reads_png_and_jpeg_headers(self):
        self.assertEqual(griddb.image_dimensions(make_png(600, 900)), (600, 900))
        self.assertEqual(griddb.image_dimensions(make_png(512, 512)), (512, 512))
        # Minimal JPEG SOI + SOF0 frame header (height=430, width=920)
        sof0 = b"\xff\xc0" + struct.pack(">HBHH", 11, 8, 430, 920) + b"\x00" * 4
        jpeg = b"\xff\xd8" + sof0 + b"\xff\xd9"
        self.assertEqual(griddb.image_dimensions(jpeg), (920, 430))
        self.assertIsNone(griddb.image_dimensions(b"not an image"))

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
        self.assertEqual(got[0]["thumb"], "https://cdn/b.png")
        self.assertEqual(got[1]["thumb"], "https://cdn/a_t.png")

    def test_fetch_saves_three_slots_respects_skip_kinds_and_removes_art(self):
        tile = config.Tile(kind=config.STEAM, name="Game", target="10", id="t1")
        get = fake_api({
            "dimensions=600x900": [{"url": "https://cdn/g.jpg", "mime": "image/jpeg", "width": 600, "height": 900}],
            "dimensions=920x430": [{"url": "https://cdn/w.png", "mime": "image/png", "width": 920, "height": 430}],
            "/heroes/steam/10": [{"url": "https://cdn/h.jpg", "mime": "image/jpeg", "width": 3840, "height": 1240}],
        })
        saved_urls = []

        def download(url, dest):
            saved_urls.append(url)
            dest.write_bytes(make_png(600, 900, b"auto"))

        with tempfile.TemporaryDirectory() as d:
            art = Path(d)
            (art / "t1.grid.png").write_bytes(make_png(512, 512, b"old"))
            (art / "t1.hero.png").write_bytes(make_png(1920, 620, b"custom-hero"))
            got = griddb.fetch(tile, "k", art, get, download, skip_kinds={"hero"})
            self.assertEqual(got, {"grid": True, "wide": True, "hero": False})
            self.assertEqual(saved_urls, ["https://cdn/g.jpg", "https://cdn/w.png"])
            self.assertEqual(griddb.art_path("t1", "grid", art).name, "t1.grid.jpg")
            self.assertEqual(griddb.art_path("t1", "wide", art).name, "t1.wide.png")
            self.assertEqual((art / "t1.hero.png").read_bytes(), make_png(1920, 620, b"custom-hero"))
            self.assertFalse((art / "t1.grid.png").exists())
            griddb.remove_art("t1", art, kinds=("wide",))
            self.assertIsNone(griddb.art_path("t1", "wide", art))
            self.assertIsNotNone(griddb.art_path("t1", "grid", art))
            griddb.remove_art("t1", art)
            self.assertIsNone(griddb.art_path("t1", "grid", art))
            self.assertIsNone(griddb.art_path("t1", "hero", art))

    def test_refresh_in_flight_does_not_overwrite_manual_pick(self):
        """Deterministic race test: automatic refresh pauses before commit, user picks a custom
        cover in the meantime, then the paused refresh resumes and must NOT overwrite the pick."""
        tile = config.Tile(kind=config.STEAM, name="Sea of Stars", target="1244090", id="t-race")
        get = fake_api({
            "dimensions=600x900": [{"url": "https://cdn/auto-grid.png", "mime": "image/png", "width": 600, "height": 900}],
            "dimensions=920x430": [],
            "/heroes/steam/1244090": [],
        })
        download_started = threading.Event()
        resume_refresh = threading.Event()
        auto_bytes = make_png(600, 900, b"AUTO-STALE")
        custom_bytes = make_png(600, 900, b"USER-CUSTOM")

        def paused_auto_download(url, dest):
            download_started.set()
            assert resume_refresh.wait(timeout=5), "timed out waiting for main thread"
            dest.write_bytes(auto_bytes)

        def custom_download(url, dest):
            dest.write_bytes(custom_bytes)

        with tempfile.TemporaryDirectory() as d:
            art = Path(d)
            result = {}

            def run_refresh():
                result["got"] = griddb.fetch(tile, "k", art, get, paused_auto_download)

            worker = threading.Thread(target=run_refresh)
            worker.start()
            self.assertTrue(download_started.wait(timeout=5))

            # While the automatic refresh is mid-download, user picks a custom cover.
            picked_ok = griddb.save_record(
                tile.id,
                "grid",
                {"url": "https://cdn/custom-grid.png", "mime": "image/png", "width": 600, "height": 900},
                art_dir=art,
                download=custom_download,
                source="custom",
                expected_gen=griddb.slot_generation(tile.id, "grid", art),
            )
            self.assertTrue(picked_ok)

            # Resume the stale automatic refresh; commit must be rejected.
            resume_refresh.set()
            worker.join(timeout=5)
            self.assertFalse(worker.is_alive())
            self.assertEqual(result["got"]["grid"], False)
            self.assertEqual(griddb.art_path(tile.id, "grid", art).read_bytes(), custom_bytes)
            self.assertEqual(griddb.custom_slots(tile.id, art), ["grid"])

    def test_reset_generation_blocks_stale_work_and_failed_writes_preserve_state(self):
        tile_id = "t-fail"
        first_bytes = make_png(600, 900, b"GOOD-INITIAL")
        second_bytes = make_png(600, 900, b"BAD-WRITE")

        with tempfile.TemporaryDirectory() as d:
            art = Path(d)
            self.assertTrue(griddb.save_record(
                tile_id, "grid",
                {"url": "https://cdn/1.png", "mime": "image/png", "width": 600, "height": 900},
                art_dir=art, download=lambda u, p: p.write_bytes(first_bytes), source="custom",
            ))
            self.assertTrue(griddb.save_record(
                tile_id, "wide",
                {"url": "https://cdn/w.png", "mime": "image/png", "width": 920, "height": 430},
                art_dir=art, download=lambda u, p: p.write_bytes(make_png(920, 430, b"WIDE")), source="custom",
            ))
            stale_gen = griddb.slot_generation(tile_id, "grid", art)

            # Failed download leaves previous custom image & state untouched.
            def fail_dl(url, dest):
                raise griddb.GridDBError("network down")

            with self.assertRaises(griddb.GridDBError):
                griddb.save_record(
                    tile_id, "grid",
                    {"url": "https://cdn/2.png", "mime": "image/png", "width": 600, "height": 900},
                    art_dir=art, download=fail_dl, source="custom", expected_gen=stale_gen,
                )
            self.assertEqual(griddb.art_path(tile_id, "grid", art).read_bytes(), first_bytes)
            self.assertEqual(griddb.custom_slots(tile_id, art), ["grid", "wide"])

            # Failed metadata write rolls back same-extension file overwrite so disk and state stay truthful.
            with patch.object(safeio, "write_json", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    griddb.save_record(
                        tile_id, "grid",
                        {"url": "https://cdn/2.png", "mime": "image/png", "width": 600, "height": 900},
                        art_dir=art, download=lambda u, p: p.write_bytes(second_bytes),
                        source="custom", expected_gen=stale_gen,
                    )
            self.assertEqual(griddb.art_path(tile_id, "grid", art).read_bytes(), first_bytes)
            self.assertEqual(griddb.slot_generation(tile_id, "grid", art), stale_gen)

            # Reset affects ONLY grid, bumps generation, and blocks any stale commit from stale_gen.
            new_gen = griddb.reset_slot(tile_id, "grid", art)
            self.assertGreater(new_gen, stale_gen)
            self.assertIsNone(griddb.art_path(tile_id, "grid", art))
            self.assertIsNotNone(griddb.art_path(tile_id, "wide", art))
            self.assertEqual(griddb.custom_slots(tile_id, art), ["wide"])

            stale_pick = griddb.save_record(
                tile_id, "grid",
                {"url": "https://cdn/stale.png", "mime": "image/png", "width": 600, "height": 900},
                art_dir=art, download=lambda u, p: p.write_bytes(second_bytes),
                source="custom", expected_gen=stale_gen,
            )
            self.assertFalse(stale_pick)
            self.assertIsNone(griddb.art_path(tile_id, "grid", art))
            self.assertEqual(griddb.custom_slots(tile_id, art), ["wide"])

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
