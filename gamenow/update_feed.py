"""Where update manifests come from, and which keys each channel trusts (issue #22, D-71).

Stable and Preview build from the same branch but are separate channels: each has its own feed
(a manifest address), its own signed manifest and its own signing keys. A key only ever
verifies its own channel, so a Preview key can't vouch for a Stable release, and the same key
may not serve both.

PRODUCTION_KEYS and PRODUCTION_FEEDS are the trust anchors built into GameNow. They are empty
on purpose: making the keys (offline, by the owner), publishing and how users get their first
updater build are separate owner gates (#21, #22). With no key, the updater says updates
aren't set up and never installs anything, so an installed preview outside the lab can't
update. Filling them in later is a reviewed code change, never a setting.

The isolated Windows review lab turns the updater on for one process by setting
GAMENOW_UPDATE_LAB to a folder that holds lab.json:

    {"feed": "C:\\\\lab\\\\feed",
     "keys": {"stable": {"lab-stable-1": "<64 hex>"}, "preview": {"lab-preview-1": "<64 hex>"}}}

and, under the feed folder, one folder per channel with manifest.json, manifest.sig and
GameNow-Obsidian-Preview.exe. Lab key ids must start with "lab-" and only ever sign test
copies (tools/update_lab.py). Settings says "test feed" whenever the lab is on.
"""
from __future__ import annotations

import contextlib
import http.client
import json
import os
from pathlib import Path
from typing import BinaryIO, Iterator, Mapping, NamedTuple
from urllib.parse import urlsplit

from . import safefetch, update_offer

LAB_ENV = "GAMENOW_UPDATE_LAB"
# Per channel: key id -> raw 32-byte Ed25519 public key. Empty until the owner adds real keys.
PRODUCTION_KEYS: dict[str, dict[str, bytes]] = {update_offer.STABLE: {}, update_offer.PREVIEW: {}}
# Per channel: the https address of manifest.json (manifest.sig sits beside it). Empty until
# publishing is decided.
PRODUCTION_FEEDS: dict[str, str] = {update_offer.STABLE: "", update_offer.PREVIEW: ""}
MAX_LAB_FILE = 8 * 1024
READ_CHUNK = 256 * 1024

# Why a channel has nothing to offer.
NO_RELEASE = "no-release"      # nothing published for this channel
UNAVAILABLE = "unavailable"    # the feed could not be reached or read


class FeedError(Exception):
    def __init__(self, kind: str, detail: str) -> None:
        super().__init__(detail)
        self.kind = kind


class Source(NamedTuple):
    kind: str                                   # "production", "lab" or "none"
    keys: Mapping[str, Mapping[str, bytes]]     # channel -> trusted keys
    feed: object | None                         # FolderFeed or HttpsFeed
    reason: str                                 # why updates are off ("" when on)


def any_production_trust() -> bool:
    return any(PRODUCTION_KEYS.get(c) for c in update_offer.CHANNELS) or any(PRODUCTION_FEEDS.values())


def source(env: Mapping[str, str] | None = None) -> Source:
    env = os.environ if env is None else env
    folder = (env.get(LAB_ENV) or "").strip()
    if folder:
        if any_production_trust():
            # A build that trusts real keys never lets an environment variable replace them.
            return Source("none", {}, None, "Test feed not used: this build has real update keys.")
        if _network_path(folder):
            return Source("none", {}, None, "Test feed not used: the lab must be on this PC.")
        return _lab(Path(folder))
    problem = _check_keys(PRODUCTION_KEYS)
    if problem or not any(PRODUCTION_KEYS.get(c) for c in update_offer.CHANNELS):
        return Source("none", {}, None, "Updates aren't set up for this build yet.")
    return Source("production", PRODUCTION_KEYS, HttpsFeed(PRODUCTION_FEEDS), "")


def _network_path(path: str) -> bool:
    """A UNC or device path (\\\\server\\share, //server/share, \\\\?\\...): opening one can send
    the user's network credentials to another machine, so the lab refuses them."""
    return path.replace("/", "\\").startswith("\\\\")


def _check_keys(keys: Mapping[str, Mapping[str, bytes]]) -> str:
    """'' when every channel's keys are its own; otherwise what is wrong."""
    seen_ids: dict[str, str] = {}
    seen_keys: dict[bytes, str] = {}
    for channel in update_offer.CHANNELS:
        for kid, raw in (keys.get(channel) or {}).items():
            if seen_ids.setdefault(kid, channel) != channel or seen_keys.setdefault(raw, channel) != channel:
                return "each channel needs its own key."
    if set(keys) - set(update_offer.CHANNELS):
        return "keys are listed for an unknown channel."
    return ""


