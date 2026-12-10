# GameNow architecture

How GameNow is built: processes, threads, data, the build pipeline, and where each piece lives.
User-facing behaviour is described in `README.md`. Why things are built this way is in `DECISIONS.md`.

## Product in one paragraph

GameNow is a controller-first, 10-foot, full-screen launcher for a Windows PC on a TV. The goal is a console-like experience (think PS5) with as little direct contact with Windows as possible.

It covers:
- games and apps: Steam, Epic, GOG, RetroArch, programs and websites;
- media: Plex shelves, Pocket Casts podcasts (played inside GameNow, so they keep going during a game), and YouTube / YouTube Music / Netflix tiles;
- a quick menu (control centre) that works over games;
- a phone remote;
- the PC's settings: Wi-Fi, Bluetooth, display, sound, profiles and accessibility.

It runs on Python 3.12 with pywebview 6 (WebView2) and is shipped as a single PyInstaller exe.

## Processes and windows

```
GameNowSupervisor.exe   (stdlib only; started by "Start with Windows" or as the Windows shell)
  └─ GameNow.exe        (PyInstaller one-file; Python + pywebview + psutil + bundled SDL3.dll)
       ├─ launcher window   web/index.html + app.js   js_api = PageApi
       ├─ quick menu window web/menu.html + menu.js   js_api = MenuApi (the Control Centre over games: always-on-top, across the lower screen; over GameNow it is drawn inside index.html instead)
       └─ website windows   one per opened site, NO js_api; web/pad.js injected for controller nav
```

**Supervisor** (`gamenow/supervisor.py`, entry `GameNowSupervisor.pyw`):
- Restarts GameNow on a crash. Exit codes: `0` = chosen exit, `75` = restart me, anything else = crash.
- `Policy`: 3 crashes in 120 s → roll back the update if possible, else safe mode. A crash in safe mode → hand over to the Windows desktop.
- Hang detection via `IsHungAppWindow` (45 s).
- Holding View+Menu during the first 5 s goes to the desktop.
- `roll_back` swaps `GameNow.old.exe` back in, restores `config.pre-update.json`, and records the skipped build.
- `--self-test` mode is used by CI.

