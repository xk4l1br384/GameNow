import unittest

from gamenow import config, sections


class SectionTests(unittest.TestCase):
    def test_section_of(self):
        self.assertEqual(sections.section_of(config.default_tiles()[0]), sections.GAMES)
        self.assertEqual(sections.section_of(config.Tile(config.STEAM, "Hades", "1145360")), sections.GAMES)
        self.assertEqual(sections.section_of(config.Tile(config.PROGRAM, "Plex", r"C:\Plex\plex.exe")), sections.APPS)

    def test_websites_are_apps(self):
        self.assertEqual(sections.section_of(config.Tile(config.WEB, "Video", "https://example.com")), sections.APPS)

    def test_tiles_in_keeps_order(self):
        a = config.Tile(config.STEAM, "A", "1")
        p = config.Tile(config.PROGRAM, "P", r"C:\p.exe")
        b = config.Tile(config.STEAM, "B", "2")
        self.assertEqual([t.name for t in sections.tiles_in(sections.GAMES, [a, p, b])], ["A", "B"])
        self.assertEqual([t.name for t in sections.tiles_in(sections.APPS, [a, p, b])], ["P"])

    def test_next_section_clamps(self):
        self.assertEqual(sections.next_section(sections.GAMES, 1), sections.APPS)
        self.assertEqual(sections.next_section(sections.GAMES, -1), sections.HOME)
        self.assertEqual(sections.next_section(sections.HOME, -1), sections.HOME)
        self.assertEqual(sections.next_section(sections.SETTINGS, 1), sections.SETTINGS)



def card(cid, category, favorite=False):
    return {"id": cid, "kind": "tile", "name": cid.upper(), "category": category, "favorite": favorite}


class HomeShelfTests(unittest.TestCase):
    def shelves(self, recent, cards):
        return {s["id"]: [i["id"] for i in s["items"]] for s in sections.home_shelves(recent, cards)}

    def test_shelves_sort_by_last_played_and_skip_empty_ones(self):
        cards = [(card("bp", "game"), 0), (card("elden", "game"), 500), (card("hades", "game"), 900),
                 (card("plex", "video", favorite=True), 100), (card("yt", "video"), 0)]
        got = sections.home_shelves([], cards)
        # Nothing played: Your Games leads; no Jump Back In, Music or Apps.
        self.assertEqual([s["id"] for s in got], ["game", "favorites", "video"])
        self.assertEqual([s["title"] for s in got], ["Your Games", "Favorites", "Movies & TV"])
        self.assertEqual(self.shelves([], cards)["game"], ["hades", "elden", "bp"])
        self.assertEqual(self.shelves([], cards)["video"], ["plex", "yt"])

    def test_category_shelves_follow_the_most_recent_play(self):
        cards = [(card("g", "game"), 100), (card("m", "music"), 900), (card("v", "video"), 0)]
        order = [s["id"] for s in sections.home_shelves([], cards)]
        self.assertEqual(order, ["game", "music", "video"])   # the lead row, then by last play
        # Nothing played: the default order.
        fresh = [(card("v", "video"), 0), (card("a", "app"), 0), (card("g", "game"), 0)]
        self.assertEqual([s["id"] for s in sections.home_shelves([], fresh)], ["game", "video", "app"])

    def test_jump_back_in_comes_first_and_keeps_its_order(self):
        recent = [{"id": "recent:b", "kind": "tile", "name": "B"}, {"id": "recent:a", "kind": "tile", "name": "A"}]
        got = sections.home_shelves(recent, [(card("a", "game"), 5)])
        self.assertEqual(got[0]["id"], "jump")
        self.assertEqual([i["id"] for i in got[0]["items"]], ["recent:b", "recent:a"])

    def test_your_games_is_left_out_once_jump_back_in_exists(self):
        # The Option B Home: Your Games only repeated Jump Back In, so it goes; the Games tab
        # (via the All Games card) is the full library.
        recent = [{"id": "recent:hades", "kind": "tile", "name": "Hades"}]
        cards = [(card("hades", "game"), 900), (card("elden", "game"), 0), (card("yt", "video"), 10)]
        got = sections.home_shelves(recent, cards)
        self.assertEqual([s["id"] for s in got], ["jump", "video"])
        self.assertEqual(sections.lead_shelf(got)["id"], "jump")

    def test_lead_row_comes_before_couch_coop_and_plex(self):
        recent = [{"id": "recent:a", "kind": "tile", "name": "A"}]
        coop = {**card("a", "game"), "coop": True}
        watching = [{"id": "plex:1", "kind": "plex", "name": "Show"}]
        got = sections.home_shelves(recent, [(coop, 5)], coop=True, watching=watching)
        self.assertEqual([s["id"] for s in got], ["jump", "coop", "plex"])
        # Nothing played: Your Games leads, Couch Co-op stays right under it.
        got = sections.home_shelves([], [(coop, 0)], coop=True)
        self.assertEqual([s["id"] for s in got], ["game", "coop"])

    def test_lead_shelf_is_found_by_id(self):
        self.assertIsNone(sections.lead_shelf([{"id": "video", "items": []}]))
        shelves = [{"id": "coop", "items": []}, {"id": "browse", "items": []}]
        self.assertEqual(sections.lead_shelf(shelves)["id"], "browse")
        self.assertEqual(sections.ALL_GAMES_CARD["id"], sections.ALL_GAMES)
        self.assertTrue(sections.ALL_GAMES_CARD["fixed"])

    def test_home_cards_are_fixed_copies(self):
        original = card("a", "game", favorite=True)
        got = sections.home_shelves([], [(original, 1)])
        self.assertTrue(all(i["fixed"] for s in got for i in s["items"]))
        self.assertNotIn("fixed", original)


if __name__ == "__main__":
    unittest.main()
