"""Artwork from SteamGridDB (https://www.steamgriddb.com), the community artwork site.

Needs a free personal API key (steamgriddb.com -> Preferences -> API), stored in
%APPDATA%\\GameNow\\steamgriddb_key.txt. Per tile it fetches up to three separate assets:
  grid -> 2:3 portrait cover for the Games grid (600x900 preferred)
  wide -> landscape capsule for Home shelves (920x430 preferred, distinct from the hero)
  hero -> highest-resolution wide backdrop shown behind the title (3840x1240 / 1920x620)
Steam games are matched by App ID, everything else by searching for the tile's name.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Iterable

from . import config

API = "https://www.steamgriddb.com/api/v2"
KEY_PATH = config.APP_DIR / "steamgriddb_key.txt"
ART_DIR = config.APP_DIR / "art"
ART_KINDS = ("grid", "wide", "hero")
# Static images only (no animated WebP/APNG), nothing NSFW or joke art.
FILTERS = {"mimes": "image/png,image/jpeg", "nsfw": "false", "humor": "false"}
PORTRAIT_FILTERS = {**FILTERS, "dimensions": "600x900,342x482"}
WIDE_FILTERS = {**FILTERS, "dimensions": "920x430,460x215"}
SQUARE_FILTERS = {**FILTERS, "dimensions": "1024x1024,512x512"}
EXTENSIONS = {"image/png": ".png", "image/jpeg": ".jpg"}


class GridDBError(Exception):
    pass


def read_key(path: Path = KEY_PATH) -> str:
    from . import secret
    try:
        return secret.reveal(path.read_text(encoding="utf-8").strip()) or ""
    except OSError:
        return ""


def save_key(key: str, path: Path = KEY_PATH) -> None:
    from . import safeio, secret
    safeio.write_text(path, secret.protect(key.strip()))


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


def _usable(items: object) -> list[dict]:
    if not isinstance(items, list):
        return []
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if not url or urllib.parse.urlparse(url).scheme != "https":
            continue
        out.append(item)
    return out


def _dims(item: dict) -> tuple[int, int]:
    try:
        w = max(0, int(item.get("width") or 0))
    except (TypeError, ValueError):
        w = 0
    try:
        h = max(0, int(item.get("height") or 0))
    except (TypeError, ValueError):
        h = 0
    return w, h


def _score(item: dict) -> int:
    try:
        return int(item.get("score") or 0)
    except (TypeError, ValueError):
        return 0


def rank_grids(items: list[dict], shape: str = "portrait") -> list[dict]:
    """Order SteamGridDB grid records for one target shape ("portrait", "wide", or "square"),
    preferring the highest-resolution match for that shape and then highest community score."""
    def tier(item: dict) -> int:
        w, h = _dims(item)
        if shape == "portrait":
            if w >= 600 and h > w:
                return 0
            if w and h > w:
                return 1
            if w and w == h:
                return 2
            return 3
        if shape == "wide":
            if w >= 920 and w > h:
                return 0
            if w and w > h:
                return 1
            if w and w == h:
                return 2
            return 3
        # square
        if w >= 1024 and w == h:
            return 0
        if w and w == h:
            return 1
        if w and h > w:
            return 2
        return 3

    usable = [i for i in (items or []) if isinstance(i, dict) and i.get("url")]
    return sorted(usable, key=lambda i: (tier(i), -_score(i), -(_dims(i)[0] * _dims(i)[1]), -_dims(i)[0]))


def choose_grid(items: list[dict], shape: str = "portrait") -> dict | None:
    """Best tile picture for the target shape ("portrait" 2:3 by default, or "wide" / "square")."""
    ranked = rank_grids(items, shape=shape)
    return ranked[0] if ranked else None


def rank_heroes(items: list[dict]) -> list[dict]:
    """Order SteamGridDB hero backdrops by highest quality tier (4K >= 3840w, HD >= 1920w),
    then community score and pixel area."""
    def tier(item: dict) -> int:
        w, _ = _dims(item)
        if w >= 3840:
            return 0
        if w >= 1920:
            return 1
        return 2

    usable = [i for i in (items or []) if isinstance(i, dict) and i.get("url")]
    return sorted(usable, key=lambda i: (tier(i), -_score(i), -(_dims(i)[0] * _dims(i)[1]), -_dims(i)[0]))


def choose_hero(items: list[dict]) -> dict | None:
    ranked = rank_heroes(items)
    return ranked[0] if ranked else None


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


def _base_path(tile: config.Tile, key: str, get=_get_json) -> str | None:
    if tile.kind == config.STEAM:
        try:
            return f"steam/{int(tile.target)}"
        except (TypeError, ValueError):
            return None
    game_id = find_game_id(tile.name, key, get)
    return f"game/{game_id}" if game_id is not None else None


def _query_candidates(base: str, kind: str, key: str, get=_get_json) -> list[dict]:
    if kind == "hero":
        return rank_heroes(_usable(get(_url(f"/heroes/{base}", FILTERS), key)))
    if kind == "wide":
        items = _usable(get(_url(f"/grids/{base}", WIDE_FILTERS), key))
        if not items:
            items = _usable(get(_url(f"/grids/{base}", SQUARE_FILTERS), key))
        return rank_grids(items, shape="wide")
    # kind == "grid": 2:3 portrait cover for Games grid
    items = _usable(get(_url(f"/grids/{base}", PORTRAIT_FILTERS), key))
    if not items:
        items = _usable(get(_url(f"/grids/{base}", FILTERS), key))
    return rank_grids(items, shape="portrait")


def list_candidates(tile: config.Tile, kind: str, key: str, get=_get_json, limit: int = 18) -> list[dict]:
    """Top SteamGridDB artwork candidates for one tile and slot ("grid", "wide", or "hero")."""
    if kind not in ART_KINDS:
        raise ValueError(f"unknown artwork slot: {kind!r}")
    base = _base_path(tile, key, get)
    if base is None:
        return []
    ranked = _query_candidates(base, kind, key, get)
    seen: set[str] = set()
    out: list[dict] = []
    for item in ranked:
        url = str(item.get("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        thumb = str(item.get("thumb") or "").strip()
        if not thumb or urllib.parse.urlparse(thumb).scheme != "https":
            thumb = url
        w, h = _dims(item)
        out.append({
            "id": item.get("id"),
            "url": url,
            "thumb": thumb,
            "mime": str(item.get("mime") or ""),
            "width": w,
            "height": h,
            "score": _score(item),
            "style": str(item.get("style") or ""),
        })
        if len(out) >= max(1, int(limit)):
            break
    return out


def lookup_all(tile: config.Tile, key: str, get=_get_json,
               kinds: Iterable[str] = ART_KINDS) -> dict[str, dict | None]:
    """Best SteamGridDB record per requested slot ("grid", "wide", "hero")."""
    requested = [k for k in kinds if k in ART_KINDS]
    out: dict[str, dict | None] = {k: None for k in requested}
    if not requested:
        return out
    base = _base_path(tile, key, get)
    if base is None:
        return out
    for kind in requested:
        candidates = _query_candidates(base, kind, key, get)
        out[kind] = candidates[0] if candidates else None
    return out


def lookup(tile: config.Tile, key: str, get=_get_json) -> tuple[dict | None, dict | None]:
    """(grid, hero) image records for a tile, either may be None."""
    found = lookup_all(tile, key, get, kinds=("grid", "hero"))
    return found["grid"], found["hero"]


def _extension(record: dict) -> str:
    ext = EXTENSIONS.get(str(record.get("mime") or ""))
    if ext:
        return ext
    suffix = Path(urllib.parse.urlparse(str(record.get("url"))).path).suffix.lower()
    return suffix if suffix in (".png", ".jpg", ".jpeg") else ".png"


def art_path(tile_id: str, kind: str, art_dir: Path | None = None) -> Path | None:
    """The saved picture for a tile ("grid", "wide" or "hero"), whatever its extension."""
    base = ART_DIR if art_dir is None else art_dir
    for ext in (".png", ".jpg", ".jpeg"):
        path = base / f"{tile_id}.{kind}{ext}"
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
    from . import safeio
    safeio.write_bytes(dest, data)


def remove_art(tile_id: str, art_dir: Path | None = None, kinds: Iterable[str] = ART_KINDS) -> None:
    for kind in kinds:
        if kind not in ART_KINDS:
            continue
        path = art_path(tile_id, kind, art_dir)
        if path is not None:
            try:
                path.unlink()
            except OSError:
                pass


def save_record(tile_id: str, kind: str, record: dict, art_dir: Path | None = None,
                download: Callable[[str, Path], None] = _download) -> Path:
    """Download one SteamGridDB artwork record into `art_dir` and remove any old extension."""
    if kind not in ART_KINDS:
        raise ValueError(f"unknown artwork slot: {kind!r}")
    base = ART_DIR if art_dir is None else art_dir
    old = art_path(tile_id, kind, base)
    dest = base / f"{tile_id}.{kind}{_extension(record)}"
    download(str(record["url"]), dest)
    if old is not None and old != dest:
        try:
            old.unlink()
        except OSError:
            pass
    return dest


def fetch(tile: config.Tile, key: str, art_dir: Path | None = None, get=_get_json,
          download: Callable[[str, Path], None] = _download,
          skip_kinds: Iterable[str] = ()) -> dict[str, bool]:
    """Download portrait grid, wide Home capsule, and hero art for a tile.
    Slots listed in `skip_kinds` (e.g. user-picked custom artwork) are left untouched."""
    skip = set(skip_kinds)
    wanted = [k for k in ART_KINDS if k not in skip]
    records = lookup_all(tile, key, get, kinds=wanted)
    got = {k: False for k in ART_KINDS}
    for kind in wanted:
        record = records.get(kind)
        if record is None:
            continue
        save_record(tile.id, kind, record, art_dir=art_dir, download=download)
        got[kind] = True
    return got
