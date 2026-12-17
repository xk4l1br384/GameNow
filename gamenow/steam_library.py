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


def _manifests(steam_root: Path):
    """(library folder, AppState dict) for every app manifest."""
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
            if isinstance(state, dict) and str(state.get("appid", "")).isdigit() \
                    and str(state.get("appid")) not in SKIP_APPIDS:
                yield library, state


def _int(value) -> int:
    try:
        return max(0, int(str(value).strip()))
    except (TypeError, ValueError):
        return 0


# EAppState bits in a manifest's StateFlags.
STATE_UPDATE_REQUIRED, STATE_UPDATE_RUNNING, STATE_UPDATE_PAUSED = 0x2, 0x100, 0x200
STATE_UPDATE_STARTED, STATE_DOWNLOADING = 0x400, 0x100000


def game_sizes(steam_root: Path) -> list[dict]:
    """Installed games by size on disk, largest first: {appid, name, bytes, library}."""
    out = []
    for library, state in _manifests(steam_root):
        name = str(state.get("name", "")).strip()
        if name and not name.startswith("Steamworks Common"):
            out.append({"appid": str(state["appid"]), "name": name,
                        "bytes": _int(state.get("SizeOnDisk")), "library": str(library)})
    return sorted(out, key=lambda g: -g["bytes"])


def downloads(steam_root: Path) -> list[dict]:
    """Games Steam is downloading, updating or has queued an update for:
    {appid, name, state: 'downloading'|'paused'|'queued', done, total, percent}.
    Steam writes manifests every few seconds while downloading, so this lags a little."""
    out = []
    for _library, state in _manifests(steam_root):
        flags = _int(state.get("StateFlags"))
        if flags & STATE_UPDATE_PAUSED:
            kind = "paused"
        elif flags & (STATE_UPDATE_RUNNING | STATE_DOWNLOADING | STATE_UPDATE_STARTED):
            kind = "downloading"
        elif flags & STATE_UPDATE_REQUIRED:
            kind = "queued"
        else:
            continue
        done, total = _int(state.get("BytesDownloaded")), _int(state.get("BytesToDownload"))
        out.append({"appid": str(state["appid"]), "name": str(state.get("name", "")).strip() or state["appid"],
                    "state": kind, "done": done, "total": total,
                    "percent": round(100 * done / total) if total else None})
    order = {"downloading": 0, "paused": 1, "queued": 2}
    return sorted(out, key=lambda d: (order[d["state"]], d["name"].lower()))


def size_text(n: int) -> str:
    """1.5 GB style, counted as Windows does (1 GB = 1024 MB)."""
    value = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1000:
            return f"{value:.0f} {unit}" if unit in ("B", "KB") or value >= 100 else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB" if value < 100 else f"{value:.0f} TB"


def install_dir(steam_root: Path, appid: str) -> Path | None:
    """Folder a Steam game is installed in (steamapps/common/<installdir>), if installed."""
    for library in library_folders(steam_root):
        acf = library / "steamapps" / f"appmanifest_{appid}.acf"
        try:
            state = vdf.parse(_read(acf)).get("AppState", {})
        except (OSError, ValueError, AttributeError):
            continue
        folder = str(state.get("installdir", "")).strip() if isinstance(state, dict) else ""
        if folder:
            return library / "steamapps" / "common" / folder
    return None


# --- recently played -----------------------------------------------------------------------

def _get(d, *keys):
    """Nested lookup that ignores key case (Steam writes both "apps" and "Apps")."""
    for key in keys:
        if not isinstance(d, dict):
            return None
        lowered = key.lower()
        d = next((v for k, v in d.items() if k.lower() == lowered), None)
    return d


