"""GameNowSupervisor: starts GameNow at sign-in (or as the Windows shell), keeps it running,
and makes sure the TV never ends up on a black screen.

It is a separate, small program (GameNowSupervisor.exe, built from GameNowSupervisor.pyw) that
the GameNow updater never replaces, so a broken GameNow update cannot break its own recovery.
It uses only the standard library and ctypes: no web view, no third-party packages.

What it does with each way GameNow ends:
  exit 0     the player chose Exit GameNow: as the shell, start the Windows desktop; stop.
  exit 75    GameNow asked to be restarted (after installing an update, leaving safe mode).
  anything   a crash (or a hang, which the supervisor ends): restart it. After CRASH_LIMIT
  else       crashes within CRASH_WINDOW seconds: if a just-installed update never became
             healthy and the previous version is still there, roll back to it; otherwise
             start GameNow in safe mode. If safe mode crashes too, start the Windows desktop
             and say why.
Holding View + Menu on a controller during the first ESCAPE_SECONDS starts the Windows desktop
instead (and GameNow is closed).

GameNow writes health.json (build, started, healthy) so the supervisor can tell an update that
never worked from one that worked for a while and crashed later.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

EXIT_OK = 0
EXIT_RESTART = 75
CRASH_LIMIT = 3
CRASH_WINDOW = 120.0
RESTART_DELAY = 2.0
HANG_LIMIT = 45.0          # seconds GameNow's window may stay "not responding"
ESCAPE_SECONDS = 5.0
ESCAPE_BUTTONS = 0x0020 | 0x0010   # XInput View (Back) + Menu (Start)
SAFE_MODE_ARG = "--safe-mode"
SUPERVISED_ENV = "GAMENOW_SUPERVISED"

APP_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "GameNow"
HEALTH = "health.json"
STATE = "supervisor.json"
PRE_UPDATE = "config.pre-update.json"


# --- decisions (pure) --------------------------------------------------------------------

@dataclass
class Policy:
    """Decides what to do after GameNow ends. No side effects: tested on its own."""
    crash_limit: int = CRASH_LIMIT
    window: float = CRASH_WINDOW
    crashes: deque = field(default_factory=deque)

    def after_exit(self, code: int, now: float, safe_mode: bool, can_roll_back: bool) -> str:
        """"stop", "restart", "rollback", "safe" or "desktop"."""
        if code == EXIT_OK:
            return "stop"
        if code == EXIT_RESTART:
            self.crashes.clear()
            return "restart"
        if safe_mode:
            return "desktop"          # even the minimal GameNow failed: hand over to Windows
        self.crashes.append(now)
        while self.crashes and now - self.crashes[0] > self.window:
            self.crashes.popleft()
        if len(self.crashes) < self.crash_limit:
            return "restart"
        self.crashes.clear()
        return "rollback" if can_roll_back else "safe"


def escape_held(buttons: int) -> bool:
    return buttons & ESCAPE_BUTTONS == ESCAPE_BUTTONS


# --- files shared with GameNow -------------------------------------------------------------

def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, indent=2))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def previous_exe(app: Path) -> Path:
    return app.with_name(app.stem + ".old" + app.suffix)


def can_roll_back(app: Path, data_dir: Path) -> bool:
    """A previous version is kept and the current one never reached "healthy"."""
    return previous_exe(app).exists() and not read_json(data_dir / HEALTH).get("healthy")


def roll_back(app: Path, data_dir: Path, log) -> bool:
    """Put the previous GameNow back, with the settings it last used. The failed version is
    kept as GameNow.bad.exe and its build is skipped by future update checks."""
    old = previous_exe(app)
    bad = app.with_name(app.stem + ".bad" + app.suffix)
    health = read_json(data_dir / HEALTH)
    try:
        if bad.exists():
            bad.unlink()
        os.replace(app, bad)
        os.replace(old, app)
    except OSError as exc:
        log(f"supervisor: rollback failed: {exc}")
        return False
    pre = data_dir / PRE_UPDATE
    config = data_dir / "config.json"
    if pre.exists():
        try:
            if config.exists():
                os.replace(config, data_dir / f"config.rolled-back-{time.strftime('%Y%m%d-%H%M%S')}.json")
            os.replace(pre, config)
        except OSError as exc:
            log(f"supervisor: could not restore the settings from before the update: {exc}")
    state = read_json(data_dir / STATE)
    if health.get("build"):
        skips = [b for b in state.get("skip_builds", []) if isinstance(b, str)]
        state["skip_builds"] = (skips + [health["build"]])[-20:]
    state["rolled_back_at"] = int(time.time())
    try:
        write_json(data_dir / STATE, state)
        write_json(data_dir / HEALTH, {"build": "", "healthy": False, "rolled_back": True})
    except OSError:
        pass
    log(f"supervisor: rolled back to the previous version (build {health.get('build', '?')[:7]} failed)")
    return True


# --- Windows ------------------------------------------------------------------------------

IS_WINDOWS = os.name == "nt"
CREATE_NO_WINDOW = 0x08000000


def _log_to(data_dir: Path):
    log_path = data_dir / "gamenow.log"

    def write(message: str) -> None:
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
        except OSError:
            pass
    return write


def start_desktop() -> None:
    """Start Explorer (the taskbar and desktop) if it is not running."""
    if not IS_WINDOWS:
        return
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq explorer.exe", "/NH"], capture_output=True,
                             text=True, timeout=10, creationflags=CREATE_NO_WINDOW).stdout
        if "explorer.exe" in out.lower():
            return
    except (OSError, subprocess.SubprocessError):
        pass
    windir = os.environ.get("WINDIR", r"C:\Windows")
    subprocess.Popen([os.path.join(windir, "explorer.exe")])


def message(text: str) -> None:
    """A notice that does not block the supervisor (shown on its own thread)."""
    if not IS_WINDOWS:
        return
    import ctypes
    import threading

    def show():
        ctypes.windll.user32.MessageBoxW(None, text, "GameNow", 0x40 | 0x40000)   # info, topmost
    threading.Thread(target=show, daemon=True).start()


class _Pads:
    """XInput buttons of every connected pad, for the escape combination."""

    def __init__(self) -> None:
        self._get = None
        if not IS_WINDOWS:
            return
        import ctypes

        class State(ctypes.Structure):
            _fields_ = [("packet", ctypes.c_uint32), ("buttons", ctypes.c_uint16), ("lt", ctypes.c_uint8),
                        ("rt", ctypes.c_uint8), ("lx", ctypes.c_int16), ("ly", ctypes.c_int16),
                        ("rx", ctypes.c_int16), ("ry", ctypes.c_int16)]
        self._State = State
        for name in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
            try:
                self._get = ctypes.WinDLL(name).XInputGetState
                break
            except (OSError, AttributeError):
                continue

    def buttons(self) -> int:
        if self._get is None:
            return 0
        import ctypes
        held = 0
        for i in range(4):
            state = self._State()
            if self._get(i, ctypes.byref(state)) == 0:
                held |= state.buttons
        return held


def _hung_gamenow_window() -> bool:
    """GameNow's main window exists and Windows reports it as not responding."""
    if not IS_WINDOWS:
        return False
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        buf = ctypes.create_unicode_buffer(64)
        user32.GetWindowTextW(hwnd, buf, 64)
        if buf.value == "GameNow":
            found.append(hwnd)
        return True
    user32.EnumWindows(each, 0)
    return any(user32.IsHungAppWindow(h) for h in found)


