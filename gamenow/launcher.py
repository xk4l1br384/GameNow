"""Starting tiles and deciding when the launcher may reappear."""
from __future__ import annotations

import ntpath
import os
import subprocess
import time
from pathlib import Path
from typing import Callable, Iterable

from . import config, steam_library, win

BIG_PICTURE_URI = "steam://open/bigpicture"
GRACE_SECONDS = 4.0          # game must stay gone this long before GameNow returns (covers launcher hand-offs)
PROGRAM_SCAN_INTERVAL = 1.0  # how often the process list is rescanned
START_SLACK = 5.0            # processes created this close to launch time still count


class RunWatch:
    """Tracks one launched item.

    poll() turns True once the item has been seen running and has then stayed stopped for
    GRACE_SECONDS, or if it never appeared within `appear_timeout` seconds (so the launcher
    can never get stuck hidden).
    """

    def __init__(self, is_running: Callable[[], bool], appear_timeout: float,
                 clock: Callable[[], float] = time.monotonic, grace: float = GRACE_SECONDS,
                 *, seen: bool = False, first_seen: float | None = None) -> None:
        self._is_running = is_running
        self._timeout = appear_timeout
        self._clock = clock
        self._grace = grace
        self._started_at = clock()
        self._seen = seen
        self._gone_since: float | None = None
        self._first_seen: float | None = first_seen if first_seen is not None else (self._started_at if seen else None)
        self._last_seen: float | None = self._started_at if seen else None

    @property
    def played(self) -> float:
        """Seconds from when it was first seen running to when it was last seen running."""
        if self._first_seen is None or self._last_seen is None:
            return 0.0
        return self._last_seen - self._first_seen

    @property
    def seen(self) -> bool:
        """The item has been seen running at least once."""
        return self._seen

    @property
    def running(self) -> bool:
        """Seen running at the last poll (False before it was ever seen)."""
        return self._seen and self._gone_since is None

    @property
    def age(self) -> float:
        return self._clock() - self._started_at

    def restart(self) -> None:
        """Count age and the appear time limit from now again, keeping what was seen and the
        play time so far. Retry uses it to watch the copy that is already running (#42)."""
        self._started_at = self._clock()

    def poll(self) -> bool:
        now = self._clock()
        if self._is_running():
            self._seen = True
            self._gone_since = None
            if self._first_seen is None:
                self._first_seen = now
            self._last_seen = now
            return False
        if self._seen:
            if self._gone_since is None:
                self._gone_since = now
            return now - self._gone_since >= self._grace
        return now - self._started_at >= self._timeout


def _norm(path: str) -> str:
    return ntpath.normcase(ntpath.normpath(path))


def _psutil_processes() -> Iterable[dict]:
    import psutil  # bundled into the exe; only needed when a program tile is running

    for proc in psutil.process_iter(["pid", "exe", "create_time"]):
        yield proc.info


def program_probe(pid: int, exe_path: str, started_at: float,
                  processes: Callable[[], Iterable[dict]] = _psutil_processes,
                  clock: Callable[[], float] = time.time,
                  interval: float = PROGRAM_SCAN_INTERVAL) -> Callable[[], bool]:
    """Probe for a program tile: running if the launched process is alive, or if any process
    started since launch runs from the same folder. That covers launcher stubs that start
    the real game and then exit."""
    folder = _norm(ntpath.dirname(exe_path)) + "\\"
    cache: dict = {"at": None, "value": False}

    def probe() -> bool:
        now = clock()
        if cache["at"] is not None and now - cache["at"] < interval:
            return cache["value"]
        value = False
        for info in processes():
            if info.get("pid") == pid:
                value = True
                break
            exe = info.get("exe")
            created = info.get("create_time") or 0.0
            if exe and created >= started_at - START_SLACK and _norm(exe).startswith(folder):
                value = True
                break
        cache["at"] = now
        cache["value"] = value
        return value

    probe.launched_pid = pid   # diagnostics only (#42): the process GameNow itself started
    return probe


def package_probe(package_name: str,
                  processes: Callable[[], Iterable[dict]] = _psutil_processes,
                  clock: Callable[[], float] = time.time,
                  interval: float = PROGRAM_SCAN_INTERVAL) -> Callable[[], bool]:
    """Probe for a Store app: running while any process runs from its package folder
    (...\\WindowsApps\\<package name>_<version>...), whatever the app's exe is called."""
    marker = "\\windowsapps\\" + package_name.lower() + "_"
    cache: dict = {"at": None, "value": False}

    def probe() -> bool:
        now = clock()
        if cache["at"] is not None and now - cache["at"] < interval:
            return cache["value"]
        value = any(marker in _norm(info.get("exe") or "x") for info in processes())
        cache["at"] = now
        cache["value"] = value
        return value

    return probe


