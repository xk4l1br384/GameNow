"""Unified launchable items. Pure Python: no Windows-only imports.

A tile (config.Tile) is what the player stored: kind, name, target, colour. An Item is the
same thing as the rest of GameNow sees it, whichever provider it comes from: a category,
how it launches, how to tell it is running, artwork, controller support and the player's
history with it. Providers (gamenow.providers) supply the defaults; ItemState holds what the
player did or chose, stored per item id in config.json under "items".
"""
from __future__ import annotations

import threading
from dataclasses import asdict, dataclass, field

from . import config

# Categories (dashboard shelves).
GAME, VIDEO, MUSIC, APP, SYSTEM = "game", "video", "music", "app", "system"
CATEGORIES = (GAME, VIDEO, MUSIC, APP, SYSTEM)

# How an item starts.
EXE, URI, BROWSER_APP = "exe", "uri", "browser_app"
LAUNCH_METHODS = {
    config.PROGRAM: EXE,
    config.STEAM: URI,         # steam://rungameid/<appid>
    config.BIG_PICTURE: URI,   # steam://open/bigpicture
    config.STORE: URI,         # shell:AppsFolder\<AppUserModelID>
    config.WEB: BROWSER_APP,
    config.TV: BROWSER_APP,
    config.URI: URI,           # another launcher's link (Epic)
}

# Controller support.
NATIVE, MOUSE_FALLBACK = "native", "mouse_fallback"
CONTROLLER_SUPPORT = (NATIVE, MOUSE_FALLBACK)

PAD_MODES = config.PAD_MODES
COOP_CHOICES = ("", "on", "off")   # couch co-op: from the store, yes, no
ART_SLOTS = ("grid", "wide", "hero")
KEEP_HISTORY = 200        # items with only play history beyond this many are forgotten
LEGACY_RECENT = 50        # entries mirrored into the old settings["recent"]


@dataclass
class ItemState:
    """What the player did with an item or chose for it."""
    last_played: int = 0     # Unix seconds, last launched from GameNow
    play_count: int = 0      # launches from GameNow
    favorite: bool = False
    category: str = ""       # the player's choice; "" = the provider's default
    pad_mode: str = ""       # controller mode while it runs; "" = the default for the item
    play_seconds: int = 0    # time spent in it, launched from GameNow (stats.py)
    coop: str = ""           # couch co-op: "on" / "off" chosen by the player; "" = from the store
    custom_name: str = ""    # display alias only; the original provider name is retained
    custom_art: list[str] = field(default_factory=list)  # user-picked SteamGridDB slots ("grid", "wide", "hero")

    @staticmethod
    def from_dict(d) -> "ItemState":
        """Lenient: bad values fall back to defaults so one bad entry never loses the rest."""
        if not isinstance(d, dict):
            return ItemState()
        s = ItemState()
        if _number(d.get("last_played")) and d["last_played"] > 0:
            s.last_played = int(d["last_played"])
        if _number(d.get("play_count")) and d["play_count"] > 0:
            s.play_count = int(d["play_count"])
        if isinstance(d.get("favorite"), bool):
            s.favorite = d["favorite"]
        if d.get("category") in CATEGORIES:
            s.category = d["category"]
        if d.get("pad_mode") in PAD_MODES:
            s.pad_mode = d["pad_mode"]
        if d.get("coop") in COOP_CHOICES:
            s.coop = d["coop"]
        if _number(d.get("play_seconds")) and d["play_seconds"] > 0:
            s.play_seconds = int(d["play_seconds"])
        alias = d.get("custom_name")
        if isinstance(alias, str) and valid_display_name(alias):
            s.custom_name = alias.strip()
        raw_art = d.get("custom_art")
        if isinstance(raw_art, list):
            s.custom_art = [slot for slot in ART_SLOTS if slot in raw_art]
        return s

    def to_dict(self) -> dict:
        """Only fields that differ from the defaults, to keep config.json readable."""
        default = ItemState()
        return {k: v for k, v in asdict(self).items() if v != getattr(default, k)}

    @property
    def chosen(self) -> bool:
        """The player picked something here (worth keeping regardless of history)."""
        return (self.favorite or bool(self.category) or bool(self.pad_mode)
                or bool(self.coop) or bool(self.custom_name) or bool(self.custom_art))


MAX_DISPLAY_NAME = 120


def valid_display_name(value: str) -> bool:
    return (isinstance(value, str) and 0 < len(value.strip()) <= MAX_DISPLAY_NAME
            and not any(ord(ch) < 32 or 127 <= ord(ch) <= 159 for ch in value))


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


