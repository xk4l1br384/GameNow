"""Profiles: one GameNow per person on a shared PC. Each profile has its own library,
favourites, play history, settings and Plex link (its own folder); artwork, the SteamGridDB
key, the phone remote pairing and website sign-ins are shared (profiles.data_dir).

The first profile is the existing %APPDATA%\\GameNow\\config.json, so nothing moves when
profiles are first used. Others live in %APPDATA%\\GameNow\\profiles\\<id>\\config.json.
Switching profile restarts GameNow (the supervisor does it), so no state is carried across.
"""
from __future__ import annotations

import re
import secrets
from pathlib import Path

from . import config, safeio

FILE = config.APP_DIR / "profiles.json"
DEFAULT_ID = "default"
MAX_PROFILES = 8
COLORS = ("#1a9fff", "#ff7043", "#66bb6a", "#ab47bc", "#ffca28", "#26c6da", "#ec407a", "#8d6e63")


def _clean_name(name: str) -> str:
    name = re.sub(r"\s+", " ", str(name)).strip()
    return name[:24]


def load(path: Path = FILE) -> dict:
    """{'current': id, 'profiles': [{id, name, color}]}, always with the default profile."""
    data, _ = safeio.read_json(path)
    profiles, seen = [], set()
    if isinstance(data, dict) and isinstance(data.get("profiles"), list):
        for p in data["profiles"]:
            if not isinstance(p, dict):
                continue
            pid, name = str(p.get("id", "")), _clean_name(p.get("name", ""))
            if not re.fullmatch(r"[a-z0-9]{1,16}", pid) or not name or pid in seen:
                continue
            seen.add(pid)
            color = p.get("color") if p.get("color") in COLORS else COLORS[len(profiles) % len(COLORS)]
            profiles.append({"id": pid, "name": name, "color": color})
    if DEFAULT_ID not in seen:
        profiles.insert(0, {"id": DEFAULT_ID, "name": "Player 1", "color": COLORS[0]})
    current = data.get("current") if isinstance(data, dict) else None
    if current not in {p["id"] for p in profiles}:
        current = DEFAULT_ID
    return {"current": current, "profiles": profiles[:MAX_PROFILES]}


def save(data: dict, path: Path = FILE) -> None:
    safeio.write_json(path, data)


def config_path(profile_id: str, base: Path = config.APP_DIR) -> Path:
    if profile_id == DEFAULT_ID:
        return base / "config.json"
    return base / "profiles" / profile_id / "config.json"


def data_dir(config_file: Path) -> Path:
    """GameNow's shared data folder for a profile's config file (profiles\\<id>\\config.json
    lives three levels down; the first profile's config.json sits in it)."""
    folder = config_file.parent
    if folder.parent.name == "profiles":
        return folder.parent.parent
    return folder


def current_config_path(path: Path = FILE, base: Path = config.APP_DIR) -> Path:
    return config_path(load(path)["current"], base)


def add(data: dict, name: str) -> tuple[dict, str | None]:
    """(data, error). The new profile is not switched to."""
    name = _clean_name(name)
    if not name:
        return data, "Give the profile a name."
    if len(data["profiles"]) >= MAX_PROFILES:
        return data, f"GameNow has room for {MAX_PROFILES} profiles."
    if name.lower() in {p["name"].lower() for p in data["profiles"]}:
        return data, "There is already a profile with that name."
    pid = secrets.token_hex(4)
    color = COLORS[len(data["profiles"]) % len(COLORS)]
    return {**data, "profiles": data["profiles"] + [{"id": pid, "name": name, "color": color}]}, None


def remove(data: dict, profile_id: str) -> tuple[dict, str | None]:
    """Forget a profile (its files stay on disk, so nothing is lost by accident)."""
    if profile_id == DEFAULT_ID:
        return data, "The first profile cannot be removed."
    if profile_id == data["current"]:
        return data, "Switch to another profile first."
    left = [p for p in data["profiles"] if p["id"] != profile_id]
    if len(left) == len(data["profiles"]):
        return data, "That profile does not exist."
    return {**data, "profiles": left}, None


def switch(data: dict, profile_id: str) -> tuple[dict, str | None]:
    if profile_id not in {p["id"] for p in data["profiles"]}:
        return data, "That profile does not exist."
    return {**data, "current": profile_id}, None
