"""The controller folder tree: drive letters and bounded, read-only folder listings.

Pure logic with no Windows calls, so it is tested anywhere. Drive enumeration and drive types
come from the caller (`services/folderpick.py`). Nothing here follows directory links, opens
files or runs anything.
"""
from __future__ import annotations

import ntpath
import posixpath
import os
import re
import time
from pathlib import Path

LOCAL_DRIVE_TYPES = (2, 3, 6)   # DRIVE_REMOVABLE, DRIVE_FIXED, DRIVE_RAMDISK (as launcher.py)
MAX_CHILDREN = 400               # folders shown under one folder
MAX_SCANNED = 5000               # directory entries read under one folder
SECONDS = 3.0                    # time budget for one listing (a slow call can still run over)
MAX_NODES = 5000                 # folders one tree may hold before it must be opened again
_HIDDEN_OR_SYSTEM = 0x2 | 0x4    # FILE_ATTRIBUTE_HIDDEN, FILE_ATTRIBUTE_SYSTEM
_REPARSE = 0x400                 # FILE_ATTRIBUTE_REPARSE_POINT (junctions, symlinks, cloud stubs)
_LETTER = re.compile(r"^\s*([A-Za-z])\s*:?\s*[\\/]?\s*$")


def drive_letter(value) -> str:
    """"G", "g:", "G:\\" -> "G:"; anything else -> ""."""
    if not isinstance(value, str):
        return ""
    m = _LETTER.match(value)
    return m.group(1).upper() + ":" if m else ""


def letters_from_mask(mask: int) -> list[str]:
    """GetLogicalDrives' bit mask (bit 0 = A:) -> ["A:", "C:", ...]."""
    if not isinstance(mask, int) or mask <= 0:
        return []
    return [chr(ord("A") + i) + ":" for i in range(26) if mask & (1 << i)]


def local_drives(letters, drive_type) -> list[str]:
    """The letters whose drive type is local (fixed, removable or RAM disk), in order.
    Network drives, CD/DVD drives and drives whose type can't be read are left out."""
    out = []
    for letter in letters:
        letter = drive_letter(letter)
        if not letter or letter in out:
            continue
        try:
            kind = drive_type(letter + "\\")
        except Exception:   # noqa: BLE001 (an unreadable drive is simply not offered)
            kind = None
        if kind in LOCAL_DRIVE_TYPES:
            out.append(letter)
    return out


def _skipped(entry: os.DirEntry) -> bool:
    """Links, junctions and hidden or system folders are not offered."""
    try:
        if entry.is_symlink() or not entry.is_dir(follow_symlinks=False):
            return True
        attrs = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
    except OSError:
        return True
    if attrs & (_REPARSE | _HIDDEN_OR_SYSTEM):
        return True
    name = entry.name
    return name.startswith(("$", ".")) or name.casefold() == "system volume information"


def usable_folder(path: Path) -> bool:
    """An existing folder that is not a link, junction or network path."""
    text = str(path)
    if text.startswith(("\\\\", "//")):
        return False
    try:
        if not path.is_absolute() or path.is_symlink() or not path.is_dir():
            return False
        attrs = getattr(path.lstat(), "st_file_attributes", 0)
    except OSError:
        return False
    return not attrs & _REPARSE


def subfolders(folder: Path, *, limit: int = MAX_CHILDREN, max_scanned: int = MAX_SCANNED,
               seconds: float = SECONDS) -> tuple[list[str], bool]:
    """Names of the folders directly inside `folder`, sorted, and whether the list was cut short.
    Raises OSError when the folder can't be read."""
    names: list[str] = []
    more = False
    deadline = time.monotonic() + seconds
    seen = 0
    with os.scandir(folder) as entries:
        for entry in entries:
            seen += 1
            if seen > max_scanned or time.monotonic() >= deadline:
                more = True
                break
            if not _skipped(entry):
                names.append(entry.name)
    names.sort(key=lambda n: (n.casefold(), n))
    if len(names) > limit:
        names, more = names[:limit], True
    return names, more


def chain(path: str, roots: list[str]) -> list[str]:
    """The folders from a root down to `path`, root first, using the root's own spelling;
    [] when `path` is not under one of `roots`. Only text is compared; nothing is read."""
    if not isinstance(path, str) or not path.strip():
        return []
    text = path.strip()
    if drive_letter(text) and len(text) == 2:
        text += "\\"   # "G:" means the drive's root here
    norm = ntpath.normpath(text) if ":" in text or "\\" in text else posixpath.normpath(text)
    for root in roots:
        windows = ":" in root
        mod = ntpath if windows else posixpath
        base = mod.normpath(root)
        prefix = base if base.endswith(("\\", "/")) else base + ("\\" if windows else "/")
        same = mod.normcase(norm) == mod.normcase(base)
        if not same and not mod.normcase(norm).startswith(mod.normcase(prefix)):
            continue
        out = [root]
        rest = norm[len(prefix):] if not same else ""
        current = base
        for part in [p for p in re.split(r"[\\/]", rest) if p]:
            current = mod.join(current, part)
            out.append(current)
        return out
    return []