**GameNow's side of supervision** (`gamenow/supervision.py`):
- Installs the bundled supervisor to `%LOCALAPPDATA%\GameNow\`.
- Writes `health.json`; a build counts as healthy after `HEALTHY_AFTER = 120` s.
- Provides `command(mode)` for the startup and shell entries.

**Website windows** have no bridge to Python. Their controller commands are pushed in with `evaluate_js` (`window.__gnPad`).

## The back end: `Api` (`gamenow/api.py`)

`Api` is composed of service mixins in `gamenow/services/` (one responsibility each):

| Mixin | File | Responsibility |
|---|---|---|
| LibraryMixin | `library.py` | `state()` for the page, Home shelves (sent as ids; the page expands them), saving |
| CardsMixin | `cards.py` | Utilities and Settings cards |
| ArtworkMixin | `artwork.py` | Icons (PowerShell extraction), SteamGridDB art |
| ImportMixin | `importing.py` | Import (Steam/Epic/GOG/RetroArch checklist), Add game, program picker |
| PlayTimeMixin | `playtime.py` | Play sessions, stats screen |
| CoopMixin | `coop.py` | Couch co-op shelf (counts pads) |
| AmbientMixin | `ambient.py` | Screensaver slides |
| SessionMixin | `session.py` | `activate()`, launching, launch splash, website windows, hide/restore |
| SettingsMixin | `settings_actions.py` | `_run_action` for `action:*` ids, startup/shell entries, updates, safe-mode actions |
| InputMixin | `inputloop.py` | The controller loop (see below) |
| QuickMenuMixin | `quickmenu.py` | Quick menu items and actions, display/sound hardware, switcher, media keys |
| PlexMixin | `plexsvc.py` | Plex link (PIN), Continue Watching / Watchlist / Recently Added, web-player sign-in |
| PodcastMixin | `podcastsvc.py` | Pocket Casts sign-in (phone code or email), Up Next / Continue Listening / New Episodes / Your Podcasts, what plays next, progress sync, the Control Centre's podcast controls |
| RemoteMixin | `remotesvc.py` | Phone remote server and pairing |
| StorageMixin, CapturesMixin | `storage.py` | Storage screen; Captures list, screenshots |
| NetworkMixin | `network.py` | Wi-Fi screen, Bluetooth screen, Windows Bluetooth page |
| NoticesMixin | `notices.py` | Notification history and banner; battery and Steam-download watcher |
| ProfilesMixin | `profilesvc.py` | Profiles list/add/switch/remove |

**Bridges** (`services/facades.py`): `PageApi` and `MenuApi` are allow-lists. pywebview exposes every public attribute of a js_api object, so the pages only ever see these facades, never `Api`. `tests/test_web_api.py` pins the exact method set, so it must be updated whenever a bridge method is added.

**Page → Python conventions:**
- Most UI actions go through `activate(id)`. Ids look like:
  - `action:<name>`, sometimes with an argument: `action:capture-open:3`, `action:profile-switch:<id>`;
  - a tile id;
  - `plex:`, `plexw:` or `plexr:` items;
  - `pc:<episode>` (play) and `pcs:<podcast>` (its episodes) items;
  - `recent:` items.
- Responses are dicts. `{"open": "<dialog>", ...}` opens a page dialog, `{"message"}` shows a toast, `{"refresh"}` reloads state, `{"splash"}` shows the launch screen.
- Python → page: `Api._run_js("window.gn && window.gn.<fn>(...)")`.
- The `window.gn` API includes `onInput`, `refresh`, `toast`, `captured`, `padPresence`, `openScreen`, `podcast` (play, toggle, skip, volume, stop), `pcCode` and `pcLinked`, and others.
- The podcast player reports to Python with `podcast_status({id, state, position, duration})` on play, pause, end and error, and every 15 s while playing.
- Quick menu: `window.ov.onInput/open/reload`.

## Threads

Started in `Api.on_started` / `_deferred_start` (skipped when `start_threads=False`, as in tests):
- **input loop:** controller polling; also drives the quick menu, websites and mouse mode;
- **icon worker** and **art worker**;
- **Plex loop**;
- **library sync** (`_sync_installed_games`, `services/importing.py`): at start and after each game; notes which store games are installed (for "Not installed") and adds new ones only when asked or with `auto_add_games`;
- **Pocket Casts loop** (`_pc_loop`): refreshes the lists every 10 minutes, or at once after signing in or finishing an episode; plus a short-lived thread that waits for a phone-code approval;
- **co-op check** and **notice watcher** (every 30 s);
- **startup update check**;
- **remote server**, when enabled;
- **health timer**, frozen builds only.

Shared state is guarded by one `Api._state_lock` (RLock), and `ItemStore` has its own RLock.

**Shutdown** (`api.py`): the main window's `closing` and `closed` events and `request_exit()` (Settings → Exit) set `Api._shutdown`. From then on the input loop ends (releasing any mouse button the controller mode held), `_run_js`, `activate`, hide/restore and window creation do nothing, and `_close_auxiliary_windows()` destroys the Control Centre and website windows, so no process is left behind. `request_exit()` returns the bridge reply first and closes the window 50 ms later.

Saves work like this:
1. `_save` takes a snapshot under the lock and numbers it (`_save_seq`).
2. It writes under `_write_lock`.
3. Snapshots older than one already written are dropped.
4. A failure sets `save_failed` and logs it.

Plex has a generation counter (`_plex_gen`) plus `_plex_lock` and `_plex_refresh_lock`. A refresh started before a link or unlink publishes nothing.

Pocket Casts works the same way: `_pc_lock` (RLock) and `_pc_gen`. Signing in, cancelling or signing out bumps the generation, so a code approval or refresh that finishes afterwards publishes nothing.

## Input pipeline (`services/inputloop.py`)

1. `gamepads.Controllers.open()` reads XInput (`win.Controller`) and, if `SDL3.dll` loads, SDL3 for non-Xbox pads. SDL skips Xbox types so no pad is read twice. `read()` merges all pads into one `win.Pad` with XInput button bits.
2. Optional `navinput.swap_ab`, then `navinput.PadPresence`, which raises the disconnected banner after a 1.5 s grace period.
3. Routing, in order:
   - recording the quick menu combo (`_capture`);
   - quick menu open → `window.ov.onInput`;
   - website window → `WEB_BUTTONS` commands;
   - an app in front (hidden) → `padmodes` mouse/keyboard mapper (per-item mode; defaults in `DEFAULT_PAD_MODES`) and the watch for the app ending;
   - otherwise `navinput.NavInput` → `window.gn.onInput`.
4. The quick menu combo (default View+LB+RB, `settings.menu_buttons`) works everywhere.

Pure logic lives in `navinput.py`, `padmodes.py` and `web/nav.js`, and is tested in isolation.

## Front end (GameNow Obsidian)

- **Design tokens.** `web/style.css` starts with every colour, spacing step (8 px grid),
  radius, type size, focus and motion value. Sizes are set against 1920×1080 and scaled by
  `--px` (the smaller of width/1920 and height/1080), so 720p to 4K and Windows DPI scaling
  keep one layout. Type sizes have a pixel floor and are multiplied by `--ts` (Settings → Text
  size).
  - The tokens are declared on `:root, body`, because `body[data-text]` changes `--ts` on body.
  - Themes override the tokens: `body[data-theme]` is obsidian (default) or light; `body[data-contrast="high"]` and `body[data-motion="reduce"]` do the same.
  - `menu.css` repeats the token set for the Control Centre window (a 560×1000 reference).
- **Page layout.** `index.html` is laid out as:
  - a background (`#bg`: a colour glow plus two crossfading art layers, with
    `body[data-bgmode]` from Dynamic background);
  - the top bar (wordmark, `#rail` tabs, status);
  - a stage (`#hero`, then `#rowPanel` holding `#row` for sections, `#shelves` for Home and
    `#settingsView` for Settings);
  - a fixed hint bar.