def cmdline_probe(marker: str, exe_name: str,
                  processes: Callable[[], Iterable[dict]] | None = None,
                  clock: Callable[[], float] = time.time,
                  interval: float = PROGRAM_SCAN_INTERVAL) -> Callable[[], bool]:
    """Probe for a process recognised by its command line (Edge with GameNow's own profile
    folder): running while any `exe_name` process has `marker` in its arguments."""
    marker = marker.lower()
    exe_name = exe_name.lower()
    cache: dict = {"at": None, "value": False}

    def _default() -> Iterable[dict]:
        import psutil
        for proc in psutil.process_iter(["name"]):
            if (proc.info.get("name") or "").lower() != exe_name:
                continue
            try:
                yield {"name": proc.info["name"], "cmdline": proc.cmdline()}
            except Exception:
                continue

    source = processes or _default

    def probe() -> bool:
        now = clock()
        if cache["at"] is not None and now - cache["at"] < interval:
            return cache["value"]
        value = any((info.get("name") or "").lower() == exe_name
                    and marker in (" ".join(info.get("cmdline") or ()) + " ").lower()
                    for info in source())
        cache["at"] = now
        cache["value"] = value
        return value

    return probe


# YouTube only serves its TV interface (youtube.com/tv) to TV browsers.
TV_USER_AGENT = ("Mozilla/5.0 (SMART-TV; LINUX; Tizen 6.0) AppleWebKit/537.36 (KHTML, like Gecko) "
                 "85.0.4183.93/6.0 TV Safari/537.36")
EDGE_CANDIDATES = (
    r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
    r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe",
)
TV_PROFILE = config.APP_DIR / "edge-tv"
WEB_PROFILES = config.APP_DIR / "edge-apps"   # one Edge profile per website item
VACUUMTUBE_EXE_NAME = "vacuumtube.exe"
VACUUMTUBE_ARGS = ("--fullscreen",)
VACUUMTUBE_CANDIDATES = (r"%LOCALAPPDATA%\Programs\VacuumTube\VacuumTube.exe",)
LOCAL_DRIVE_TYPES = (2, 3, 6)   # DRIVE_REMOVABLE, DRIVE_FIXED, DRIVE_RAMDISK


def program_command(path: str, extra_args: tuple[str, ...] = ()) -> list[str]:
    """Build an explicit process argv list (never a shell command string)."""
    return [path, *extra_args]


def _is_remote_prefix(path: str) -> bool:
    return path.startswith(("\\\\", "//"))


def _valid_windows_local_shape(path: str) -> bool:
    return (len(path) >= 3 and path[0].isascii() and path[0].isalpha()
            and path[1] == ":" and path[2] in ("\\", "/") and ":" not in path[2:])


def _strict_realpath(path: str) -> str:
    """Resolve symlinks and junctions strictly so OS resolution failures fail closed."""
    return os.path.realpath(path, strict=True)