def _lab(folder: Path) -> Source:
    off = lambda why: Source("none", {}, None, f"Test feed not used: {why}")   # noqa: E731
    try:
        raw = (folder / "lab.json").read_bytes()
    except OSError:
        return off("lab.json is missing.")
    if len(raw) > MAX_LAB_FILE:
        return off("lab.json is too large.")
    try:
        doc = json.loads(raw.decode("utf-8-sig"))
        feed = Path(str(doc["feed"]))
        keys = {str(channel): {str(k): update_offer.parse_public_key(v) for k, v in dict(listed).items()}
                for channel, listed in dict(doc["keys"]).items()}
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        return off("lab.json is not valid.")
    if not any(keys.get(c) for c in update_offer.CHANNELS):
        return off("lab.json lists no keys.")
    problem = _check_keys(keys)
    if problem:
        return off(problem)
    production = {k for c in update_offer.CHANNELS for k in PRODUCTION_KEYS.get(c, {})}
    if any(not k.startswith("lab-") or k in production for listed in keys.values() for k in listed):
        return off("lab key ids must start with lab-.")
    if _network_path(str(doc["feed"])):
        return off("the lab must be on this PC.")
    if not feed.is_absolute() or not feed.is_dir():
        return off("the feed folder does not exist.")
    return Source("lab", keys, FolderFeed(feed), "")


def _read_limited(stream: BinaryIO, limit: int, what: str) -> bytes:
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise OSError(f"{what} is larger than {limit} bytes")
    return data


class FolderFeed:
    """The lab feed: <feed>/<channel>/manifest.json, manifest.sig and the exe itself."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def read(self, channel: str) -> tuple[bytes, bytes]:
        if channel not in update_offer.CHANNELS:
            raise FeedError(NO_RELEASE, "unknown channel")
        here = self.folder / channel
        if not (here / update_offer.MANIFEST_NAME).exists():
            if not self.folder.is_dir():
                raise FeedError(UNAVAILABLE, "the feed folder is not reachable")
            raise FeedError(NO_RELEASE, f"no {channel} manifest")
        try:
            with open(here / update_offer.MANIFEST_NAME, "rb") as f:
                meta = _read_limited(f, update_offer.MAX_METADATA_BYTES, "manifest.json")
            with open(here / update_offer.SIGNATURE_NAME, "rb") as f:
                sig = _read_limited(f, update_offer.MAX_SIGNATURE_BYTES, "manifest.sig")
        except OSError as exc:
            raise FeedError(UNAVAILABLE, f"could not read the manifest: {exc}") from exc
        return meta, sig

    @contextlib.contextmanager
    def open_asset(self, offer: update_offer.Offer) -> Iterator[BinaryIO]:
        if offer.asset.url != offer.asset.name:
            raise OSError("a folder feed serves the file beside its manifest")
        with open(self.folder / offer.channel / offer.asset.name, "rb") as f:
            yield f


class HttpsFeed:
    """A published feed: each channel's manifest.json at a fixed https address built into
    GameNow, manifest.sig beside it, and the exe at the https address the signed manifest
    names. Requests go only to public internet addresses (safefetch) and every hop must stay
    https; the signed size and digest decide whether the download is good."""

    def __init__(self, feeds: Mapping[str, str], open_url=None) -> None:
        self.feeds = dict(feeds)
        self._open_url = open_url or (lambda url: safefetch.open_url(url, https_only=True))

    @contextlib.contextmanager
    def _open(self, url: str) -> Iterator[http.client.HTTPResponse]:
        if urlsplit(url).scheme != "https":
            raise safefetch.FetchError("the address is not https")
        response, final = self._open_url(url)
        try:
            if urlsplit(final).scheme != "https":
                raise safefetch.FetchError("redirected away from https")
            yield response
        finally:
            response.close()

    def read(self, channel: str) -> tuple[bytes, bytes]:
        url = self.feeds.get(channel) or ""
        if not url:
            raise FeedError(NO_RELEASE, f"no {channel} feed in this build")
        sig_url = url.rsplit("/", 1)[0] + "/" + update_offer.SIGNATURE_NAME
        try:
            with self._open(url) as r:
                meta = _read_limited(r, update_offer.MAX_METADATA_BYTES, "manifest.json")
            with self._open(sig_url) as r:
                sig = _read_limited(r, update_offer.MAX_SIGNATURE_BYTES, "manifest.sig")
        except safefetch.FetchError as exc:
            if getattr(exc, "status", None) == 404:
                raise FeedError(NO_RELEASE, f"no {channel} manifest published") from exc
            raise FeedError(UNAVAILABLE, f"could not fetch the manifest: {exc}") from exc
        except (OSError, http.client.HTTPException) as exc:
            raise FeedError(UNAVAILABLE, f"could not fetch the manifest: {exc}") from exc
        return meta, sig

    @contextlib.contextmanager
    def open_asset(self, offer: update_offer.Offer) -> Iterator[BinaryIO]:
        with self._open(offer.asset.url) as response:
            length = response.getheader("Content-Length")
            if length and length.isdigit() and int(length) != offer.asset.size:
                raise OSError("the download size differs from the signed manifest")
            yield response
