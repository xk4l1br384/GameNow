"""Artwork from SteamGridDB (https://www.steamgriddb.com), the community artwork site.

Needs a free personal API key (steamgriddb.com -> Preferences -> API), stored in
%APPDATA%\\GameNow\\steamgriddb_key.txt. Per tile it fetches:
  grid -> the tile picture (square preferred, else the 600x900 portrait style)
  hero -> the wide banner shown behind the title
Steam games are matched by App ID, everything else by searching for the tile's name.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

from . import config

API = "https://www.steamgriddb.com/api/v2"
KEY_PATH = config.APP_DIR / "steamgriddb_key.txt"
ART_DIR = config.APP_DIR / "art"
# Static images only (no animated WebP/APNG), nothing NSFW or joke art.
FILTERS = {"mimes": "image/png,image/jpeg", "nsfw": "false", "humor": "false"}
EXTENSIONS = {"image/png": ".png", "image/jpeg": ".jpg"}


class GridDBError(Exception):
    pass


def read_key(path: Path = KEY_PATH) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def save_key(key: str, path: Path = KEY_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key.strip(), encoding="utf-8")


def _get_json(url: str, key: str, timeout: float = 15) -> object:
    request = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {key}", "Accept": "application/json", "User-Agent": "GameNow",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            raise GridDBError("SteamGridDB rejected the API key. Check it in Settings.") from exc
        if exc.code == 404:
            return []  # no such game / no artwork
        raise GridDBError(f"SteamGridDB returned HTTP {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise GridDBError(f"Could not reach SteamGridDB: {exc}") from exc
    except ValueError as exc:
        raise GridDBError("SteamGridDB sent an unreadable reply.") from exc
    if not isinstance(payload, dict) or not payload.get("success"):
        errors = payload.get("errors") if isinstance(payload, dict) else None
        raise GridDBError(f"SteamGridDB error: {errors or 'unknown'}")
    return payload.get("data") or []


def _url(path: str, params: dict | None = None) -> str:
    query = urllib.parse.urlencode(params or {})
    return f"{API}{path}" + (f"?{query}" if query else "")


def choose_grid(items: list[dict]) -> dict | None:
    """Best tile picture: square first (tiles are near square), then portrait, then anything;
    within a shape the highest community score, then the largest."""
    def shape(item: dict) -> int:
        w, h = item.get("width") or 0, item.get("height") or 0
        if w and w == h:
            return 0
        if w and h > w:
            return 1
        return 2
    usable = [i for i in items if isinstance(i, dict) and i.get("url")]
    if not usable:
        return None
    return min(usable, key=lambda i: (shape(i), -(i.get("score") or 0), -(i.get("width") or 0)))


def choose_hero(items: list[dict]) -> dict | None:
    usable = [i for i in items if isinstance(i, dict) and i.get("url")]
    if not usable:
        return None
    return min(usable, key=lambda i: (-(i.get("score") or 0), -(i.get("width") or 0)))


def find_game_id(name: str, key: str, get=_get_json) -> int | None:
    """SteamGridDB game id for a name (first autocomplete match)."""
    term = name.strip()
    if not term:
        return None
    results = get(_url("/search/autocomplete/" + urllib.parse.quote(term, safe="")), key)
    for item in results if isinstance(results, list) else []:
        if isinstance(item, dict) and isinstance(item.get("id"), int):
            return item["id"]
    return None


def lookup(tile: config.Tile, key: str, get=_get_json) -> tuple[dict | None, dict | None]:
    """(grid, hero) image records for a tile, either may be None."""
    if tile.kind == config.STEAM:
        base = f"steam/{int(tile.target)}"
    else:
        game_id = find_game_id(tile.name, key, get)
        if game_id is None:
            return None, None
        base = f"game/{game_id}"
    grids = get(_url(f"/grids/{base}", FILTERS), key)
    heroes = get(_url(f"/heroes/{base}", FILTERS), key)
    return (choose_grid(grids if isinstance(grids, list) else []),
            choose_hero(heroes if isinstance(heroes, list) else []))


def _extension(record: dict) -> str:
    ext = EXTENSIONS.get(str(record.get("mime") or ""))
    if ext:
        return ext
    suffix = Path(urllib.parse.urlparse(str(record.get("url"))).path).suffix.lower()
    return suffix if suffix in (".png", ".jpg", ".jpeg") else ".png"


def art_path(tile_id: str, kind: str, art_dir: Path = ART_DIR) -> Path | None:
    """The saved picture for a tile ("grid" or "hero"), whatever its extension."""
    for ext in (".png", ".jpg", ".jpeg"):
        path = art_dir / f"{tile_id}.{kind}{ext}"
        if path.exists():
            return path
    return None


def _download(url: str, dest: Path, timeout: float = 30) -> None:
    """Fetch an image from SteamGridDB's CDN. The API key is not sent there."""
    if urllib.parse.urlparse(url).scheme != "https":
        raise GridDBError("refusing a non-https image address")
    request = urllib.request.Request(url, headers={"User-Agent": "GameNow"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read(20 * 1024 * 1024 + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise GridDBError(f"Could not download artwork: {exc}") from exc
    if len(data) > 20 * 1024 * 1024:
        raise GridDBError("artwork file is unexpectedly large")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(dest)


def remove_art(tile_id: str, art_dir: Path = ART_DIR) -> None:
    for kind in ("grid", "hero"):
        path = art_path(tile_id, kind, art_dir)
        if path is not None:
            try:
                path.unlink()
            except OSError:
                pass


def fetch(tile: config.Tile, key: str, art_dir: Path = ART_DIR, get=_get_json,
          download: Callable[[str, Path], None] = _download) -> tuple[bool, bool]:
    """Download grid and hero art for a tile. Returns (got_grid, got_hero)."""
    grid, hero = lookup(tile, key, get)
    got = []
    for kind, record in (("grid", grid), ("hero", hero)):
        if record is None:
            got.append(False)
            continue
        old = art_path(tile.id, kind, art_dir)
        dest = art_dir / f"{tile.id}.{kind}{_extension(record)}"
        download(str(record["url"]), dest)
        if old is not None and old != dest:
            try:
                old.unlink()
            except OSError:
                pass
        got.append(True)
    return got[0], got[1]
