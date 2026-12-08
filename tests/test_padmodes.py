import unittest

from gamenow import padmodes
from gamenow.win import BUTTON, Pad


def pad(buttons=0, lx=0.0, ly=0.0, rx=0.0, ry=0.0, lt=0.0, rt=0.0):
    return Pad(buttons, lx, ly, rx, ry, lt, rt)


CHORD = BUTTON["lb"] | BUTTON["rb"] | BUTTON["start"]


class QuickMenuTests(unittest.TestCase):
    def test_chord_fires_once_when_completed(self):
        self.assertFalse(padmodes.quick_menu_pressed(0, BUTTON["lb"] | BUTTON["rb"], CHORD))
        self.assertTrue(padmodes.quick_menu_pressed(BUTTON["lb"] | BUTTON["rb"], CHORD, CHORD))
        self.assertFalse(padmodes.quick_menu_pressed(CHORD, CHORD, CHORD))   # still held

    def test_custom_combo(self):
        combo = BUTTON["back"] | BUTTON["start"]
        self.assertTrue(padmodes.quick_menu_pressed(BUTTON["back"], combo | BUTTON["a"], combo))
        self.assertFalse(padmodes.quick_menu_pressed(0, BUTTON["guide"], combo))
        self.assertTrue(padmodes.quick_menu_pressed(0, BUTTON["guide"], BUTTON["guide"]))

    def test_combo_label_and_check(self):
        self.assertEqual(padmodes.combo_label(CHORD), "Menu + LB + RB")
        self.assertEqual(padmodes.combo_label(BUTTON["lthumb"] | BUTTON["rthumb"]), "LS + RS")
        self.assertIsNone(padmodes.check_combo(BUTTON["back"] | BUTTON["start"]))
        self.assertIsNone(padmodes.check_combo(BUTTON["guide"]))
        self.assertIn("two buttons", padmodes.check_combo(BUTTON["a"]))
        self.assertIsNotNone(padmodes.check_combo(0))
        self.assertIsNotNone(padmodes.check_combo(0x00FF))  # D-pad, Menu, View, LS, RS: too many

    def test_next_mode_cycles(self):
        self.assertEqual(padmodes.next_mode("off"), "mouse")
        self.assertEqual(padmodes.next_mode("mouse"), "keys")
        self.assertEqual(padmodes.next_mode("keys"), "off")
        self.assertEqual(padmodes.next_mode("bogus"), "mouse")


class MouseModeTests(unittest.TestCase):
    def test_stick_inside_deadzone_does_not_move(self):
        m = padmodes.MouseMapper()
        self.assertEqual(m.step(pad(lx=0.1, ly=-0.1), 0.016, 0.0), [])

    def test_full_right_moves_right_and_up_moves_up(self):
        m = padmodes.MouseMapper()
        moves = [a for a in m.step(pad(lx=1.0), 0.016, 0.0) if a[0] == "move"]
        self.assertEqual(len(moves), 1)
        self.assertGreater(moves[0][1], 20)
        self.assertEqual(moves[0][2], 0)
        up = [a for a in padmodes.MouseMapper().step(pad(ly=1.0), 0.016, 0.0) if a[0] == "move"][0]
        self.assertLess(up[2], 0)

    def test_small_tilt_accumulates_subpixel_motion(self):
        m = padmodes.MouseMapper()
        total = 0
        for i in range(60):
            total += sum(a[1] for a in m.step(pad(lx=0.3), 0.016, i * 0.016) if a[0] == "move")
        self.assertGreater(total, 0)
        self.assertLess(total, 100)   # slow and precise near the centre

    def test_long_stall_is_capped(self):
        m = padmodes.MouseMapper()
        move = [a for a in m.step(pad(lx=1.0), 5.0, 0.0) if a[0] == "move"][0]
        self.assertLessEqual(move[1], padmodes.CURSOR_MAX_SPEED * 0.1 + 1)

    def test_trigger_clicks_with_hysteresis(self):
        m = padmodes.MouseMapper()
        self.assertIn(("button", "left", True), m.step(pad(rt=0.9), 0.016, 0))
        self.assertEqual([a for a in m.step(pad(rt=0.4), 0.016, 0) if a[0] == "button"], [])
        self.assertIn(("button", "left", False), m.step(pad(rt=0.1), 0.016, 0))
        self.assertIn(("button", "right", True), m.step(pad(lt=1.0), 0.016, 0))
        self.assertIn(("button", "right", False), m.release())

    def test_a_clicks_and_b_escapes(self):
        m = padmodes.MouseMapper()
        actions = m.step(pad(BUTTON["a"] | BUTTON["b"]), 0.016, 0)
        self.assertIn(("button", "left", True), actions)
        self.assertIn(("tap", "escape"), actions)

    def test_right_stick_scrolls_in_chunks(self):
        m = padmodes.MouseMapper()
        wheel = []
        for i in range(10):
            wheel += [a for a in m.step(pad(ry=1.0), 0.016, i * 0.016) if a[0] == "wheel"]
        self.assertTrue(wheel)
        self.assertTrue(all(a[1] > 0 and a[1] % padmodes.SCROLL_CHUNK == 0 for a in wheel))

    def test_custom_combo_buttons_are_quiet_while_chording(self):
        combo = BUTTON["back"] | BUTTON["b"]
        m = padmodes.MouseMapper(combo)
        self.assertNotIn(("tap", "escape"), m.step(pad(combo), 0.016, 0))

    def test_start_is_ignored_while_chording(self):
        m = padmodes.MouseMapper()
        self.assertNotIn(("tap", "enter"), m.step(pad(CHORD), 0.016, 0))
        m2 = padmodes.MouseMapper()
        self.assertIn(("tap", "enter"), m2.step(pad(BUTTON["start"]), 0.016, 0))


class KeysModeTests(unittest.TestCase):
    def test_buttons_map_to_keys(self):
        m = padmodes.KeysMapper()
        self.assertEqual(m.step(pad(BUTTON["a"]), 0.016, 0), [("tap", "enter")])
        self.assertEqual(m.step(pad(BUTTON["a"]), 0.016, 0), [])   # held: no repeat
        self.assertEqual(m.step(pad(BUTTON["b"]), 0.016, 0), [("tap", "escape")])

    def test_held_direction_repeats_after_delay(self):
        m = padmodes.KeysMapper()
        self.assertEqual(m.step(pad(BUTTON["down"]), 0.016, 0.0), [("tap", "down")])
        self.assertEqual(m.step(pad(BUTTON["down"]), 0.016, 0.2), [])
        self.assertEqual(m.step(pad(BUTTON["down"]), 0.016, padmodes.REPEAT_DELAY + 0.01), [("tap", "down")])

    def test_left_stick_acts_as_arrows(self):
        m = padmodes.KeysMapper()
        self.assertEqual(m.step(pad(lx=-0.9), 0.016, 0), [("tap", "left")])

    def test_chord_does_not_page(self):
        m = padmodes.KeysMapper()
        m.step(pad(BUTTON["lb"]), 0.016, 0)
        self.assertEqual(m.step(pad(CHORD), 0.016, 0), [])


if __name__ == "__main__":
    unittest.main()
