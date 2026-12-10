"""Pocket Casts: sign in, read your Up Next, new releases, in-progress episodes and podcasts,
and keep listening progress in step with your other devices.

Pocket Casts has no public API. This uses the same endpoints as its own apps (documented by
their open-source Android app and the Music Assistant project), so it may need changes if
Pocket Casts changes them.

Signing in, two ways:
- Device sign-in (as Pocket Casts' own TV app does): GameNow shows a short code and a QR code;
  you approve it at pocketcasts.com/pair on your phone, where you are already signed in, with
  Google or otherwise. No password is typed on the TV.
- Email and password (accounts made with Google can add a password with Pocket Casts'
  "Forgot password?" form).

Only the tokens are kept (encrypted, in pocketcasts.json next to this profile's settings),
never the password. Everything network-facing takes an `http` function so tests run offline.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import config, safeio, secret

API = "https://api.pocketcasts.com"
PODCAST_API = "https://podcast-api.pocketcasts.com"
STATIC = "https://static.pocketcasts.com"
PAIR_HOST = "pocketcasts.com/pair"
STORE_PATH = config.APP_DIR / "pocketcasts.json"
SCOPE = "tv"                 # the platform Pocket Casts' TV app signs in as; GameNow is a TV client
USER_AGENT = "GameNow"
DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"
MIN_POLL = 5                 # seconds between device sign-in checks (the server's minimum)
UNPLAYED, IN_PROGRESS, PLAYED = 1, 2, 3   # Pocket Casts' playing status values
COLOR = "#f43e37"
# Artwork size in pixels. The image server has only some sizes as JPEG (130, 140, 200, 280,
# 340, 400, 680 and 960 were there for every podcast tried; 480 is missing for all of them).
# 400 is sharp on a 1080p card and the hero, and small enough for a shelf of them.
ART_SIZE = 400


class PocketCastsError(Exception):
    """A request failed (network, server, or an answer GameNow does not understand)."""


class SignInError(PocketCastsError):
    """Wrong email or password, or a sign-in that has run out: sign in again."""


# --- HTTP -----------------------------------------------------------------------------------

def http_json(method: str, url: str, body: dict | None = None, token: str | None = None,
              timeout: float = 15) -> tuple[int, object]:
    """(status, parsed JSON). Never raises for an HTTP error status; raises OSError when the
    server cannot be reached."""
    headers = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode("utf-8") if body is not None else (b"" if method == "POST" else None)
    req = urllib.request.Request(url, method=method, headers=headers, data=data)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:   # noqa: S310 (fixed hosts)
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read() or b""
    except urllib.error.URLError as exc:
        raise OSError(str(exc.reason)) from exc
    try:
        return status, (json.loads(raw.decode("utf-8")) if raw else {})
    except ValueError:
        return status, {}


# --- stored sign-in -----------------------------------------------------------------------

_lock = threading.Lock()


def load(path: Path = STORE_PATH) -> dict:
    """pocketcasts.json with its tokens decrypted (secret.py)."""
    data, _ = safeio.read_json(path)
    if not isinstance(data, dict):
        return {}
    for key in ("access", "refresh"):
        if data.get(key):
            data[key] = secret.reveal(data[key])
            if data[key] is None:   # encrypted for another user or PC: sign in again
                data.pop(key)
    return data


def save(data: dict, path: Path = STORE_PATH) -> None:
    out = dict(data)
    for key in ("access", "refresh"):
        if out.get(key):
            out[key] = secret.protect(out[key])
    with _lock:
        safeio.write_json(path, out)


def signed_in(path: Path = STORE_PATH) -> bool:
    data = load(path)
    return bool(data.get("access") or data.get("refresh"))


def sign_out(path: Path = STORE_PATH) -> None:
    save({}, path)


def tokens_from(answer: object, now: float | None = None) -> dict:
    """The stored form of a sign-in answer (accessToken, refreshToken, expiresIn, ...)."""
    if not isinstance(answer, dict) or not answer.get("accessToken"):
        raise PocketCastsError("Pocket Casts did not send a sign-in token")
    now = time.time() if now is None else now
    expires = int(answer.get("expiresIn") or 0)
    return {"access": str(answer["accessToken"]), "refresh": str(answer.get("refreshToken") or ""),
            "expires_at": now + expires if expires else 0, "email": str(answer.get("email") or ""),
            "uuid": str(answer.get("uuid") or "")}


# --- signing in -----------------------------------------------------------------------------

def start_device(http=http_json) -> dict:
    """A new device sign-in: {device_code, user_code, verification_uri, verification_uri_complete,
    expires_in, interval}."""
    status, data = http("POST", f"{API}/device/authorize", {"scope": SCOPE})
    if status != 200 or not isinstance(data, dict) or not data.get("device_code") or not data.get("user_code"):
        raise PocketCastsError(f"Pocket Casts could not start sign-in (HTTP {status})")
    data["interval"] = max(MIN_POLL, int(data.get("interval") or MIN_POLL))
    return data


def poll_device(device_code: str, http=http_json) -> tuple[str, dict | None]:
    """('ok', tokens) once approved; ('pending', None) while waiting; ('slow', None) to wait
    longer; ('expired', None) for a new code; ('denied', None) or ('error', None) to stop."""
    status, data = http("POST", f"{API}/user/token", {"grant_type": DEVICE_GRANT, "device_code": device_code})
    if status == 200:
        return "ok", tokens_from(data)
    error = data.get("error") if isinstance(data, dict) else None
    return {"authorization_pending": "pending", "slow_down": "slow", "expired_token": "expired",
            "access_denied": "denied"}.get(error, "error"), None


def login_password(email: str, password: str, http=http_json) -> dict:
    status, data = http("POST", f"{API}/user/login_pocket_casts",
                        {"email": email, "password": password, "scope": SCOPE})
    if status == 200:
        return tokens_from(data)
    message = data.get("errorMessage") if isinstance(data, dict) else None
    if status in (400, 401, 403):
        raise SignInError(message or "Pocket Casts did not accept that email and password.")
    raise PocketCastsError(message or f"Pocket Casts could not sign in (HTTP {status})")


def refresh(refresh_token: str, http=http_json) -> dict:
    status, data = http("POST", f"{API}/user/token", {"grant_type": "refresh_token", "refresh_token": refresh_token})
    if status == 200:
        return tokens_from(data)
    if status in (400, 401, 403):
        raise SignInError("The Pocket Casts sign-in has run out. Sign in again.")
    raise PocketCastsError(f"Pocket Casts could not renew the sign-in (HTTP {status})")


class Client:
    """Signed-in requests: renews the access token when it runs out (once per request)."""

    def __init__(self, path: Path = STORE_PATH, http=http_json, clock=time.time) -> None:
        self.path, self.http, self.clock = path, http, clock

    def _renew(self, data: dict) -> dict:
        if not data.get("refresh"):
            raise SignInError("Sign in to Pocket Casts again.")
        fresh = refresh(data["refresh"], self.http)
        fresh["refresh"] = fresh["refresh"] or data["refresh"]
        save({**data, **fresh}, self.path)
        return fresh

    def call(self, path: str, body: dict | None = None, method: str = "POST") -> object:
        data = load(self.path)
        if not data.get("access") and not data.get("refresh"):
            raise SignInError("Sign in to Pocket Casts first.")
        if not data.get("access") or (data.get("expires_at") and self.clock() > data["expires_at"] - 60):
            data = {**data, **self._renew(data)}
        status, answer = self.http(method, f"{API}{path}", body, data["access"])
        if status == 401:
            data = {**data, **self._renew(data)}
            status, answer = self.http(method, f"{API}{path}", body, data["access"])
        if status == 401:
            raise SignInError("Sign in to Pocket Casts again.")
        if status != 200:
            raise PocketCastsError(f"Pocket Casts answered HTTP {status} for {path}")
        return answer

    # --- what to listen to -----------------------------------------------------------------

    def up_next(self) -> list[dict]:
        answer = self.call("/up_next/list")
        episodes = answer.get("episodes", []) if isinstance(answer, dict) else []
        if isinstance(episodes, dict):   # keyed by uuid, in queue order
            episodes = [{"uuid": k, **v} for k, v in episodes.items() if isinstance(v, dict)]
        return [e for e in episodes if isinstance(e, dict)]

    def _episodes(self, path: str) -> list[dict]:
        answer = self.call(path)
        episodes = answer.get("episodes", []) if isinstance(answer, dict) else []
        return [e for e in episodes if isinstance(e, dict)] if isinstance(episodes, list) else []

    def new_releases(self) -> list[dict]:
        return self._episodes("/user/new_releases")

    def in_progress(self) -> list[dict]:
        return self._episodes("/user/in_progress")

    def podcasts(self) -> list[dict]:
        answer = self.call("/user/podcast/list")
        shows = answer.get("podcasts", []) if isinstance(answer, dict) else []
        return [p for p in shows if isinstance(p, dict) and p.get("uuid")] if isinstance(shows, list) else []

    def episode(self, uuid: str) -> dict:
        answer = self.call("/user/episode", {"uuid": uuid})
        return answer if isinstance(answer, dict) else {}

    def show_episodes(self, podcast_uuid: str) -> tuple[str, list[dict]]:
        """A podcast's title and episodes, newest first (public, no sign-in needed)."""
        status, answer = self.http("GET", f"{PODCAST_API}/podcast/full/{podcast_uuid}")
        if status != 200 or not isinstance(answer, dict):
            raise PocketCastsError(f"Pocket Casts answered HTTP {status} for that podcast")
        show = answer.get("podcast") or {}
        episodes = [e for e in show.get("episodes") or [] if isinstance(e, dict) and e.get("uuid")]
        episodes.sort(key=lambda e: str(e.get("published") or ""), reverse=True)
        return str(show.get("title") or ""), episodes

    # --- keeping other devices in step -----------------------------------------------------

    def save_position(self, uuid: str, podcast: str, seconds: float) -> None:
        self.call("/sync/update_episode", {"uuid": uuid, "podcast": podcast, "status": IN_PROGRESS,
                                           "position": str(int(max(0, seconds)))})

    def mark_played(self, uuid: str, podcast: str) -> None:
        self.call("/sync/update_episode", {"uuid": uuid, "podcast": podcast, "status": PLAYED})

    def remove_from_up_next(self, uuid: str) -> None:
        self.call("/up_next/remove", {"version": 2, "uuids": [uuid]})


