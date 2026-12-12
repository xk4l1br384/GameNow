"""Signed update offers for GameNow Obsidian Preview (issue #22, D-71).

An offer is two small files published with a build:

  offer.json      the metadata, signed byte for byte
  offer.sig       {"key": "<key id>", "sig": "<base64 Ed25519 signature over offer.json>"}

offer.json binds everything the installed build relies on:

  {"schema": 1, "product": "GameNow-Obsidian-Preview", "channel": "preview",
   "build": 212, "commit": "<40 hex>", "published": "2026-12-12T15:40:00Z",
   "asset": {"name": "GameNow-Obsidian-Preview.exe", "size": 31457280, "sha256": "<64 hex>"}}

Trust comes only from keys built into the installed GameNow (or, for the isolated lab, from
the lab configuration, see update_lab.py), never from the feed: a key id in offer.sig only
says which trusted key to try. The signature is checked over the raw bytes before the JSON is
parsed. Anything unexpected fails closed: there is no unsigned fallback.

Build numbers are one release order shared by every channel, so a lower number on another
channel can never replace a newer build (no downgrade by switching channel, no replay of an
older signed offer). This module is pure: no files, network or clock.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
from typing import Mapping, NamedTuple

from . import ed25519

SCHEMA = 1
PRODUCT = "GameNow-Obsidian-Preview"
ASSET_NAME = "GameNow-Obsidian-Preview.exe"
STABLE, PREVIEW = "stable", "preview"
CHANNELS = (STABLE, PREVIEW)
CHANNEL_NAMES = {STABLE: "Stable", PREVIEW: "Preview"}
MAX_METADATA_BYTES = 16 * 1024
MAX_SIGNATURE_BYTES = 1024
MAX_ASSET_BYTES = 512 * 1024 * 1024

_KEY_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_FIELDS = {"schema", "product", "channel", "build", "commit", "published", "asset"}
_ASSET_FIELDS = {"name", "size", "sha256"}

# Why an offer was refused. Each is shown differently from "You're up to date".
BAD_SIGNATURE = "bad-signature"     # unknown key, malformed or wrong signature
INVALID = "invalid"                 # signed, but not a well-formed offer for this product
WRONG_CHANNEL = "wrong-channel"     # signed for another channel than the one asked for


class OfferError(Exception):
    def __init__(self, kind: str, detail: str) -> None:
        super().__init__(detail)
        self.kind = kind


class Asset(NamedTuple):
    name: str
    size: int
    sha256: str


class Offer(NamedTuple):
    channel: str
    build: int
    commit: str
    published: str
    asset: Asset
    key_id: str


def parse_public_key(text: str) -> bytes:
    """A trusted key written as 64 hex digits."""
    value = str(text or "").strip().lower()
    if not _HEX64.match(value):
        raise ValueError("a public key is 64 hex digits")
    return bytes.fromhex(value)


def verify(metadata: bytes, signature_file: bytes, keys: Mapping[str, bytes]) -> Offer:
    """Check the signature over the exact metadata bytes, then the metadata itself."""
    if not keys:
        raise OfferError(BAD_SIGNATURE, "no trusted update keys in this build")
    if not isinstance(metadata, bytes) or not metadata or len(metadata) > MAX_METADATA_BYTES:
        raise OfferError(INVALID, "offer metadata missing or too large")
    if not isinstance(signature_file, bytes) or len(signature_file) > MAX_SIGNATURE_BYTES:
        raise OfferError(BAD_SIGNATURE, "signature file missing or too large")
    try:
        sig_doc = json.loads(signature_file.decode("utf-8"))
        key_id = sig_doc["key"]
        raw_sig = base64.b64decode(sig_doc["sig"], validate=True)
    except (UnicodeDecodeError, ValueError, KeyError, TypeError, binascii.Error) as exc:
        raise OfferError(BAD_SIGNATURE, "malformed signature file") from exc
    if not isinstance(key_id, str) or not _KEY_ID.match(key_id) or key_id not in keys:
        raise OfferError(BAD_SIGNATURE, "signed by a key this build does not trust")
    if not ed25519.verify(keys[key_id], metadata, raw_sig):
        raise OfferError(BAD_SIGNATURE, "signature does not match the offer")
    return _parse(metadata, key_id)


def _parse(metadata: bytes, key_id: str) -> Offer:
    try:
        doc = json.loads(metadata.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise OfferError(INVALID, "offer is not valid JSON") from exc
    if not isinstance(doc, dict) or set(doc) != _FIELDS:
        raise OfferError(INVALID, "offer fields are not the expected set")
    if doc["schema"] != SCHEMA or isinstance(doc["schema"], bool):
        raise OfferError(INVALID, f"unsupported offer schema {doc['schema']!r}")
    if doc["product"] != PRODUCT:
        raise OfferError(INVALID, "offer is for another product")
    channel = doc["channel"]
    if channel not in CHANNELS:
        raise OfferError(INVALID, "unknown channel")
    build = doc["build"]
    if isinstance(build, bool) or not isinstance(build, int) or not 0 < build < 10 ** 9:
        raise OfferError(INVALID, "build number out of range")
    commit, published = doc["commit"], doc["published"]
    if not isinstance(commit, str) or not _HEX40.match(commit):
        raise OfferError(INVALID, "commit is not a full SHA")
    if not isinstance(published, str) or not _TIME.match(published):
        raise OfferError(INVALID, "published time is not UTC ISO 8601")
    asset = doc["asset"]
    if not isinstance(asset, dict) or set(asset) != _ASSET_FIELDS:
        raise OfferError(INVALID, "asset fields are not the expected set")
    size, digest = asset["size"], asset["sha256"]
    if asset["name"] != ASSET_NAME:
        raise OfferError(INVALID, "unexpected asset name")
    if isinstance(size, bool) or not isinstance(size, int) or not 0 < size <= MAX_ASSET_BYTES:
        raise OfferError(INVALID, "asset size out of range")
    if not isinstance(digest, str) or not _HEX64.match(digest):
        raise OfferError(INVALID, "asset digest is not SHA-256 hex")
    return Offer(channel, build, commit, published, Asset(ASSET_NAME, size, digest), key_id)


# Outcomes of comparing a verified offer with this installation.
AVAILABLE = "available"
UP_TO_DATE = "up-to-date"
SKIPPED = "skipped"        # this build failed its trial here before; not offered again


def classify(offer: Offer, channel: str, installed_build: int, failed_builds=()) -> str:
    """Whether a verified offer is an update for this installation on the chosen channel.

    A valid offer for another channel is refused (never a fallback). An equal or older build
    is "up to date", whatever its channel."""
    if offer.channel != channel:
        raise OfferError(WRONG_CHANNEL, f"offer is for {offer.channel}, not {channel}")
    if offer.build <= installed_build:
        return UP_TO_DATE
    if offer.build in set(failed_builds):
        return SKIPPED
    return AVAILABLE


def sign_offer(seed: bytes, key_id: str, metadata: bytes) -> bytes:
    """The offer.sig file for metadata (lab tool and tests; GameNow never signs)."""
    sig = base64.b64encode(ed25519.sign(seed, metadata)).decode("ascii")
    return json.dumps({"key": key_id, "sig": sig}).encode("utf-8")


def metadata_bytes(channel: str, build: int, commit: str, published: str, size: int, sha256: str) -> bytes:
    """offer.json for a build (lab tool and tests)."""
    return json.dumps({"schema": SCHEMA, "product": PRODUCT, "channel": channel, "build": build,
                       "commit": commit, "published": published,
                       "asset": {"name": ASSET_NAME, "size": size, "sha256": sha256}},
                      indent=2, sort_keys=True).encode("utf-8")
