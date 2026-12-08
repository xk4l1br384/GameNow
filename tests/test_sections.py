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
        self.assertEqual(sections.next_section(sections.GAMES, -1), sections.RECENT)
        self.assertEqual(sections.next_section(sections.RECENT, -1), sections.RECENT)
        self.assertEqual(sections.next_section(sections.SETTINGS, 1), sections.SETTINGS)


if __name__ == "__main__":
    unittest.main()