# --- shaping episodes for the page ------------------------------------------------------------

def artwork(podcast_uuid: str, size: int = ART_SIZE) -> str:
    return f"{STATIC}/discover/images/{size}/{podcast_uuid}.jpg" if podcast_uuid else ""


def _podcast_of(ep: dict) -> tuple[str, str]:
    """(podcast uuid, podcast title): the lists name them in a few different ways."""
    field = ep.get("podcast")
    uuid = ep.get("podcastUuid") or (field.get("uuid") if isinstance(field, dict) else field) or ""
    title = ep.get("podcastTitle") or (field.get("title") if isinstance(field, dict) else "") or ""
    return str(uuid), str(title)


def time_left(duration: int, played: int) -> str:
    left = max(0, int(duration) - int(played)) if duration else 0
    if not left:
        return ""
    minutes = max(1, round(left / 60))
    text = f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min"
    return f"{text} left" if played > 0 else text


def episode_card(ep: dict, titles: dict[str, str] | None = None, kicker: str = "Podcast") -> dict | None:
    """What the page shows for an episode. The audio address stays in Python (play_info)."""
    uuid = str(ep.get("uuid") or "")
    title = str(ep.get("title") or "").strip()
    if not uuid or not title:
        return None
    podcast, podcast_title = _podcast_of(ep)
    podcast_title = podcast_title or (titles or {}).get(podcast, "")
    duration = int(ep.get("duration") or 0)
    played = int(ep.get("playedUpTo") or ep.get("played_up_to") or 0)
    left = time_left(duration, played)
    return {
        "id": f"pc:{uuid}", "kind": "podcast", "name": title, "podcast": podcast_title,
        "subtitle": " · ".join(p for p in (podcast_title, left) if p), "kicker": kicker,
        "description": "", "icon": artwork(podcast), "fullArt": True, "hero": None,
        "progress": round(played / duration, 3) if duration and played else 0,
        "color": COLOR, "glyph": None, "category": "podcast", "provider": "pocketcasts", "fixed": True,
    }


