"""Where update offers come from, and which keys are trusted (issue #22, D-71).

PRODUCTION_KEYS is the trust anchor built into GameNow. It is empty on purpose: release-key
custody and how users get their first trusted build are separate owner gates (#21, #22). With
no key, the updater reports that updates are not set up and never installs anything, so an
installed preview outside the lab cannot update.

The isolated Windows review lab turns the updater on for one process by setting
GAMENOW_UPDATE_LAB to a folder that holds lab.json:

    {"feed": "C:\\\\lab\\\\feed", "keys": {"lab-test-1": "<64 hex public key>"}}

and, under the feed folder, one folder per channel with offer.json, offer.sig and
GameNow-Obsidian-Preview.exe. Lab key ids must start with "lab-", never match a production
id, and only ever sign test copies. Settings says "Test feed" whenever the lab is on.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping, NamedTuple

from . import update_offer

LAB_ENV = "GAMENOW_UPDATE_LAB"
PRODUCTION_KEYS: dict[str, bytes] = {}
MAX_LAB_FILE = 8 * 1024


class Source(NamedTuple):
    kind: str                 # "lab" or "none"
    keys: Mapping[str, bytes]
    feed: Path | None
    reason: str               # why updates are off ("" when on)


def source(env: Mapping[str, str] | None = None) -> Source:
    env = os.environ if env is None else env
    folder = (env.get(LAB_ENV) or "").strip()
    if not folder:
        if PRODUCTION_KEYS:
            # A real feed and its trust anchors arrive in a later, separately approved change.
            return Source("none", {}, None, "This build has no update feed yet.")
        return Source("none", {}, None, "Updates aren't set up for this build yet.")
    return _lab(Path(folder))


def _lab(folder: Path) -> Source:
    import json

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
        keys = {str(k): update_offer.parse_public_key(v) for k, v in dict(doc["keys"]).items()}
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        return off("lab.json is not valid.")
    if not keys:
        return off("lab.json lists no keys.")
    if any(not k.startswith("lab-") or k in PRODUCTION_KEYS for k in keys):
        return off("lab key ids must start with lab-.")
    if not feed.is_absolute() or not feed.is_dir():
        return off("the feed folder does not exist.")
    return Source("lab", keys, feed, "")


# --- reading the lab feed ----------------------------------------------------------------------

NO_RELEASE = "no-release"      # nothing published for this channel
UNAVAILABLE = "unavailable"    # the feed could not be read


class FeedError(Exception):
    def __init__(self, kind: str, detail: str) -> None:
        super().__init__(detail)
        self.kind = kind


def read_offer(feed: Path, channel: str) -> tuple[bytes, bytes]:
    """offer.json and offer.sig for a channel, size-limited."""
    if channel not in update_offer.CHANNELS:
        raise FeedError(NO_RELEASE, "unknown channel")
    folder = feed / channel
    if not (folder / "offer.json").exists():
        if not feed.is_dir():
            raise FeedError(UNAVAILABLE, "the feed folder is not reachable")
        raise FeedError(NO_RELEASE, f"no {channel} offer")
    try:
        meta = _read_limited(folder / "offer.json", update_offer.MAX_METADATA_BYTES)
        sig = _read_limited(folder / "offer.sig", update_offer.MAX_SIGNATURE_BYTES)
    except OSError as exc:
        raise FeedError(UNAVAILABLE, f"could not read the offer: {exc}") from exc
    return meta, sig


def asset_path(feed: Path, offer: update_offer.Offer) -> Path:
    return feed / offer.channel / offer.asset.name


def _read_limited(path: Path, limit: int) -> bytes:
    with open(path, "rb") as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise OSError(f"{path.name} is larger than {limit} bytes")
    return data
