"""Download, hand over and prove an update (issue #22, D-71).

The running GameNow never touches its own executable. After the owner confirms Update &
Restart:

1. stage(): the offered file is downloaded from the feed into updates/ while GameNow stays open,
   with progress and cancel, and must match the release's size and SHA-256 exactly.
2. GameNow writes updates/plan.json, copies its own (trusted, current) executable to
   updates/GameNow-Update-Helper.exe, starts it with --update-helper, and exits through the
   normal shutdown path.
3. run_helper(): waits for GameNow to exit, checks the staged file again, keeps a verified
   last-known-good copy of the current executable, swaps the candidate in and starts it with
   --update-trial <token>.
4. The candidate writes updates/ack-<token>.json once its Home screen has rendered
   (acknowledge(), from the page's first Home render). With the acknowledgement the helper
   deletes the last-known-good copy. Without it (the candidate exits, or the time runs out)
   the helper stops the candidate, puts the exact previous bytes back, records the build as
   failed so it is not offered again, and starts the previous build. There is no retry loop.

If the helper itself dies mid-way, recover_interrupted() runs at the next start of either
build and finishes the rollback rather than trusting an unproven candidate twice.

Preview data and the WebView2 profile are never moved or rewritten. Every wait is bounded.
"""
from __future__ import annotations

import hashlib
import http.client
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import BinaryIO, Callable, ContextManager, NamedTuple

from . import config, log, safeio, update_offer

UPDATES_DIR = config.APP_DIR / "updates"
HELPER_ARG = "--update-helper"
TRIAL_ARG = "--update-trial"
AFTER_PID_ARG = "--after-pid"
HELPER_NAME = "GameNow-Update-Helper.exe"
CANDIDATE_NAME = "candidate.exe"
KEEP_NAME = "last-known-good.exe"
PLAN_NAME = "plan.json"
STATE_NAME = "state.json"

EXIT_WAIT = 90.0       # seconds GameNow has to close before the helper gives up
TRIAL_WAIT = 120.0     # seconds the new build has to show Home
REPLACE_TRIES = 20     # antivirus can hold a fresh file for a moment
CHUNK = 1 << 16

_TOKEN = re.compile(r"^[0-9a-f]{32}$")

# Mark of the Web: the note a browser leaves on a download so Windows (SmartScreen, Smart App
# Control) treats the file as coming from the internet. GameNow writes the same note on the
# update it downloads and carries it onto the installed file, and the helper starts the new
# build through the Windows shell so those checks run (issue #22; never bypass SmartScreen).
ZONE_STREAM = ":Zone.Identifier"
INTERNET_ZONE = 3
ZONE_REFERRER = "https://github.com/xk4l1br384/GameNow/releases"

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200


class InstallError(Exception):
    pass


class Cancelled(InstallError):
    pass


# --- installation state (channel choice, failed builds, last result) ------------------------

def read_state(folder: Path | None = None) -> dict:
    folder = UPDATES_DIR if folder is None else folder
    data, _ = safeio.read_json(folder / STATE_NAME)
    data = data if isinstance(data, dict) else {}
    channel = data.get("channel")
    failed = [b for b in data.get("failed_builds") or [] if isinstance(b, int) and not isinstance(b, bool)]
    result = data.get("result") if isinstance(data.get("result"), dict) else None
    from . import preview_mode
    default = update_offer.PREVIEW if preview_mode.test_profile() == "test-preview" else update_offer.STABLE
    return {"channel": channel if channel in update_offer.CHANNELS else default,
            "failed_builds": failed[-20:], "result": result}


def write_state(state: dict, folder: Path | None = None) -> None:
    folder = UPDATES_DIR if folder is None else folder
    safeio.write_json(folder / STATE_NAME, state)


def _update_state(folder: Path, change: Callable[[dict], None]) -> None:
    state = read_state(folder)
    change(state)
    try:
        write_state(state, folder)
    except OSError as exc:
        log.write(f"update: could not save update state: {exc}")


def record_result(folder: Path, outcome: str, build: int, previous: int, failed: bool,
                  announce: bool = True) -> None:
    """Remember how the last update ended. announce=False when the running build has already
    said so (a confirmed update announces itself)."""
    def change(state: dict) -> None:
        state["result"] = {"outcome": outcome, "build": build, "previous": previous, "seen": not announce}
        if failed and build not in state["failed_builds"]:
            state["failed_builds"].append(build)
    _update_state(folder, change)