def _kill_tree(pid: int) -> None:
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                   creationflags=CREATE_NO_WINDOW if IS_WINDOWS else 0)


def run_once(app: Path, safe_mode: bool, pads: _Pads, escape_until: float, log,
             clock=time.monotonic, sleep=time.sleep, hung=_hung_gamenow_window) -> int | str:
    """Start GameNow and wait for it. Returns its exit code, or "escape" when View + Menu
    was held at boot."""
    env = dict(os.environ, **{SUPERVISED_ENV: "1"})
    args = [str(app)] + ([SAFE_MODE_ARG] if safe_mode else [])
    proc = subprocess.Popen(args, cwd=str(app.parent), env=env)
    hung_since = None
    held_since = None
    while True:
        code = proc.poll()
        if code is not None:
            return code
        now = clock()
        if now < escape_until:
            if escape_held(pads.buttons()):
                held_since = held_since or now
                if now - held_since >= 1.0:
                    log("supervisor: View + Menu held at boot; starting the Windows desktop")
                    _kill_tree(proc.pid)
                    return "escape"
            else:
                held_since = None
        if hung():
            hung_since = hung_since or now
            if now - hung_since > HANG_LIMIT:
                log("supervisor: GameNow stopped responding; ending it")
                _kill_tree(proc.pid)
                proc.wait(10)
                return -1
        else:
            hung_since = None
        sleep(0.25)


