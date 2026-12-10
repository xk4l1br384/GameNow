"""Read-only installed-game identities and bounded, explicitly requested folder discovery."""
from __future__ import annotations

import hashlib
import ntpath
import os
import re
import time
from pathlib import Path

from . import config

STORE_SOURCES = ("steam", "epic", "gog")
SKIP_DIRS = {"windows", "programdata", "appdata", "system volume information", "$recycle.bin",
             "windowsapps", "steamapps", "redist", "_commonredist", "redistributables", "directx",
             "installer", "installers", "uninstall", "crashreporter", "support", ".git"}
SKIP_EXES = re.compile(r"^(?:unins\d*|uninstall.*|setup.*|install.*|update.*|vcredist.*|vc_redist.*|dxsetup|"
                       r"crashreport.*|crashpad.*|unitycrashhandler.*|ue4prereq.*|prereq.*|"
                       r"easyanticheat.*|battleye.*|beservice.*|helper.*|reporter.*)\.exe$", re.I)


# Steam installs these alongside games; they are tools, never added automatically.
STEAM_TOOLS = {"228980", "1007", "250820", "1070560", "1391110", "1628350", "1826330", "2180100",
               "858280", "961940", "1054830", "1113280", "1245040", "1420170", "1493710", "1580130",
               "1887720", "2348590", "2805730"}


def is_tool(tile: config.Tile) -> bool:
    return tile.kind == config.STEAM and tile.target in STEAM_TOOLS


def identity(tile: config.Tile) -> tuple[str, str] | None:
    if tile.kind == config.STEAM:
        return "steam", tile.target
    for source in ("epic", "gog", "local"):
        if tile.id.startswith(source + "-"):
            return source, tile.id
    return None


def identity_key(tile: config.Tile) -> str:
    pair = identity(tile)
    return ":".join(pair) if pair else ""


def hidden_key(tile: config.Tile) -> str:
    # Store identity survives discovery and older imports with random IDs.
    return identity_key(tile) or "tile:" + tile.id


def path_key(path: str) -> str:
    return ntpath.normcase(ntpath.normpath(path))


def local_tile(path: Path) -> config.Tile:
    target = str(path)
    digest = hashlib.sha256(path_key(target).encode("utf-8")).hexdigest()[:24]
    return config.Tile(config.PROGRAM, path.stem, target, config.PALETTE[int(digest[:6], 16) % len(config.PALETTE)],
                       id="local-" + digest)


def _reparse(path: Path) -> bool:
    try:
        info = path.lstat()
        return path.is_symlink() or bool(getattr(info, "st_file_attributes", 0) & 0x400)
    except OSError:
        return True


def is_file(path: str) -> bool:
    try:
        return Path(path).is_file()
    except OSError:
        return False


def scan_folder(root: Path, *, max_entries: int = 40000, max_candidates: int = 500,
                max_depth: int = 12, seconds: float = 12.0) -> tuple[list[config.Tile], bool]:
    """Return candidates and partial flag. Never execute or follow directory links.
    Filenames cannot reliably identify games. Slow filesystem calls can exceed the budget.
    """
    if str(root).startswith(("\\\\", "//")):
        raise ValueError("Network paths are not supported.")
    if not root.is_absolute() or not root.is_dir() or _reparse(root):
        raise ValueError("Choose an existing local drive or folder (not a shortcut).")
    found = []
    seen = 0
    partial = False
    deadline = time.monotonic() + seconds
    stack = [(root, 0)]
    while stack:
        folder, depth = stack.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    seen += 1
                    if seen > max_entries or len(found) >= max_candidates or time.monotonic() >= deadline:
                        return sorted(found, key=lambda t: (t.name.casefold(), t.target.casefold())), True
                    path = Path(entry.path)
                    try:
                        if entry.is_symlink() or _reparse(path):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if entry.name.casefold() in SKIP_DIRS:
                                continue
                            if depth < max_depth:
                                stack.append((path, depth + 1))
                            else:
                                partial = True
                        elif entry.is_file(follow_symlinks=False) and path.suffix.lower() == ".exe":
                            if not SKIP_EXES.match(entry.name):
                                found.append(local_tile(path))
                    except OSError:
                        partial = True
        except OSError:
            partial = True
    return sorted(found, key=lambda t: (t.name.casefold(), t.target.casefold())), partial
