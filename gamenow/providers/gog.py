"""GOG: installed games from the registry GOG Galaxy and GOG's installers write
(HKLM\\SOFTWARE\\GOG.com\\Games\\<game id>, in the 32-bit registry view).

GOG games run without a launcher, so each becomes an ordinary program tile (the game's own
.exe and its launch arguments) with a "gog-" id; that keeps them working in older GameNow
builds too.
"""
from __future__ import annotations

from dataclasses import dataclass

from .. import config, items, win
from .base import Provider

PREFIX = "gog-"
GAMES_KEY = r"SOFTWARE\GOG.com\Games"


@dataclass(frozen=True)
class Game:
    game_id: str
    name: str
    exe: str
    args: str
    folder: str


def parse_entry(game_id: str, values: dict) -> Game | None:
    """A game from one registry key's values, or None for DLC and broken entries."""
    name = str(values.get("gameName") or values.get("GAMENAME") or "").strip()
    exe = str(values.get("exe") or values.get("EXE") or "").strip()
    if not game_id.isdigit() or not name or not exe.lower().endswith(".exe"):
        return None
    if str(values.get("dependsOn") or "").strip():
        return None   # DLC: installed into its game
    return Game(game_id, name, exe, str(values.get("launchParam") or "").strip(),
                str(values.get("path") or values.get("PATH") or "").strip())


def _read_registry() -> dict[str, dict]:
    import winreg

    out: dict[str, dict] = {}
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, GAMES_KEY, 0,
                              winreg.KEY_READ | winreg.KEY_WOW64_32KEY)
    except OSError:
        return out
    with root:
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            try:
                with winreg.OpenKey(root, sub) as key:
                    values, j = {}, 0
                    while True:
                        try:
                            name, value, _ = winreg.EnumValue(key, j)
                        except OSError:
                            break
                        values[name] = value
                        j += 1
                out[sub] = values
            except OSError:
                continue
    return out


def installed(read=None) -> list[Game]:
    if read is None:
        if not win.IS_WINDOWS:
            return []
        read = _read_registry
    games = [g for gid, values in read().items() if (g := parse_entry(gid, values)) is not None]
    return sorted(games, key=lambda g: g.name.lower())


class GogProvider(Provider):
    name = "gog"

    def __init__(self, read=None) -> None:
        self._read = read

    def owns(self, tile: config.Tile) -> bool:
        return tile.kind == config.PROGRAM and tile.id.startswith(PREFIX)

    def discover(self) -> list[config.Tile]:
        return [config.Tile(config.PROGRAM, g.name, g.exe, config.PALETTE[int(g.game_id) % len(config.PALETTE)],
                            id=PREFIX + g.game_id, args=g.args)
                for g in installed(self._read)]

    def category(self, tile: config.Tile) -> str:
        return items.GAME
