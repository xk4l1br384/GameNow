"""Plex: link an account with a code (no typing on the TV), find the player's server and
read its Continue Watching list.

Linking uses Plex's PIN flow, as TV apps do: GameNow asks plex.tv for a short code, the
player enters it at plex.tv/link on a phone, and plex.tv hands GameNow a token. The token,
the chosen server and a client id live in %APPDATA%\\GameNow\\plex.json.

Everything network-facing takes a `get`/`post` function so tests run without a network.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from . import config, log, safeio, secret

PLEX_TV = "https://plex.tv"
LINK_URL = "plex.tv/link"
STORE_PATH = config.APP_DIR / "plex.json"
ART_DIR = config.APP_DIR / "plex_art"
PRODUCT = "GameNow"
PIN_TIMEOUT = 15 * 60   # plex.tv codes expire after about 15 minutes


# --- stored link --------------------------------------------------------------------------

_lock = threading.Lock()


def load(path: Path = STORE_PATH) -> dict:
    """plex.json with its tokens decrypted (secret.py)."""
    data, _ = safeio.read_json(path)
    if not isinstance(data, dict):
        return {}
    if data.get("token"):
        data["token"] = secret.reveal(data["token"])
        if data["token"] is None:   # encrypted for another user or PC: link again
            data.pop("token")
    server = data.get("server")
    if isinstance(server, dict) and server.get("token"):
        server["token"] = secret.reveal(server["token"]) or ""
    return data


def _sealed(data: dict) -> dict:
    """A copy with the account and server tokens encrypted for storage."""
    out = dict(data)
    if out.get("token"):
        out["token"] = secret.protect(out["token"])
    if isinstance(out.get("server"), dict) and out["server"].get("token"):
        out["server"] = {**out["server"], "token": secret.protect(out["server"]["token"])}
    return out


def save(data: dict, path: Path = STORE_PATH) -> None:
    with _lock:
        safeio.write_json(path, _sealed(data))


def update(change, path: Path = STORE_PATH) -> dict:
    """Read, change and write plex.json as one step (no other update can run in between).
    `change(data)` edits the dict in place, or returns False to write nothing."""
    with _lock:
        data = load(path)
        if change(data) is False:
            return data
        safeio.write_json(path, _sealed(data))
        return data


def client_id(path: Path = STORE_PATH) -> str:
    """This PC's id for Plex (its device list shows GameNow under it). Made once."""
    data = load(path)
    if not data.get("client_id"):
        data["client_id"] = uuid.uuid4().hex
        save(data, path)
    return data["client_id"]


def linked(path: Path = STORE_PATH) -> bool:
    return bool(load(path).get("token"))


def unlink(path: Path = STORE_PATH) -> None:
    data = load(path)
    save({"client_id": data.get("client_id") or uuid.uuid4().hex}, path)


# --- HTTP ---------------------------------------------------------------------------------

def headers(client: str, token: str | None = None) -> dict:
    h = {"Accept": "application/json", "X-Plex-Product": PRODUCT, "X-Plex-Client-Identifier": client,
         "X-Plex-Device-Name": "GameNow", "X-Plex-Platform": "Windows"}
    if token:
        h["X-Plex-Token"] = token
    return h


def http_json(method: str, url: str, hdrs: dict, timeout: float = 10) -> object:
    req = urllib.request.Request(url, method=method, headers=hdrs, data=b"" if method == "POST" else None)
    with urllib.request.urlopen(req, timeout=timeout) as resp:   # noqa: S310 (fixed hosts)
        body = resp.read()
    return json.loads(body.decode("utf-8")) if body else {}


# --- linking (PIN flow) -------------------------------------------------------------------

def start_link(client: str, http=http_json) -> dict:
    """{'id', 'code'}: the code to enter at plex.tv/link."""
    data = http("POST", f"{PLEX_TV}/api/v2/pins?strong=false", headers(client))
    if not isinstance(data, dict) or not data.get("id") or not data.get("code"):
        raise ValueError("plex.tv did not return a code")
    return {"id": int(data["id"]), "code": str(data["code"])}


def check_link(client: str, pin_id: int, http=http_json) -> str | None:
    """The account token once the code has been entered, else None."""
    data = http("GET", f"{PLEX_TV}/api/v2/pins/{int(pin_id)}", headers(client))
    token = data.get("authToken") if isinstance(data, dict) else None
    return str(token) if token else None


# --- servers ------------------------------------------------------------------------------