def take_result(folder: Path | None = None) -> dict | None:
    """The outcome of the last update, once (for a notice after a restart)."""
    folder = UPDATES_DIR if folder is None else folder
    state = read_state(folder)
    result = state.get("result")
    if not result or result.get("seen"):
        return None
    _update_state(folder, lambda s: s["result"].update(seen=True) if s.get("result") else None)
    return result


# --- files ------------------------------------------------------------------------------------

def sha256_of(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK)
            if not chunk:
                break
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def matches(path: Path, size: int, sha256: str) -> bool:
    try:
        return sha256_of(path) == (size, sha256)
    except OSError:
        return False


def stage(opener: Callable[[], ContextManager[BinaryIO]], asset: update_offer.Asset,
          folder: Path | None = None, progress: Callable[[int, int], None] | None = None,
          cancel: threading.Event | None = None) -> Path:
    """Download the offered file (opener() gives a readable stream, from a feed folder or an
    https response) into the staging folder and check it against the release's size and checksum.
    The running executable is not touched. A partial file never survives."""
    folder = UPDATES_DIR if folder is None else folder
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / (CANDIDATE_NAME + ".part")
    final = folder / CANDIDATE_NAME
    final.unlink(missing_ok=True)
    digest = hashlib.sha256()
    done = 0
    try:
        with opener() as src, open(part, "wb") as out:
            while True:
                if cancel is not None and cancel.is_set():
                    raise Cancelled("cancelled")
                chunk = src.read(CHUNK)
                if not chunk:
                    break
                done += len(chunk)
                if done > asset.size:
                    raise InstallError("the download is larger than the release says")
                out.write(chunk)
                digest.update(chunk)
                if progress is not None:
                    progress(done, asset.size)
            out.flush()
            os.fsync(out.fileno())
        if done != asset.size or digest.hexdigest() != asset.sha256:
            raise InstallError("the download does not match the release checksum")
        os.replace(part, final)
        mark_from_internet(final, asset.url)
    except ProtectionError:
        part.unlink(missing_ok=True)
        discard_staged(folder)
        raise
    except (OSError, http.client.HTTPException) as exc:
        part.unlink(missing_ok=True)
        raise InstallError(f"could not download the update: {exc}") from exc
    except InstallError:
        part.unlink(missing_ok=True)
        raise
    return final


class ProtectionError(InstallError):
    """Windows' internet-download protection could not be kept on the update."""


def _zone(path: Path) -> Path:
    return Path(str(path) + ZONE_STREAM)


def internet_mark(url: str) -> str:
    return (f"[ZoneTransfer]\r\nZoneId={INTERNET_ZONE}\r\nReferrerUrl={ZONE_REFERRER}\r\n"
            f"HostUrl={url}\r\n")


def _write_zone(path: Path, mark: bytes, sleep: Callable[[float], None] | None = None) -> None:
    """Write a file's mark, retrying while antivirus briefly holds a fresh file."""
    sleep = sleep or time.sleep
    for attempt in range(REPLACE_TRIES):
        try:
            _zone(path).write_bytes(mark)
            return
        except OSError:
            if attempt == REPLACE_TRIES - 1:
                raise
            sleep(0.5)


def mark_from_internet(path: Path, url: str, sleep: Callable[[float], None] | None = None) -> None:
    """Write the Mark of the Web on a downloaded file. Raises ProtectionError when it can't be
    kept (for example a drive without alternate data streams): GameNow then installs nothing."""
    try:
        _write_zone(path, internet_mark(url).encode("ascii"), sleep)
    except (OSError, UnicodeError) as exc:
        raise ProtectionError(f"could not mark the download as coming from the internet ({exc})") from exc
    if not marked_from_internet(path):
        raise ProtectionError("the download's internet mark did not stay on the file")


def marked_from_internet(path: Path) -> bool:
    """The file carries a Mark of the Web for the internet zone (or a less trusted one)."""
    try:
        text = _zone(path).read_bytes().decode("utf-8", "replace")
    except OSError:
        return False
    found = re.search(r"(?im)^\s*ZoneId\s*=\s*(\d+)\s*$", text)
    return bool(found) and int(found.group(1)) >= INTERNET_ZONE


