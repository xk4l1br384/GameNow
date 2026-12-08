"""CPU, GPU and memory use for the quick menu.

CPU and memory come from psutil. GPU use comes from Windows' own performance counters
(the "GPU Engine" counters Task Manager shows), read through pdh.dll with ctypes.
Temperatures are not shown: Windows has no reliable source for them without vendor drivers.
"""
from __future__ import annotations

import ctypes
import threading

from . import log, win

GPU_COUNTER = r"\GPU Engine(*)\Utilization Percentage"
PDH_FMT_DOUBLE = 0x00000200
PDH_MORE_DATA = 0x800007D2


class _VALUE_ITEM(ctypes.Structure):   # PDH_FMT_COUNTERVALUE_ITEM_W with a double value
    _fields_ = [("name", ctypes.c_wchar_p), ("status", ctypes.c_uint32), ("value", ctypes.c_double)]


def gpu_total(items: list[tuple[str, float]]) -> int:
    """GPU use from per-engine counters: the busiest engine type (3D, video decode, ...)
    summed over processes, on the busiest adapter, capped at 100. Matches Task Manager's
    overall GPU figure closely enough."""
    per: dict[tuple[str, str], float] = {}
    for name, value in items:
        lowered = name.lower()
        adapter = lowered.split("_phys_", 1)[0].split("luid_", 1)[-1] if "luid_" in lowered else ""
        engine = lowered.rsplit("engtype_", 1)[-1] if "engtype_" in lowered else "other"
        key = (adapter, engine)
        per[key] = per.get(key, 0.0) + max(0.0, value)
    return int(round(min(100.0, max(per.values(), default=0.0))))


class _Gpu:
    """An open PDH query. The first reading after opening has no rate yet, so it is
    opened once and sampled each time the status is asked for."""

    def __init__(self) -> None:
        self.pdh = ctypes.WinDLL("pdh")
        self.query = ctypes.c_void_p()
        self.counter = ctypes.c_void_p()
        if self.pdh.PdhOpenQueryW(None, None, ctypes.byref(self.query)):
            raise OSError("PdhOpenQuery failed")
        if self.pdh.PdhAddEnglishCounterW(self.query, ctypes.c_wchar_p(GPU_COUNTER), None,
                                          ctypes.byref(self.counter)):
            raise OSError("no GPU Engine counters")
        self.pdh.PdhCollectQueryData(self.query)

    def read(self) -> int | None:
        if self.pdh.PdhCollectQueryData(self.query):
            return None
        size, count = ctypes.c_uint32(0), ctypes.c_uint32(0)
        status = self.pdh.PdhGetFormattedCounterArrayW(self.counter, PDH_FMT_DOUBLE, ctypes.byref(size),
                                                       ctypes.byref(count), None) & 0xFFFFFFFF
        if status != PDH_MORE_DATA or not size.value:
            return 0 if status == 0 else None
        buf = (ctypes.c_byte * size.value)()
        if self.pdh.PdhGetFormattedCounterArrayW(self.counter, PDH_FMT_DOUBLE, ctypes.byref(size),
                                                 ctypes.byref(count), buf):
            return None
        items = ctypes.cast(buf, ctypes.POINTER(_VALUE_ITEM))
        return gpu_total([(items[i].name or "", items[i].value) for i in range(count.value)
                          if items[i].status in (0, 1)])   # PDH_CSTATUS_VALID_DATA / NEW_DATA


_gpu: _Gpu | None = None
_gpu_failed = False
_lock = threading.Lock()


def _gpu_percent() -> int | None:
    global _gpu, _gpu_failed
    if not win.IS_WINDOWS or _gpu_failed:
        return None
    with _lock:
        try:
            if _gpu is None:
                _gpu = _Gpu()
                return None   # no rate until the second sample
            return _gpu.read()
        except (OSError, AttributeError, ValueError) as exc:
            _gpu_failed = True
            log.write(f"telemetry: GPU use unavailable: {exc}")
            return None


def sample() -> dict:
    """{'cpu', 'ram', 'gpu'} percentages; a value is missing when it cannot be read."""
    out: dict = {}
    try:
        import psutil
        out["cpu"] = int(round(psutil.cpu_percent(interval=None)))
        out["ram"] = int(round(psutil.virtual_memory().percent))
    except Exception:
        pass
    gpu = _gpu_percent()
    if gpu is not None:
        out["gpu"] = gpu
    return out
