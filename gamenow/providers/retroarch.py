"""RetroArch: games from RetroArch's playlists, each started straight into its emulator core.

RetroArch keeps one playlist per system (playlists\\Nintendo - SNES.lpl and so on), written
when you scan a folder of games in RetroArch. Each entry gives the game file and, usually, the
core to run it with. GameNow turns each entry into a program tile:
    retroarch.exe -f -L "<core>.dll" "<game file>"
with an id "ra-<system>-<hash>", so the tile keeps working in builds that know nothing about
RetroArch. Box art comes from RetroArch's own thumbnails when it has downloaded them.
"""
from __future__ import annotations

import hashlib
import json
import ntpath
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .. import config, items, steam_library
from .base import Provider

PREFIX = "ra-"
STEAM_APPID = "1118310"   # RetroArch on Steam

# Short names for RetroArch's system playlists (by slug of the playlist name).
SYSTEMS = {
    "nintendo_nintendo_entertainment_system": "NES",
    "nintendo_super_nintendo_entertainment_system": "SNES",
    "nintendo_nintendo_64": "Nintendo 64",
    "nintendo_gamecube": "GameCube",
    "nintendo_wii": "Wii",
    "nintendo_game_boy": "Game Boy",
    "nintendo_game_boy_color": "Game Boy Color",
    "nintendo_game_boy_advance": "Game Boy Advance",
    "nintendo_nintendo_ds": "Nintendo DS",
    "sega_master_system_mark_iii": "Master System",
    "sega_mega_drive_genesis": "Mega Drive / Genesis",
    "sega_game_gear": "Game Gear",
    "sega_saturn": "Saturn",
    "sega_dreamcast": "Dreamcast",
    "sega_mega_cd_sega_cd": "Sega CD",
    "sega_32x": "32X",
    "sony_playstation": "PlayStation",
    "sony_playstation_2": "PlayStation 2",
    "sony_playstation_portable": "PSP",
    "nec_pc_engine_turbografx_16": "PC Engine / TurboGrafx-16",
    "snk_neo_geo_pocket_color": "Neo Geo Pocket Color",
    "atari_2600": "Atari 2600",
    "atari_7800": "Atari 7800",
    "atari_lynx": "Atari Lynx",
    "mame": "Arcade", "fbneo_arcade_games": "Arcade", "fbneo": "Arcade",
}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "games"


def system_name(system_slug: str) -> str:
    return SYSTEMS.get(system_slug) or system_slug.replace("_", " ").title()


def system_of(tile: config.Tile) -> str | None:
    """The system (shelf name) of a RetroArch tile, from its id; None for other tiles."""
    if not tile.id.startswith(PREFIX):
        return None
    return system_name(tile.id[len(PREFIX):].rsplit("-", 1)[0])


def thumbnail_name(label: str) -> str:
    """RetroArch's thumbnail file name for a game: these characters become underscores."""
    return re.sub(r'[&*/:`<>?\\|"]', "_", label)


@dataclass(frozen=True)
class Game:
    id: str
    name: str
    system: str
    rom: str
    core: str
    boxart: str   # '' when RetroArch has no thumbnail for it


@dataclass(frozen=True)
class Install:
    exe: Path
    playlists: Path
    thumbnails: Path


# --- finding RetroArch -------------------------------------------------------------------

def read_cfg(path: Path) -> dict[str, str]:
    """key = "value" lines of retroarch.cfg."""
    out = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            out[key.strip()] = value.strip().strip('"')
    return out


def _under(base: Path, rest: str) -> Path:
    """`base` joined with a path written with either slash."""
    return base.joinpath(*[part for part in re.split(r"[\\/]+", rest) if part])


def _resolve(base: Path, value: str, default: str) -> Path:
    """A RetroArch path setting: ':' at the start means the RetroArch folder; 'default' or
    empty means the usual place."""
    if not value or value == "default":
        return base / default
    if value.startswith(":"):
        return _under(base, value[1:])
    return Path(value)


def candidates(steam_root: Path | None) -> list[Path]:
    dirs = []
    for var, sub in (("APPDATA", "RetroArch"), ("ProgramFiles", "RetroArch"),
                     ("ProgramFiles", "RetroArch-Win64")):
        base = os.environ.get(var)
        if base:
            dirs.append(Path(base) / sub)
    drive = os.environ.get("SystemDrive", "C:") + "\\"
    dirs += [Path(drive) / "RetroArch-Win64", Path(drive) / "RetroArch"]
    if steam_root is not None:
        folder = steam_library.install_dir(steam_root, STEAM_APPID)
        if folder is not None:
            dirs.append(folder)
    return dirs