def supervise(app: Path, shell: bool, data_dir: Path = APP_DIR, runner=run_once, clock=time.monotonic,
              sleep=time.sleep, desktop=start_desktop, notify=message) -> str:
    """The main loop. Returns why it stopped (for tests): "exit", "escape", "desktop",
    "missing"."""
    log = _log_to(data_dir)
    policy = Policy()
    pads = _Pads()
    escape_until = clock() + ESCAPE_SECONDS
    safe_mode = False
    log(f"supervisor: starting {app.name} ({'shell' if shell else 'sign-in'} mode)")
    while True:
        if not app.exists():
            log(f"supervisor: {app} is missing; starting the Windows desktop")
            desktop()
            notify("GameNow could not be found, so the Windows desktop was started. "
                   "Reinstall GameNow, then turn its Start with Windows setting on again.")
            return "missing"
        code = runner(app, safe_mode, pads, escape_until, log)
        if code == "escape":
            desktop()
            return "escape"
        action = policy.after_exit(code, clock(), safe_mode, can_roll_back(app, data_dir))
        log(f"supervisor: GameNow ended with code {code}; {action}")
        if action == "stop":
            if shell:
                desktop()     # never leave the TV on a black screen
            return "exit"
        if action == "desktop":
            desktop()
            notify("GameNow stopped working, even in safe mode, so the Windows desktop was started. "
                   "Restart the PC to try GameNow again. Details are in gamenow.log.")
            return "desktop"
        if action == "rollback":
            if roll_back(app, data_dir, log):
                safe_mode = False
                continue
            action = "safe"
        if action == "safe":
            safe_mode = True
            continue
        if code != EXIT_RESTART:
            sleep(RESTART_DELAY)
        else:
            safe_mode = False


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--self-test" in argv:
        # For CI: the decisions work and Windows' APIs used here load.
        i = argv.index("--self-test")
        report = Path(argv[i + 1]) if i + 1 < len(argv) else Path("supervisor-self-test.json")
        policy = Policy()
        ok = (policy.after_exit(0, 0, False, False) == "stop" and policy.after_exit(1, 0, False, False) == "restart")
        try:
            _Pads().buttons()
            _hung_gamenow_window()
        except Exception as exc:   # noqa: BLE001
            ok = False
            report.write_text(json.dumps({"ok": False, "detail": str(exc)}), encoding="utf-8")
            sys.exit(1)
        report.write_text(json.dumps({"ok": ok}), encoding="utf-8")
        sys.exit(0 if ok else 1)
    app, shell = None, False
    if "--app" in argv and argv.index("--app") + 1 < len(argv):
        app = Path(argv[argv.index("--app") + 1])
    if "--mode" in argv and argv.index("--mode") + 1 < len(argv):
        shell = argv[argv.index("--mode") + 1] == "shell"
    if app is None:
        app = Path(read_json(APP_DIR / STATE).get("app") or "")
    supervise(app, shell)