def show_card(show: dict) -> dict | None:
    uuid = str(show.get("uuid") or "")
    title = str(show.get("title") or "").strip()
    if not uuid or not title:
        return None
    return {"id": f"pcs:{uuid}", "kind": "pcshow", "name": title, "subtitle": str(show.get("author") or ""),
            "kicker": "Podcast", "description": "", "icon": artwork(uuid), "fullArt": True, "hero": None,
            "progress": 0, "color": COLOR, "glyph": None, "category": "podcast", "provider": "pocketcasts",
            "fixed": True}


def play_info(ep: dict, titles: dict[str, str] | None = None) -> dict | None:
    """What the player needs: the audio address, where to resume, and what to show."""
    uuid, url = str(ep.get("uuid") or ""), str(ep.get("url") or "")
    if not uuid or not url.startswith(("https://", "http://")):
        return None
    podcast, podcast_title = _podcast_of(ep)
    duration = int(ep.get("duration") or 0)
    played = int(ep.get("playedUpTo") or ep.get("played_up_to") or 0)
    if ep.get("playingStatus") == PLAYED or (duration and played >= duration - 30):
        played = 0   # finished before: start again from the beginning
    return {"id": f"pc:{uuid}", "uuid": uuid, "podcastUuid": podcast, "title": str(ep.get("title") or ""),
            "podcast": podcast_title or (titles or {}).get(podcast, ""), "url": url,
            "position": played, "duration": duration, "art": artwork(podcast)}
