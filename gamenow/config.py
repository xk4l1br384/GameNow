"""Tile storage. Pure Python: no Windows-only imports, so it can be tested anywhere."""
from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import preview_mode
from .brandprefs import brand_prefs
from .clockprefs import clock_prefs
from .folders import drive_letter as _drive_letter

APP_DIR = preview_mode.app_dir()
CONFIG_PATH = APP_DIR / "config.json"
SCHEMA_VERSION = 4  # 3: per-item state under "items"; 4: "uri" tiles (Epic) with an install folder
ICON_DIR = APP_DIR / "icons512"  # 512 px; the old 128 px "icons" folder is no longer used

BIG_PICTURE = "bigpicture"
STEAM = "steam"
PROGRAM = "program"
WEB = "web"
STORE = "store"  # Microsoft Store app; target is its AppUserModelID ("Family!AppId")
TV = "tv"        # website shown in Microsoft Edge as a TV app (e.g. YouTube's TV interface)
URI = "uri"      # started through another launcher's link (Epic: com.epicgames.launcher://...)
KINDS = (BIG_PICTURE, STEAM, PROGRAM, WEB, STORE, TV, URI)

PALETTE = ["#1a9fff", "#e86a2c", "#4caf50", "#9c27b0", "#f0b400", "#e91e63", "#00897b", "#5c6bc0"]


@dataclass
class Tile:
    kind: str
    name: str
    target: str = ""  # Steam App ID for STEAM, full .exe path for PROGRAM, unused for BIG_PICTURE
    color: str = PALETTE[0]
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    args: str = ""   # PROGRAM only: command-line arguments (from a Start-menu shortcut)
    folder: str = ""  # URI only: install folder; the game counts as running while a process runs from it

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown tile kind: {self.kind!r}")
        if not self.name.strip():
            raise ValueError("tile needs a name")
        if self.kind == STEAM and not self.target.isdigit():
            raise ValueError(f"invalid Steam App ID: {self.target!r}")
        if self.kind == PROGRAM and not self.target:
            raise ValueError("program tile needs a path")
        if self.kind in (WEB, TV) and not self.target.lower().startswith(("http://", "https://")):
            raise ValueError("website address must start with http:// or https://")
        if self.kind == URI and "://" not in self.target:
            raise ValueError(f"invalid launch link: {self.target!r}")
        if self.kind == STORE and "!" not in self.target:
            raise ValueError(f"invalid Store app id: {self.target!r}")

    @staticmethod
    def from_dict(d: dict) -> "Tile":
        return Tile(
            kind=str(d.get("kind", "")),
            name=str(d.get("name", "")),
            target=str(d.get("target", "")),
            color=str(d.get("color") or PALETTE[0]),
            id=str(d.get("id") or uuid.uuid4().hex),
            args=str(d.get("args") or ""),
            folder=str(d.get("folder") or ""),
        )

    def to_dict(self) -> dict:
        d = asdict(self)
        for optional in ("args", "folder"):
            if not d[optional]:
                del d[optional]   # keeps configs readable by older builds unchanged
        return d


def default_tiles() -> list[Tile]:
    return [Tile(kind=BIG_PICTURE, name="Steam Big Picture", color=PALETTE[0], id=BIG_PICTURE)]


# --- reading: one parse, with recovery ------------------------------------------------------

def last_good_path(path: Path) -> Path:
    """The last config that loaded correctly (written only from a file that parsed)."""
    return path.with_name(f"{path.stem}.bak{path.suffix}")


@dataclass
class Loaded:
    """The config as read at startup.

    status: "ok", "new" (no file yet), "restored" (the file was damaged; the last good copy
    was used) or "reset" (damaged and no good copy: defaults). `notice` explains a restore or
    reset for the player; `quarantined` is where the damaged file was moved (never deleted).
    """
    data: dict | None
    status: str
    notice: str = ""
    quarantined: Path | None = None


def open_config(path: Path = CONFIG_PATH) -> Loaded:
    from . import log, safeio
    data, state = safeio.read_json(path)
    if state == safeio.MISSING:
        return Loaded(None, "new")
    if state == safeio.OK and isinstance(data, dict):
        _keep_last_good(path)
        return Loaded(data, "ok")
    # Damaged: move it aside first, so nothing we write later can destroy it.
    moved = safeio.quarantine(path)
    log.write(f"config: {path.name} could not be read; moved to {moved.name if moved else '(could not move)'}")
    good, good_state = safeio.read_json(last_good_path(path))
    if good_state == safeio.OK and isinstance(good, dict):
        log.write("config: restored the last good copy")
        return Loaded(good, "restored",
                      "Your settings file was damaged, so GameNow restored the last good copy. "
                      f"The damaged file was kept as {moved.name if moved else path.name}.", moved)
    log.write("config: no good copy to restore; starting with defaults")
    return Loaded(None, "reset",
                  "Your settings file was damaged and there was no good copy, so GameNow started "
                  f"fresh. The damaged file was kept as {moved.name if moved else path.name}.", moved)


