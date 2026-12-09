import unittest

from gamenow import display


MODES = [(1280, 720, 32, 60), (1920, 1080, 32, 60), (1920, 1080, 32, 120), (3840, 2160, 32, 60),
         (800, 600, 32, 60), (1920, 1080, 16, 60)]


class PureTests(unittest.TestCase):
    def test_resolutions_tv_sized_current_depth_smallest_first(self):
        self.assertEqual(display.resolutions_for(MODES, (1920, 1080, 32, 120)),
                         [(1280, 720), (1920, 1080), (3840, 2160)])

    def test_best_rate(self):
        self.assertEqual(display.best_rate(MODES, (1920, 1080), 32, 120), 120)
        self.assertEqual(display.best_rate(MODES, (3840, 2160), 32, 120), 60)   # not offered: highest
        self.assertIsNone(display.best_rate(MODES, (2560, 1440), 32, 60))

    def test_cycles_with_next_rate(self):
        sizes = [(1280, 720), (1920, 1080), (3840, 2160)]
        self.assertEqual(display.next_rate(sizes, (1920, 1080), 1), (3840, 2160))
        self.assertEqual(display.next_rate(sizes, (1280, 720), -1), (3840, 2160))


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.calls = []
        self.ok = True

        def apply(device, w, h, hz, persist=False):
            self.calls.append((w, h, hz, persist))
            return self.ok
        self.trial = display.ResolutionTrial(apply, lambda: self.now)

    def test_reverts_when_not_kept(self):
        self.assertTrue(self.trial.start("D1", (1920, 1080, 60), (3840, 2160, 60)))
        self.now = display.REVERT_AFTER - 1
        self.assertFalse(self.trial.check())
        self.assertEqual(self.trial.seconds_left(), 1)
        self.now = display.REVERT_AFTER
        self.assertTrue(self.trial.check())
        self.assertEqual(self.calls[-1], (1920, 1080, 60, False))
        self.assertIsNone(self.trial.pending)

    def test_keep_saves_it(self):
        self.trial.start("D1", (1920, 1080, 60), (3840, 2160, 60))
        self.assertTrue(self.trial.keep())
        self.assertEqual(self.calls[-1], (3840, 2160, 60, True))
        self.now = 100
        self.assertFalse(self.trial.check())

    def test_second_try_still_reverts_to_the_original(self):
        self.trial.start("D1", (1920, 1080, 60), (3840, 2160, 60))
        self.trial.start("D1", (3840, 2160, 60), (1280, 720, 60))
        self.trial.revert()
        self.assertEqual(self.calls[-1], (1920, 1080, 60, False))

    def test_rejected_mode_is_not_pending(self):
        self.ok = False
        self.assertFalse(self.trial.start("D1", (1920, 1080, 60), (3840, 2160, 60)))
        self.assertIsNone(self.trial.pending)


if __name__ == "__main__":
    unittest.main()