- **Navigation zones** (`nav.js`). `rail` is the tab bar: left/right change section, down
  enters. `row` is the content. Settings (`VERTICAL`) is a list: up/down move, and its rows
  are not reorderable.
- **Settings groups.** `app.js` orders Settings into groups (`SETTING_GROUPS`) when state
  arrives, so the navigation index matches what is drawn.
- **Hidden sections keep their DOM** (Home keeps its scroll positions). Code that looks for
  "the focused element" must look inside the visible container (see `pressed()` in
  `app.js`).
- **Card art modes** (`artHtml` in `app.js`):
  - wide `hero` art covers the tile;
  - `stock/` logos sit on a dark brand-colour glow;
  - full portrait or grid art is cropped, never stretched;
  - small icons are centred;
  - otherwise initials are shown.
- **Glyphs.** `GLYPHS` in `app.js` holds Xbox and PlayStation button sets, chosen by
  `data.padStyle`. The back end does not send `padStyle` yet, so Xbox is always used.
- **Podcasts.** `podcasts` is a screen without a tab (`NAV.SHELVED` in `nav.js`, like Home's
  shelves). It opens from the Pocket Casts card, counts as Apps for LB/RB and the tab
  highlight, and B returns through the focus stack. The player lives in `app.js`: one `Audio`
  element, `podCommand` (play/toggle/back/fwd/volume/stop), the MediaSession API (Windows'
  media overlay and media keys), and the top-bar pill `#hudPod`. Podcast cards
  (`kind` `podcast`/`pcshow`) draw square art on a blurred copy of itself. Python decides what
  plays (D-57); the page only reports.
- **Control Centre.** `ccgrid.js` (pure, Node-tested) turns `menu_state()` items into rows (Back
  to GameNow / the podcast's back-play-forward and volume when one is loaded / volume / media /
  the app in front / two-column tiles) and does the 2D movement. `menu.js` draws them and carries out the actions. `menu_state()` also returns
  `look` (theme and accessibility), so the panel matches the launcher.

## Launching and watching (`launcher.py`, `services/session.py`)

`launcher.launch(tile)` returns `(is_running probe, appear_timeout)`. `RunWatch` turns True once the app has been seen and then stays gone for a grace period, or never appears. The probes are:
- Steam: the `RunningAppID` registry value plus the install folder (Big Picture: its window title);
- Store apps: the package folder;
- Edge profiles: the command line (`cmdline_probe`);
- programs: pid or folder.

