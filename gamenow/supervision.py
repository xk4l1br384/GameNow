"""GameNow's side of the supervisor (gamenow/supervisor.py, a separate program).

- install(): copies the GameNowSupervisor.exe bundled inside GameNow.exe to
  %LOCALAPPDATA%\\GameNow\\, where sign-in and the shell setting start it. It is only copied
  when it changed, and never by the updater in the same step as GameNow itself.
- command(): what Windows runs at sign-in or as the shell, when the supervisor is available.
- Health: GameNow records which build is running and, after HEALTHY_AFTER seconds, that it
  is healthy. Until then the previous exe is kept, so the supervisor can roll back.
- The first run of a new build keeps the settings as they were before it
  (config.pre-update.json), for that rollback.
"""
from __future__ import annotations

import hashlib
import os
import sys
import time
from pathlib import Path

from . import config, log, preview_mode, safeio
from .supervisor import EXIT_RESTART, HEALTH, PRE_UPDATE, SAFE_MODE_ARG, STATE, SUPERVISED_ENV

SUPERVISOR_EXE = "GameNowSupervisor.exe"
HEALTHY_AFTER = 120.0     # seconds of running before a build counts as working


def install_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or config.APP_DIR) / "GameNow"


def installed() -> Path:
    return install_dir() / SUPERVISOR_EXE


def bundled() -> Path | None:
    """The supervisor packed inside this GameNow.exe (frozen builds only)."""
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        return None
    path = Path(base) / SUPERVISOR_EXE
    return path if path.exists() else None


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install() -> Path | None:
    """Copy the bundled supervisor into place if it is missing or different. Returns where it
    is, or None when this build has none (a source run)."""
    if preview_mode.ENABLED:
        return None
    source = bundled()
    if source is None:
        return installed() if installed().exists() else None
    dest = installed()
    try:
        if dest.exists() and _digest(dest) == _digest(source):
            return dest
        if dest.exists():
            # A running supervisor's exe cannot be overwritten, but it can be renamed.
            aside = dest.with_name(f"{dest.stem}.old-{os.getpid()}{dest.suffix}")
            try:
                os.replace(dest, aside)
            except OSError as exc:
                log.write(f"supervisor: could not replace the installed copy: {exc}")
                return dest
        safeio.write_bytes(dest, source.read_bytes())
        log.write(f"supervisor: installed {dest}")
        return dest
    except OSError as exc:
        log.write(f"supervisor: could not install: {exc}")
        return dest if dest.exists() else None


def cleanup_installed() -> None:
    if preview_mode.ENABLED:
        return
    for old in install_dir().glob(f"{Path(SUPERVISOR_EXE).stem}.old-*{Path(SUPERVISOR_EXE).suffix}"):
        try:
            old.unlink()
        except OSError:
            pass


def command(mode: str, app: str | None = None) -> str | None:
    """The sign-in ("startup") or shell ("shell") command through the supervisor, or None."""
    path = install()
    if path is None:
        return None
    app = app or sys.executable
    remember_app(app)
    return f'"{path}" --mode {mode} --app "{app}"'


def remember_app(app: str, data_dir: Path = config.APP_DIR) -> None:
    state = _read(data_dir / STATE)
    if state.get("app") != app:
        state["app"] = app
        _write(data_dir / STATE, state)


def supervised() -> bool:
    return not preview_mode.ENABLED and os.environ.get(SUPERVISED_ENV) == "1"


def safe_mode(argv: list[str] | None = None) -> bool:
    return SAFE_MODE_ARG in (sys.argv if argv is None else argv)


def restart_code() -> int:
    return EXIT_RESTART


# --- health and rollback --------------------------------------------------------------------

def _read(path: Path) -> dict:
    data, _ = safeio.read_json(path)
    return data if isinstance(data, dict) else {}


def _write(path: Path, data: dict) -> None:
    try:
        safeio.write_json(path, data)
    except OSError as exc:
        log.write(f"supervisor: could not write {path.name}: {exc}")


def started(build: str, data_dir: Path = config.APP_DIR, config_path: Path | None = None) -> bool:
    """Record that `build` is starting. On the first run of a new build, keep the settings
    as they were before it (for a rollback). Returns True on a new build's first run."""
    health = _read(data_dir / HEALTH)
    previous = health.get("build")
    first = bool(previous) and previous != build
    if first:
        config_path = config_path or data_dir / "config.json"
        if config_path.exists():
            try:
                safeio.write_bytes(data_dir / PRE_UPDATE, config_path.read_bytes())
                log.write(f"update: first run of {build[:7]}; settings from {previous[:7]} kept for rollback")
            except OSError:
                pass
    same_and_healthy = previous == build and health.get("healthy")
    _write(data_dir / HEALTH, {"build": build, "started": int(time.time()),
                               "healthy": bool(same_and_healthy)})
    return first


def mark_healthy(build: str, data_dir: Path = config.APP_DIR) -> None:
    health = _read(data_dir / HEALTH)
    if health.get("build") == build and health.get("healthy"):
        return
    _write(data_dir / HEALTH, {**health, "build": build, "healthy": True, "healthy_at": int(time.time())})
    log.write(f"update: build {build[:7]} is healthy")


def is_healthy(build: str, data_dir: Path = config.APP_DIR) -> bool:
    health = _read(data_dir / HEALTH)
    return health.get("build") == build and bool(health.get("healthy"))


def skipped_builds(data_dir: Path = config.APP_DIR) -> set[str]:
    """Builds the supervisor rolled back from: never offered as updates again."""
    return {b for b in _read(data_dir / STATE).get("skip_builds", []) if isinstance(b, str)}


def rolled_back_notice(data_dir: Path = config.APP_DIR) -> str:
    """A one-time notice after the supervisor rolled back an update."""
    state = _read(data_dir / STATE)
    if not state.get("rolled_back_at") or state.get("rolled_back_seen"):
        return ""
    state["rolled_back_seen"] = True
    _write(data_dir / STATE, state)
    return ("The last update kept crashing, so GameNow went back to the previous version and "
            "the settings you had before it. That update will not be offered again.")
