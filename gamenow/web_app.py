"""GameNow entry point: starts the launcher window.

Python owns everything that touches Windows; the screen (web/) only renders state and sends
intents back. The back end lives in `gamenow.api.Api`, which combines the pieces in
`gamenow/services/` (library, session, settings, controller input, quick menu). Names are
re-exported here so older imports keep working.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from . import buildmeta, config, log, preview_mode, supervision, system, updater, win
from .build_info import BUILD_ID
from .api import Api, MenuApi, PageApi  # noqa: F401  (re-exported)
from .services.common import (  # noqa: F401  (re-exported)
    BOOT_VIDEO,
    BUTTON_NAMES,
    DEFAULT_PAD_MODES,
    DESKTOP,
    INDEX_HTML,
    INPUT_LOOP_FAST,
    INPUT_LOOP_HIDDEN,
    INPUT_LOOP_MOUSE,
    INPUT_LOOP_SLOW,
    LAUNCHER_TITLE,
    MENU_BUTTONS,
    MENU_HTML,
    MENU_TITLE,
    PAD_JS,
    RECENT_COUNT,
    SPLASH_AFTER_SEEN,
    SPLASH_MAX,
    STATUS_EVERY,
    STICK_THRESHOLD,
    WATCH_EVERY,
    WEB_BUTTONS,
    WEB_DIR,
    WEB_REPEAT_DELAY,
    WEB_REPEAT_EVERY,
    WEB_SCROLL_DEADZONE,
    WEB_SCROLL_SPEED,
    _icon_data_uri,
    _stick_direction,
    arrange,
    boot_info,
    played_label,
    startup_command,
)


def self_test(report: Path) -> int:
    """`GameNow.exe --self-test <file>`: check the build can start (every module imports,
    the page files and the bundled supervisor are there, Windows encryption works), write
    the results to <file> and exit 0 when all passed. Used by CI on the built exe."""
    import importlib
    import json
    import pkgutil

    from . import secret
    results = {}

    def check(name, fn):
        try:
            value = fn()
            results[name] = {"ok": value is not False, "detail": "" if value in (None, True) else str(value)}
        except Exception as exc:   # noqa: BLE001 (report everything)
            results[name] = {"ok": False, "detail": f"{type(exc).__name__}: {exc}"}

    import gamenow
    for mod in pkgutil.walk_packages(gamenow.__path__, "gamenow."):
        check(f"import {mod.name}", lambda m=mod.name: importlib.import_module(m) and True)
    check("import webview", lambda: importlib.import_module("webview") and True)
    check("import psutil", lambda: importlib.import_module("psutil") and True)
    for name in ("index.html", "app.js", "nav.js", "osk.js", "foldertree.js", "clockfmt.js", "brand.js", "brand.css", "search.js", "pick.js", "escape.js", "youtube.js", "layouts.js", "orbitcore.js", "orbit.js", "orbit.css", "spines.js", "spinesview.js", "spines.css", "cursor.js", "buildinfo.js", "style.css",
                 "menu.html", "menu.js", "menu.css", "prism.css", "ccgrid.js", "remote.html", "pad.js"):
        check(f"web/{name}", lambda n=name: (WEB_DIR / n).is_file())
    for name in ("bootplan.js", "intro.mp4"):   # the Obsidian intro video (D-92)
        check(f"web/{name}", lambda n=name: (WEB_DIR / n).is_file())
    if updater.is_frozen():
        if preview_mode.ENABLED:
            check("isolated preview directory", lambda: config.APP_DIR.name == "GameNow-Preview" + (
                "-" + preview_mode.test_profile() if preview_mode.test_profile() else ""))
            check("no bundled supervisor", lambda: supervision.bundled() is None)
            check("build stamp", _build_stamp_check)
            check("independent installation protections", lambda: all(preview_mode.blocked_setting(a) for a in
                   ("shell-confirm", "update", "startup", "remote-on", "profile-switch:x")))
            check("in-app updates read this repository's GitHub releases; release check works", _update_lab_check)
            check("interactive system controls enabled", lambda: all(not preview_mode.blocked_menu(a) for a in
                   ("shutdown", "restart", "sleep", "resolution", "refresh", "hdr", "switch", "open-page", "exit"))
                   and not preview_mode.blocked_setting("wifi") and not preview_mode.blocked_setting("bt-pair"))
        else:
            check("bundled supervisor", lambda: supervision.bundled() is not None)
        check("SDL3 controllers", _sdl_check)
    check("DPAPI round trip", lambda: secret.reveal(secret.protect("self-test")) == "self-test")
    check("config round trip", _config_round_trip)
    ok = all(r["ok"] for r in results.values())
    report.write_text(json.dumps({"ok": ok, "build": BUILD_ID, "buildInfo": buildmeta.describe(),
                                  "testProfile": preview_mode.test_profile(),
                                  "results": results}, indent=2), encoding="utf-8")
    return 0 if ok else 1


def _build_stamp_check():
    """A packaged preview must carry the build number and build time it shows under the logo."""
    info = buildmeta.describe()
    if not (info["number"] and info["commit"] and info["time"]):
        raise ValueError(f"incomplete stamp: {info}")
    return True


def _update_lab_check():
    """A packaged preview updates from this repository's GitHub releases (issue #22, D-71):
    outside the lab it reads the GitHub feed, and the bundled release parser picks the right
    build per channel and reads the workflow's SHA256.txt."""
    from . import update_feed, update_offer
    found = update_feed.source({})
    if found.kind != "github" or update_feed.RELEASES_URL != (
            f"https://api.github.com/repos/{update_offer.REPO}/releases?per_page=30"):
        raise ValueError("the in-app updater is not reading this repository's releases")
    digest = "ab" * 32
    releases = update_offer.parse_releases([
        update_offer.release_entry(update_offer.tag_for(7), 10, prerelease=False),
        update_offer.release_entry(update_offer.tag_for(9), 10, prerelease=True)])
    picks = (update_offer.pick(releases, update_offer.STABLE).build, update_offer.pick(releases, update_offer.PREVIEW).build)
    if picks != (7, 9):
        raise ValueError(f"wrong channel picks: {picks}")
    if update_offer.parse_checksum(update_offer.checksum_line(digest)) != digest:
        raise ValueError("SHA256.txt not read")
    return True


