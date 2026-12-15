import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import log


class HangDumpTests(unittest.TestCase):
    def test_does_nothing_without_the_crash_log_file(self):
        with mock.patch.object(log, "_fault_file", None), \
                mock.patch("faulthandler.dump_traceback_later") as arm, \
                mock.patch("faulthandler.cancel_dump_traceback_later") as cancel:
            log.arm_hang_dump()
            log.disarm_hang_dump()
        arm.assert_not_called()
        cancel.assert_not_called()

    def test_arms_a_single_dump_into_the_log_and_cancels_it(self):
        with tempfile.TemporaryDirectory() as tmp, \
                (Path(tmp) / "gamenow.log").open("a", encoding="utf-8") as f, \
                mock.patch.object(log, "_fault_file", f), \
                mock.patch("faulthandler.dump_traceback_later") as arm, \
                mock.patch("faulthandler.cancel_dump_traceback_later") as cancel:
            log.arm_hang_dump()
            log.disarm_hang_dump()
        arm.assert_called_once_with(log.HANG_DUMP_SECONDS, repeat=False, file=f, exit=False)
        cancel.assert_called_once_with()

    def test_a_real_stall_writes_every_threads_stack(self):
        import faulthandler
        import time
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gamenow.log"
            with path.open("a", encoding="utf-8") as f, mock.patch.object(log, "_fault_file", f):
                log.arm_hang_dump(0.2)
                try:
                    time.sleep(0.6)
                finally:
                    faulthandler.cancel_dump_traceback_later()
            text = path.read_text(encoding="utf-8")
        self.assertIn("Timeout", text)
        self.assertIn("test_a_real_stall_writes_every_threads_stack", text)


if __name__ == "__main__":
    unittest.main()