def _copy_zone(src: Path, dest: Path, ops: "Ops") -> None:
    """Give dest the same Mark of the Web as src (or none, if src has none)."""
    try:
        mark = _zone(src).read_bytes()
    except OSError:
        mark = None
    try:
        if mark is None:
            _zone(dest).unlink(missing_ok=True)
        else:
            _write_zone(dest, mark, ops.sleep)
    except OSError as exc:
        log.write(f"update: could not carry the internet mark from {src.name} to {dest.name}: {exc}")


def discard_staged(folder: Path | None = None) -> None:
    folder = UPDATES_DIR if folder is None else folder
    for name in (CANDIDATE_NAME, CANDIDATE_NAME + ".part"):
        _zone(folder / name).unlink(missing_ok=True)   # a no-op on Windows once the file is gone
        (folder / name).unlink(missing_ok=True)


# --- the plan the helper follows ----------------------------------------------------------------

class Plan(NamedTuple):
    token: str
    target: str          # the installed executable
    from_build: int
    build: int
    size: int
    sha256: str
    app_pid: int


def write_plan(plan: Plan, folder: Path | None = None) -> Path:
    folder = UPDATES_DIR if folder is None else folder
    path = folder / PLAN_NAME
    safeio.write_json(path, {**plan._asdict(), "state": "ready"})
    return path


def read_plan(folder: Path | None = None) -> tuple[Plan, dict] | None:
    folder = UPDATES_DIR if folder is None else folder
    data, _ = safeio.read_json(folder / PLAN_NAME)
    if not isinstance(data, dict):
        return None
    try:
        plan = Plan(str(data["token"]), str(data["target"]), int(data["from_build"]), int(data["build"]),
                    int(data["size"]), str(data["sha256"]), int(data["app_pid"]))
    except (KeyError, TypeError, ValueError):
        return None
    if not _TOKEN.match(plan.token) or not re.fullmatch(r"[0-9a-f]{64}", plan.sha256):
        return None
    return plan, data


def _set_plan(folder: Path, **changes) -> None:
    found = read_plan(folder)
    if found is None:
        return
    _, data = found
    data.update(changes)
    try:
        safeio.write_json(folder / PLAN_NAME, data)
    except OSError as exc:
        log.write(f"update: could not record the update step: {exc}")


def new_token() -> str:
    return secrets.token_hex(16)


# --- the new build's acknowledgement -----------------------------------------------------------

def trial_token(argv: list[str]) -> str | None:
    if TRIAL_ARG not in argv:
        return None
    i = argv.index(TRIAL_ARG)
    token = argv[i + 1] if i + 1 < len(argv) else ""
    return token if _TOKEN.match(token) else None


def acknowledge(token: str, build: int, folder: Path | None = None) -> bool:
    """Called by the new build once Home has rendered."""
    folder = UPDATES_DIR if folder is None else folder
    if not _TOKEN.match(token or ""):
        return False
    try:
        safeio.write_json(folder / f"ack-{token}.json", {"token": token, "build": build, "pid": os.getpid()})
    except OSError as exc:
        log.write(f"update: could not acknowledge the new build: {exc}")
        return False
    log.write(f"update: build {build} showed Home; acknowledged the update")
    return True


def acknowledged(token: str, build: int, folder: Path | None = None) -> bool:
    folder = UPDATES_DIR if folder is None else folder
    data, _ = safeio.read_json(folder / f"ack-{token}.json")
    return isinstance(data, dict) and data.get("token") == token and data.get("build") == build


# --- the helper ---------------------------------------------------------------------------------

class Ops:
    """Process and clock operations, replaceable in tests (nothing is started there).

    A process this helper started is tracked through its Popen object: holding the handle
    stops Windows reusing the PID, so a finished trial can't be mistaken for (or end) an
    unrelated process that later gets the same number."""

    def __init__(self) -> None:
        self._procs: dict[int, subprocess.Popen] = {}

    def pid_alive(self, pid: int) -> bool:
        proc = self._procs.get(pid)
        if proc is not None:
            return proc.poll() is None
        from . import system
        return system.pid_alive(pid)

    def start(self, exe: Path, args: list[str]) -> int:
        from . import win
        proc = subprocess.Popen([str(exe), *args], cwd=str(exe.parent), close_fds=True, env=win.child_env(),
                                creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP)
        self._procs[proc.pid] = proc
        return proc.pid

    def start_checked(self, exe: Path, args: list[str]) -> int:
        """Start a downloaded build through the Windows shell so SmartScreen checks it (it may
        show its prompt). Raises OSError if it doesn't start or the prompt is declined."""
        if os.name != "nt":
            return self.start(exe, args)
        from . import win
        proc = win.shell_start(exe, args)
        self._procs[proc.pid] = proc
        return proc.pid

    def stop(self, pid: int) -> None:
        proc = self._procs.get(pid)
        if proc is not None and proc.poll() is not None:
            return        # already gone: never touch whatever has the number now
        from . import system
        system.kill_tree(pid)

    def started_at(self, pid: int) -> float | None:
        """When a process started (to tell a live helper from a reused PID), if known."""
        try:
            import psutil
            return float(psutil.Process(pid).create_time())
        except Exception:   # noqa: BLE001
            return None

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)

    def now(self) -> float:
        return time.monotonic()


