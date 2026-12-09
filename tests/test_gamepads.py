import unittest

from gamenow import gamepads
from gamenow.win import BUTTON, Pad


class HelperTests(unittest.TestCase):
    def test_buttons_map_to_xinput_bits(self):
        self.assertEqual(gamepads.to_xinput_buttons([0, 11]), BUTTON["a"] | BUTTON["up"])
        self.assertEqual(gamepads.to_xinput_buttons([]), 0)
        self.assertEqual(gamepads.to_xinput_buttons([99]), 0)       # unknown buttons ignored

    def test_touchpad_acts_as_view(self):
        self.assertEqual(gamepads.to_xinput_buttons([20]), BUTTON["back"])

    def test_axis_scales_clamps_and_flips(self):
        self.assertAlmostEqual(gamepads.axis(32767), 1.0)
        self.assertAlmostEqual(gamepads.axis(-32768), -1.0)
        self.assertAlmostEqual(gamepads.axis(-32768, flip=True), 1.0)   # SDL down is positive
        self.assertEqual(gamepads.axis(0), 0.0)

    def test_trigger_range(self):
        self.assertEqual(gamepads.trigger(0), 0.0)
        self.assertAlmostEqual(gamepads.trigger(32767), 1.0)
        self.assertEqual(gamepads.trigger(-5), 0.0)

    def test_battery_labels(self):
        self.assertEqual(gamepads.battery_label(gamepads.POWER_CHARGING, 50), "wired")
        self.assertEqual(gamepads.battery_label(gamepads.POWER_ON_BATTERY, 90), "full")
        self.assertEqual(gamepads.battery_label(gamepads.POWER_ON_BATTERY, 50), "medium")
        self.assertEqual(gamepads.battery_label(gamepads.POWER_ON_BATTERY, 20), "low")
        self.assertEqual(gamepads.battery_label(gamepads.POWER_ON_BATTERY, 5), "empty")
        self.assertEqual(gamepads.battery_label(gamepads.POWER_ON_BATTERY, -1), "unknown")
        self.assertEqual(gamepads.battery_label(0, 50), "unknown")

    def test_merge(self):
        self.assertIsNone(gamepads.merge([]))
        one = Pad(BUTTON["a"], 0.1, 0.0)
        self.assertIs(gamepads.merge([one]), one)
        two = Pad(BUTTON["b"], -0.8, 0.2, lt=0.5, index=4)
        merged = gamepads.merge([one, two])
        self.assertEqual(merged.buttons, BUTTON["a"] | BUTTON["b"])
        self.assertEqual(merged.lx, -0.8)        # pushed furthest wins
        self.assertEqual(merged.ly, 0.2)
        self.assertEqual(merged.lt, 0.5)


class FakeXInput:
    def __init__(self, pads, available=True):
        self.pads, self.available, self.guide = pads, available, False

    def read_all(self):
        return list(self.pads)

    def battery(self, index):
        return "full"


class FakeSdl:
    def __init__(self, pads, fail=False):
        self.pads, self.fail, self.power_reads = pads, fail, []

    def update(self, read_power=False):
        if self.fail:
            raise OSError("device gone")
        self.power_reads.append(read_power)
        return list(self.pads)

    def read_all(self):
        return list(self.pads)

    def battery(self, index):
        return "low"


