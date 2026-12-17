"""Artwork from SteamGridDB (https://www.steamgriddb.com), the community artwork site.

Needs a free personal API key (steamgriddb.com -> Preferences -> API), stored in
%APPDATA%\\GameNow\\steamgriddb_key.txt. Per tile it fetches up to three separate assets:
  grid -> 2:3 portrait cover for the Games grid (600x900 preferred)
  wide -> landscape capsule for Home shelves (920x430 preferred, distinct from the hero)
  hero -> highest-resolution wide backdrop shown behind the title (3840x1240 / 1920x620)
Steam games are matched by App ID, everything else by searching for the tile's name.

Ownership ("auto" vs "custom"), per-slot generations, and migration schema live in
`art/artwork_meta.json` alongside the shared art files so every profile reads and respects
the same custom picks and in-flight automatic refreshes cannot overwrite newer picks or resets.
"""
from __future__ import annotations

import json
import os
import struct
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Iterable

from . import config, safeio

API = "https://www.steamgriddb.com/api/v2"
KEY_PATH = config.APP_DIR / "steamgriddb_key.txt"
ART_DIR = config.APP_DIR / "art"
ART_KINDS = ("grid", "wide", "hero")
META_FILENAME = "artwork_meta.json"
ART_SCHEMA = 2
# Static images only (no animated WebP/APNG), nothing NSFW or joke art.
FILTERS = {"mimes": "image/png,image/jpeg", "nsfw": "false", "humor": "false"}
PORTRAIT_FILTERS = {**FILTERS, "dimensions": "600x900,342x482"}
WIDE_FILTERS = {**FILTERS, "dimensions": "920x430,460x215"}
SQUARE_FILTERS = {**FILTERS, "dimensions": "1024x1024,512x512"}
EXTENSIONS = {"image/png": ".png", "image/jpeg": ".jpg"}

_commit_locks: dict[str, threading.Lock] = {}
_commit_locks_guard = threading.Lock()


class GridDBError(Exception):
    pass


def _base_dir(art_dir: Path | None) -> Path:
    return Path(ART_DIR if art_dir is None else art_dir)


def _commit_lock(art_dir: Path) -> threading.Lock:
    """Per-art-directory commit lock (never held across network calls)."""
    key = os.path.normcase(os.path.abspath(str(art_dir)))
    with _commit_locks_guard:
        return _commit_locks.setdefault(key, threading.Lock())


def image_dimensions(data: bytes) -> tuple[int, int] | None:
    """Parse (width, height) from PNG or JPEG bytes without external libraries."""
    if not isinstance(data, (bytes, bytearray)) or len(data) < 12:
        return None
    # PNG: 8-byte signature + IHDR chunk (width, height at bytes 16..24)
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        w, h = struct.unpack(">II", data[16:24])
        return (w, h) if w > 0 and h > 0 else None
    # JPEG: SOI (FFD8), scan markers until SOF frame header
    if data[:2] == b"\xff\xd8":
        i = 2
        n = len(data)
        sof_markers = {
            0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
            0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
        }
        while i + 3 < n:
            while i < n and data[i] != 0xFF:
                i += 1
            while i < n and data[i] == 0xFF:
                i += 1
            if i >= n:
                return None
            marker = data[i]
            i += 1
            if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
                continue
            if i + 2 > n:
                return None
            seg_len = struct.unpack(">H", data[i:i + 2])[0]
            if seg_len < 2 or i + seg_len > n:
                return None
            if marker in sof_markers and seg_len >= 7:
                h, w = struct.unpack(">HH", data[i + 3:i + 7])
                return (w, h) if w > 0 and h > 0 else None
            i += seg_len
    return None


def file_dimensions(path: Path) -> tuple[int, int] | None:
    """Read (width, height) from a local PNG/JPEG file header (bounded read)."""
    try:
        with Path(path).open("rb") as f:
            head = f.read(65536)
    except OSError:
        return None
    return image_dimensions(head)


def _load_meta_unlocked(base: Path) -> dict | None:
    """Return shared artwork metadata dict, empty dict if missing, or None if unreadable."""
    data, status = safeio.read_json(base / META_FILENAME)
    if status == safeio.MISSING:
        return {"version": 1, "tiles": {}}
    if status != safeio.OK or not isinstance(data, dict):
        return None
    tiles = data.get("tiles")
    if not isinstance(tiles, dict):
        return None
    return {"version": int(data.get("version") or 1), "tiles": tiles}


def _save_meta_unlocked(base: Path, meta: dict) -> None:
    safeio.write_json(base / META_FILENAME, meta)