def find(dirs: list[Path]) -> Install | None:
    for folder in dirs:
        exe = folder / "retroarch.exe"
        if not exe.is_file():
            continue
        cfg = read_cfg(folder / "retroarch.cfg")
        return Install(exe, _resolve(folder, cfg.get("playlist_directory", ""), "playlists"),
                       _resolve(folder, cfg.get("thumbnails_directory", ""), "thumbnails"))
    return None


# --- playlists ---------------------------------------------------------------------------

def parse_playlist(text: str) -> tuple[list[dict], str]:
    """(entries, default core) from a playlist: the JSON format of RetroArch 1.7.6 and later,
    or the older six-lines-per-game format. Entries have path, label and core_path."""
    text = text.lstrip("﻿")
    if text.lstrip().startswith("{"):
        data = json.loads(text)
        entries = [e for e in data.get("items") or [] if isinstance(e, dict)]
        return entries, str(data.get("default_core_path") or "")
    lines = text.splitlines()
    entries = []
    for i in range(0, len(lines) - 5, 6):
        entries.append({"path": lines[i], "label": lines[i + 1], "core_path": lines[i + 2]})
    return entries, ""


def _usable_core(value: str, base: Path) -> str:
    value = (value or "").strip()
    if not value or value.upper() == "DETECT":
        return ""
    if value.startswith(":"):
        value = str(_under(base, value[1:]))
    return value


def games_in(install: Install, exists: Callable[[str], bool] = os.path.isfile) -> list[Game]:
    """Every game in every playlist that has a core to run it with. Entries whose core is
    left to RetroArch to "detect" fall back to the playlist's default core, else are skipped."""
    found: dict[str, Game] = {}
    base = install.exe.parent
    try:
        playlists = sorted(install.playlists.glob("*.lpl"))
    except OSError:
        return []
    for playlist in playlists:
        try:
            entries, default_core = parse_playlist(playlist.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        system_slug = slug(playlist.stem)
        for entry in entries:
            rom = str(entry.get("path") or "").strip()
            core = _usable_core(str(entry.get("core_path") or ""), base) or _usable_core(default_core, base)
            if not rom or not core or not exists(core):
                continue
            label = str(entry.get("label") or "").strip() or ntpath.splitext(ntpath.basename(rom.split("#")[0]))[0]
            digest = hashlib.sha1(f"{playlist.stem}|{rom}".lower().encode("utf-8")).hexdigest()[:10]
            art = install.thumbnails / playlist.stem / "Named_Boxarts" / (thumbnail_name(label) + ".png")
            game = Game(f"{PREFIX}{system_slug}-{digest}", label, system_name(system_slug), rom, core,
                        str(art) if art.is_file() else "")
            found[game.id] = game
    return sorted(found.values(), key=lambda g: (g.system.lower(), g.name.lower()))


def launch_args(game: Game) -> str:
    return f'-f -L "{game.core}" "{game.rom}"'


class RetroArchProvider(Provider):
    name = "retroarch"

    def __init__(self, steam_root: Callable[[], Path | None], dirs: list[Path] | None = None) -> None:
        self._steam_root = steam_root
        self._dirs = dirs
        self._art: dict[str, str] | None = None   # tile id -> box art, read on first use

    def install(self) -> Install | None:
        return find(self._dirs if self._dirs is not None else candidates(self._steam_root()))

    def games(self) -> list[Game]:
        install = self.install()
        games = games_in(install) if install else []
        self._art = {g.id: g.boxart for g in games if g.boxart}
        return games

    def owns(self, tile: config.Tile) -> bool:
        return tile.kind == config.PROGRAM and tile.id.startswith(PREFIX)

    def discover(self) -> list[config.Tile]:
        install = self.install()
        if install is None:
            return []
        palette = config.PALETTE
        return [config.Tile(config.PROGRAM, g.name, str(install.exe), palette[int(g.id[-6:], 16) % len(palette)],
                            id=g.id, args=launch_args(g))
                for g in self.games()]

    def category(self, tile: config.Tile) -> str:
        return items.GAME

    def process_match(self, tile: config.Tile) -> str:
        return tile.args

    def artwork(self, tile: config.Tile) -> dict[str, Path]:
        if self._art is None:
            try:
                self.games()
            except OSError:
                self._art = {}
        path = (self._art or {}).get(tile.id)
        return {"poster": Path(path)} if path else {}