def _keep_last_good(path: Path) -> None:
    """Copy a config that just loaded correctly to config.bak.json (only when it changed)."""
    from . import safeio
    try:
        raw = path.read_bytes()
        backup = last_good_path(path)
        if not backup.exists() or backup.read_bytes() != raw:
            safeio.write_bytes(backup, raw)
    except OSError:
        pass


def load(path: Path = CONFIG_PATH) -> list[Tile]:
    """Load tiles. Missing or unreadable config gives the defaults; bad entries are skipped."""
    return tiles_from(_read(path))


def tiles_from(data) -> list[Tile]:
    raw = data.get("tiles") if isinstance(data, dict) else None
    if not isinstance(raw, list):
        return default_tiles()
    tiles: list[Tile] = []
    for entry in raw:
        try:
            tiles.append(Tile.from_dict(entry))
        except (ValueError, TypeError, AttributeError):
            continue
    return tiles


DEFAULT_SETTINGS = {
    "tile_size": "large", "theme": "obsidian", "hidden_stock": [],
    "hidden_games": [], "game_scan_folder": "", "auto_import_games": True,
    "game_drive": "",          # drive letter ("G:") the folder tree opens on; "" = show every drive
    "theme_v2": True,          # set once the Obsidian redesign's theme migration has run
    "accent": "prism", "glow": "balanced", "bg_intensity": "normal", "art_fit": "fill",
    "dynamic_bg": True,        # the background follows the selected item's art and colour
    "sounds": True,            # navigation sounds
    "dim_minutes": 10,         # dim the screen after this long without input; 0 = never
    "idle_screen": "screensaver",   # what idle shows: "screensaver" (artwork) or "dim"
    "remote": False,           # phone remote server on the home network (remote.py)
    "boot_animation": True,    # startup animation (or boot.mp4 when present)
    "intro_video": "once",     # the bundled Obsidian intro: "once" (first start) or "always" (D-92)
    "intro_seen": False,       # set once the intro has played on this profile (D-92)
    "web_in_edge": False,
    "youtube_tv": True,        # YouTube opens its TV interface (Edge); off: the regular site      # websites open in Microsoft Edge (own profile each) instead of GameNow's window
    "youtube_player": "edge_tv",        # "edge_tv", "website" or "vacuumtube"
    "youtube_vacuumtube_path": "",      # validated local VacuumTube.exe path when youtube_player == "vacuumtube"
    "podcast_volume": 80,      # the podcast player's own volume (0-100); not Windows' volume
    "system_shelves": True,    # a Home shelf per emulator system (RetroArch) instead of Your Games
    # Accessibility
    "text_size": "normal",     # TEXT_SIZES: scales all launcher text
    "high_contrast": False,    # solid panels, strong outlines, a yellow focus ring
    "reduce_motion": False,    # no sliding, zooming or moving backgrounds
    "light_resources": False,  # Light on resources: the heavier effects off together (lightres.py)
    "light_resources_was": {}, # what those settings were before the switch was turned on
    "swap_ab": False,          # B confirms and A goes back, in GameNow only (not in games)
    "menu_buttons": 0x0320,    # XInput buttons that open the quick menu (View+LB+RB)
    # Mouse mode: which stick moves the cursor, speed, dead zone, response (padmodes.MOUSE_CHOICES)
    "mouse": {"stick": "left", "speed": "normal", "deadzone": "normal", "curve": "balanced"},
    # Clock: hour style, day and date, size (clockprefs.CLOCK_CHOICES; D-84)
    "clock": {"format": "auto", "date": "off", "size": "normal"},
    # Brand: Obsidian brutalist logo lockup and icon badge (brandprefs.BRAND_CHOICES; D-89)
    "brand": {"logo": "precision", "icon": "ring"},
    # Home screen layout: "classic" (tabs and rows) or another one drawn by the page (layouts.py; D-85)
    "layout": "classic",
    # Legacy (version 2) per-item maps. Version 3 keeps this under "items" (items.ItemStore);
    # they are still written, as a mirror, so an older GameNow keeps working after a rollback.
    "pad_modes": {},           # tile id -> controller mode while that app runs (padmodes)
    "recent": {},              # tile id -> last launched from GameNow (Unix seconds)
    "action_order": {},        # section -> action ids in the order the player arranged them
}
APPEARANCE_CHOICES = {"accent":["prism","ocean","violet","ember","jade"],"glow":["balanced","soft","vivid","off"],"bg_intensity":["normal","subtle","vivid"],"art_fit":["fill","fit"]}
YOUTUBE_PLAYERS = ("edge_tv", "website", "vacuumtube")
YOUTUBE_PATH_MAX = 1024
TILE_SIZES = ("small", "large")
# Obsidian is the sole layout. Light is a palette; legacy dark falls back to Obsidian.
THEME_LABELS = {"obsidian": "Obsidian", "light": "Light",
                "night-shift": "Night Shift", "signal-run": "Signal Run"}
