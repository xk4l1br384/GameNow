"""Find installed Steam games by reading library manifests. Read-only, no Windows-only calls."""
from __future__ import annotations

from pathlib import Path

from . import vdf

# Steamworks Common Redistributables is installed as a dependency, not a game.
SKIP_APPIDS = {"228980"}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def library_folders(steam_root: Path) -> list[Path]:
    """The Steam install folder plus every extra library listed in libraryfolders.vdf."""
    roots = [steam_root]
    try:
        data = vdf.parse(_read(steam_root / "steamapps" / "libraryfolders.vdf"))
    except (OSError, ValueError):
        return roots
    folders = data.get("libraryfolders", {})
    if isinstance(folders, dict):
        for entry in folders.values():
            if isinstance(entry, dict) and entry.get("path"):
                path = Path(entry["path"])
                if path not in roots:
                    roots.append(path)
    return roots


def installed_games(steam_root: Path) -> list[tuple[str, str]]:
    """Return (appid, name) for each installed game across all libraries, sorted by name."""
    found: dict[str, str] = {}
    for library in library_folders(steam_root):
        try:
            manifests = sorted((library / "steamapps").glob("appmanifest_*.acf"))
        except OSError:
            continue
        for acf in manifests:
            try:
                state = vdf.parse(_read(acf)).get("AppState", {})
            except (OSError, ValueError, AttributeError):
                continue
            if not isinstance(state, dict):
                continue
            appid = str(state.get("appid", "")).strip()
            name = str(state.get("name", "")).strip()
            if not appid.isdigit() or not name or appid in SKIP_APPIDS:
                continue
            if name.startswith("Steamworks Common"):
                continue
            found.setdefault(appid, name)
    return sorted(found.items(), key=lambda kv: kv[1].lower())