class ItemStore:
    """ItemState per item id."""

    def __init__(self, states: dict[str, ItemState] | None = None) -> None:
        self._states: dict[str, ItemState] = dict(states or {})
        # The page, the input loop and background workers all touch item state: every
        # method takes this lock, so reading never meets a dict that is changing size.
        self._lock = threading.RLock()

    # --- reading -------------------------------------------------------------------------
    def get(self, item_id: str) -> ItemState:
        """The item's state; a fresh default (not stored) when it has none."""
        with self._lock:
            return self._states.get(item_id) or ItemState()

    def recent(self) -> dict[str, int]:
        """item id -> last played, for items launched from GameNow."""
        with self._lock:
            return {k: s.last_played for k, s in self._states.items() if s.last_played}

    def pad_mode(self, item_id: str) -> str:
        return self.get(item_id).pad_mode

    # --- changing ------------------------------------------------------------------------
    def _edit(self, item_id: str) -> ItemState:
        with self._lock:
            return self._states.setdefault(item_id, ItemState())

    def mark_played(self, item_id: str, when: int) -> None:
        with self._lock:
            state = self._edit(item_id)
            state.last_played = int(when)
            state.play_count += 1
            self._prune()

    def set_coop(self, item_id: str, choice: str) -> None:
        if choice not in COOP_CHOICES:
            raise ValueError(f"unknown co-op choice: {choice!r}")
        with self._lock:
            self._edit(item_id).coop = choice

    def add_play_time(self, item_id: str, seconds: float) -> None:
        with self._lock:
            self._edit(item_id).play_seconds += int(seconds)

    def play_seconds(self) -> dict[str, int]:
        with self._lock:
            return {k: s.play_seconds for k, s in self._states.items() if s.play_seconds}

    def set_pad_mode(self, item_id: str, mode: str) -> None:
        if mode not in PAD_MODES:
            raise ValueError(f"unknown controller mode: {mode!r}")
        with self._lock:
            self._edit(item_id).pad_mode = mode

    def set_favorite(self, item_id: str, favorite: bool) -> None:
        with self._lock:
            self._edit(item_id).favorite = bool(favorite)

    def set_category(self, item_id: str, category: str) -> None:
        if category and category not in CATEGORIES:
            raise ValueError(f"unknown category: {category!r}")
        with self._lock:
            self._edit(item_id).category = category

    def set_custom_name(self, item_id: str, name: str) -> None:
        if name and not valid_display_name(name):
            raise ValueError("Enter a name between 1 and 120 characters, without line breaks.")
        with self._lock:
            self._edit(item_id).custom_name = name.strip()

    def set_custom_art(self, item_id: str, slot: str, custom: bool) -> None:
        if slot not in ART_SLOTS:
            raise ValueError(f"unknown artwork slot: {slot!r}")
        with self._lock:
            state = self._edit(item_id)
            current = set(state.custom_art)
            if custom:
                current.add(slot)
            else:
                current.discard(slot)
            state.custom_art = [s for s in ART_SLOTS if s in current]

    def forget(self, item_id: str) -> None:
        with self._lock:
            self._states.pop(item_id, None)

    def _prune(self) -> None:
        with self._lock:
            history = [k for k, s in self._states.items() if not s.chosen]
            history.sort(key=lambda k: self._states[k].last_played, reverse=True)
            for k in history[KEEP_HISTORY:]:
                del self._states[k]

    # --- storage -------------------------------------------------------------------------
    def to_json(self) -> dict:
        with self._lock:
            return {k: s.to_dict() for k, s in self._states.items() if s.to_dict()}

    @staticmethod
    def from_json(raw) -> "ItemStore":
        if not isinstance(raw, dict):
            return ItemStore()
        return ItemStore({str(k): ItemState.from_dict(v) for k, v in raw.items()})

    @staticmethod
    def from_legacy(recent: dict[str, int], pad_modes: dict[str, str]) -> "ItemStore":
        """Build from the pre-registry settings["recent"] / settings["pad_modes"]."""
        store = ItemStore()
        for item_id, stamp in recent.items():
            state = store._edit(str(item_id))
            state.last_played = int(stamp)
            state.play_count = max(state.play_count, 1)
        for item_id, mode in pad_modes.items():
            if mode in PAD_MODES:
                store._edit(str(item_id)).pad_mode = mode
        return store

    def legacy_recent(self) -> dict[str, int]:
        """The old settings["recent"], still written so an older GameNow keeps its history."""
        recent = self.recent()
        return dict(sorted(recent.items(), key=lambda e: -e[1])[:LEGACY_RECENT])

    def legacy_pad_modes(self) -> dict[str, str]:
        with self._lock:
            return {k: s.pad_mode for k, s in self._states.items() if s.pad_mode}


@dataclass(frozen=True)
class Item:
    """One launchable thing, in the same shape whichever provider it comes from."""
    id: str
    name: str
    category: str
    provider: str
    launch_method: str
    target: str
    process_match: str            # exe name, install folder, Steam App ID or package name
    controller_support: str
    kind: str                     # the stored tile kind (config.KINDS), used by the launcher
    color: str = config.PALETTE[0]
    artwork: dict = field(default_factory=dict)   # "poster" / "hero" / "icon" -> file path
    last_played: int = 0
    play_count: int = 0
    is_favorite: bool = False

    def to_dict(self) -> dict:
        return asdict(self)
