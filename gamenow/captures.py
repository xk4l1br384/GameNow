"""Screenshots and recordings: taking a screenshot from the quick menu (Windows' own
Win+PrtScn, saved to Pictures\\Screenshots) and listing what Windows and Game Bar saved."""
from __future__ import annotations

import ctypes
import os
import time
from pathlib import Path

from . import win

EXTENSIONS = {".png": "image", ".jpg": "image", ".jpeg": "image", ".mp4": "video"}
FOLDERID_PICTURES = "{33E28130-4E1E-4676-835A-98395C3BC3BB}"
FOLDERID_VIDEOS = "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}"


def _known_folder(guid: str) -> Path | None:
    """A Windows known folder (follows OneDrive and moved libraries)."""
    if not win.IS_WINDOWS:
        return None

    class GUID(ctypes.Structure):
        _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16),
                    ("d", ctypes.c_ubyte * 8)]
    g = GUID()
    if ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p(guid), ctypes.byref(g)):
        return None
    path = ctypes.c_wchar_p()
    try:
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(path)):
            return None
        return Path(path.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(path)


def folders() -> list[Path]:
    """Pictures\\Screenshots (Win+PrtScn) and Videos\\Captures (Game Bar)."""
    out = []
    pictures, videos = _known_folder(FOLDERID_PICTURES), _known_folder(FOLDERID_VIDEOS)
    home = Path(os.environ.get("USERPROFILE", str(Path.home())))
    out.append((pictures or home / "Pictures") / "Screenshots")
    out.append((videos or home / "Videos") / "Captures")
    return out


def list_captures(dirs: list[Path], limit: int = 30) -> list[dict]:
    """Newest first: {path, name, kind, mtime, bytes}."""
    found = []
    for d in dirs:
        try:
            entries = list(os.scandir(d))
        except OSError:
            continue
        for e in entries:
            kind = EXTENSIONS.get(Path(e.name).suffix.lower())
            if kind is None or not e.is_file():
                continue
            try:
                st = e.stat()
            except OSError:
                continue
            found.append({"path": e.path, "name": e.name, "kind": kind,
                          "mtime": st.st_mtime, "bytes": st.st_size})
    found.sort(key=lambda c: -c["mtime"])
    return found[:limit]


def when_text(mtime: float, now: float | None = None) -> str:
    now = time.time() if now is None else now
    age = max(0, now - mtime)
    if age < 60:
        return "Just now"
    if age < 3600:
        return f"{int(age // 60)} min ago"
    if age < 86400:
        return f"{int(age // 3600)} h ago"
    return time.strftime("%d %b %Y", time.localtime(mtime))


def newest_mtime(dirs: list[Path]) -> float:
    latest = list_captures(dirs, limit=1)
    return latest[0]["mtime"] if latest else 0.0