Tile kinds (`config.KINDS`):
- `BIG_PICTURE`, `STEAM`, `PROGRAM`, `WEB`, `STORE` (AppUserModelID), `TV` (YouTube TV in Edge with a TV user agent) and `URI` (Epic and other launcher links).

Stock tiles (`stock.py`) are Steam Big Picture, Plex HTPC, YouTube Music, YouTube and Netflix.

## Data on disk (`%APPDATA%\GameNow\`, `config.APP_DIR`)

| File | Notes |
|---|---|
| `config.json` | Tiles, settings, per-item state (`items`), play log. Schema `SCHEMA_VERSION = 4`. Older files are copied to `config.v<N>.json` before upgrading. |
| `config.bak.json` | Last good copy; written only from a file that parsed. A damaged file is quarantined as `.corrupt-<ts>` and the backup used (`config.open_config` → `Loaded(status ok/new/restored/reset)`). |
| `profiles.json`, `profiles\<id>\config.json` | Profiles. The first profile is the root `config.json`. `profiles.data_dir()` maps any profile back to the shared folder. |
| `plex.json`, `plex_art\` | Per profile (sits next to that profile's config). Tokens are DPAPI-sealed. |
| `pocketcasts.json` | Per profile. The Pocket Casts sign-in: DPAPI-sealed access and refresh tokens, expiry and account email. Never a password. |
| `remote.json`, `steam_store.json`, `health.json`, `supervisor.json`, `config.pre-update.json` | Shared (`Api.data_dir`). |
| `steamgriddb_key.txt`, `art\`, `webview\`, `edge-tv\`, `edge-apps\<id>\`, `boot.mp4`, `gamenow.log` | Shared. |

**Writing and secrets:**
- All writes go through `safeio`: unique temp file, fsync, atomic `os.replace`, a per-path lock.
- `read_json` reports OK / MISSING / UNREADABLE.
- Secrets use `secret.protect/reveal` (DPAPI, `dpapi:` prefix; legacy plain values are still read).

## Build, CI and release (`.github/workflows/build-exe.yml`)

Trigger: every push to `ccr-116640f8-8ttxpi` or `main` (the repo's HEAD branch is `ccr-116640f8-8ttxpi`).

The **build job** (windows-latest, Python 3.12) runs these steps:
1. `pip install --require-hashes -r requirements-lock.txt`.
2. Python tests: `python -m unittest discover -s tests`.
3. Node tests: `node --test tests/js/*.test.js`.
4. Stamp `build_info.py` (`BUILD_ID` = SHA, `BUILD_NUMBER` = run number).
5. Build `GameNowSupervisor.exe`.
6. Run `tools/fetch_sdl.ps1` (SDL3 3.4.20 win32-x64, SHA-256 verified, into `vendor\`).
7. Build `GameNow.exe` with the supervisor, `SDL3.dll`, the SDL licence and `gamenow/web` bundled.
8. Run `--self-test` on both built exes (imports, web files, bundled supervisor, SDL init, DPAPI, config round trip).

The **release job** (`contents: write`, push only) publishes a release tagged `build-<run>-<sha7>` with `SHA256:` in the notes. Its title is "GameNow <tag>", unless the pushed commit's message has a `Release-Name: <name>` line (letters, digits, spaces and `. - _ ( )`, up to 80 characters). The updater reads only the tag.

Workflow permissions default to `contents: read`, and actions are pinned by commit SHA.

The in-app updater (`updater.py`, repo `xk4l1br384/GameNow`):
- installs the latest release;
- never downgrades (`is_newer` compares build numbers);
- requires the checksum;
- keeps `GameNow.old.exe` until the new build is healthy.

When supervised, the install exits with code 75.

`build.bat` mirrors CI for a local Windows build.

## Module map

| Path | Purpose |
|---|---|
| `GameNow.pyw`, `gamenow/web_app.py` | Entry point: `main()` (profile config path, window, `--self-test`, restart when unsupervised) |
| `GameNowSupervisor.pyw`, `gamenow/supervisor.py`, `gamenow/supervision.py` | Watchdog, safe mode, rollback; GameNow's side of it |
| `gamenow/api.py`, `gamenow/services/*` | Back end (see the table above); `services/common.py` holds shared constants |
| `gamenow/config.py`, `items.py`, `safeio.py`, `secret.py`, `profiles.py` | Storage model, per-item state, crash-safe IO, DPAPI, profiles |
| `gamenow/win.py`, `system.py`, `display.py`, `audio.py`, `hotkey.py`, `telemetry.py` | Windows APIs via ctypes: XInput, Steam registry, windows/processes, SendInput, power, refresh/resolution/HDR, Core Audio, Ctrl+Alt+G recall, perf counters |
| `gamenow/gamepads.py` | XInput + SDL3 controllers |
| `gamenow/navinput.py`, `padmodes.py` | Pure input logic: navigation, presence, swap A/B; mouse/keyboard modes, combo labels |
| `gamenow/launcher.py`, `stock.py`, `shortcuts.py`, `providers/` | Launching and probes; stock tiles; Start-menu `.lnk` parser for the program picker; item sources (Steam, Epic, GOG, RetroArch, custom, stock) |
| `gamenow/steam_library.py`, `vdf.py`, `steamstore.py` | Steam manifests (games, sizes, download state); VDF parser; store metadata cache |
| `gamenow/plex.py`, `griddb.py`, `icons.py` + `make_icon.ps1` | Plex API; SteamGridDB; icon extraction |
| `gamenow/discovery.py` | Pure: store identities for Hide, Steam tools never auto-added, the bounded folder scanner (no links, no network paths, time and entry limits) |
| `gamenow/pocketcasts.py` | Pocket Casts API (pure, no Windows calls): sign-in, token renewal, lists, progress, card and play shaping |
| `gamenow/wifi.py`, `bluetooth.py`, `captures.py` | `netsh wlan` + WlanScan; paired Bluetooth devices; capture folders |
| `gamenow/remote.py` | Phone remote HTTP server (home-network only, 16-connection cap, 10 s timeouts, strict Content-Length) |
| `gamenow/sections.py`, `stats.py`, `qr.py` | Rail sections and Home shelves; play-time stats; pure-Python QR encoder |
| `gamenow/updater.py`, `build_info.py`, `log.py` | Updates, build stamp, `gamenow.log` |
| `gamenow/web/` | `index.html`, `prism.css` (Prism colour tokens: accent palettes and glow, set on the page root), `style.css` (design tokens + components), `app.js` (main page, about 2,370 lines, including the podcast player), `nav.js`, `osk.js`, `search.js`, `pick.js`, `ccgrid.js` (pure, Node-tested), `menu.html/.css/.js` (Control Centre), `pad.js` (website controller layer), `remote.html` (phone), `preview.html` + `mock.js` and `menu-preview.html` (browser previews only) |
| `tools/fetch_sdl.ps1` | Pinned SDL3 download |
| `tests/`, `tests/js/` | unittest suites; Node tests |

**Obsidian refinement:** `nav.js` owns the Games library projection, grid/toolbar navigation and card signatures. `app.js` recomputes the projection on data/filter changes, remembers selected IDs on section changes and refreshes, and retains section-card DOM when its rendering signature is unchanged. `zone: 'tools'` identifies the toolbar; saved game ordering remains backend-owned. No new bridge methods or dependencies.

Home and Settings retain DOM references to the focused item; Home updates only old/new focused cards and active shelf markers. Control Centre uses targeted focus updates on normal movement and rebuilds when data or confirmation state changes. Its load sequence rejects superseded snapshots and refreshes clear pending confirmations.

Media is a frontend projection (`nav.mediaShelves`) of expanded Home shelves. `nav.shelvesFor` selects the view, while Home and Media share a single shelf renderer. Backend sections, provider state, universal search and launch contracts remain unchanged.

Control Centre uses a pure category projection (`ccgrid.dockGroups`) of the existing quick-menu contract. The native window uses `system.dock_bottom`/`place_bottom`; no new overlay process, injection, or backend action. The dock and panel are distinct focus zones. Over GameNow the same `menu.js` runs inside `index.html` (`#prism-hud`, `data-inline="yes"`) and talks to `PageApi.menu_state` / `menu_action`, which answer only while `Api._inline_menu` is set; `window.gn.onInput` hands input to `window.ov` while it is open. A loaded podcast is the first group (`podcast`).
