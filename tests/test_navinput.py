import unittest

from gamenow import navinput, padmodes
from gamenow.win import BUTTON, Pad

COMBO = padmodes.CHORD   # View + LB + RB


def pad(*names, lx=0.0, ly=0.0, lt=0.0, rt=0.0):
    mask = 0
    for n in names:
        mask |= BUTTON[n]
    return Pad(mask, lx, ly, lt=lt, rt=rt)


class NavInputTests(unittest.TestCase):
    def setUp(self):
        self.nav = navinput.NavInput(COMBO)
        self.t = 0.0

    def feed(self, p, dt=0.016):
        self.t += dt
        return self.nav.step(p, self.t)

    def tap(self, *names):
        """Press and release; returns what each of the two frames produced."""
        return [self.feed(pad(*names)), self.feed(pad())]

    def test_plain_buttons_fire_on_press(self):
        for name, expect in (("a", "a"), ("b", "b"), ("x", "x"), ("y", "y"), ("start", "start"),
                             ("up", "up"), ("right", "right")):
            with self.subTest(name):
                self.assertEqual(self.tap(name), [expect, None])

    def test_combination_buttons_fire_when_let_go(self):
        self.assertEqual(self.tap("back"), [None, "view"])
        self.assertEqual(self.tap("lb"), [None, "lb"])
        self.assertEqual(self.tap("rb"), [None, "rb"])

    def test_reaching_for_the_quick_menu_never_navigates(self):
        out = [self.feed(pad("back")), self.feed(pad("back", "lb")), self.feed(pad("back", "lb", "rb")),
               self.feed(pad("lb", "rb")), self.feed(pad("rb")), self.feed(pad())]
        self.assertEqual(out, [None] * 6)
        # ...and the buttons work normally again afterwards.
        self.assertEqual(self.tap("lb"), [None, "lb"])

    def test_holding_a_navigation_button_alongside_still_counts_for_it(self):
        # Holding A (not in the combination) while tapping View: A fires, View still taps.
        self.assertEqual(self.feed(pad("a")), "a")
        self.assertIsNone(self.feed(pad("a", "back")))
        self.assertEqual(self.feed(pad("a")), "view")

    def test_quick_menu_on_a_single_button_is_ignored_here(self):
        nav = navinput.NavInput(BUTTON["guide"])
        self.assertIsNone(nav.step(pad("guide"), 1.0))
        self.assertIsNone(nav.step(pad(), 1.1))

    def test_custom_combination_with_start(self):
        self.nav.combo = BUTTON["start"] | BUTTON["back"]
        self.assertEqual(self.tap("start"), [None, "start"])
        self.assertEqual(self.tap("lb"), ["lb", None])   # LB is no longer in the combination

    def test_triggers_page_with_repeat_and_hysteresis(self):
        self.assertEqual(self.feed(pad(rt=0.9)), "rt")
        self.assertIsNone(self.feed(pad(rt=0.9), dt=0.1))
        self.assertIsNone(self.feed(pad(rt=0.4), dt=0.1))           # above the release level: still held
        self.assertEqual(self.feed(pad(rt=0.9), dt=navinput.REPEAT_DELAY), "rt")   # repeats
        self.assertIsNone(self.feed(pad(rt=0.1)))
        self.assertEqual(self.feed(pad(lt=0.7)), "lt")
        self.assertIsNone(self.feed(pad(lt=0.4)))                    # resting finger: no flicker

    def test_stick_moves_with_repeat(self):
        self.assertEqual(self.feed(pad(lx=1.0)), "right")
        self.assertIsNone(self.feed(pad(lx=1.0), dt=0.1))
        self.assertEqual(self.feed(pad(lx=1.0), dt=navinput.REPEAT_DELAY), "right")
        self.assertEqual(self.feed(pad(ly=-1.0)), "down")            # new direction fires at once
        self.assertIsNone(self.feed(pad()))

    def test_no_controller_resets(self):
        self.feed(pad("back"))
        self.assertIsNone(self.feed(None))
        self.assertIsNone(self.feed(pad()))   # the View that was held is forgotten, not tapped