def slot_meta(tile_id: str, kind: str, art_dir: Path | None = None) -> dict:
    """Shared metadata for one (tile_id, slot), or {} if none/unreadable."""
    if kind not in ART_KINDS:
        return {}
    base = _base_dir(art_dir)
    with _commit_lock(base):
        meta = _load_meta_unlocked(base)
        if not meta:
            return {}
        tile_map = meta["tiles"].get(tile_id)
        entry = tile_map.get(kind) if isinstance(tile_map, dict) else None
        return dict(entry) if isinstance(entry, dict) else {}


def custom_slots(tile_id: str, art_dir: Path | None = None) -> list[str]:
    """Slots currently owned by a user custom pick (and present on disk), shared across profiles."""
    base = _base_dir(art_dir)
    with _commit_lock(base):
        meta = _load_meta_unlocked(base)
        if not meta:
            return []
        tile_map = meta["tiles"].get(tile_id)
        if not isinstance(tile_map, dict):
            return []
        out = []
        for kind in ART_KINDS:
            entry = tile_map.get(kind)
            if isinstance(entry, dict) and entry.get("source") == "custom" and art_path(tile_id, kind, base) is not None:
                out.append(kind)
        return out


def slot_generation(tile_id: str, kind: str, art_dir: Path | None = None) -> int:
    """Monotonic generation counter for one (tile_id, slot) in shared metadata."""
    entry = slot_meta(tile_id, kind, art_dir)
    try:
        return int(entry.get("gen") or 0)
    except (TypeError, ValueError):
        return 0


def portrait_upgrade_needed(tile_id: str, art_dir: Path | None = None) -> bool:
    """True when an existing automatic Games `grid` file is a legacy non-portrait cover
    (schema < ART_SCHEMA, w >= h) that should be upgraded to a portrait cover.

    Protected manual picks (`source == "custom"`) and already-migrated covers (`schema >= 2`)
    return False. Existing portrait covers (`h > w`) are stamped `schema = 2` locally with no
    network call. Unreadable metadata or unknown image formats fail safe (return False).
    """
    base = _base_dir(art_dir)
    with _commit_lock(base):
        meta = _load_meta_unlocked(base)
        if meta is None:
            return False
        tile_map = meta["tiles"].get(tile_id)
        entry = tile_map.get("grid") if isinstance(tile_map, dict) else None
        entry = entry if isinstance(entry, dict) else {}
        if entry.get("source") == "custom":
            return False
        if int(entry.get("schema") or 0) >= ART_SCHEMA:
            return False
        existing = art_path(tile_id, "grid", base)
        if existing is None:
            return False
        dims = file_dimensions(existing)
        if dims is None:
            return False
        w, h = dims
        if h > w:
            # Already a portrait cover: record schema version so future startups skip inspection.
            tile_entry = meta["tiles"].setdefault(tile_id, {})
            if not isinstance(tile_entry, dict):
                tile_entry = {}
                meta["tiles"][tile_id] = tile_entry
            tile_entry["grid"] = {
                "source": entry.get("source") or "auto",
                "gen": int(entry.get("gen") or 0),
                "width": w,
                "height": h,
                "schema": ART_SCHEMA,
            }
            try:
                _save_meta_unlocked(base, meta)
            except OSError:
                pass
            return False
        return True


def read_key(path: Path = KEY_PATH) -> str:
    from . import secret
    try:
        return secret.reveal(path.read_text(encoding="utf-8").strip()) or ""
    except OSError:
        return ""


def save_key(key: str, path: Path = KEY_PATH) -> None:
    from . import secret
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


def find_game_id(name: str, key: str, get=None) -> int | None:
    """SteamGridDB game id for a name (first autocomplete match)."""
    getter = _get_json if get is None else get
    term = name.strip()
    if not term:
        return None
    results = getter(_url("/search/autocomplete/" + urllib.parse.quote(term, safe="")), key)
    for item in results if isinstance(results, list) else []:
        if isinstance(item, dict) and isinstance(item.get("id"), int):
            return item["id"]
    return None


def _base_path(tile: config.Tile, key: str, get=None) -> str | None:
    if tile.kind == config.STEAM:
        try:
            return f"steam/{int(tile.target)}"
        except (TypeError, ValueError):
            return None
    game_id = find_game_id(tile.name, key, get)
    return f"game/{game_id}" if game_id is not None else None


def _query_candidates(base: str, kind: str, key: str, get=None) -> list[dict]:
    getter = _get_json if get is None else get
    if kind == "hero":
        return rank_heroes(_usable(getter(_url(f"/heroes/{base}", FILTERS), key)))
    if kind == "wide":
        items = _usable(getter(_url(f"/grids/{base}", WIDE_FILTERS), key))
        if not items:
            items = _usable(getter(_url(f"/grids/{base}", SQUARE_FILTERS), key))
        return rank_grids(items, shape="wide")
    items = _usable(getter(_url(f"/grids/{base}", PORTRAIT_FILTERS), key))
    if not items:
        items = _usable(getter(_url(f"/grids/{base}", FILTERS), key))
    return rank_grids(items, shape="portrait")