def validate_vacuumtube_path(
    raw: str,
    *,
    is_file: Callable[[str], bool] = os.path.isfile,
    is_dir: Callable[[str], bool] = os.path.isdir,
    drive_type: Callable[[str], int | None] | None = None,
    realpath: Callable[[str], str] = _strict_realpath,
    is_windows: bool | None = None,
) -> tuple[bool, str, str]:
    """Validate an optional local VacuumTube.exe path.

    Returns `(ok, reason_code, canonical_path)`. Reason codes never embed the path.
    Fails closed when local volume type or canonical destination cannot be established.
    """
    if not isinstance(raw, str) or not raw.strip():
        return False, "unset", ""
    if len(raw) > config.YOUTUBE_PATH_MAX or any(ord(c) < 32 for c in raw) or '"' in raw or "://" in raw:
        return False, "invalid", ""
    cleaned = raw.strip()
    if _is_remote_prefix(cleaned):
        return False, "remote", ""
    win_mode = win.IS_WINDOWS if is_windows is None else bool(is_windows)
    expanded = ntpath.expandvars(cleaned) if win_mode else os.path.expandvars(cleaned)
    if (not expanded or len(expanded) > config.YOUTUBE_PATH_MAX
            or "%" in expanded or any(ord(c) < 32 for c in expanded) or '"' in expanded or "://" in expanded):
        return False, "invalid", ""
    if _is_remote_prefix(expanded):
        return False, "remote", ""
    dt_fn = drive_type
    if win_mode:
        if not _valid_windows_local_shape(expanded):
            return False, "invalid", ""
        if ntpath.basename(expanded).lower() != VACUUMTUBE_EXE_NAME:
            return False, "wrong_exe", ""
        if dt_fn is None:
            from . import system
            dt_fn = system.drive_type
        if dt_fn(expanded) not in LOCAL_DRIVE_TYPES:
            return False, "remote", ""
    else:
        if not expanded.startswith("/") or ":" in expanded:
            return False, "invalid", ""
        if os.path.basename(expanded).lower() != VACUUMTUBE_EXE_NAME:
            return False, "wrong_exe", ""
    try:
        resolved = realpath(expanded)
    except FileNotFoundError:
        return False, "missing", ""
    except NotADirectoryError:
        return False, "not_file", ""
    except OSError:
        return False, "invalid", ""
    if (not isinstance(resolved, str) or not resolved or len(resolved) > config.YOUTUBE_PATH_MAX
            or any(ord(c) < 32 for c in resolved) or '"' in resolved or "://" in resolved):
        return False, "invalid", ""
    if _is_remote_prefix(resolved):
        return False, "remote", ""
    if win_mode:
        if not _valid_windows_local_shape(resolved):
            return False, "invalid", ""
        if dt_fn(resolved) not in LOCAL_DRIVE_TYPES:
            return False, "remote", ""
        if ntpath.basename(resolved).lower() != VACUUMTUBE_EXE_NAME:
            return False, "wrong_exe", ""
    else:
        if not resolved.startswith("/") or ":" in resolved:
            return False, "invalid", ""
        if os.path.basename(resolved).lower() != VACUUMTUBE_EXE_NAME:
            return False, "wrong_exe", ""
    if is_dir(resolved):
        return False, "not_file", ""
    if not is_file(resolved):
        return False, "missing", ""
    return True, "ok", resolved


def vacuumtube_probe(
    launched_pid: int,
    exe_path: str,
    processes: Callable[[], Iterable[dict]] = _psutil_processes,
    pid_state: Callable[[int], bool | None] | None = None,
    clock: Callable[[], float] = time.time,
    interval: float = PROGRAM_SCAN_INTERVAL,
) -> Callable[[], bool]:
    """Startup discovery probe for VacuumTube: running while `launched_pid` is still alive
    or any running process matches canonical `exe_path` exactly (covers single-instance quit
    when an existing instance takes focus)."""
    from . import system
    target = _norm(exe_path)
    if pid_state is None:
        started_at = system.process_started_at(launched_pid) if launched_pid else None
        check_pid = lambda pid: system.pid_matches(pid, started_at)
    else:
        check_pid = lambda pid: pid_state(pid) is True
    cache: dict = {"at": None, "value": False}

    def probe() -> bool:
        now = clock()
        if cache["at"] is not None and now - cache["at"] < interval:
            return cache["value"]
        value = False
        try:
            value = bool(launched_pid and check_pid(launched_pid))
        except Exception:
            value = False
        if not value:
            try:
                for info in processes():
                    exe = info.get("exe")
                    if exe and _norm(exe) == target:
                        value = True
                        break
            except Exception:
                value = False
        cache["at"] = now
        cache["value"] = value
        return value

    probe.launched_pid = launched_pid
    return probe