def servers(client: str, token: str, http=http_json) -> list[dict]:
    """Media servers on the account, owned ones first:
    [{'name', 'machine', 'token', 'connections': [uri, ...] best first}]."""
    data = http("GET", f"{PLEX_TV}/api/v2/resources?includeHttps=1&includeRelay=1", headers(client, token))
    out = []
    for res in data if isinstance(data, list) else []:
        if not isinstance(res, dict) or "server" not in str(res.get("provides", "")):
            continue
        conns = [c for c in res.get("connections") or [] if isinstance(c, dict) and c.get("uri")]
        # Same network first, then direct remote, then Plex's relay (slow, but works).
        conns.sort(key=lambda c: (bool(c.get("relay")), not c.get("local")))
        out.append({"name": str(res.get("name") or "Plex"), "machine": str(res.get("clientIdentifier") or ""),
                    "token": str(res.get("accessToken") or token), "owned": bool(res.get("owned")),
                    "connections": [str(c["uri"]).rstrip("/") for c in conns]})
    out.sort(key=lambda s: not s["owned"])
    return out


def reachable(server: dict, client: str, http=http_json) -> str | None:
    """The first connection that answers, or None."""
    for uri in server["connections"]:
        try:
            http("GET", f"{uri}/identity", headers(client, server["token"]), 4)
            return uri
        except (OSError, ValueError, urllib.error.URLError):
            continue
    return None


# --- Continue Watching --------------------------------------------------------------------

def _metadata(data: object) -> list[dict]:
    container = data.get("MediaContainer") if isinstance(data, dict) else None
    if not isinstance(container, dict):
        return []
    found = [m for m in container.get("Metadata") or [] if isinstance(m, dict)]
    for hub in container.get("Hub") or []:   # /hubs/... can wrap items in a hub
        if isinstance(hub, dict):
            found += [m for m in hub.get("Metadata") or [] if isinstance(m, dict)]
    return found


def continue_watching(uri: str, client: str, token: str, http=http_json) -> list[dict]:
    """In-progress and next-up movies and episodes, as Plex lists them. Older servers lack the
    newer lists, so each is tried in turn. Raises OSError when the server did not answer at
    all, so the caller can tell "nothing to watch" from "server gone"."""
    answered = False
    last_error: Exception | None = None
    for path in ("/hubs/continueWatching/items", "/hubs/home/continueWatching", "/library/onDeck"):
        try:
            items = _metadata(http("GET", f"{uri}{path}", headers(client, token)))
        except (OSError, ValueError, urllib.error.URLError) as exc:
            last_error = exc
            continue
        answered = True
        if items:
            return items
    if not answered:
        raise OSError(f"Plex server did not answer: {last_error}")
    return []


def recently_added(uri: str, client: str, token: str, http=http_json) -> list[dict]:
    """Newest additions to the server's libraries (movies, episodes, seasons). Raises OSError
    when the server did not answer."""
    try:
        return _metadata(http("GET", f"{uri}/library/recentlyAdded?X-Plex-Container-Start=0"
                                     f"&X-Plex-Container-Size=30", headers(client, token)))
    except (ValueError, urllib.error.URLError) as exc:
        raise OSError(f"Plex server did not answer: {exc}") from exc


def minutes_left(meta: dict) -> int | None:
    duration, offset = int(meta.get("duration") or 0), int(meta.get("viewOffset") or 0)
    if not duration or not offset:
        return None
    return max(1, round((duration - offset) / 60000))


def card(meta: dict) -> dict:
    """What the page shows for one Plex item."""
    duration, offset = int(meta.get("duration") or 0), int(meta.get("viewOffset") or 0)
    left = minutes_left(meta)
    left_text = (f"{left // 60} h {left % 60} min left" if left and left >= 60 else f"{left} min left") if left else ""
    if meta.get("type") == "season":
        name = str(meta.get("parentTitle") or meta.get("title") or "")
        subtitle = str(meta.get("title") or "")
        poster = meta.get("thumb") or meta.get("parentThumb")
    elif meta.get("type") == "episode":
        name = str(meta.get("grandparentTitle") or meta.get("title") or "")
        episode = f"S{meta.get('parentIndex', '?')} E{meta.get('index', '?')}"
        subtitle = " · ".join(p for p in (episode, left_text or str(meta.get("title") or "")) if p)
        poster = meta.get("grandparentThumb") or meta.get("parentThumb") or meta.get("thumb")
    else:
        name = str(meta.get("title") or "")
        subtitle = " · ".join(p for p in (str(meta.get("year") or ""), left_text) if p)
        poster = meta.get("thumb")
    return {"key": str(meta.get("ratingKey") or ""), "name": name, "subtitle": subtitle,
            "episodeTitle": str(meta.get("title") or ""),
            "progress": round(offset / duration, 3) if duration and offset else 0,
            "poster": str(poster or ""), "art": str(meta.get("art") or meta.get("grandparentArt") or "")}


