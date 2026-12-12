"""Signed update manifests for GameNow Obsidian Preview (issue #22, D-71).

Each channel publishes two small files next to its build:

  manifest.json   the release description, signed byte for byte
  manifest.sig    {"key": "<key id>", "sig": "<base64 Ed25519 signature over manifest.json>"}

manifest.json binds everything the installed build relies on:

  {"schema": 1, "product": "GameNow-Obsidian-Preview", "channel": "preview",
   "build": 212, "commit": "<40 hex>",
   "published": "2026-12-12T15:40:00Z", "expires": "2027-01-11T15:40:00Z",
   "asset": {"name": "GameNow-Obsidian-Preview.exe", "size": 31457280, "sha256": "<64 hex>",
             "url": "https://.../GameNow-Obsidian-Preview.exe"}}

Trust comes only from keys built into the installed GameNow (or, for the isolated lab, from
the lab configuration, see update_feed.py), never from the feed, and each channel has its own
keys: a key id in manifest.sig only says which of the channel's keys to try. The signature is
checked with the `cryptography` package over the raw bytes before the JSON is parsed. Anything
unexpected fails closed: there is no unsigned fallback.

`build` is the release version: one rising sequence shared by both channels, so a lower number
on another channel never replaces a newer build (no downgrade by switching channel, and an
older signed manifest can't be replayed). `expires` stops a stale manifest from being served
for ever: an expired manifest says nothing about what is current, so it is refused rather
than read as "up to date". This module is pure: no files, network or clock.
"""
from __future__ import annotations

import base64
import binascii
import calendar
import json
import re
import time
from typing import Mapping, NamedTuple
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

SCHEMA = 1
PRODUCT = "GameNow-Obsidian-Preview"
ASSET_NAME = "GameNow-Obsidian-Preview.exe"
STABLE, PREVIEW = "stable", "preview"
CHANNELS = (STABLE, PREVIEW)
CHANNEL_NAMES = {STABLE: "Stable", PREVIEW: "Preview"}
MANIFEST_NAME, SIGNATURE_NAME = "manifest.json", "manifest.sig"
MAX_METADATA_BYTES = 16 * 1024
MAX_SIGNATURE_BYTES = 1024
MAX_ASSET_BYTES = 512 * 1024 * 1024
MAX_LIFETIME = 90 * 24 * 3600          # a manifest is valid for at most 90 days after publishing
MAX_URL = 2048

_KEY_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_FIELDS = {"schema", "product", "channel", "build", "commit", "published", "expires", "asset"}
_ASSET_FIELDS = {"name", "size", "sha256", "url"}

# Why a manifest was refused. Each is shown differently from "You're up to date".
BAD_SIGNATURE = "bad-signature"     # unknown key (or another channel's key), malformed or wrong signature
INVALID = "invalid"                 # signed, but not a well-formed manifest for this product
WRONG_CHANNEL = "wrong-channel"     # signed by this channel's key but describing another channel
EXPIRED = "expired"                 # past its expiry time: it no longer says what is current


class OfferError(Exception):
    def __init__(self, kind: str, detail: str) -> None:
        super().__init__(detail)
        self.kind = kind


class Asset(NamedTuple):
    name: str
    size: int
    sha256: str
    url: str          # an https address, or just the file name for a feed folder


class Offer(NamedTuple):
    channel: str
    build: int
    commit: str
    published: str
    expires: str
    asset: Asset
    key_id: str


def parse_public_key(text: str) -> bytes:
    """A trusted key written as 64 hex digits (the raw 32-byte Ed25519 public key)."""
    value = str(text or "").strip().lower()
    if not _HEX64.match(value):
        raise ValueError("a public key is 64 hex digits")
    raw = bytes.fromhex(value)
    Ed25519PublicKey.from_public_bytes(raw)     # raises ValueError for a malformed key
    return raw


def verify(metadata: bytes, signature_file: bytes, keys: Mapping[str, bytes]) -> Offer:
    """Check the signature over the exact manifest bytes with one channel's trusted keys, then
    the manifest itself."""
    if not keys:
        raise OfferError(BAD_SIGNATURE, "no trusted update keys for this channel")
    if not isinstance(metadata, bytes) or not metadata or len(metadata) > MAX_METADATA_BYTES:
        raise OfferError(INVALID, "manifest missing or too large")
    if not isinstance(signature_file, bytes) or len(signature_file) > MAX_SIGNATURE_BYTES:
        raise OfferError(BAD_SIGNATURE, "signature file missing or too large")
    try:
        sig_doc = json.loads(signature_file.decode("utf-8"))
        key_id = sig_doc["key"]
        raw_sig = base64.b64decode(sig_doc["sig"], validate=True)
    except (UnicodeDecodeError, ValueError, KeyError, TypeError, binascii.Error) as exc:
        raise OfferError(BAD_SIGNATURE, "malformed signature file") from exc
    if not isinstance(key_id, str) or not _KEY_ID.match(key_id) or key_id not in keys:
        raise OfferError(BAD_SIGNATURE, "signed by a key this channel does not trust")
    if len(raw_sig) != 64:
        raise OfferError(BAD_SIGNATURE, "signature has the wrong length")
    try:
        Ed25519PublicKey.from_public_bytes(keys[key_id]).verify(raw_sig, metadata)
    except (InvalidSignature, ValueError) as exc:
        raise OfferError(BAD_SIGNATURE, "signature does not match the manifest") from exc
    return _parse(metadata, key_id)