def _replace(src: Path, dest: Path, ops: Ops) -> None:
    for attempt in range(REPLACE_TRIES):
        try:
            os.replace(src, dest)
            return
        except OSError:
            if attempt == REPLACE_TRIES - 1:
                raise
            ops.sleep(0.5)


def _copy_verified(src: Path, dest: Path, size: int, sha256: str, ops: Ops) -> None:
    """Copy to a temporary name beside dest, check the bytes, then rename into place."""
    tmp = dest.with_name(dest.name + ".tmp")
    try:
        shutil.copyfile(src, tmp)
        if not matches(tmp, size, sha256):
            raise InstallError(f"copy of {src.name} does not match")
        _replace(tmp, dest, ops)
    finally:
        tmp.unlink(missing_ok=True)
    _copy_zone(src, dest, ops)   # a copy keeps only the file's bytes; keep its internet mark too


def _wait(condition: Callable[[], bool], seconds: float, ops: Ops, step: float = 0.5) -> bool:
    deadline = ops.now() + seconds
    while ops.now() < deadline:
        if condition():
            return True
        ops.sleep(step)
    return condition()


def run_helper(folder: Path | None = None, ops: Ops | None = None,
               exit_wait: float = EXIT_WAIT, trial_wait: float = TRIAL_WAIT) -> str:
    """Follow plan.json. Returns the outcome: "updated", "rolled-back", "kept" (nothing was
    replaced), "restore-failed" or "no-plan"."""
    folder = UPDATES_DIR if folder is None else folder
    ops = ops or Ops()
    found = read_plan(folder)
    if found is None:
        log.write("update helper: no valid plan; nothing done")
        return "no-plan"
    plan, data = found
    if data.get("state") != "ready":
        log.write(f"update helper: plan is {data.get('state')!r}, not ready; nothing done")
        return "no-plan"
    target = Path(plan.target)
    candidate = folder / CANDIDATE_NAME
    keep = folder / KEEP_NAME
    _set_plan(folder, state="waiting", helper_pid=os.getpid(), helper_started=ops.started_at(os.getpid()))

    def keep_old(why: str, relaunch: bool) -> str:
        log.write(f"update helper: {why}; build {plan.from_build} kept")
        _set_plan(folder, state="kept")
        record_result(folder, "kept", plan.build, plan.from_build, failed=False)
        if relaunch:
            ops.start(target, [])
        return "kept"

    if not _wait(lambda: not ops.pid_alive(plan.app_pid), exit_wait, ops):
        return keep_old("GameNow did not close", relaunch=False)
    if not matches(candidate, plan.size, plan.sha256):
        return keep_old("the staged file changed or is missing", relaunch=True)
    if not marked_from_internet(candidate):
        return keep_old("the staged file lost its internet mark", relaunch=True)
    try:
        old_size, old_sha = sha256_of(target)
        _copy_verified(target, keep, old_size, old_sha, ops)
    except (OSError, InstallError) as exc:
        return keep_old(f"could not keep a copy of the working build ({exc})", relaunch=True)
    _set_plan(folder, state="swapping", keep_size=old_size, keep_sha256=old_sha)
    try:
        _copy_verified(candidate, target, plan.size, plan.sha256, ops)
    except (OSError, InstallError) as exc:
        # The target may still be the old file (the rename never happened) or the new one.
        if not matches(target, old_size, old_sha):
            return _roll_back(folder, plan, ops, None, f"swap failed ({exc})")
        return keep_old(f"could not replace the executable ({exc})", relaunch=True)
    if not marked_from_internet(target):
        return _roll_back(folder, plan, ops, None, "the new build could not keep its internet mark",
                          blame_build=False)
    _set_plan(folder, state="trial")
    log.write(f"update helper: build {plan.build} in place; starting it on trial through Windows' checks")
    try:
        trial_pid = ops.start_checked(target, [TRIAL_ARG, plan.token])
    except OSError as exc:
        return _roll_back(folder, plan, ops, None, f"the new build did not start ({exc})")
    _set_plan(folder, trial_pid=trial_pid)

    def settled() -> bool:
        return acknowledged(plan.token, plan.build, folder) or not ops.pid_alive(trial_pid)

    _wait(settled, trial_wait, ops)
    if acknowledged(plan.token, plan.build, folder):
        keep.unlink(missing_ok=True)
        discard_staged(folder)
        (folder / f"ack-{plan.token}.json").unlink(missing_ok=True)
        _set_plan(folder, state="done")
        record_result(folder, "updated", plan.build, plan.from_build, failed=False, announce=False)
        log.write(f"update helper: build {plan.build} confirmed Home; update complete")
        return "updated"
    why = "the new build closed before showing Home" if not ops.pid_alive(trial_pid) \
        else "the new build did not show Home in time"
    return _roll_back(folder, plan, ops, trial_pid, why)