# --- Watchlist ----------------------------------------------------------------------------
# Kept by plex.tv for the account (not on the server). Items carry a Plex-wide guid; the same
# guid finds the film or show in the player's own library when it is there.

WATCHLIST_HOSTS = ("https://discover.provider.plex.tv", "https://metadata.provider.plex.tv")


def watchlist(client: str, token: str, http=http_json) -> list[dict]:
    """The account's watchlist, newest first. Raises OSError when plex.tv did not answer."""
    last: Exception | None = None
    for host in WATCHLIST_HOSTS:
        try:
            data = http("GET", f"{host}/library/sections/watchlist/all?sort=watchlistedAt:desc",
                        headers(client, token))
        except (OSError, ValueError, urllib.error.URLError) as exc:
            last = exc
            continue
        return _metadata(data)
    raise OSError(f"Plex watchlist not reachable: {last}")


def find_on_server(uri: str, client: str, token: str, guid: str, http=http_json) -> str | None:
    """The server's own ratingKey for a Plex guid (plex://movie/...), or None if it is not in
    the library."""
    if not guid:
        return None
    query = urllib.parse.urlencode({"guid": guid})
    try:
        items = _metadata(http("GET", f"{uri}/library/all?{query}", headers(client, token)))
    except (OSError, ValueError, urllib.error.URLError):
        return None
    for item in items:
        if item.get("ratingKey"):
            return str(item["ratingKey"])
    return None


def watchlist_card(meta: dict, local: bool) -> dict:
    kind = {"movie": "Film", "show": "Series"}.get(str(meta.get("type")), "")
    year = str(meta.get("year") or "")
    subtitle = " · ".join(p for p in (kind, year, "In your library" if local else "") if p)
    return {"key": str(meta.get("ratingKey") or ""), "guid": str(meta.get("guid") or ""),
            "name": str(meta.get("title") or ""), "subtitle": subtitle,
            "poster": str(meta.get("thumb") or ""), "art": str(meta.get("art") or "")}


def discover_url(rating_key: str) -> str:
    """Plex's own page for a title that is not on the player's server (where to watch it)."""
    key = urllib.parse.quote(f"/library/metadata/{rating_key}", safe="")
    return f"https://app.plex.tv/desktop/#!/provider/tv.plex.provider.discover/details?key={key}"


def web_url(machine: str, rating_key: str) -> str:
    """Plex's web player, on the item's page (Resume / Play)."""
    key = urllib.parse.quote(f"/library/metadata/{rating_key}", safe="")
    return f"https://app.plex.tv/desktop/#!/server/{machine}/details?key={key}"


def image_url(uri: str, token: str, path: str, width: int, height: int) -> str:
    query = urllib.parse.urlencode({"width": width, "height": height, "minSize": 1, "upscale": 1,
                                    "url": path, "X-Plex-Token": token})
    return f"{uri}/photo/:/transcode?{query}"


def cache_image(url: str, name: str, art_dir: Path = ART_DIR, fetch=None) -> Path | None:
    """Download an image once (posters stay local, so the page never sees the token)."""
    dest = art_dir / f"{hashlib.sha1(name.encode('utf-8')).hexdigest()[:16]}.jpg"
    if dest.exists():
        try:
            os.utime(dest, None)   # in use: the week before clean-up starts again
        except OSError:
            pass
        return dest
    try:
        art_dir.mkdir(parents=True, exist_ok=True)
        if fetch is None:
            with urllib.request.urlopen(url, timeout=15) as resp:   # noqa: S310
                data = resp.read()
        else:
            data = fetch(url)
        safeio.write_bytes(dest, data)
        return dest
    except (OSError, ValueError, urllib.error.URLError) as exc:
        log.write(f"plex: could not fetch artwork: {exc}")
        return None


def is_plex_image_host(url: str) -> bool:
    """Artwork addresses from plex.tv must point at Plex's own HTTPS hosts."""
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and (host == "plex.tv" or host.endswith(".plex.tv"))


def clear_images(art_dir: Path = ART_DIR) -> None:
    """Remove all cached Plex artwork (when the account is unlinked)."""
    try:
        for path in art_dir.glob("*.jpg"):
            path.unlink()
    except OSError:
        pass


def prune_images(keep: set[Path], art_dir: Path = ART_DIR, older_than: float = 7 * 86400) -> None:
    """Remove artwork not shown for a week."""
    now = time.time()
    try:
        for path in art_dir.glob("*.jpg"):
            if path not in keep and now - path.stat().st_mtime > older_than:
                path.unlink()
    except OSError:
        pass