def list_candidates(tile: config.Tile, kind: str, key: str, get=None, limit: int = 18) -> list[dict]:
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


def lookup_all(tile: config.Tile, key: str, get=None,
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


def lookup(tile: config.Tile, key: str, get=None) -> tuple[dict | None, dict | None]:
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
    base = _base_dir(art_dir)
    for ext in (".png", ".jpg", ".jpeg"):
        path = base / f"{tile_id}.{kind}{ext}"
        if path.exists():
            return path
    return None


def _download_bytes(url: str, timeout: float = 30) -> bytes:
    """Fetch image bytes from SteamGridDB's CDN. The API key is not sent there."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise GridDBError("refusing a non-https image address")
    request = urllib.request.Request(url, headers={"User-Agent": "GameNow"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read(20 * 1024 * 1024 + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise GridDBError(f"Could not download artwork: {exc}") from exc
    if not data:
        raise GridDBError("artwork download returned an empty file")
    if len(data) > 20 * 1024 * 1024:
        raise GridDBError("artwork file is unexpectedly large")
    return data


def _download(url: str, dest: Path, timeout: float = 30) -> None:
    """Fetch an image from SteamGridDB's CDN and write it atomically to `dest`."""
    data = _download_bytes(url, timeout=timeout)
    safeio.write_bytes(dest, data)


def _fetch_into_bytes(url: str, base: Path, dest_name: str,
                      download: Callable[[str, Path], None] | None) -> bytes:
    """Download outside the commit lock into isolated temp bytes so the visible file is untouched
    until commit-time ownership and generation checks pass."""
    if download is None or download is _download:
        return _download_bytes(url)
    base.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(base), prefix=dest_name + ".dl.", suffix=".tmp")
    os.close(fd)
    tmp_path = Path(tmp)
    try:
        download(url, tmp_path)
        data = tmp_path.read_bytes()
    finally:
        try:
            tmp_path.unlink()
        except OSError:
            pass
    if not data:
        raise GridDBError("artwork download returned an empty file")
    return data


def remove_art(tile_id: str, art_dir: Path | None = None, kinds: Iterable[str] = ART_KINDS) -> None:
    """Remove saved artwork files and clear/advance shared metadata under the commit lock."""
    base = _base_dir(art_dir)
    selected = [k for k in kinds if k in ART_KINDS]
    if not selected:
        return
    with _commit_lock(base):
        meta = _load_meta_unlocked(base)
        for kind in selected:
            path = art_path(tile_id, kind, base)
            if path is not None:
                try:
                    path.unlink()
                except OSError:
                    pass
        if meta is not None:
            tile_map = meta["tiles"].get(tile_id)
            if isinstance(tile_map, dict):
                for kind in selected:
                    tile_map.pop(kind, None)
                if not tile_map:
                    meta["tiles"].pop(tile_id, None)
                try:
                    _save_meta_unlocked(base, meta)
                except OSError:
                    pass


def reset_slot(tile_id: str, kind: str, art_dir: Path | None = None) -> int:
    """Clear custom ownership and remove only `kind`, bumping its generation so stale in-flight
    downloads cannot overwrite the reset slot. Returns the new generation."""
    if kind not in ART_KINDS:
        raise ValueError(f"unknown artwork slot: {kind!r}")
    base = _base_dir(art_dir)
    with _commit_lock(base):
        meta = _load_meta_unlocked(base)
        if meta is None:
            safeio.quarantine(base / META_FILENAME)
            meta = {"version": 1, "tiles": {}}
        path = art_path(tile_id, kind, base)
        if path is not None:
            try:
                path.unlink()
            except FileNotFoundError:
                pass
        tile_map = meta["tiles"].setdefault(tile_id, {})
        if not isinstance(tile_map, dict):
            tile_map = {}
            meta["tiles"][tile_id] = tile_map
        prev = tile_map.get(kind) if isinstance(tile_map.get(kind), dict) else {}
        new_gen = int(prev.get("gen") or 0) + 1
        tile_map[kind] = {"source": "auto", "gen": new_gen, "width": 0, "height": 0, "schema": 0}
        _save_meta_unlocked(base, meta)
        return new_gen


