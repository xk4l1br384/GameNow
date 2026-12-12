"""Podcasts from public RSS feeds: pure parsing and checks, no network and no Windows calls.

Feeds, OPML files and artwork come from outside GameNow, so everything here treats them as
untrusted: inputs are size-capped, documents with a DOCTYPE or entity declaration are refused
before parsing (no external entities, no entity expansion), URLs must be plain http(s) with no
user name or password in them, and text is trimmed to plain, bounded strings. The page renders
the text with escaping; nothing here produces HTML.

Ids are opaque: a feed is "f" plus a hash of its address and an episode is "e" plus a hash of
its feed id and guid. The page only ever sends these back, and the service looks them up again.
"""
from __future__ import annotations

import hashlib
import ipaddress
import re
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit, urlunsplit

MAX_OPML_BYTES = 1 * 1024 * 1024
MAX_FEED_BYTES = 8 * 1024 * 1024
MAX_ART_BYTES = 3 * 1024 * 1024
MAX_FEEDS = 300
MAX_EPISODES = 60            # newest episodes kept per feed
MAX_URL = 2048
MAX_TITLE = 200
MAX_TEXT = 600

ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
AUDIO_TYPES = ("audio/",)
AUDIO_EXTENSIONS = (".mp3", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".wav", ".flac")
_UNSAFE_DECL = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)
_TAGS = re.compile(r"<[^>]*>")
_SPACE = re.compile(r"\s+")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class FeedError(ValueError):
    """The document is not something GameNow will read (too big, unsafe or not a feed)."""


# --- addresses ----------------------------------------------------------------------------------

def clean_url(value: object) -> str | None:
    """A plain public-looking http(s) URL, normalised, or None.

    Refused: other schemes, no host, a user name or password (credential-bearing URLs), IP
    literals that are not global, "localhost", over-long addresses, and control characters.
    The host's DNS answer is checked again at fetch time (safefetch)."""
    if not isinstance(value, str):
        return None
    url = value.strip()
    if not url or len(url) > MAX_URL or _CONTROL.search(url) or any(c.isspace() for c in url):
        return None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return None
    host = parts.hostname.lower().rstrip(".")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".home.arpa", ".lan")):
        return None
    try:
        if not ip_is_public(ipaddress.ip_address(host)):
            return None
    except ValueError:
        if not re.fullmatch(r"[a-z0-9.-]+", host) or "." not in host:
            return None
    netloc = host if port is None else f"{host}:{port}"
    if ":" in host:   # an IPv6 literal
        netloc = f"[{host}]" if port is None else f"[{host}]:{port}"
    return urlunsplit((parts.scheme.lower(), netloc, parts.path or "/", parts.query, ""))


def ip_is_public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Only globally routable unicast addresses: no loopback, private, link-local, CGNAT,
    multicast, reserved or unspecified ranges (and their IPv4-mapped forms)."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(ip.is_global) and not ip.is_multicast and not ip.is_reserved


def feed_id(url: str) -> str:
    return "f" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def episode_id(fid: str, guid: str) -> str:
    return "e" + hashlib.sha256(f"{fid}\n{guid}".encode("utf-8")).hexdigest()[:16]


# --- text ---------------------------------------------------------------------------------------