class ControllersTests(unittest.TestCase):
    def test_xinput_only(self):
        c = gamepads.Controllers(FakeXInput([Pad(BUTTON["a"], 0, 0)]), None)
        self.assertTrue(c.available)
        self.assertEqual(c.read().buttons, BUTTON["a"])

    def test_sdl_pads_join_xinput(self):
        sdl = FakeSdl([Pad(BUTTON["y"], 0, 0, index=4)])
        c = gamepads.Controllers(FakeXInput([Pad(BUTTON["a"], 0, 0)]), sdl)
        self.assertEqual(c.read().buttons, BUTTON["a"] | BUTTON["y"])
        self.assertEqual(len(c.read_all()), 2)
        self.assertTrue(c.guide)

    def test_sdl_alone_counts_as_available(self):
        c = gamepads.Controllers(FakeXInput([], available=False), FakeSdl([Pad(BUTTON["b"], 0, 0, index=4)]))
        self.assertTrue(c.available)
        self.assertEqual(c.read().buttons, BUTTON["b"])

    def test_battery_comes_from_the_right_backend(self):
        c = gamepads.Controllers(FakeXInput([]), FakeSdl([]))
        self.assertEqual(c.battery(0), "full")
        self.assertEqual(c.battery(4), "low")

    def test_power_read_at_most_every_few_seconds(self):
        now = [100.0]
        sdl = FakeSdl([])
        c = gamepads.Controllers(FakeXInput([]), sdl, clock=lambda: now[0])
        c.read()
        c.read()
        now[0] += gamepads.Controllers.POWER_EVERY
        c.read()
        self.assertEqual(sdl.power_reads, [True, False, True])

    def test_sdl_failure_falls_back_to_xinput(self):
        c = gamepads.Controllers(FakeXInput([Pad(BUTTON["a"], 0, 0)]), FakeSdl([], fail=True))
        self.assertEqual(c.read().buttons, BUTTON["a"])
        self.assertIsNone(c.sdl)
        self.assertEqual(c.read().buttons, BUTTON["a"])

    def test_no_pads(self):
        self.assertIsNone(gamepads.Controllers(FakeXInput([]), None).read())


class LoadTests(unittest.TestCase):
    def test_load_is_none_off_windows_or_without_dll(self):
        from unittest import mock
        with mock.patch.object(gamepads, "sdl_path", return_value=None):
            self.assertIsNone(gamepads.SdlPads.load())


if __name__ == "__main__":
    unittest.main()


class SwapTests(unittest.TestCase):
    def test_swap_ab(self):
        from gamenow import navinput
        self.assertEqual(navinput.swap_ab(BUTTON["a"]), BUTTON["b"])
        self.assertEqual(navinput.swap_ab(BUTTON["b"] | BUTTON["x"]), BUTTON["a"] | BUTTON["x"])
        self.assertEqual(navinput.swap_ab(BUTTON["a"] | BUTTON["b"]), BUTTON["a"] | BUTTON["b"])
        self.assertEqual(navinput.swap_ab(0), 0)


class PresenceTests(unittest.TestCase):
    def setUp(self):
        from gamenow import navinput
        self.p = navinput.PadPresence()

    def test_nothing_before_any_controller(self):
        self.assertIsNone(self.p.step(0, 0.0))
        self.assertIsNone(self.p.step(0, 10.0))

    def test_lost_after_grace_then_back(self):
        self.p.step(1, 0.0)
        self.assertIsNone(self.p.step(0, 1.0))
        self.assertIsNone(self.p.step(0, 2.0))
        self.assertEqual(self.p.step(0, 2.6), "lost")
        self.assertIsNone(self.p.step(0, 5.0))          # said once
        self.assertEqual(self.p.step(2, 6.0), "back")
        self.assertIsNone(self.p.step(1, 7.0))

    def test_brief_dropout_is_ignored(self):
        self.p.step(1, 0.0)
        self.p.step(0, 1.0)
        self.assertIsNone(self.p.step(1, 1.5))
        self.assertIsNone(self.p.step(0, 2.0))
        self.assertIsNone(self.p.step(0, 3.0))          # grace restarted at 2.0
        self.assertEqual(self.p.step(0, 3.6), "lost")

    def test_controllers_count_connected_pads(self):
        c = gamepads.Controllers(FakeXInput([Pad(0, 0, 0)]), FakeSdl([Pad(0, 0, 0, index=4)]))
        c.read()
        self.assertEqual(c.connected, 2)
