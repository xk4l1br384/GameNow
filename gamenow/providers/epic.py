"""Epic Games: installed games read from the Epic Games Launcher's install records
(%ProgramData%\\Epic\\EpicGamesLauncher\\Data\\Manifests\\*.item, one JSON file per install).

Games start through the launcher's own link, as its library does: most Epic games refuse to
run when started directly. They count as running while a process runs from the install folder.
"""
from __future__ import annotations

import json
import ntpath
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from .. import config, items
from .base import Provider

PREFIX = "epic-"


def manifests_dir() -> Path:
    return Path(os.environ.get("ProgramData") or r"C:\ProgramData") / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"


@dataclass(frozen=True)
class Game:
    app_name: str
    name: str
    folder: str
    exe: str
    uri: str


def launch_uri(namespace: str, catalog_item: str, app_name: str) -> str:
    ident = quote(f"{namespace}:{catalog_item}:{app_name}", safe="")
    return f"com.epicgames.launcher://apps/{ident}?action=launch&silent=true"


def parse_manifest(data: object) -> Game | None:
    """A game from one install record, or None for add-ons, engines, plug-ins and
    unfinished installs."""
    if not isinstance(data, dict):
        return None
    app = str(data.get("AppName") or "")
    name = str(data.get("DisplayName") or "").strip()
    folder = str(data.get("InstallLocation") or "")
    if not app or not name or not folder or data.get("bIsIncompleteInstall"):
        return None
    main = data.get("MainGameAppName")
    if main and main != app:
        return None   # DLC installs carry the game's AppName here
    categories = [str(c).lower() for c in data.get("AppCategories") or []]
    if categories and "games" not in categories:
        return None   # Unreal Engine, plug-ins
    namespace = str(data.get("CatalogNamespace") or data.get("MainGameCatalogNamespace") or "")
    item = str(data.get("CatalogItemId") or data.get("MainGameCatalogItemId") or "")
    if not namespace or not item:
        return None
    exe = str(data.get("LaunchExecutable") or "")
    return Game(app, name, folder, ntpath.join(folder, exe) if exe else "", launch_uri(namespace, item, app))


def installed(folder: Path | None = None) -> list[Game]:
    folder = folder or manifests_dir()
    games = {}
    try:
        files = sorted(folder.glob("*.item"))
    except OSError:
        return []
    for path in files:
        try:
            game = parse_manifest(json.loads(path.read_text(encoding="utf-8-sig")))
        except (OSError, ValueError):
            continue
        if game is not None:
            games[game.app_name] = game
    return sorted(games.values(), key=lambda g: g.name.lower())


def exe_for(tile: config.Tile, folder: Path | None = None) -> str:
    """The game's own program, for its icon."""
    app = tile.id[len(PREFIX):]
    return next((g.exe for g in installed(folder) if g.app_name == app), "")


class EpicProvider(Provider):
    name = "epic"

    def __init__(self, folder: Path | None = None) -> None:
        self._folder = folder

    def owns(self, tile: config.Tile) -> bool:
        return tile.kind == config.URI and tile.id.startswith(PREFIX)

    def discover(self) -> list[config.Tile]:
        return [config.Tile(config.URI, g.name, g.uri, config.PALETTE[sum(map(ord, g.app_name)) % len(config.PALETTE)],
                            id=PREFIX + g.app_name, folder=g.folder)
                for g in installed(self._folder)]

    def category(self, tile: config.Tile) -> str:
        return items.GAME

    def process_match(self, tile: config.Tile) -> str:
        return tile.folder
