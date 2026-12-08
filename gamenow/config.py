"""Tile storage. Pure Python: no Windows-only imports, so it can be tested anywhere."""
from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "GameNow"
CONFIG_PATH = APP_DIR / "config.json"
ICON_DIR = APP_DIR / "icons512"  # 512 px; the old 128 px "icons" folder is no longer used

BIG_PICTURE = "bigpicture"
STEAM = "steam"
PROGRAM = "program"
WEB = "web"
STORE = "store"  # Microsoft Store app; target is its AppUserModelID ("Family!AppId")
KINDS = (BIG_PICTURE, STEAM, PROGRAM, WEB, STORE)

PALETTE = ["#1a9fff", "#e86a2c", "#4caf50", "#9c27b0", "#f0b400", "#e91e63", "#00897b", "#5c6bc0"]


@dataclass
class Tile:
    kind: str
    name: str
    target: str = ""  # Steam App ID for STEAM, full .exe path for PROGRAM, unused for BIG_PICTURE
    color: str = PALETTE[0]
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown tile kind: {self.kind!r}")
        if not self.name.strip():
            raise ValueError("tile needs a name")
        if self.kind == STEAM and not self.target.isdigit():
            raise ValueError(f"invalid Steam App ID: {self.target!r}")
        if self.kind == PROGRAM and not self.target:
            raise ValueError("program tile needs a path")
        if self.kind == WEB and not self.target.lower().startswith(("http://", "https://")):
            raise ValueError("website address must start with http:// or https://")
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
        )


def default_tiles() -> list[Tile]:
    return [Tile(kind=BIG_PICTURE, name="Steam Big Picture", color=PALETTE[0], id=BIG_PICTURE)]


def load(path: Path = CONFIG_PATH) -> list[Tile]:
    """Load tiles. Missing or unreadable config gives the defaults; bad entries are skipped."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        raw = data.get("tiles", [])
        if not isinstance(raw, list):
            raise ValueError("tiles must be a list")
    except FileNotFoundError:
        return default_tiles()
    except (OSError, ValueError, AttributeError):
        return default_tiles()

    tiles: list[Tile] = []
    for entry in raw:
        try:
            tiles.append(Tile.from_dict(entry))
        except (ValueError, TypeError, AttributeError):
            continue
    return tiles


DEFAULT_SETTINGS = {"tile_size": "large", "theme": "dark", "hidden_stock": []}
TILE_SIZES = ("small", "large")
THEMES = ("dark", "light")


def load_settings(path: Path = CONFIG_PATH) -> dict:
    settings = dict(DEFAULT_SETTINGS)
    settings["hidden_stock"] = []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return settings
    stored = data.get("settings", {}) if isinstance(data, dict) else {}
    if isinstance(stored, dict) and stored.get("tile_size") in TILE_SIZES:
        settings["tile_size"] = stored["tile_size"]
    if isinstance(stored, dict) and stored.get("theme") in THEMES:
        settings["theme"] = stored["theme"]
    hidden = stored.get("hidden_stock") if isinstance(stored, dict) else None
    if isinstance(hidden, list):
        settings["hidden_stock"] = [str(h) for h in hidden]
    return settings


def save(tiles: list[Tile], path: Path = CONFIG_PATH, settings: dict | None = None) -> None:
    """Write atomically so a crash mid-save cannot corrupt the config."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    payload = {
        "version": 2,
        "settings": settings or dict(DEFAULT_SETTINGS),
        "tiles": [asdict(t) for t in tiles],
    }
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp, path)


_APPID_RE = re.compile(r"(?:rungameid/|/app/|run/|appid=)(\d+)")


def parse_appid(text: str) -> str:
    """Accept '1245620', 'steam://rungameid/1245620' or a store URL. Returns '' if invalid."""
    text = text.strip()
    if text.isdigit():
        return text
    m = _APPID_RE.search(text)
    return m.group(1) if m else ""