THEMES = tuple(THEME_LABELS)
TEXT_SIZES = ("normal", "large", "larger")
DIM_CHOICES = (0, 5, 10, 20)
IDLE_SCREENS = ("screensaver", "dim")
INTRO_CHOICES = ("once", "always")
PAD_MODES = ("off", "mouse", "keys")


def load_settings(path: Path = CONFIG_PATH) -> dict:
    return settings_from(_read(path))


def settings_from(data) -> dict:
    settings = json.loads(json.dumps(DEFAULT_SETTINGS))  # deep copy
    stored = data.get("settings", {}) if isinstance(data, dict) else {}
    if not isinstance(stored, dict):
        return settings
    if stored.get("tile_size") in TILE_SIZES:
        settings["tile_size"] = stored["tile_size"]
    if stored.get("theme") in THEMES:
        settings["theme"] = stored["theme"]
    for key, choices in APPEARANCE_CHOICES.items():
        if stored.get(key) in choices:
            settings[key] = stored[key]
    hidden = stored.get("hidden_stock")
    if isinstance(hidden, list):
        settings["hidden_stock"] = [str(h) for h in hidden]
    hidden_games = stored.get("hidden_games")
    if isinstance(hidden_games, list):
        settings["hidden_games"] = [h for h in hidden_games if isinstance(h, str)]
    if isinstance(stored.get("game_scan_folder"), str):
        settings["game_scan_folder"] = stored["game_scan_folder"]
    settings["game_drive"] = _drive_letter(stored.get("game_drive"))
    buttons = stored.get("menu_buttons")
    if isinstance(buttons, int) and not isinstance(buttons, bool) and 0 < buttons <= 0xFFFF:
        settings["menu_buttons"] = buttons
    if stored.get("text_size") in TEXT_SIZES:
        settings["text_size"] = stored["text_size"]
    for flag in ("sounds", "boot_animation", "web_in_edge", "system_shelves", "remote", "youtube_tv", "dynamic_bg",
                 "high_contrast", "reduce_motion", "swap_ab", "auto_import_games", "intro_seen"):
        if isinstance(stored.get(flag), bool):
            settings[flag] = stored[flag]
    player = stored.get("youtube_player")
    if player in YOUTUBE_PLAYERS:
        settings["youtube_player"] = player
    else:
        settings["youtube_player"] = "edge_tv" if settings["youtube_tv"] else "website"
    if settings["youtube_player"] == "edge_tv":
        settings["youtube_tv"] = True
    elif settings["youtube_player"] == "website":
        settings["youtube_tv"] = False
    vt_path = stored.get("youtube_vacuumtube_path")
    if isinstance(vt_path, str) and len(vt_path) <= YOUTUBE_PATH_MAX and "\x00" not in vt_path:
        settings["youtube_vacuumtube_path"] = vt_path
    if isinstance(stored.get("mouse"), dict):
        from .padmodes import mouse_prefs   # padmodes imports win only; no cycle with config
        settings["mouse"] = mouse_prefs(stored["mouse"])
    if isinstance(stored.get("clock"), dict):
        settings["clock"] = clock_prefs(stored["clock"])
    if isinstance(stored.get("brand"), dict):
        settings["brand"] = brand_prefs(stored["brand"])
    from . import layouts   # pure, no imports of its own
    settings["layout"] = layouts.layout_from(stored.get("layout"))
    volume = stored.get("podcast_volume")
    if isinstance(volume, int) and not isinstance(volume, bool) and 0 <= volume <= 100:
        settings["podcast_volume"] = volume
    if stored.get("intro_video") in INTRO_CHOICES:
        settings["intro_video"] = stored["intro_video"]
    if stored.get("idle_screen") in IDLE_SCREENS:
        settings["idle_screen"] = stored["idle_screen"]
    if stored.get("dim_minutes") in DIM_CHOICES:
        settings["dim_minutes"] = stored["dim_minutes"]
    if stored.get("light_resources") is True:
        from . import lightres
        settings["light_resources"] = True
        settings["light_resources_was"] = lightres.was_from(stored.get("light_resources_was"), _light_value_ok)
    modes = stored.get("pad_modes")
    if isinstance(modes, dict):
        settings["pad_modes"] = {str(k): v for k, v in modes.items() if v in PAD_MODES}
    order = stored.get("action_order")
    if isinstance(order, dict):
        settings["action_order"] = {str(k): [str(i) for i in v] for k, v in order.items()
                                    if isinstance(v, list)}
    recent = stored.get("recent")
    if isinstance(recent, dict):
        settings["recent"] = {str(k): int(v) for k, v in recent.items()
                              if isinstance(v, (int, float)) and v > 0}
    return settings


