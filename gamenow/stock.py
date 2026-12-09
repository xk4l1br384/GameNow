"""Stock tiles: entries GameNow always offers (Big Picture, Plex, YouTube Music, YouTube, Netflix).

They are added automatically, can be removed like any tile, and come back with the
"Restore stock tiles" setting. Pure Python, so it can be tested anywhere.
"""
from __future__ import annotations

import ntpath
import os
from dataclasses import dataclass
from pathlib import Path

from . import config

ICON_DIR = Path(__file__).resolve().parent / "web" / "stock"


@dataclass(frozen=True)
class Stock:
    id: str
    kind: str
    name: str
    target: str          # see config.Tile.target; for PROGRAM the first existing candidate wins
    color: str
    candidates: tuple[str, ...] = ()   # PROGRAM only: install locations to try, env vars allowed
    install_store_id: str = ""         # Microsoft Store product to open when not installed
    install_url: str = ""              # web page to open (inside GameNow) when not installed
    category: str = "app"              # items.CATEGORIES: the dashboard shelf it belongs on
    controller_support: str = "native" # "mouse_fallback": starts with the controller as a mouse
    tagline: str = ""                  # one line about the service, shown with the selected item


STOCK = (
    Stock(config.BIG_PICTURE, config.BIG_PICTURE, "Steam Big Picture", "", "#1a9fff", category="game",
          tagline="Your Steam library, made for the controller."),
    Stock("stock-plex", config.PROGRAM, "Plex", r"%ProgramFiles%\Plex\Plex HTPC\Plex HTPC.exe",
          "#e5a00d",
          candidates=(r"%ProgramFiles%\Plex\Plex HTPC\Plex HTPC.exe",
                      r"%ProgramFiles(x86)%\Plex\Plex HTPC\Plex HTPC.exe",
                      r"%LOCALAPPDATA%\Programs\Plex HTPC\Plex HTPC.exe"),
          install_url="https://www.plex.tv/apps-devices/", category="video",
          tagline="Stream movies, TV shows and your own media."),
    Stock("stock-ytmusic", config.WEB, "YouTube Music", "https://music.youtube.com/", "#ff0033",
          category="music", tagline="Music, playlists and mixes."),
    Stock("stock-youtube", config.TV, "YouTube", "https://www.youtube.com/tv", "#ff0000",
          category="video", tagline="Videos and channels, made for the big screen."),
    Stock("stock-netflix", config.STORE, "Netflix", "4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App",
          "#e50914", install_store_id="9WZDNCRFJ3TJ",
          category="video", controller_support="mouse_fallback", tagline="Movies, series and originals."),
)
BY_ID = {s.id: s for s in STOCK}


def is_stock(tile_id: str) -> bool:
    return tile_id in BY_ID


def to_tile(stock: Stock) -> config.Tile:
    return config.Tile(kind=stock.kind, name=stock.name, target=stock.target,
                       color=stock.color, id=stock.id)


def ensure(tiles: list[config.Tile], hidden: list[str]) -> list[config.Tile]:
    """Return tiles with every stock tile present (unless hidden) and up to date.

    Existing stock tiles keep their position; their kind, name and target follow the
    definition above so fixes reach existing installs. Missing ones are appended in order.
    """
    result: list[config.Tile] = []
    present = set()
    for tile in tiles:
        stock = BY_ID.get(tile.id)
        if stock is not None:
            if stock.id in hidden:
                continue
            present.add(stock.id)
            result.append(to_tile(stock))
        else:
            result.append(tile)
    for stock in STOCK:
        if stock.id not in present and stock.id not in hidden:
            result.append(to_tile(stock))
    return result


def program_path(stock: Stock, exists=os.path.isfile) -> str | None:
    """First install location of a stock program that exists on this PC."""
    for candidate in stock.candidates or (stock.target,):
        path = ntpath.expandvars(candidate)  # %VAR% syntax, on any OS (testable)
        if "%" not in path and exists(path):
            return path
    return None


def icon_file(tile_id: str) -> Path | None:
    """Bundled artwork for a stock tile (web/stock/<id>.png), if it has been added."""
    if not is_stock(tile_id):
        return None
    path = ICON_DIR / f"{tile_id}.png"
    return path if path.exists() else None
