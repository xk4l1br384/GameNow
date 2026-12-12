"""Where updates come from: this repository's GitHub releases (issue #22, D-71).

A packaged GameNow reads the release list from the GitHub API, picks the newest GameNow build
for its channel (update_offer), reads that release's SHA256.txt and, on Update & Restart,
downloads the exe from the release. Every request goes only to public internet addresses
(safefetch) and every hop must stay https. Nothing is signed: the checksum guards against a
damaged or cut off download, and the release being on this repository is the only proof of
where it came from.

The isolated Windows review lab replaces GitHub for one process: set GAMENOW_UPDATE_LAB to a
folder on this PC that holds releases.json (a GitHub "list releases" answer) and, for each
release, <folder>/<tag>/GameNow-Obsidian-Preview.exe and SHA256.txt (tools/update_lab.py makes
these). Settings says "test feed" whenever the lab is on.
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
RELEASES_URL = f"https://api.github.com/repos/{update_offer.REPO}/releases?per_page=30"
API_HEADERS = {"Accept": "application/vnd.github+json"}
READ_CHUNK = 256 * 1024

# Why a channel has nothing to offer.
NO_RELEASE = "no-release"          # the feed answered but has no build for this channel
UNAVAILABLE = "unavailable"        # the feed could not be read (offline, refused, rate limited)


class FeedError(Exception):
    def __init__(self, kind: str, detail: str) -> None:
        super().__init__(detail)
        self.kind = kind


class Source(NamedTuple):
    kind: str            # "github", "lab" or "none"
    feed: object | None  # GitHubFeed or FolderFeed
    reason: str          # why updates are off (kind "none")


def source(env: Mapping[str, str] | None = None) -> Source:
    env = os.environ if env is None else env
    folder = (env.get(LAB_ENV) or "").strip()
    if folder:
        if _network_path(folder):
            return Source("none", None, "Test feed not used: the lab must be on this PC.")
        lab = Path(folder)
        if not lab.is_absolute() or not (lab / "releases.json").is_file():
            return Source("none", None, "Test feed not used: releases.json is missing.")
        return Source("lab", FolderFeed(lab), "")
    return Source("github", GitHubFeed(), "")


def _network_path(path: str) -> bool:
    """A UNC or device path (\\\\server\\share, //server/share, \\\\?\\...): opening one can send
    the user's network credentials to another machine, so the lab refuses them."""
    return path.replace("/", "\\").startswith("\\\\")


def _read_limited(stream: BinaryIO, limit: int, what: str) -> bytes:
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise OSError(f"{what} is larger than {limit} bytes")
    return data


class _Feed:
    """read(channel) -> Offer, open_asset(offer) -> a readable stream of the exe."""

    def _release_list(self) -> bytes:
        raise NotImplementedError

    def _checksum(self, release: update_offer.Release) -> bytes:
        raise NotImplementedError

    def read(self, channel: str) -> update_offer.Offer:
        try:
            doc = json.loads(self._release_list().decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise update_offer.OfferError(update_offer.INVALID, "the release list is not JSON") from exc
        release = update_offer.pick(update_offer.parse_releases(doc), channel)
        if release is None:
            raise FeedError(NO_RELEASE, f"no {channel} build among the releases")
        return update_offer.offer(release, channel, self._checksum(release))


class FolderFeed(_Feed):
    """The lab feed: releases.json and <tag>/<file> in a folder on this PC."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def _file(self, url: str) -> Path:
        tag, name = urlsplit(url).path.rsplit("/", 2)[-2:]
        return self.folder / tag / name

    def _release_list(self) -> bytes:
        try:
            with open(self.folder / "releases.json", "rb") as f:
                return _read_limited(f, update_offer.MAX_RELEASES_BYTES, "releases.json")
        except OSError as exc:
            raise FeedError(UNAVAILABLE, f"could not read the test feed: {exc}") from exc

    def _checksum(self, release: update_offer.Release) -> bytes:
        try:
            with open(self._file(release.checksum_url), "rb") as f:
                return _read_limited(f, update_offer.MAX_CHECKSUM_BYTES, "SHA256.txt")
        except OSError as exc:
            raise FeedError(UNAVAILABLE, f"could not read SHA256.txt: {exc}") from exc

    @contextlib.contextmanager
    def open_asset(self, offer: update_offer.Offer) -> Iterator[BinaryIO]:
        with open(self._file(offer.asset.url), "rb") as f:
            yield f


class GitHubFeed(_Feed):
    """The published feed: the GitHub API's release list and the release download addresses."""

    def __init__(self, open_url=None, releases_url: str = RELEASES_URL) -> None:
        self.releases_url = releases_url
        self._open_url = open_url or (lambda url, headers=None: safefetch.open_url(url, headers=headers,
                                                                                    https_only=True))

    @contextlib.contextmanager
    def _open(self, url: str, headers: dict | None = None) -> Iterator[http.client.HTTPResponse]:
        if urlsplit(url).scheme != "https":
            raise safefetch.FetchError("the address is not https")
        response, final = self._open_url(url, headers)
        try:
            if urlsplit(final).scheme != "https":
                raise safefetch.FetchError("redirected away from https")
            yield response
        finally:
            response.close()

    def _fetch(self, url: str, limit: int, what: str, headers: dict | None = None) -> bytes:
        try:
            with self._open(url, headers) as r:
                return _read_limited(r, limit, what)
        except safefetch.FetchError as exc:
            if getattr(exc, "status", None) == 404:
                raise FeedError(NO_RELEASE, f"{what} not found") from exc
            raise FeedError(UNAVAILABLE, f"could not fetch {what}: {exc}") from exc
        except (OSError, http.client.HTTPException) as exc:
            raise FeedError(UNAVAILABLE, f"could not fetch {what}: {exc}") from exc

    def _release_list(self) -> bytes:
        return self._fetch(self.releases_url, update_offer.MAX_RELEASES_BYTES, "the release list", API_HEADERS)

    def _checksum(self, release: update_offer.Release) -> bytes:
        try:
            return self._fetch(release.checksum_url, update_offer.MAX_CHECKSUM_BYTES, "SHA256.txt")
        except FeedError as exc:
            raise FeedError(UNAVAILABLE, str(exc)) from exc     # listed but unreadable: not "no release"

    @contextlib.contextmanager
    def open_asset(self, offer: update_offer.Offer) -> Iterator[BinaryIO]:
        with self._open(offer.asset.url) as response:
            length = response.getheader("Content-Length")
            if length and length.isdigit() and int(length) != offer.asset.size:
                raise OSError("the download size differs from the release")
            yield response