def _light_value_ok(key: str, value) -> bool:
    """A remembered Light on resources value is one the setting itself accepts."""
    if key == "glow":
        return value in APPEARANCE_CHOICES["glow"]
    if key == "idle_screen":
        return value in IDLE_SCREENS
    return isinstance(value, bool)


def _read(path: Path):
    from . import safeio
    return safeio.read_json(path)[0]


def stored_version(data) -> int:
    """Schema version of a loaded config (files from before versioning count as 1)."""
    if not isinstance(data, dict):
        return 0
    v = data.get("version", 1)
    return v if isinstance(v, int) and not isinstance(v, bool) else 1


def load_items(path: Path = CONFIG_PATH):
    """Per-item state (items.ItemStore). Older configs are migrated from their settings."""
    return items_from(_read(path))


def items_from(data):
    from . import items   # items imports config
    if isinstance(data, dict) and isinstance(data.get("items"), dict):
        return items.ItemStore.from_json(data["items"])
    legacy = settings_from(data)
    return items.ItemStore.from_legacy(legacy["recent"], legacy["pad_modes"])


def backup_path(path: Path, version: int) -> Path:
    return path.with_name(f"{path.stem}.v{version}{path.suffix}")


def backup_before_upgrade(path: Path) -> Path | None:
    """Copy a config written by an older GameNow (once per old version) before it is replaced
    by a newer format. Returns the backup written, if any."""
    data = _read(path)
    version = stored_version(data)
    if data is None or version >= SCHEMA_VERSION:
        return None
    backup = backup_path(path, version)
    if backup.exists():
        return None
    try:
        from . import safeio
        safeio.write_bytes(backup, path.read_bytes())
    except OSError:
        return None
    return backup


def load_playlog(path: Path = CONFIG_PATH) -> list[dict]:
    """The play session log (stats.py); empty for configs from before it existed."""
    return playlog_from(_read(path))


def playlog_from(data) -> list[dict]:
    from . import stats
    return stats.clean_log(data.get("playlog") if isinstance(data, dict) else None)


def save(tiles: list[Tile], path: Path = CONFIG_PATH, settings: dict | None = None,
         items=None, playlog: list[dict] | None = None) -> None:
    """Write atomically and durably (safeio) so a crash mid-save cannot corrupt the config.

    `items` is an items.ItemStore; when given, it is stored under "items" and mirrored into
    the legacy settings keys. When omitted, existing item state in the file is kept.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    backup_before_upgrade(path)
    from . import safeio
    safeio.write_json(path, build_payload(tiles, settings, items, playlog, path))


def build_payload(tiles: list[Tile], settings: dict | None, items=None, playlog: list[dict] | None = None,
                  path: Path | None = None) -> dict:
    """The JSON document for config.json. Parts not given are kept from the file at `path`."""
    settings = dict(settings or DEFAULT_SETTINGS)
    if items is not None:
        item_json = items.to_json()
        settings["recent"] = items.legacy_recent()
        settings["pad_modes"] = items.legacy_pad_modes()
    else:
        existing = _read(path) if path is not None else None
        item_json = existing.get("items", {}) if isinstance(existing, dict) else {}
    if playlog is None:
        existing = _read(path) if path is not None else None
        playlog = existing.get("playlog", []) if isinstance(existing, dict) else []
    return {
        "version": SCHEMA_VERSION,
        "settings": settings,
        "tiles": [t.to_dict() for t in tiles],
        "items": item_json,
        "playlog": list(playlog),
    }


_APPID_RE = re.compile(r"(?:rungameid/|/app/|run/|appid=)(\d+)")


def parse_appid(text: str) -> str:
    """Accept '1245620', 'steam://rungameid/1245620' or a store URL. Returns '' if invalid."""
    text = text.strip()
    if text.isdigit():
        return text
    m = _APPID_RE.search(text)
    return m.group(1) if m else ""