def _sdl_check():
    from . import gamepads
    path = gamepads.sdl_path()
    if path is None:
        raise FileNotFoundError("SDL3.dll is not bundled")
    import ctypes
    pads = gamepads.SdlPads(ctypes.CDLL(str(path)))
    return f"initialised; {len(pads.update(read_power=True))} non-Xbox pads"


def _config_round_trip() -> bool:
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "config.json"
        config.save(config.default_tiles(), path)
        return config.open_config(path).status == "ok"


def main() -> None:
    if "--self-test" in sys.argv:
        i = sys.argv.index("--self-test")
        report = Path(sys.argv[i + 1]) if i + 1 < len(sys.argv) else Path("self-test.json")
        sys.exit(self_test(report))
    import webview

    log.install_crash_logging()
    log.write(f"startup: Python running {_since_launch()} after the exe was launched")
    safe = not preview_mode.ENABLED and supervision.safe_mode()
    if updater.is_frozen() and not preview_mode.ENABLED:
        updater.wait_for_previous(sys.argv)
        # The previous version is deleted only once this one has proved itself (see
        # Api._become_healthy); a new build's first run also keeps the settings from before it.
        if not safe:
            supervision.started(BUILD_ID)
        if supervision.is_healthy(BUILD_ID):
            updater.cleanup_old(Path(sys.executable))
    win.set_dpi_aware()
    system.repair_taskbar()
    import atexit
    atexit.register(system.repair_taskbar)
    from . import profiles
    api = Api(config_path=profiles.current_config_path(), safe_mode=safe)
    # A file:// URL loads the page directly. A plain path would make pywebview start its
    # built-in HTTP server on every launch.
    # Plain file URL only: WebView2 on Windows reads "?..." as part of the file name.
    api.index_url = INDEX_HTML.as_uri()
    window = webview.create_window(
        LAUNCHER_TITLE, url=api.index_url, js_api=PageApi(api),
        fullscreen=True, on_top=True, background_color="#05070d",
    )
    api.window = window
    if preview_mode.ENABLED:
        preview_mode.set_restore_handler(api.bring_forward)
    window.events.loaded += api.on_page_loaded
    window.events.closing += api.on_launcher_closing
    window.events.closed += api.on_launcher_closed
    # A persistent profile lets WebView2 reuse its data between launches instead of building
    # and deleting a private profile each time. Website sign-ins persist as a result.
    storage = config.APP_DIR / "webview"
    storage.mkdir(parents=True, exist_ok=True)
    webview.start(api.on_started, private_mode=False, storage_path=str(storage))
    api.on_launcher_closing()
    log.write("shutdown: webview event loop ended")
    # 0: a chosen exit; 75: restart me (the supervisor does, after an update or safe mode).
    if api.exit_code == supervision.restart_code() and not supervision.supervised():
        _restart_unsupervised()
        sys.exit(0)
    sys.exit(api.exit_code)


def _restart_unsupervised() -> None:
    """No supervisor to restart GameNow (a source run, or started directly): start a new copy."""
    import subprocess
    args = [sys.executable] + ([] if updater.is_frozen() else [sys.argv[0]]) + \
        [a for a in sys.argv[1:] if a != supervision.SAFE_MODE_ARG]
    try:
        subprocess.Popen(args, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    except OSError as exc:
        log.write(f"restart: could not start GameNow again: {exc}")


def _since_launch() -> str:
    """Time between the user launching the exe and Python starting. A one-file build unpacks
    itself first, in a parent process, so measure from that process when there is one."""
    try:
        import psutil
        proc = psutil.Process()
        start = proc.create_time()
        parent = proc.parent()
        if getattr(sys, "frozen", False) and parent is not None and parent.name() == proc.name():
            start = parent.create_time()
        return f"{time.time() - start:.1f}s"
    except Exception:
        return "unknown"
