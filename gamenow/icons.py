"""Tile icons, cached as PNG in %APPDATA%\\GameNow\\icons.

Sources:
  Steam Big Picture -> steam.exe's own icon
  Steam game        -> Steam's library cache artwork for that App ID
  Program           -> the program's .exe icon
Conversion to PNG is done by make_icon.ps1 (System.Drawing ships with Windows).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from . import config, win

_PS1 = Path(__file__).with_name("make_icon.ps1")


def icon_path(tile: config.Tile) -> Path:
    return config.ICON_DIR / f"{tile.id}.png"


def _source_for(tile: config.Tile) -> Path | None:
    if tile.kind == config.BIG_PICTURE:
        base = win.steam_path()
        exe = base / "steam.exe" if base else None
        return exe if exe and exe.exists() else None

    if tile.kind == config.STEAM:
        base = win.steam_path()
        if not base:
            return None
        cache = base / "appcache" / "librarycache"
        for name in (f"{tile.target}_library_600x900.jpg", f"{tile.target}_header.jpg"):
            candidate = cache / name
            if candidate.exists():
                return candidate
        return None

    if tile.kind == config.PROGRAM:
        exe = Path(tile.target)
        return exe if exe.exists() else None

    return None


def build(tile: config.Tile) -> bool:
    """Create the PNG for a tile. Blocking (runs PowerShell), so call from a worker thread."""
    src = _source_for(tile)
    if src is None:
        return False
    dst = icon_path(tile)
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(_PS1),
             "-Src", str(src), "-Dst", str(dst)],
            capture_output=True, timeout=30, creationflags=win.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and dst.exists()


def remove(tile: config.Tile) -> None:
    try:
        icon_path(tile).unlink()
    except OSError:
        pass