def last_played(steam_root: Path) -> dict[str, int]:
    """App ID -> last played time (Unix seconds) across every Steam account on this PC,
    from userdata/<account>/config/localconfig.vdf."""
    result: dict[str, int] = {}
    try:
        configs = list((steam_root / "userdata").glob("*/config/localconfig.vdf"))
    except OSError:
        return result
    for path in configs:
        try:
            data = vdf.parse(_read(path))
        except (OSError, ValueError):
            continue
        apps = _get(data, "UserLocalConfigStore", "Software", "Valve", "Steam", "apps")
        if not isinstance(apps, dict):
            continue
        for appid, entry in apps.items():
            stamp = _get(entry, "LastPlayed")
            if appid.isdigit() and isinstance(stamp, str) and stamp.isdigit() and int(stamp) > 0:
                result[appid] = max(result.get(appid, 0), int(stamp))
    return result


def playtime(steam_root: Path) -> dict[str, int]:
    """App ID -> minutes played, as Steam records it (largest across accounts on this PC)."""
    result: dict[str, int] = {}
    try:
        configs = list((steam_root / "userdata").glob("*/config/localconfig.vdf"))
    except OSError:
        return result
    for path in configs:
        try:
            data = vdf.parse(_read(path))
        except (OSError, ValueError):
            continue
        apps = _get(data, "UserLocalConfigStore", "Software", "Valve", "Steam", "apps")
        if not isinstance(apps, dict):
            continue
        for appid, entry in apps.items():
            minutes = _get(entry, "Playtime")
            if appid.isdigit() and isinstance(minutes, str) and minutes.isdigit() and int(minutes) > 0:
                result[appid] = max(result.get(appid, 0), int(minutes))
    return result


# --- library artwork -------------------------------------------------------------------------

# Steam's cached store art. Older clients keep flat "<appid>_<name>" files; newer ones use a
# folder per game, sometimes with one more (hashed) folder inside.
ART_NAMES = {
    "portrait": ("library_600x900.jpg", "library_capsule.jpg"),
    "header": ("header.jpg", "library_header.jpg"),
    "hero": ("library_hero.jpg",),
    "logo": ("logo.png",),
}


def library_art(steam_root: Path, appid: str, kind: str) -> Path | None:
    cache = steam_root / "appcache" / "librarycache"
    for name in ART_NAMES[kind]:
        for candidate in (cache / f"{appid}_{name}", cache / appid / name):
            if candidate.is_file():
                return candidate
        try:
            nested = sorted((cache / appid).glob(f"*/{name}"))
        except OSError:
            nested = []
        if nested:
            return nested[0]
    return None


def install_states(steam_root: Path) -> dict[str, dict]:
    """Best-effort install state; a manifest alone never proves an install is playable."""
    result = {}
    for library, state in _manifests(steam_root):
        appid = str(state['appid'])
        flags = _int(state.get('StateFlags'))
        folder = str(state.get('installdir', '')).strip()
        safe_folder = bool(folder and folder not in ('.', '..') and '/' not in folder and '\\' not in folder and ':' not in folder)
        path = library / 'steamapps' / 'common' / folder if safe_folder else None
        busy = flags & (STATE_UPDATE_REQUIRED | STATE_UPDATE_RUNNING | STATE_UPDATE_PAUSED | STATE_UPDATE_STARTED | STATE_DOWNLOADING)
        raw_done, raw_total = state.get('BytesDownloaded'), state.get('BytesToDownload')
        reliable = isinstance(raw_done, str) and raw_done.isascii() and raw_done.isdigit() and isinstance(raw_total, str) and raw_total.isascii() and raw_total.isdigit()
        done, total = _int(raw_done), _int(raw_total)
        if flags == 4 and path and path.is_dir():
            result[appid] = {'state': 'installed'}
        elif busy:
            if reliable and total > 0 and done == total:
                kind = 'finishing'
            elif flags & (STATE_UPDATE_RUNNING | STATE_UPDATE_STARTED | STATE_DOWNLOADING):
                kind = 'downloading'
            else:
                kind = 'queued'
            item = {'state': kind}
            if reliable and total > 0 and 0 <= done <= total:
                item['percent'] = round(done * 100 / total)
            result[appid] = item
        elif flags:
            result[appid] = {'state': 'finishing'}
    return result