def _epoch(text: str) -> int:
    return calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%M:%SZ"))


def _valid_url(url) -> bool:
    if not isinstance(url, str) or not url or len(url) > MAX_URL or any(c.isspace() for c in url):
        return False
    if url == ASSET_NAME:
        return True
    parts = urlsplit(url)
    return parts.scheme == "https" and bool(parts.hostname) and "@" not in parts.netloc


def _parse(metadata: bytes, key_id: str) -> Offer:
    try:
        doc = json.loads(metadata.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise OfferError(INVALID, "manifest is not valid JSON") from exc
    if not isinstance(doc, dict) or set(doc) != _FIELDS:
        raise OfferError(INVALID, "manifest fields are not the expected set")
    if doc["schema"] != SCHEMA or isinstance(doc["schema"], bool):
        raise OfferError(INVALID, f"unsupported manifest schema {doc['schema']!r}")
    if doc["product"] != PRODUCT:
        raise OfferError(INVALID, "manifest is for another product")
    channel = doc["channel"]
    if channel not in CHANNELS:
        raise OfferError(INVALID, "unknown channel")
    build = doc["build"]
    if isinstance(build, bool) or not isinstance(build, int) or not 0 < build < 10 ** 9:
        raise OfferError(INVALID, "build number out of range")
    commit, published, expires = doc["commit"], doc["published"], doc["expires"]
    if not isinstance(commit, str) or not _HEX40.match(commit):
        raise OfferError(INVALID, "commit is not a full SHA")
    try:
        if not all(isinstance(t, str) and _TIME.match(t) for t in (published, expires)):
            raise ValueError
        lifetime = _epoch(expires) - _epoch(published)
    except ValueError as exc:
        raise OfferError(INVALID, "published or expires is not a UTC ISO 8601 time") from exc
    if not 0 < lifetime <= MAX_LIFETIME:
        raise OfferError(INVALID, "expires must be after published and within 90 days of it")
    asset = doc["asset"]
    if not isinstance(asset, dict) or set(asset) != _ASSET_FIELDS:
        raise OfferError(INVALID, "asset fields are not the expected set")
    size, digest, url = asset["size"], asset["sha256"], asset["url"]
    if asset["name"] != ASSET_NAME:
        raise OfferError(INVALID, "unexpected asset name")
    if isinstance(size, bool) or not isinstance(size, int) or not 0 < size <= MAX_ASSET_BYTES:
        raise OfferError(INVALID, "asset size out of range")
    if not isinstance(digest, str) or not _HEX64.match(digest):
        raise OfferError(INVALID, "asset digest is not SHA-256 hex")
    if not _valid_url(url):
        raise OfferError(INVALID, "asset address is not https or the asset's file name")
    return Offer(channel, build, commit, published, expires, Asset(ASSET_NAME, size, digest, url), key_id)


# Outcomes of comparing a verified manifest with this installation.
AVAILABLE = "available"
UP_TO_DATE = "up-to-date"
SKIPPED = "skipped"        # this build failed its trial here before; not offered again


def classify(offer: Offer, channel: str, installed_build: int, failed_builds=(), now: float | None = None) -> str:
    """Whether a verified manifest is an update for this installation on the chosen channel.

    A manifest for another channel is refused (never a fallback), and so is an expired one.
    An equal or older build is "up to date", whatever its channel."""
    if offer.channel != channel:
        raise OfferError(WRONG_CHANNEL, f"manifest is for {offer.channel}, not {channel}")
    if (time.time() if now is None else now) >= _epoch(offer.expires):
        raise OfferError(EXPIRED, f"manifest expired at {offer.expires}")
    if offer.build <= installed_build:
        return UP_TO_DATE
    if offer.build in set(failed_builds):
        return SKIPPED
    return AVAILABLE


# --- lab tool and tests only: GameNow itself never signs -----------------------------------------

def public_key(seed: bytes) -> bytes:
    """The raw public key for a 32-byte private seed."""
    return Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


def sign_offer(seed: bytes, key_id: str, metadata: bytes) -> bytes:
    """The manifest.sig file for a manifest."""
    sig = base64.b64encode(Ed25519PrivateKey.from_private_bytes(seed).sign(metadata)).decode("ascii")
    return json.dumps({"key": key_id, "sig": sig}).encode("utf-8")


def metadata_bytes(channel: str, build: int, commit: str, published: str, expires: str, size: int,
                   sha256: str, url: str = ASSET_NAME) -> bytes:
    """manifest.json for a build."""
    return json.dumps({"schema": SCHEMA, "product": PRODUCT, "channel": channel, "build": build,
                       "commit": commit, "published": published, "expires": expires,
                       "asset": {"name": ASSET_NAME, "size": size, "sha256": sha256, "url": url}},
                      indent=2, sort_keys=True).encode("utf-8")
