"""Play time: the session log and the numbers the Stats screen shows. Pure Python.

GameNow measures a session from when the app is first seen running to when it was last seen
running (so launch screens and the grace period after it closes do not count). Each session
is logged as {"start": unix seconds, "id": item id, "seconds": n}; the log keeps 90 days.
All-time totals live on each item (items.ItemState.play_seconds) so they outlast the log.
"""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta

KEEP_DAYS = 90
KEEP_SESSIONS = 2000
MIN_SESSION = 30          # seconds; shorter runs (a crash on start, a mis-click) are not play
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def clean_log(raw) -> list[dict]:
    """Valid sessions from stored JSON, oldest first."""
    out = []
    for s in raw if isinstance(raw, list) else []:
        if not isinstance(s, dict):
            continue
        start, secs, item_id = s.get("start"), s.get("seconds"), s.get("id")
        if (isinstance(start, (int, float)) and isinstance(secs, (int, float)) and not isinstance(secs, bool)
                and isinstance(item_id, str) and start > 0 and secs > 0):
            out.append({"start": int(start), "id": item_id, "seconds": int(secs)})
    return sorted(out, key=lambda s: s["start"])


def add_session(log: list[dict], item_id: str, seconds: float, end: float | None = None) -> bool:
    """Log a session that ended at `end` (now). Returns False when too short to count."""
    if seconds < MIN_SESSION:
        return False
    end = time.time() if end is None else end
    log.append({"start": int(end - seconds), "id": item_id, "seconds": int(seconds)})
    cutoff = end - KEEP_DAYS * 86400
    log[:] = [s for s in log if s["start"] >= cutoff][-KEEP_SESSIONS:]
    return True


def duration(seconds: int) -> str:
    """'3 h 12 min', '45 min', 'under a minute'."""
    minutes = int(seconds) // 60
    if minutes < 1:
        return "under a minute"
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"{hours} h {rest} min" if rest else f"{hours} h"


def _day(ts: float) -> date:
    return datetime.fromtimestamp(ts).date()


def summarize(log: list[dict], totals: dict[str, int], names: dict[str, dict], now: float | None = None,
              top: int = 6) -> dict:
    """The Stats screen.

    `totals`: item id -> all-time seconds (GameNow's own, or Steam's when larger).
    `names`: item id -> {"name", "icon", "color"} for items still in the library.
    """
    now = time.time() if now is None else now
    today = _day(now)
    week = [today - timedelta(days=6 - i) for i in range(7)]
    per_day = {d: 0 for d in week}
    this_week = last_week = sessions = 0
    played_days = set()
    for s in log:
        d = _day(s["start"])
        played_days.add(d)
        age = (today - d).days
        if d in per_day:
            per_day[d] += s["seconds"]
        if 0 <= age < 7:
            this_week += s["seconds"]
            sessions += 1
        elif 7 <= age < 14:
            last_week += s["seconds"]
    streak, d = 0, today
    if d not in played_days:
        d -= timedelta(days=1)   # a streak is not broken before today's play
    while d in played_days:
        streak += 1
        d -= timedelta(days=1)
    known = [(item_id, secs) for item_id, secs in totals.items() if item_id in names and secs >= 60]
    known.sort(key=lambda e: -e[1])
    recent_long = [s for s in log if (today - _day(s["start"])).days < 30 and s["id"] in names]
    longest = max(recent_long, key=lambda s: s["seconds"], default=None)
    return {
        "week": {"seconds": this_week, "text": duration(this_week), "previous": last_week,
                 "previousText": duration(last_week), "sessions": sessions},
        "days": [{"label": "Today" if d == today else DAY_NAMES[d.weekday()], "date": d.isoformat(),
                  "seconds": per_day[d], "text": duration(per_day[d]) if per_day[d] else ""} for d in week],
        "top": [{"id": item_id, "seconds": secs, "text": duration(secs), **names[item_id]}
                for item_id, secs in known[:top]],
        "longest": None if longest is None else {
            "id": longest["id"], "name": names[longest["id"]]["name"], "seconds": longest["seconds"],
            "text": duration(longest["seconds"]), "date": _day(longest["start"]).strftime("%a %d %b")},
        "streak": streak,
        "total": {"seconds": sum(secs for _, secs in known), "text": duration(sum(secs for _, secs in known))},
    }