def vacuumtube_cover_probe(
    exe_path: str,
    owner_pid: int,
    owner_started_at: float | None,
    *,
    processes: Callable[[], Iterable[dict]] = _psutil_processes,
    top_windows: Callable[[], list[tuple[int, int, str]]] | None = None,
    pid_matches: Callable[[int, float | None], bool] | None = None,
    on_replace: Callable[[int, int, float], None] | None = None,
    clock: Callable[[], float] = time.time,
    interval: float = PROGRAM_SCAN_INTERVAL,
) -> Callable[[], bool]:
    """Covered-lifetime probe for VacuumTube.

    Tracks the verified window-owning process by PID and creation time (so minimize or
    HWND recreation never counts as exit). If the owner exits, only a replacement
    same-image process that owns a visible top-level window and has a readable creation
    time keeps the cover alive; lingering windowless Electron helpers do not hold the
    cover indefinitely, and enumeration errors never escape."""
    from . import system
    target = _norm(exe_path)
    match_fn = pid_matches or system.pid_matches
    windows_fn = top_windows or system.top_windows
    state: dict = {"pid": owner_pid, "started_at": owner_started_at}
    cache: dict = {"at": None, "value": True}

    def probe() -> bool:
        now = clock()
        if cache["at"] is not None and now - cache["at"] < interval:
            return cache["value"]
        value = False
        cur_pid, cur_started = state["pid"], state["started_at"]
        try:
            if cur_pid and cur_started is not None and match_fn(cur_pid, cur_started):
                value = True
        except Exception:
            value = False
        if not value:
            try:
                wins = windows_fn()
                by_pid: dict[int, int] = {}
                for hwnd, pid, _ in wins:
                    if pid and pid not in by_pid:
                        by_pid[pid] = hwnd
                if by_pid:
                    for info in processes():
                        pid = info.get("pid")
                        exe = info.get("exe")
                        created = info.get("create_time")
                        if (pid in by_pid and exe and _norm(exe) == target
                                and created is not None and match_fn(pid, created)):
                            state["pid"] = pid
                            state["started_at"] = created
                            if on_replace is not None:
                                on_replace(by_pid[pid], pid, created)
                            value = True
                            break
            except Exception:
                value = False
        cache["at"] = now
        cache["value"] = value
        return value

    return probe


def launch_vacuumtube(path: str) -> tuple[Callable[[], bool], float]:
    """Start VacuumTube fullscreen with a fixed argument list (no shell)."""
    ok, reason, resolved = validate_vacuumtube_path(path)
    if not ok:
        raise ValueError(reason)
    proc = subprocess.Popen(
        program_command(resolved, VACUUMTUBE_ARGS),
        cwd=os.path.dirname(resolved) or None,
        env=win.child_env(),
        shell=False,
    )
    return vacuumtube_probe(proc.pid, resolved), 20.0


def detect_vacuumtube_path(
    candidates: tuple[str, ...] = VACUUMTUBE_CANDIDATES,
    validator: Callable[[str], tuple[bool, str, str]] = validate_vacuumtube_path,
) -> str:
    """Return the first valid installed VacuumTube.exe path, or ''."""
    for candidate in candidates:
        ok, _, resolved = validator(candidate)
        if ok:
            return resolved
    return ""


def web_profile(tile: config.Tile) -> Path:
    """A website opened in Edge gets its own profile folder: Edge hands a second window with
    the same profile to the process already running it, so a shared profile could not be
    told apart (and closing one site would look like closing all of them)."""
    safe = "".join(c for c in tile.id if c.isalnum() or c in "-_") or "site"
    return WEB_PROFILES / safe


def profile_marker(profile: Path) -> str:
    """Text in Edge's command line that identifies one profile (the trailing space keeps
    "edge-apps\\ab" from matching "edge-apps\\abc")."""
    return f"--user-data-dir={profile} "


def tv_fallback_url(url: str) -> str:
    """The regular site for a TV interface address (youtube.com/tv -> youtube.com/)."""
    base = url.split("#", 1)[0].rstrip("/")
    if base.lower().endswith("/tv"):
        base = base[:-3]
    return base + "/"


def edge_profile(tile: config.Tile) -> Path | None:
    if tile.kind == config.TV:
        return TV_PROFILE
    if tile.kind == config.WEB:
        return web_profile(tile)
    return None


def edge_path(exists: Callable[[str], bool] = os.path.isfile) -> str | None:
    for candidate in EDGE_CANDIDATES:
        path = ntpath.expandvars(candidate)
        if exists(path):
            return path
    return None


def tv_command(edge: str, url: str, profile: str = str(TV_PROFILE)) -> list[str]:
    """Edge as a full-screen app window with its own profile (so it never joins the user's
    normal Edge session, and sign-ins stay put) and a TV browser identity."""
    return [edge, f"--app={url}", "--start-fullscreen", f"--user-data-dir={profile}",
            f"--user-agent={TV_USER_AGENT}", "--no-first-run", "--no-default-browser-check",
            "--disable-features=msEdgeSidebarV2,msHubApps"]


def web_command(edge: str, url: str, profile: str) -> list[str]:
    """Edge as a full-screen app window with the item's own profile (normal browser identity)."""
    return [edge, f"--app={url}", "--start-fullscreen", f"--user-data-dir={profile}",
            "--no-first-run", "--no-default-browser-check",
            "--disable-features=msEdgeSidebarV2,msHubApps"]


