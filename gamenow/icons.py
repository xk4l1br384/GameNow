"""Tile icons, cached as PNG in %APPDATA%\\GameNow\\icons.

Sources:
  Steam Big Picture -> steam.exe's own icon
  Steam game        -> Steam's library cache artwork for that App ID
  Program           -> the program's .exe icon
Conversion to PNG is done by make_icon.ps1 (System.Drawing ships with Windows).
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from . import config, log, steam_library, win

_PS1 = Path(__file__).with_name("make_icon.ps1")


def icon_path(tile: config.Tile) -> Path:
    return config.ICON_DIR / f"{tile.id}.png"


def _source_for(tile: config.Tile) -> Path | None:
    if tile.kind == config.BIG_PICTURE:
        candidates = []
        base = win.steam_path()
        if base:
            candidates.append(base / "steam.exe")
        candidates.append(Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam" / "steam.exe")
        for candidate in candidates:
            if candidate.exists():
                return candidate
        return None

    if tile.kind == config.STEAM:
        base = win.steam_path()
        if not base:
            return None
        return (steam_library.library_art(base, tile.target, "portrait")
                or steam_library.library_art(base, tile.target, "header"))

    if tile.kind == config.PROGRAM:
        exe = Path(os.path.expandvars(tile.target))
        return exe if exe.exists() else None

    if tile.kind == config.URI:   # Epic: the game's own program
        from .providers import epic
        exe = epic.exe_for(tile)
        return Path(exe) if exe and Path(exe).exists() else None

    return None


def build(tile: config.Tile, source: Path | None = None) -> bool:
    """Create the PNG for a tile, from `source` (e.g. RetroArch box art) or the usual place.
    Blocking (runs PowerShell), so call from a worker thread."""
    src = source if source is not None and source.exists() else _source_for(tile)
    if src is None:
        log.write(f"icon: no source image found for '{tile.name}' ({tile.kind})")
        return False
    dst = icon_path(tile)
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(_PS1),
             "-Src", str(src), "-Dst", str(dst)],
            capture_output=True, timeout=30, creationflags=win.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.write(f"icon: could not run PowerShell for '{tile.name}': {exc}")
        return False
    if result.returncode != 0 or not dst.exists():
        err = result.stderr.decode(errors="replace").strip()[:400]
        log.write(f"icon: conversion failed for '{tile.name}' from {src}: {err}")
        return False
    return True


def remove(tile: config.Tile) -> None:
    try:
        icon_path(tile).unlink()
    except OSError:
        pass