def _roll_back(folder: Path, plan: Plan, ops: Ops, trial_pid: int | None, why: str,
               blame_build: bool = True) -> str:
    """Put the previous build back. blame_build=False when the problem was this PC (the mark
    couldn't be kept), not the new build: it is then offered again later."""
    log.write(f"update helper: {why}; restoring build {plan.from_build}")
    target = Path(plan.target)
    keep = folder / KEEP_NAME
    if trial_pid is not None and ops.pid_alive(trial_pid):
        ops.stop(trial_pid)
        _wait(lambda: not ops.pid_alive(trial_pid), 15.0, ops)
    found = read_plan(folder)
    data = found[1] if found else {}
    try:
        _copy_verified(keep, target, int(data["keep_size"]), str(data["keep_sha256"]), ops)
    except (OSError, InstallError, KeyError, TypeError, ValueError) as exc:
        log.write(f"update helper: could not restore the previous build ({exc}); "
                  f"a copy remains at {keep}")
        _set_plan(folder, state="restore-failed")
        record_result(folder, "restore-failed", plan.build, plan.from_build, failed=True)
        return "restore-failed"
    keep.unlink(missing_ok=True)
    discard_staged(folder)
    _set_plan(folder, state="rolled-back")
    record_result(folder, "rolled-back", plan.build, plan.from_build, failed=blame_build)
    ops.start(target, [])
    log.write(f"update helper: build {plan.from_build} restored and started")
    return "rolled-back"


def helper_main(argv: list[str]) -> int:
    """`GameNow-Update-Helper.exe --update-helper <updates folder>`."""
    try:
        folder = Path(argv[argv.index(HELPER_ARG) + 1])
    except (ValueError, IndexError):
        return 2
    if folder.resolve() != UPDATES_DIR.resolve():
        log.write("update helper: refused a plan outside the updates folder")
        return 2
    outcome = run_helper(folder)
    return 0 if outcome in ("updated", "kept") else 1


# --- starting up after an interrupted handoff ----------------------------------------------------

def wait_after_pid(argv: list[str], timeout: float = 20.0, ops: Ops | None = None) -> None:
    """`--after-pid <pid>`: wait for the process that started this one to exit first."""
    if AFTER_PID_ARG not in argv:
        return
    ops = ops or Ops()
    try:
        pid = int(argv[argv.index(AFTER_PID_ARG) + 1])
    except (IndexError, ValueError):
        return
    _wait(lambda: not ops.pid_alive(pid), timeout, ops, step=0.2)