def steam_folder(appid: str) -> Path | None:
    root = win.steam_path()
    return steam_library.install_dir(root, appid) if root else None


def folder_probe(folder: str, processes: Callable[[], Iterable[dict]] = _psutil_processes,
                 clock: Callable[[], float] = time.time,
                 interval: float = PROGRAM_SCAN_INTERVAL) -> Callable[[], bool]:
    """Running while any process runs from inside `folder` (a Steam game's install folder)."""
    prefix = _norm(folder) + "\\"
    cache: dict = {"at": None, "value": False}

    def probe() -> bool:
        now = clock()
        if cache["at"] is not None and now - cache["at"] < interval:
            return cache["value"]
        value = any(_norm(info.get("exe") or "").startswith(prefix) for info in processes())
        cache["at"], cache["value"] = now, value
        return value

    return probe


def folder_clear_probe(folder: str, processes: Callable[[], Iterable[dict]] = _psutil_processes,
                       clock: Callable[[], float] = time.time,
                       interval: float = PROGRAM_SCAN_INTERVAL) -> Callable[[], bool | None]:
    """Diagnostics: True once no readable process runs from `folder`, False while one does,
    None when the scan fails. Scans at most once per `interval`. Processes whose path cannot
    be read are not counted, so True is not proof that the game has exited."""
    prefix = _norm(folder) + "\\"
    cache: dict = {"at": None, "value": None}

    def probe() -> bool | None:
        now = clock()
        if cache["at"] is not None and now - cache["at"] < interval:
            return cache["value"]
        try:
            value = not any(_norm(info.get("exe") or "").startswith(prefix) for info in processes())
        except Exception:
            value = None
        cache["at"], cache["value"] = now, value
        return value

    return probe


def steam_probe(appid: int, folder: str | None,
                running_app_id: Callable[[], int] = win.running_app_id,
                processes: Callable[[], Iterable[dict]] = _psutil_processes,
                clock: Callable[[], float] = time.time) -> Callable[[], bool]:
    """A Steam game is running while Steam reports it (RunningAppID) or, for games that never
    set that, while a process runs from its install folder."""
    in_folder = folder_probe(folder, processes, clock) if folder else (lambda: False)
    return lambda: running_app_id() == appid or in_folder()


def running_pids(tile: config.Tile, processes: Iterable[dict] | None = None,
                 steam_dir: Callable[[str], Path | None] = steam_folder) -> list[int]:
    """Processes of an item that is already running (for switching to it instead of starting
    a second copy). `processes` items have pid, exe and, for Edge, name and cmdline."""
    match = _matcher(tile, steam_dir)
    if match is None:
        return []
    if processes is None:
        processes = _all_processes(with_cmdline=edge_profile(tile) is not None or tile.id.startswith("ra-"))
    return [info["pid"] for info in processes if match(info)]


def handoff_pids(tile: config.Tile, started_at: float, processes: Iterable[dict] | None = None,
                 steam_dir: Callable[[str], Path | None] = steam_folder) -> list[int]:
    """Processes whose window counts as the launched item's own, so GameNow can stay behind
    it (#42). A program tile also counts any process started since launch from its folder,
    the same rule program_probe uses, so the game a launcher stub starts is recognised."""
    if tile.kind != config.PROGRAM or tile.id.startswith("ra-"):
        return running_pids(tile, processes, steam_dir)
    target = _norm(os.path.expandvars(tile.target))
    folder = _norm(ntpath.dirname(target)) + "\\"
    if processes is None:
        processes = _psutil_processes()
    pids = []
    for info in processes:
        exe = _norm(info.get("exe") or "")
        if not exe:
            continue
        created = info.get("create_time") or 0.0
        if exe == target or (created >= started_at - START_SLACK and exe.startswith(folder)):
            pids.append(info["pid"])
    return pids


def identifiable(tile: config.Tile, steam_dir: Callable[[str], Path | None] = steam_folder) -> bool:
    """running_pids can find this item's processes (so it can tell when the item has closed)."""
    return _matcher(tile, steam_dir) is not None


