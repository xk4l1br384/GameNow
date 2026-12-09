"""GameNow's own notifications: a short history in the quick menu and a banner when GameNow
is on screen. Sources: a controller battery running low, a Steam download finishing, a
screenshot saved, an update ready. (Windows' own notifications are left alone: there is no
documented way to hold them back, and GameNow does not edit undocumented settings.)"""
from __future__ import annotations

import json
import threading
import time
from collections import deque

from .. import log, steam_library, win

KEEP = 20
WATCH_EVERY = 30.0
LOW_BATTERY = ("low", "empty")


def battery_alerts(previous: dict[int, str], current: dict[int, str]) -> list[str]:
    """Messages for pads whose battery has just become low or empty (once per drop)."""
    rank = {"low": 1, "empty": 2}
    out = []
    for index, level in sorted(current.items()):
        if rank.get(level, 0) > rank.get(previous.get(index, ""), 0):
            word = "almost empty" if level == "empty" else "low"
            out.append(f"Controller {index + 1} battery is {word}")
    return out


def finished_downloads(previous: dict[str, str], current: list[dict]) -> list[str]:
    """Names of games that were downloading last time and have left Steam's queue since."""
    now = {d["appid"] for d in current}
    return [name for appid, name in previous.items() if appid not in now]


class NoticesMixin:
    """The notification list, the banner and the background watcher."""

    def _notices_init(self) -> None:
        if getattr(self, "_notices", None) is None:
            self._notices = deque(maxlen=KEEP)
            self._notices_lock = threading.Lock()

    def _notify(self, text: str, icon: str = "ℹ") -> None:
        self._notices_init()
        with self._notices_lock:
            self._notices.appendleft({"text": text, "icon": icon, "at": time.time()})
        log.write(f"notice: {text}")
        if not self.hidden and not self.web_mode:
            self._run_js(f"window.gn && window.gn.toast({json.dumps(text)})")
        if self.menu_open:
            self._menu_js("window.ov && window.ov.reload && window.ov.reload()")

    def _notice_items(self) -> list[dict]:
        self._notices_init()
        with self._notices_lock:
            notices = list(self._notices)
        if not notices:
            return []
        children = [{"id": "notice", "label": n["text"], "icon": n["icon"],
                     "hint": _ago(n["at"])} for n in notices]
        children.append({"id": "notices-clear", "label": "Clear all", "icon": "✕"})
        return [{"id": "notices", "label": f"Notifications ({len(notices)})", "icon": "\U0001F514",
                 "hint": notices[0]["text"], "children": children}]

    def _clear_notices(self) -> None:
        self._notices_init()
        with self._notices_lock:
            self._notices.clear()

    def _notice_watch(self) -> None:
        """Background: controller batteries and Steam downloads, every 30 seconds."""
        batteries: dict[int, str] = {}
        downloading: dict[str, str] | None = None
        while True:
            try:
                controller = self.controller
                if controller is not None:
                    now = {p.index: controller.battery(p.index) for p in controller.read_all()}
                    for text in battery_alerts(batteries, now):
                        self._notify(text, "\U0001FAAB")
                    batteries = now
                root = win.steam_path()
                if root is not None:
                    queue = steam_library.downloads(root)
                    if downloading is not None:
                        for name in finished_downloads(downloading, queue):
                            self._notify(f"{name} is ready to play", "⬇")
                    downloading = {d["appid"]: d["name"] for d in queue if d["state"] == "downloading"}
            except Exception as exc:   # noqa: BLE001 (keep watching)
                log.write(f"notice: watcher error: {exc}")
            time.sleep(WATCH_EVERY)


def _ago(at: float) -> str:
    age = max(0, time.time() - at)
    if age < 60:
        return "Just now"
    if age < 3600:
        return f"{int(age // 60)} min ago"
    return time.strftime("%H:%M", time.localtime(at))
