"""What the page shows under the GameNow logo (issue #32): the running package's own build
number, commit and build time, read from the stamp CI wrote into build_info.py.

Pure: no Windows calls, no network, no clock. Nothing is invented: a value that is missing or
malformed is sent as None and the page leaves it out. A source run says so."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from . import build_info

_SHA = re.compile(r"[0-9a-f]{7,40}")
_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


def _number(value) -> int | None:
    return value if type(value) is int and value > 0 else None


def _commit(value) -> str | None:
    return value[:7] if isinstance(value, str) and _SHA.fullmatch(value) else None


def _time(value) -> str | None:
    if not isinstance(value, str) or not _TIME.fullmatch(value):
        return None
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return value


def describe(build_id=None, build_number=None, build_time=None) -> dict:
    """{"dev", "number", "commit", "time"} for the running build. "time" is UTC ISO 8601
    with a Z; the page shows it in local time with the time zone."""
    if build_id is None:
        build_id = getattr(build_info, "BUILD_ID", None)
    if build_number is None:
        build_number = getattr(build_info, "BUILD_NUMBER", None)
    if build_time is None:
        build_time = getattr(build_info, "BUILD_TIME", None)
    commit = _commit(build_id)
    return {"dev": build_id == "dev", "number": _number(build_number),
            "commit": commit, "time": _time(build_time)}