def _matcher(tile: config.Tile, steam_dir: Callable[[str], Path | None]) -> Callable[[dict], bool] | None:
    if tile.kind == config.PROGRAM and tile.id.startswith("ra-") and tile.args:
        # RetroArch runs every game: match the game file on its command line too.
        target = _norm(os.path.expandvars(tile.target))
        rom = tile.args.rsplit('"', 2)[-2].lower() if tile.args.count('"') >= 2 else tile.args.lower()
        return lambda info: (bool(info.get("exe")) and _norm(info["exe"]) == target
                             and rom in " ".join(info.get("cmdline") or ()).lower())
    if tile.kind == config.PROGRAM:
        target = _norm(os.path.expandvars(tile.target))
        return lambda info: bool(info.get("exe")) and _norm(info["exe"]) == target
    if tile.kind == config.URI:
        if not tile.folder:
            return None
        prefix = _norm(tile.folder) + "\\"
        return lambda info: _norm(info.get("exe") or "").startswith(prefix)
    if tile.kind == config.STORE:
        marker = "\\windowsapps\\" + store_package_name(tile.target).lower() + "_"
        return lambda info: marker in _norm(info.get("exe") or "x")
    if tile.kind == config.STEAM:
        folder = steam_dir(tile.target)
        if folder is None:
            return None
        prefix = _norm(str(folder)) + "\\"
        return lambda info: _norm(info.get("exe") or "").startswith(prefix)
    profile = edge_profile(tile)
    if profile is not None:
        marker = profile_marker(profile).lower()
        return lambda info: ((info.get("name") or "").lower() == "msedge.exe"
                             and marker in (" ".join(info.get("cmdline") or ()) + " ").lower())
    return None   # Big Picture: opening it again just brings it to the front


def _all_processes(with_cmdline: bool) -> Iterable[dict]:
    import psutil

    for proc in psutil.process_iter(["pid", "exe", "name"]):
        info = dict(proc.info)
        if with_cmdline and (info.get("name") or "").lower() in ("msedge.exe", "retroarch.exe"):
            try:
                info["cmdline"] = proc.cmdline()
            except Exception:
                info["cmdline"] = []
        yield info


def store_package_name(app_id: str) -> str:
    """Package name from an AppUserModelID, e.g. 4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App
    gives 4DF9E0F8.Netflix."""
    family = app_id.split("!", 1)[0]
    return family.rpartition("_")[0] or family


def launch(tile: config.Tile) -> tuple[Callable[[], bool], float]:
    """Start a tile. Returns (is_running probe, seconds to wait for it to appear).

    Raises OSError/ValueError if it cannot be started.
    """
    if tile.kind == config.BIG_PICTURE:
        win.open_uri(BIG_PICTURE_URI)
        return win.big_picture_window_open, 60.0

    if tile.kind == config.STEAM:
        appid = int(tile.target)
        win.open_uri(f"steam://rungameid/{appid}")
        # Steam may need to start first, and may show an update or launch dialog.
        folder = steam_folder(tile.target)
        return steam_probe(appid, str(folder) if folder else None), 120.0

    if tile.kind == config.PROGRAM:
        path = os.path.expandvars(tile.target)
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")
        started_at = time.time()
        command = [path] if not tile.args else f'"{path}" {tile.args}'
        proc = subprocess.Popen(command, cwd=os.path.dirname(path) or None, env=win.child_env())
        return program_probe(proc.pid, path, started_at), 20.0

    if tile.kind == config.URI:
        if tile.folder and not os.path.isdir(tile.folder):
            raise FileNotFoundError(f"The game is no longer installed in {tile.folder}")
        win.open_uri(tile.target)
        # The launcher may start first, sign in or update the game: allow it time.
        return (folder_probe(tile.folder) if tile.folder else (lambda: True)), 120.0

    if tile.kind == config.STORE:
        win.open_store_app(tile.target)
        return package_probe(store_package_name(tile.target)), 30.0

    if tile.kind == config.TV:
        edge = edge_path()
        if edge is None:
            raise FileNotFoundError("Microsoft Edge was not found on this PC")
        TV_PROFILE.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(tv_command(edge, tile.target), env=win.child_env())
        return cmdline_probe(profile_marker(TV_PROFILE), "msedge.exe"), 30.0

    if tile.kind == config.WEB:   # only when websites open in Edge (see the Settings card)
        edge = edge_path()
        if edge is None:
            raise FileNotFoundError("Microsoft Edge was not found on this PC")
        profile = web_profile(tile)
        profile.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(web_command(edge, tile.target, str(profile)), env=win.child_env())
        return cmdline_probe(profile_marker(profile), "msedge.exe"), 30.0

    raise ValueError(f"unknown tile kind: {tile.kind!r}")
