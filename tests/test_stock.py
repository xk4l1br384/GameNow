import os
import unittest
from unittest import mock

from gamenow import config, stock


class StockTests(unittest.TestCase):
    def test_ensure_adds_missing_in_order(self):
        tiles = stock.ensure([], [])
        self.assertEqual([t.id for t in tiles], [s.id for s in stock.STOCK])

    def test_ensure_keeps_positions_and_user_tiles(self):
        user = config.Tile(kind=config.STEAM, name="Game", target="10")
        netflix = stock.to_tile(stock.BY_ID["stock-netflix"])
        tiles = stock.ensure([netflix, user], [])
        self.assertEqual(tiles[0].id, "stock-netflix")
        self.assertEqual(tiles[1].id, user.id)
        self.assertEqual(len(tiles), len(stock.STOCK) + 1)

    def test_ensure_skips_hidden(self):
        tiles = stock.ensure([], ["stock-plex"])
        self.assertNotIn("stock-plex", [t.id for t in tiles])

    def test_ensure_refreshes_stale_stock_entries(self):
        stale = config.Tile(kind=config.WEB, name="Old name", target="https://old.example/",
                            id="stock-ytmusic")
        tiles = stock.ensure([stale], [])
        yt = next(t for t in tiles if t.id == "stock-ytmusic")
        self.assertEqual(yt.target, "https://music.youtube.com/")
        self.assertEqual(yt.name, "YouTube Music")

    def test_program_path_takes_first_existing_candidate(self):
        plex = stock.BY_ID["stock-plex"]
        env = {"ProgramFiles": r"C:\PF", "ProgramFiles(x86)": r"C:\PF86", "LOCALAPPDATA": r"C:\LA"}
        with mock.patch.dict(os.environ, env):
            second = r"C:\PF86\Plex\Plex HTPC\Plex HTPC.exe"
            self.assertEqual(stock.program_path(plex, exists=lambda p: p == second), second)
            self.assertIsNone(stock.program_path(plex, exists=lambda p: False))

    def test_store_tile_needs_app_id(self):
        with self.assertRaises(ValueError):
            config.Tile(kind=config.STORE, name="X", target="no-bang")
        config.Tile(kind=config.STORE, name="X", target="Fam_pub!App")


if __name__ == "__main__":
    unittest.main()