def recover_interrupted(argv: list[str], exe: Path, folder: Path | None = None,
                        ops: Ops | None = None) -> str:
    """At startup: if a handoff was cut short (the helper is gone mid-swap or mid-trial),
    put the previous build back. Returns "none", "cleared" or "restored" (the caller then
    exits; the previous build has been started)."""
    folder = UPDATES_DIR if folder is None else folder
    ops = ops or Ops()
    found = read_plan(folder)
    if found is None:
        return "none"
    plan, data = found
    state = data.get("state")
    helper = data.get("helper_pid")
    if state not in ("waiting", "swapping", "trial"):
        return "none"
    if isinstance(helper, int) and helper != os.getpid() and _helper_alive(helper, data.get("helper_started"), ops):
        return "none"    # the helper is still working (this may be its trial run)
    if trial_token(argv) == plan.token:
        return "none"    # this process is the trial the helper started
    if Path(plan.target).resolve() != exe.resolve():
        return "none"    # another copy of GameNow; leave its update alone
    keep = folder / KEEP_NAME
    if state == "trial" and acknowledged(plan.token, plan.build, folder) and matches(exe, plan.size, plan.sha256):
        # The new build showed Home but the helper was cut off before finishing: the update
        # succeeded, so complete it instead of rolling back a proven build.
        keep.unlink(missing_ok=True)
        discard_staged(folder)
        (folder / f"ack-{plan.token}.json").unlink(missing_ok=True)
        _set_plan(folder, state="done")
        record_result(folder, "updated", plan.build, plan.from_build, failed=False, announce=False)
        log.write(f"update: build {plan.build} had confirmed Home; finished the interrupted update")
        return "cleared"
    keep_ok = keep.exists() and "keep_sha256" in data and matches(
        keep, int(data.get("keep_size", -1)), str(data.get("keep_sha256")))
    if state == "waiting" or not keep_ok or matches(exe, int(data.get("keep_size", -1)), str(data.get("keep_sha256"))):
        # Nothing was replaced (or the working build is already back): just tidy up.
        _set_plan(folder, state="kept")
        log.write("update: an interrupted update left the working build in place")
        return "cleared"
    # The executable is the unproven candidate: rename the running file aside (Windows allows
    # renaming a running exe), put the kept bytes back, and start them once this exits.
    aside = exe.with_name(exe.stem + ".failed-update" + exe.suffix)
    try:
        aside.unlink(missing_ok=True)
        os.replace(exe, aside)
        _copy_verified(keep, exe, int(data["keep_size"]), str(data["keep_sha256"]), ops)
    except (OSError, InstallError) as exc:
        if not exe.exists() and aside.exists():
            try:
                os.replace(aside, exe)
            except OSError:
                pass
        log.write(f"update: could not restore the previous build after an interrupted update: {exc}")
        _set_plan(folder, state="restore-failed")
        return "none"
    keep.unlink(missing_ok=True)
    discard_staged(folder)
    _set_plan(folder, state="rolled-back")
    record_result(folder, "rolled-back", plan.build, plan.from_build, failed=True)
    ops.start(exe, [AFTER_PID_ARG, str(os.getpid())])
    log.write(f"update: interrupted update rolled back to build {plan.from_build}")
    return "restored"


def _helper_alive(pid: int, started, ops: Ops) -> bool:
    """The helper recorded in the plan is still running: the PID is alive and, when the plan
    recorded its start time, it is the same process (not a reused PID after a reboot)."""
    if not ops.pid_alive(pid):
        return False
    if not isinstance(started, (int, float)) or isinstance(started, bool):
        return True       # no start time recorded: assume it is the helper
    now = ops.started_at(pid)
    return now is not None and abs(now - started) < 1.0


def cleanup_after_start(exe: Path, folder: Path | None = None) -> None:
    """Remove leftovers that are no longer needed: the helper copy, a failed candidate set
    aside and, when no update is under way, a staged download or a kept copy left behind."""
    folder = UPDATES_DIR if folder is None else folder
    found = read_plan(folder)
    busy = found is not None and found[1].get("state") in ("ready", "waiting", "swapping", "trial")
    leftovers = [folder / HELPER_NAME, exe.with_name(exe.stem + ".failed-update" + exe.suffix)]
    if not busy:
        leftovers += [folder / CANDIDATE_NAME, folder / (CANDIDATE_NAME + ".part"), folder / KEEP_NAME,
                      *folder.glob("ack-*.json")]
    for path in leftovers:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass   # still running; next start


def prepare_helper(exe: Path, folder: Path | None = None) -> Path:
    """Copy the running (trusted) executable to the helper name in the updates folder."""
    folder = UPDATES_DIR if folder is None else folder
    folder.mkdir(parents=True, exist_ok=True)
    helper = folder / HELPER_NAME
    tmp = helper.with_name(helper.name + ".tmp")
    shutil.copyfile(exe, tmp)
    os.replace(tmp, helper)
    return helper


def start_helper(helper: Path, folder: Path | None = None, ops: Ops | None = None) -> int:
    folder = UPDATES_DIR if folder is None else folder
    return (ops or Ops()).start(helper, [HELPER_ARG, str(folder)])


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))