def save_record(tile_id: str, kind: str, record: dict, art_dir: Path | None = None,
                download: Callable[[str, Path], None] | None = None, *,
                source: str = "custom", expected_gen: int | None = None,
                require_portrait: bool = False) -> bool:
    """Download one SteamGridDB artwork record outside the commit lock, then atomically recheck
    shared ownership and slot generation before replacing the visible file.

    Returns True when the file was committed, or False when superseded by a custom pick /
    newer generation (or rejected by `require_portrait`). Raises GridDBError/OSError on I/O
    failure while leaving the previous usable artwork and shared metadata intact.
    """
    if kind not in ART_KINDS:
        raise ValueError(f"unknown artwork slot: {kind!r}")
    if source not in ("auto", "custom"):
        raise ValueError(f"unknown artwork source: {source!r}")
    base = _base_dir(art_dir)

    # Pre-check before network I/O so we don't waste bandwidth on already-protected slots.
    with _commit_lock(base):
        pre = _load_meta_unlocked(base)
        if pre is None and source == "auto":
            return False
        if pre is not None:
            tile_map = pre["tiles"].get(tile_id)
            entry = tile_map.get(kind) if isinstance(tile_map, dict) else None
            if isinstance(entry, dict):
                cur_gen = int(entry.get("gen") or 0)
                if source == "auto" and entry.get("source") == "custom" and art_path(tile_id, kind, base) is not None:
                    return False
                if expected_gen is not None and cur_gen != expected_gen:
                    return False
            elif expected_gen is not None and expected_gen != 0:
                return False

    ext = _extension(record)
    dest_name = f"{tile_id}.{kind}{ext}"
    # Phase 1: network download outside the commit lock.
    data = _fetch_into_bytes(str(record["url"]), base, dest_name, download)

    parsed_dims = image_dimensions(data)
    w, h = parsed_dims if parsed_dims is not None else _dims(record)
    if require_portrait and not (w > 0 and h > w):
        return False

    # Phase 2: short locked commit with ownership + generation recheck.
    with _commit_lock(base):
        meta = _load_meta_unlocked(base)
        if meta is None:
            if source == "auto":
                return False
            safeio.quarantine(base / META_FILENAME)
            meta = {"version": 1, "tiles": {}}
        tile_map = meta["tiles"].get(tile_id)
        entry = tile_map.get(kind) if isinstance(tile_map, dict) else None
        cur_gen = int(entry.get("gen") or 0) if isinstance(entry, dict) else 0
        cur_source = entry.get("source") if isinstance(entry, dict) else ""
        if source == "auto" and cur_source == "custom" and art_path(tile_id, kind, base) is not None:
            return False
        if expected_gen is not None and cur_gen != expected_gen:
            return False

        old = art_path(tile_id, kind, base)
        dest = base / dest_name
        backup = None
        if old is not None and old == dest:
            try:
                backup = old.read_bytes()
            except OSError:
                backup = None
        safeio.write_bytes(dest, data)
        new_tile_map = meta["tiles"].setdefault(tile_id, {})
        if not isinstance(new_tile_map, dict):
            new_tile_map = {}
            meta["tiles"][tile_id] = new_tile_map
        new_tile_map[kind] = {
            "source": source,
            "gen": cur_gen + 1,
            "width": w,
            "height": h,
            "schema": ART_SCHEMA,
        }
        try:
            _save_meta_unlocked(base, meta)
        except OSError:
            if backup is not None:
                try:
                    safeio.write_bytes(dest, backup)
                except OSError:
                    pass
            elif old != dest:
                try:
                    dest.unlink()
                except OSError:
                    pass
            raise
        if old is not None and old != dest:
            try:
                old.unlink()
            except OSError:
                pass
        return True


def fetch(tile: config.Tile, key: str, art_dir: Path | None = None, get=None,
          download: Callable[[str, Path], None] | None = None,
          skip_kinds: Iterable[str] = (), *,
          portrait_only_grid: bool = False) -> dict[str, bool]:
    """Download portrait grid, wide Home capsule, and hero art for a tile.

    Respects shared custom ownership (`artwork_meta.json`) across all profiles and checks
    per-slot generations at commit time so an in-flight refresh can never overwrite a manual
    pick or reset. When `portrait_only_grid` is True, an existing non-portrait Games cover
    is replaced only if SteamGridDB yields a verified portrait (`h > w`).
    """
    base = _base_dir(art_dir)
    skip = set(skip_kinds) | set(custom_slots(tile.id, base))
    wanted = [k for k in ART_KINDS if k not in skip]
    start_gens = {k: slot_generation(tile.id, k, base) for k in wanted}
    records = lookup_all(tile, key, get, kinds=wanted)
    got = {k: False for k in ART_KINDS}
    for kind in wanted:
        record = records.get(kind)
        if record is None:
            continue
        require_portrait = bool(portrait_only_grid and kind == "grid")
        if require_portrait:
            rw, rh = _dims(record)
            if not (rw > 0 and rh > rw):
                continue
        committed = save_record(
            tile.id,
            kind,
            record,
            art_dir=base,
            download=download,
            source="auto",
            expected_gen=start_gens[kind],
            require_portrait=require_portrait,
        )
        got[kind] = committed
    return got
