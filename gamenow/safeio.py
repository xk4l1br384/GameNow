"""Crash-safe files: every file GameNow stores goes through here.

write_*: the data goes to a uniquely named temporary file in the same folder, is flushed to
the disk (fsync), and only then replaces the old file in one atomic rename. A crash or power
cut leaves either the old file or the new one, never half of one (as far as the disk and
Windows honour the flush; no software can promise more). Writes to one path are serialised.

read_json: tells "missing" apart from "unreadable", so a damaged file is never mistaken for a
first run. quarantine() moves a damaged file aside (it is never deleted) for later recovery.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from pathlib import Path

OK, MISSING, UNREADABLE = "ok", "missing", "unreadable"

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def lock_for(path: Path) -> threading.Lock:
    key = os.path.normcase(os.path.abspath(str(path)))
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


def write_bytes(path: Path, data: bytes) -> None:
    """Replace `path` with `data` atomically and durably. Raises OSError on failure (the old
    file is then untouched)."""
    path = Path(path)
    with lock_for(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            _replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


def _replace(tmp: str, path: Path, attempts: int = 5) -> None:
    """os.replace, retried briefly: on Windows an antivirus scan or a reader can hold the
    target open for a moment (sharing violation)."""
    for i in range(attempts):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(0.05 * (i + 1))


def write_text(path: Path, text: str) -> None:
    write_bytes(path, text.encode("utf-8"))


def write_json(path: Path, data, indent: int | None = 2) -> None:
    write_text(path, json.dumps(data, indent=indent))


def read_json(path: Path):
    """(data, status): status is OK, MISSING or UNREADABLE (empty, cut short, not JSON, or
    could not be read)."""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None, MISSING
    except OSError:
        return None, UNREADABLE
    try:
        return json.loads(raw.decode("utf-8-sig")), OK
    except (ValueError, UnicodeDecodeError):
        return None, UNREADABLE


def quarantine(path: Path) -> Path | None:
    """Move a damaged file aside as <name>.corrupt-<time><ext>. Returns the new path, or None
    if it could not be moved (it is then left where it is, still never overwritten by us
    without a copy: see copy_aside)."""
    path = Path(path)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = path.with_name(f"{path.stem}.corrupt-{stamp}{path.suffix}")
    n = 1
    while dest.exists():
        dest = path.with_name(f"{path.stem}.corrupt-{stamp}-{n}{path.suffix}")
        n += 1
    try:
        os.replace(path, dest)
        return dest
    except OSError:
        return copy_aside(path, dest)


def copy_aside(path: Path, dest: Path) -> Path | None:
    try:
        dest.write_bytes(Path(path).read_bytes())
        return dest
    except OSError:
        return None
