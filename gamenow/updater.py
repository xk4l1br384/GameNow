"""In-app updates.

Each push to the branch publishes a GitHub Release tagged build-<sha7> with GameNow.exe and its
SHA-256 in the release notes. The app compares that tag with its own build stamp, downloads the
new exe, verifies the checksum, then a small helper script swaps the file after GameNow exits.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import NamedTuple

from . import config, log, win

REPO = "xk4l1br384/GameNow"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET_NAME = "GameNow.exe"
TOKEN_PATH = config.APP_DIR / "update_token.txt"

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


class UpdateError(Exception):
    pass


class UpdateInfo(NamedTuple):
    tag: str
    asset_url: str   # API url for the asset (works with a token for private repos)
    sha256: str      # expected checksum, '' if the release did not list one


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def read_token() -> str:
    try:
        return TOKEN_PATH.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def parse_release(data: dict) -> UpdateInfo | None:
    tag = str(data.get("tag_name") or "")
    assets = [a for a in data.get("assets") or [] if a.get("name") == ASSET_NAME]
    if not tag.startswith("build-") or not assets:
        return None
    match = re.search(r"SHA256:\s*([0-9a-fA-F]{64})", str(data.get("body") or ""))
    return UpdateInfo(tag, str(assets[0].get("url") or ""), match.group(1).lower() if match else "")


_TAG_RE = re.compile(r"^build-(\d+)-([0-9a-f]{7})$")


def tag_number(tag: str) -> int:
    """The build number in a "build-<number>-<sha7>" tag; 0 for older "build-<sha7>" tags."""
    match = _TAG_RE.match(tag)
    return int(match.group(1)) if match else 0


def tag_sha(tag: str) -> str:
    match = _TAG_RE.match(tag)
    if match:
        return match.group(2)
    return tag[len("build-"):] if tag.startswith("build-") else ""


def is_newer(build_id: str, tag: str, build_number: int = 0) -> bool:
    """True when the published build should replace this one. Numbered builds compare
    numbers, so an older release is never offered as an update (no downgrades). Source runs
    and pre-numbering builds offer anything that is not themselves."""
    if build_number > 0:
        return tag_number(tag) > build_number
    return tag != f"build-{build_id[:7]}" and tag_sha(tag) != build_id[:7]


def _headers(token: str, accept: str) -> dict:
    headers = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "GameNow-updater"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _http_error(exc: urllib.error.HTTPError) -> UpdateError:
    if exc.code in (401, 403, 404):
        return UpdateError("GitHub refused the request. For a private repo, add an access token "
                           f"to {TOKEN_PATH} (see README).")
    return UpdateError(f"GitHub returned an error ({exc.code}).")


def fetch_latest(token: str, timeout: float = 15) -> UpdateInfo | None:
    req = urllib.request.Request(LATEST_URL, headers=_headers(token, "application/vnd.github+json"))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as exc:
        raise _http_error(exc) from exc
    except (OSError, ValueError) as exc:
        raise UpdateError("Could not reach GitHub. Check the internet connection.") from exc
    return parse_release(data)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Stop at the first redirect so the token is never sent to the file host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_no_redirect = urllib.request.build_opener(_NoRedirect)


def download(info: UpdateInfo, token: str, dest: Path, timeout: float = 60) -> None:
    """Download the release exe to dest and check its SHA-256. Raises UpdateError on failure,
    including when the release lists no checksum (nothing unverified is installed)."""
    if not re.fullmatch(r"[0-9a-f]{64}", info.sha256 or ""):
        raise UpdateError("This release has no checksum, so it was not installed.")
    req = urllib.request.Request(info.asset_url, headers=_headers(token, "application/octet-stream"))
    try:
        try:
            resp = _no_redirect.open(req, timeout=timeout)
        except urllib.error.HTTPError as exc:
            if exc.code not in (301, 302, 303, 307, 308):
                raise _http_error(exc) from exc
            location = exc.headers.get("Location")
            if not location:
                raise UpdateError("GitHub sent a redirect without a location.") from exc
            # The file host uses its own signed URL: fetch it without the GitHub token.
            resp = urllib.request.urlopen(
                urllib.request.Request(location, headers={"User-Agent": "GameNow-updater"}), timeout=timeout)
        digest = hashlib.sha256()
        dest.parent.mkdir(parents=True, exist_ok=True)
        with resp, dest.open("wb") as out:
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
    except (OSError, ValueError) as exc:
        dest.unlink(missing_ok=True)
        raise UpdateError(f"Download failed: {exc}") from exc

    actual = digest.hexdigest()
    if actual != info.sha256:
        dest.unlink(missing_ok=True)
        log.write(f"update checksum mismatch: expected {info.sha256}, got {actual}")
        raise UpdateError("The download did not match the published checksum. Nothing was installed.")
    log.write(f"downloaded {info.tag} to {dest} (sha256 {actual})")


def download_path(target_exe: Path) -> Path:
    """Where to save the new exe: next to the running one when that folder is writable (so a
    Defender exclusion on that folder also covers the download, and the swap is a rename),
    otherwise in %APPDATA%\\GameNow."""
    folder = target_exe.parent
    probe = folder / "GameNow.write-test"
    try:
        probe.write_bytes(b"")
        probe.unlink()
        return folder / "GameNow.new.exe"
    except OSError:
        return config.APP_DIR / "GameNow.new.exe"


def build_swap_script(new_exe: Path, target_exe: Path, pid: int, log_path: Path = log.LOG_PATH) -> str:
    """Batch file: wait for GameNow to exit, replace the exe, start it again, delete itself.

    Every wait is bounded and the last step always starts GameNow, so a failed swap (file
    removed by antivirus, exe still locked) still brings the launcher back on the old version.
    The helper has no console, where `timeout` fails at once, so `ping` is the one-second sleep.
    """
    new, target, logf = f'"{new_exe}"', f'"{target_exe}"', f'"{log_path}"'
    old_exe = target_exe.with_name(target_exe.stem + ".old" + target_exe.suffix)
    sleep = "ping -n 2 127.0.0.1 >NUL"
    return "\r\n".join([
        "@echo off",
        "set /a n=0",
        ":wait",
        f'tasklist /FI "PID eq {pid}" 2>NUL | find "{pid}" >NUL',
        "if errorlevel 1 goto move",
        "set /a n+=1",
        f"if %n% geq 60 (echo %date% %time% update: GameNow did not close, keeping the old version>>{logf}& goto start)",
        sleep,
        "goto wait",
        ":move",
        # Keep the version being replaced, for a rollback if the new one never works.
        f'copy /Y {target} "{old_exe}" >NUL 2>&1',
        "set /a n=0",
        ":moveloop",
        f"if not exist {new} (echo %date% %time% update: downloaded file is missing, it may have been removed by antivirus>>{logf}& goto start)",
        f"move /Y {new} {target} >NUL 2>&1",
        f"if not errorlevel 1 (echo %date% %time% update: new version installed>>{logf}& goto start)",
        "set /a n+=1",
        f"if %n% geq 30 (echo %date% %time% update: could not replace the exe, keeping the old version>>{logf}& goto start)",
        sleep,
        "goto moveloop",
        ":start",
        f'echo %date% %time% update: starting GameNow>>{logf}',
        f'start "" {target}',
        'del "%~f0"',
        "",
    ])


def swap_in_place(new_exe: Path, target_exe: Path) -> Path:
    """Put the new exe in place of the running one, without a helper process.

    Windows will not overwrite or delete a running exe, but it does allow renaming it. So
    the running GameNow.exe becomes GameNow.old.exe and the download takes its name. On
    failure the original name is restored. Returns the old exe's new path.
    """
    old = target_exe.with_name(target_exe.stem + ".old" + target_exe.suffix)
    try:
        old.unlink()  # left over from an earlier update
    except FileNotFoundError:
        pass
    except OSError:
        # Still in use (an old instance has not exited yet): use a unique name instead.
        old = target_exe.with_name(f"{target_exe.stem}.old-{os.getpid()}{target_exe.suffix}")
    os.replace(target_exe, old)
    try:
        os.replace(new_exe, target_exe)
    except OSError:
        os.replace(old, target_exe)
        raise
    return old


def restart(target_exe: Path) -> None:
    """Start the new GameNow. It waits for this process to exit before showing its window
    (see wait_for_previous), so the two never hold the recall hotkey at the same time."""
    subprocess.Popen([str(target_exe), AFTER_UPDATE_ARG, str(os.getpid())],
                     cwd=str(target_exe.parent), close_fds=True, env=win.child_env(),
                     creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP)


AFTER_UPDATE_ARG = "--after-update"


def install_and_restart(new_exe: Path, target_exe: Path, supervised: bool = False) -> str:
    """Install the downloaded exe and start it. Returns how ("in place", "helper", or
    "supervised": the exe was swapped and the supervisor will start it when GameNow exits
    with the restart code).

    The in-place swap needs no extra process, which matters because antivirus tools tend to
    stop a script that replaces and starts an exe. The batch helper remains as a fallback
    (for example when the download had to go to a different drive).
    """
    try:
        old = swap_in_place(new_exe, target_exe)
    except OSError as exc:
        log.write(f"update: in-place swap failed ({exc}); using the helper script")
        apply_update(new_exe, target_exe)
        return "helper"
    log.write(f"update: new version installed, previous exe kept as {old.name}; restarting")
    if supervised:
        return "supervised"
    restart(target_exe)
    return "in place"


def wait_for_previous(argv: list[str], timeout: float = 20.0) -> None:
    """In a freshly updated GameNow: wait for the instance that started it to exit."""
    if AFTER_UPDATE_ARG not in argv:
        return
    try:
        pid = int(argv[argv.index(AFTER_UPDATE_ARG) + 1])
    except (IndexError, ValueError):
        return
    try:
        import psutil
    except ImportError:
        return
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and psutil.pid_exists(pid):
        time.sleep(0.2)
    time.sleep(0.5)  # let the old one-file bootstrap finish cleaning up


def cleanup_old(target_exe: Path) -> None:
    """Delete GameNow.old*.exe left next to the exe by an earlier update."""
    for old in target_exe.parent.glob(target_exe.stem + ".old*" + target_exe.suffix):
        try:
            old.unlink()
            log.write(f"update: removed {old.name}")
        except OSError:
            pass  # still running or locked; try again next start


def apply_update(new_exe: Path, target_exe: Path) -> None:
    """Start the helper. The caller should close GameNow straight after this returns."""
    script = config.APP_DIR / "apply_update.bat"
    script.write_text(build_swap_script(new_exe, target_exe, os.getpid()), encoding="utf-8")
    subprocess.Popen(["cmd", "/c", str(script)], close_fds=True, env=win.child_env(),
                     creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW)
    log.write(f"update helper started for {target_exe}")