def plain(value: object, limit: int = MAX_TITLE) -> str:
    """Plain, single-line, bounded text (markup removed; the page still escapes it)."""
    if not isinstance(value, str):
        return ""
    text = _CONTROL.sub("", _TAGS.sub(" ", value))
    text = (text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
            .replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'"))
    text = _SPACE.sub(" ", text).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def duration_seconds(value: object) -> int:
    """itunes:duration: "1:02:03", "62:03" or "3723". Anything else is 0 (unknown)."""
    if not isinstance(value, str):
        return 0
    text = value.strip()
    if re.fullmatch(r"\d{1,6}", text):
        return int(text)
    m = re.fullmatch(r"(?:(\d{1,3}):)?(\d{1,3}):(\d{1,2})", text)
    if not m:
        return 0
    hours, minutes, seconds = int(m.group(1) or 0), int(m.group(2)), int(m.group(3))
    return hours * 3600 + minutes * 60 + seconds


def published(value: object) -> float:
    try:
        return parsedate_to_datetime(str(value)).timestamp()
    except (TypeError, ValueError, IndexError, OverflowError):
        return 0.0


# --- documents ----------------------------------------------------------------------------------

def _parse_xml(data: bytes, limit: int) -> ET.Element:
    if not isinstance(data, (bytes, bytearray)):
        raise FeedError("not a document")
    if len(data) > limit:
        raise FeedError("too big")
    if _UNSAFE_DECL.search(data):
        raise FeedError("declarations are not accepted")
    try:
        return ET.fromstring(bytes(data))
    except ET.ParseError as exc:
        raise FeedError("not valid XML") from exc


def parse_opml(data: bytes) -> tuple[list[dict], int]:
    """Subscriptions in an OPML export (Pocket Casts: Profile > Settings > Export podcasts).

    Returns ([{url, title}], invalid) in file order, without duplicates. `invalid` counts
    outlines that named a feed GameNow will not use (bad or credential-bearing address)."""
    root = _parse_xml(data, MAX_OPML_BYTES)
    if root.tag.lower() != "opml":
        raise FeedError("not an OPML file")
    found: list[dict] = []
    seen: set[str] = set()
    invalid = 0
    for outline in root.iter("outline"):
        raw = outline.get("xmlUrl") or outline.get("xmlurl")
        if raw is None:
            continue
        url = clean_url(raw)
        if url is None:
            invalid += 1
            continue
        if url in seen:
            continue
        seen.add(url)
        found.append({"url": url, "title": plain(outline.get("title") or outline.get("text") or "")})
        if len(found) >= MAX_FEEDS:
            break
    return found, invalid


def _is_audio(url: str, kind: str) -> bool:
    if kind.lower().startswith(AUDIO_TYPES):
        return True
    return not kind and urlsplit(url).path.lower().endswith(AUDIO_EXTENSIONS)


def parse_feed(data: bytes, url: str) -> dict:
    """An RSS 2.0 podcast feed: {title, art, episodes: [...]} with the newest episodes first.

    Each episode: {id, guid, title, published, audio, duration, art}. Episodes without a
    playable audio enclosure (video, missing or unsafe address) are left out."""
    root = _parse_xml(data, MAX_FEED_BYTES)
    channel = root.find("channel")
    if root.tag.lower() != "rss" or channel is None:
        raise FeedError("not an RSS feed")
    fid = feed_id(url)
    art = _image(channel)
    episodes = []
    for item in channel.findall("item"):
        enclosure = item.find("enclosure")
        if enclosure is None:
            continue
        audio = clean_url(enclosure.get("url"))
        if audio is None or not _is_audio(audio, enclosure.get("type") or ""):
            continue
        guid = plain(item.findtext("guid") or "", MAX_URL) or audio
        episodes.append({
            "id": episode_id(fid, guid),
            "title": plain(item.findtext("title") or "") or "Episode",
            "published": published(item.findtext("pubDate")),
            "audio": audio,
            "duration": duration_seconds(item.findtext(f"{ITUNES}duration")),
            "art": _image(item),
            "summary": plain(item.findtext(f"{ITUNES}summary") or item.findtext("description") or "", MAX_TEXT),
        })
    episodes.sort(key=lambda e: -e["published"])
    unique, seen = [], set()
    for ep in episodes:
        if ep["id"] not in seen:
            seen.add(ep["id"])
            unique.append(ep)
    return {"title": plain(channel.findtext("title") or ""), "art": art, "episodes": unique[:MAX_EPISODES]}


def _image(node: ET.Element) -> str | None:
    tag = node.find(f"{ITUNES}image")
    if tag is not None and tag.get("href"):
        return clean_url(tag.get("href"))
    return clean_url(node.findtext("image/url") or "")


# --- artwork ------------------------------------------------------------------------------------

def image_type(data: bytes) -> str | None:
    """The picture's real type from its first bytes (not what the server claimed), or None."""
    if not isinstance(data, (bytes, bytearray)) or len(data) < 12 or len(data) > MAX_ART_BYTES:
        return None
    head = bytes(data[:12])
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


# --- listening ----------------------------------------------------------------------------------

FINISHED_MARGIN = 30       # seconds from the end that count as finished
MIN_RESUME = 5             # don't bother resuming the first few seconds


def resume_at(position: float, duration: float) -> float:
    """Where to start: the saved position, unless it is at the very start or the end."""
    try:
        position, duration = float(position or 0), float(duration or 0)
    except (TypeError, ValueError):
        return 0.0
    if position < MIN_RESUME or position != position:   # NaN
        return 0.0
    if duration > 0 and position >= duration - FINISHED_MARGIN:
        return 0.0
    return position


def progress_fraction(position: float, duration: float) -> float:
    if not duration or duration <= 0 or position <= 0:
        return 0.0
    return round(min(1.0, position / duration), 3)


def time_label(seconds: float) -> str:
    seconds = int(max(0, seconds or 0))
    hours, minutes = seconds // 3600, (seconds % 3600) // 60
    if hours:
        return f"{hours} h {minutes} min"
    return f"{max(1, minutes)} min"


def age_label(stamp: float, now: float | None = None) -> str:
    if not stamp:
        return ""
    days = int(((now or time.time()) - stamp) // 86400)
    if days <= 0:
        return "Today"
    if days == 1:
        return "Yesterday"
    if days < 7:
        return f"{days} days ago"
    return time.strftime("%d %b", time.localtime(stamp)).lstrip("0")
