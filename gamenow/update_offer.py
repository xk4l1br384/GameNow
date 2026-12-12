"""Which GitHub release is an update, and for which channel (issue #22, D-71).

Updates come straight from this repository's GitHub releases. There are no signing keys (the
owner chose this on Dec 12, 2026): a release is trusted because it is on this repository, and
the download is checked against the SHA-256 checksum published with it, so a damaged or cut
off download is never installed. Anyone who can publish releases on the repository can
therefore ship an update to every installed copy.

A release counts as a GameNow build only when it is not a draft and has:

  tag     obsidian-preview-b<build>-<7 hex>   (the build workflow makes these)
  assets  GameNow-Obsidian-Preview.exe and SHA256.txt, both at this repository's
          https://github.com/<repo>/releases/download/<tag>/ address

Channels follow GitHub's own flag: a full release is Stable, a pre-release is Preview.
Preview takes the highest build of either kind, so Preview users also get a Stable build that
is newer than their last preview; Stable takes full releases only. `build` is one rising
sequence (the workflow's run number) shared by both channels, so a lower number never
replaces a newer build: no downgrade by switching channel or by an old release.

This module is pure: no files, network or clock.
"""
from __future__ import annotations

import re
from typing import NamedTuple
from urllib.parse import urlsplit

REPO = "xk4l1br384/GameNow"
ASSET_NAME = "GameNow-Obsidian-Preview.exe"
CHECKSUM_NAME = "SHA256.txt"
STABLE, PREVIEW = "stable", "preview"
CHANNELS = (STABLE, PREVIEW)
CHANNEL_NAMES = {STABLE: "Stable", PREVIEW: "Preview"}
MAX_RELEASES_BYTES = 2 * 1024 * 1024
MAX_CHECKSUM_BYTES = 1024
MAX_ASSET_BYTES = 512 * 1024 * 1024
MAX_URL = 2048

TAG = re.compile(r"^obsidian-preview-b([1-9][0-9]{0,8})-[0-9a-f]{7}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HEX40 = re.compile(r"^[0-9a-f]{40}$")

# Why a release was refused. Shown differently from "You're up to date".
INVALID = "invalid"           # the release list or checksum file is not what a GameNow build has


class OfferError(Exception):
    def __init__(self, kind: str, detail: str) -> None:
        super().__init__(detail)
        self.kind = kind


class Asset(NamedTuple):
    name: str
    size: int
    sha256: str
    url: str


class Release(NamedTuple):
    """A GameNow build found in the release list, before its checksum file is read."""
    tag: str
    build: int
    prerelease: bool
    commit: str            # the full commit SHA when the release names one, else ""
    published: str
    exe_url: str
    exe_size: int
    exe_digest: str        # GitHub's own sha256 for the exe when it reports one, else ""
    checksum_url: str


class Offer(NamedTuple):
    channel: str           # the channel it was found on
    build: int
    tag: str
    commit: str
    published: str
    asset: Asset


def download_url(tag: str, name: str, repo: str = REPO) -> str:
    return f"https://github.com/{repo}/releases/download/{tag}/{name}"


def _own_url(url, tag: str, name: str, repo: str) -> bool:
    """An asset address must be this repository's own release download address."""
    if not isinstance(url, str) or len(url) > MAX_URL or any(c.isspace() for c in url):
        return False
    parts = urlsplit(url)
    return (parts.scheme == "https" and parts.netloc.lower() == "github.com" and not parts.query
            and not parts.fragment
            and parts.path.lower() == urlsplit(download_url(tag, name, repo)).path.lower())


def parse_releases(doc, repo: str = REPO) -> list[Release]:
    """The GameNow builds in a GitHub "list releases" answer. Anything that isn't one (other
    tags, drafts, missing or foreign assets) is left out rather than treated as an error."""
    if not isinstance(doc, list):
        raise OfferError(INVALID, "the release list is not a list")
    found: list[Release] = []
    for item in doc:
        if not isinstance(item, dict) or item.get("draft") is not False:
            continue
        tag = item.get("tag_name")
        match = TAG.match(tag) if isinstance(tag, str) else None
        if not match:
            continue
        assets = {a.get("name"): a for a in item.get("assets") or [] if isinstance(a, dict)}
        exe, checksum = assets.get(ASSET_NAME), assets.get(CHECKSUM_NAME)
        if exe is None or checksum is None:
            continue
        size = exe.get("size")
        if isinstance(size, bool) or not isinstance(size, int) or not 0 < size <= MAX_ASSET_BYTES:
            continue
        if not (_own_url(exe.get("browser_download_url"), tag, ASSET_NAME, repo)
                and _own_url(checksum.get("browser_download_url"), tag, CHECKSUM_NAME, repo)):
            continue
        digest = exe.get("digest")
        digest = digest[len("sha256:"):].lower() if isinstance(digest, str) and digest.startswith("sha256:") else ""
        commit = item.get("target_commitish")
        found.append(Release(tag, int(match.group(1)), item.get("prerelease") is True,
                             commit if isinstance(commit, str) and _HEX40.match(commit) else "",
                             str(item.get("published_at") or ""), exe["browser_download_url"], size,
                             digest if _HEX64.match(digest) else "", checksum["browser_download_url"]))
    return found


def pick(releases: list[Release], channel: str) -> Release | None:
    """The newest build for a channel: Stable takes full releases only, Preview takes both."""
    if channel not in CHANNELS:
        raise OfferError(INVALID, "unknown channel")
    allowed = [r for r in releases if channel == PREVIEW or not r.prerelease]
    return max(allowed, key=lambda r: r.build, default=None)


def parse_checksum(data: bytes) -> str:
    """SHA256.txt as the build workflow writes it: "<64 hex>  GameNow-Obsidian-Preview.exe"."""
    if not isinstance(data, bytes) or not data or len(data) > MAX_CHECKSUM_BYTES:
        raise OfferError(INVALID, "checksum file missing or too large")
    try:
        lines = [line for line in data.decode("utf-8-sig").splitlines() if line.strip()]
    except UnicodeDecodeError as exc:
        raise OfferError(INVALID, "checksum file is not text") from exc
    parts = lines[0].split() if len(lines) == 1 else []
    digest = parts[0].lower() if parts else ""
    if len(parts) != 2 or parts[1].lstrip("*") != ASSET_NAME or not _HEX64.match(digest):
        raise OfferError(INVALID, "checksum file is not one SHA-256 line for the exe")
    return digest


def offer(release: Release, channel: str, checksum_file: bytes) -> Offer:
    """The update for a release, once its checksum file has been read. When GitHub also
    reports a digest for the exe, the two must agree."""
    digest = parse_checksum(checksum_file)
    if release.exe_digest and release.exe_digest != digest:
        raise OfferError(INVALID, "SHA256.txt disagrees with GitHub's checksum for the exe")
    return Offer(channel, release.build, release.tag, release.commit, release.published,
                 Asset(ASSET_NAME, release.exe_size, digest, release.exe_url))


# Outcomes of comparing a build with this installation.
AVAILABLE = "available"
UP_TO_DATE = "up-to-date"
SKIPPED = "skipped"        # this build failed its trial here before; not offered again


def classify(build: int, installed_build: int, failed_builds=()) -> str:
    """Whether a build is an update. An equal or older build is "up to date"."""
    if build <= installed_build:
        return UP_TO_DATE
    if build in set(failed_builds):
        return SKIPPED
    return AVAILABLE


# --- lab tool and tests only ---------------------------------------------------------------------

def tag_for(build: int, commit: str = "0" * 40) -> str:
    return f"obsidian-preview-b{build}-{commit[:7]}"


def release_entry(tag: str, size: int, prerelease: bool, commit: str = "", digest: str = "",
                  published: str = "2026-12-12T00:00:00Z", repo: str = REPO) -> dict:
    """One item of a GitHub "list releases" answer for a GameNow build."""
    exe = {"name": ASSET_NAME, "size": size, "browser_download_url": download_url(tag, ASSET_NAME, repo)}
    if digest:
        exe["digest"] = "sha256:" + digest
    return {"tag_name": tag, "draft": False, "prerelease": prerelease, "target_commitish": commit,
            "published_at": published,
            "assets": [exe, {"name": CHECKSUM_NAME, "size": 96,
                             "browser_download_url": download_url(tag, CHECKSUM_NAME, repo)}]}


def checksum_line(digest: str) -> bytes:
    return f"{digest}  {ASSET_NAME}\n".encode("ascii")
