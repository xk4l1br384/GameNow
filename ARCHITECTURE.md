# GameNow architecture

How GameNow is built: processes, threads, data, the build pipeline, and where each piece lives.
User-facing behaviour is described in `README.md`. Why things are built this way is in `DECISIONS.md`.

## Product and current release identifiers

GameNow - Obsidian is the unified Windows product under the GameNow brand (D-60). The preview distribution uses the GameNow Obsidian Preview name for new builds. Historical releases keep their original tags and files. The data location, mutex, launch preflight and release isolation continue to apply.

GameNow is a controller-first, 10-foot, full-screen launcher for a Windows PC on a TV. The goal is a console-like experience (think PS5) with as little direct contact with Windows as possible.

It covers:
- games and apps: Steam, Epic, GOG, RetroArch, programs and websites;
- media: Plex shelves, and YouTube / YouTube Music / Netflix tiles;
- a quick menu (control centre) that works over games;
- a phone remote;
- the PC's settings: Wi-Fi, Bluetooth, display, sound, profiles and accessibility.

It runs on Python 3.12 with pywebview 6 (WebView2) and is shipped as a single PyInstaller exe.

## Processes and windows

`GameNowObsidianPreview.pyw` enables the isolated launch policy before importing the launcher. It checks the session mutex and known launcher/supervisor processes before normal startup. `gamenow/web_app.py` hosts the launcher in WebView2. The current PyInstaller executable ships without a supervisor.

- Launcher and inline Prism use the narrow `PageApi`. Inline menu state and actions are gated by an open inline menu.
- The focused external-app path uses the bottom-docked Control Centre WebView with `MenuApi`.
- Website windows receive controller commands through `evaluate_js` and have no Python bridge.
- Prism Exit uses the same lifecycle as Settings Exit. It stops input and closes GameNow-owned windows. The launch policy also blocks Desktop dispatch.

Supervisor, safe mode, production update and rollback implementations remain in the source tree for historical context. The current entry point does not use those lifecycle integrations.

## The back end: `Api` (`gamenow/api.py`)

`Api` is composed of service mixins in `gamenow/services/` (one responsibility each):

| Mixin | File | Responsibility |
|---|---|---|
| LibraryMixin | `library.py` | `state()` for the page, Home shelves (sent as ids; the page expands them), saving |
| CardsMixin | `cards.py` | Utilities and Settings cards |
| ArtworkMixin | `artwork.py` | Icons (PowerShell extraction), SteamGridDB art |
| ImportMixin | `importing.py` | Import (Steam/Epic/GOG/RetroArch checklist), Add game, program picker |
| FolderPickMixin | `folderpick.py` | Controller folder tree for Scan folder and Add game (`action:folders-*`, D-81) and the Game drive setting |
| PlayTimeMixin | `playtime.py` | Play sessions, stats screen |
| CoopMixin | `coop.py` | Couch co-op shelf (counts pads) |
| AmbientMixin | `ambient.py` | Screensaver slides |
| SessionMixin | `session.py` | `activate()`, launching, launch splash, website windows, hide/restore |
| SettingsMixin | `settings_actions.py` | `_run_action` for `action:*` ids, startup/shell entries, updates, safe-mode actions |
| InputMixin | `inputloop.py` | The controller loop (see below) |
| InputTraceMixin | `inputtrace_svc.py` | Opt-in, manually armed foreground-only input diagnostic trace (`GAMENOW_INPUT_TRACE=1` / `--input-trace`) |
| QuickMenuMixin | `quickmenu.py` | Quick menu items and actions, display/sound hardware, switcher, media keys |
| PodcastMixin | `podcastsvc.py` | Podcast subscriptions (OPML import), feed/artwork refresh thread, playback session, Prism podcast controls |
| PlexMixin | `plexsvc.py` | Plex link (PIN), Continue Watching / Watchlist / Recently Added, web-player sign-in |
| RemoteMixin | `remotesvc.py` | Phone remote server and pairing |
| StorageMixin, CapturesMixin | `storage.py` | Storage screen; Captures list, screenshots |
| NetworkMixin | `network.py` | Wi-Fi screen, Bluetooth screen, Windows Bluetooth page |
| NoticesMixin | `notices.py` | Notification history and banner; battery and Steam-download watcher |
| ProfilesMixin | `profilesvc.py` | Profiles list/add/switch/remove |

**Bridges** (`services/facades.py`): `PageApi` and `MenuApi` are allow-lists. pywebview exposes every public attribute of a js_api object, so the pages only ever see these facades, never `Api`. `tests/test_web_api.py` pins the exact method set, so it must be updated whenever a bridge method is added.

**Page → Python conventions:**
- Most UI actions go through `activate(id)`. Ids look like:
  - `action:<name>`, sometimes with an argument: `action:capture-open:3`;
  - a tile id;
  - `plex:`, `plexw:` or `plexr:` items;
  - `recent:` items.
- Responses are dicts. `{"open": "<dialog>", ...}` opens a page dialog, `{"message"}` shows a toast, `{"refresh"}` reloads state, `{"splash"}` shows the launch screen.
- Python → page: `Api._run_js("window.gn && window.gn.<fn>(...)")`.
- The `window.gn` API includes `onInput`, `refresh`, `toast`, `captured`, `padPresence`, `openScreen`, and others.
- Quick menu: `window.ov.onInput/open/reload`.

## Threads

Started in `Api.on_started` / `_deferred_start` (skipped when `start_threads=False`, as in tests):
- **input loop:** controller polling; also drives the quick menu, websites and mouse mode;
- **icon worker** and **art worker**;
- **Plex loop**;
- **podcast refresh** (at start, hourly, and on demand) and, once something plays, the **podcast audio relay** (127.0.0.1 only);
- **co-op check** and **notice watcher** (every 30 s);
- **startup update check**;
- **remote server**, when enabled;
- **health timer**, frozen builds only.

Shared state is guarded by one `Api._state_lock` (RLock), and `ItemStore` has its own RLock.

Saves work like this:
1. `_save` takes a snapshot under the lock and numbers it (`_save_seq`).
2. It writes under `_write_lock`.
3. Snapshots older than one already written are dropped.
4. A failure sets `save_failed` and logs it.

Plex has a generation counter (`_plex_gen`) plus `_plex_lock` and `_plex_refresh_lock`. A refresh started before a link or unlink publishes nothing.

## Input pipeline (`services/inputloop.py`)

1. `gamepads.Controllers.open()` reads XInput (`win.Controller`) and, if `SDL3.dll` loads, SDL3 for non-Xbox pads. SDL skips Xbox types so no pad is read twice. `read()` merges all pads into one `win.Pad` with XInput button bits.
2. Optional `navinput.swap_ab`, then `navinput.PadPresence`, which raises the disconnected banner after a 1.5 s grace period.
3. Routing, in order:
   - recording the quick menu combo (`_capture`);
   - quick menu open → `window.ov.onInput`;
   - website window → `WEB_BUTTONS` commands;
   - an app in front (hidden) → `padmodes` mouse/keyboard mapper (per-item mode; defaults in `DEFAULT_PAD_MODES`) and the watch for the app ending (for a covered Steam game, `_cover_step`);
   - otherwise `navinput.NavInput` → `window.gn.onInput`.
4. The quick menu combo (default View+LB+RB, `settings.menu_buttons`) works everywhere.

Pure logic lives in `navinput.py`, `padmodes.py`, `inputtrace.py`, `web/nav.js` and `web/inputtrace.js`, and is tested in isolation.

**Opt-in input diagnostic (`inputtrace.py`, `services/inputtrace_svc.py`, `web/inputtrace.js`).** Inactive unless `GAMENOW_INPUT_TRACE=1` or `--input-trace` is set (`win.child_env` strips the env var from launched games). When opted in, capture must still be armed manually (Settings → **Input diagnostic trace** or `Ctrl+Shift+F12`), enforces a shared server-side foreground and timeout boundary on every backend and frontend writer, stops cleanly at editable/OSK boundaries (`editable_ui`), runs for at most 60 s or 500 events, and flushes atomically via `safeio` to a unique session-named file `input-trace-<UTC>-<session_id>.jsonl` in `data_dir` (reporting write failures honestly rather than claiming a save). `Controllers.read()` keeps its allocation-free hot path when tracing is off; only armed captures call `read_detailed()` / `update_typed()` to record pre-merge XInput/SDL source changes (nav buttons and thresholded stick/triggers only, plus SDL open/first-sample/close type enums in the existing poller) and emitted `NavInput` commands. Frontend logs an anonymous `page_id` + clock-alignment marker per capture and reload, strictly allowlisted non-character navigation keys, single-counted pointer actions with fixed structural labels (e.g. `rail:home`, never coordinates or text), controller arrivals, and page lifecycle events. `PageApi` / `MenuApi` allow-lists are unchanged (web trace events flow through `activate("action:inputtrace-*")`).

## Front end (GameNow Obsidian)

- **Design tokens.** `web/style.css` starts with every colour, spacing step (8 px grid),
  radius, type size, focus and motion value. Sizes are set against 1920×1080 and scaled by
  `--px` (the smaller of width/1920 and height/1080), so 720p to 4K and Windows DPI scaling
  keep one layout. Type sizes have a pixel floor and are multiplied by `--ts` (Settings → Text
  size).
  - The tokens are declared on `:root, body`, because `body[data-text]` changes `--ts` on body.
  - Themes override the tokens: `body[data-theme]` is obsidian (default) or light; `body[data-contrast="high"]` and `body[data-motion="reduce"]` do the same.
  - `menu.css` repeats the token set for the Control Centre window (the dock scale).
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
- **Presentation themes.** The per-profile `theme` stores a built-in ID. The Settings picker previews in the page only; it commits one validated ID over the existing `activate` contract. The launcher and Prism share the selected palette through existing look state; accessibility and explicit Prism accents remain separate.
- **Control Centre.** `ccgrid.js` projects backend capabilities into the Prism dock and panels. `menu.js` renders both hosts and handles focus and confirmations. The backend supplies appearance state.
- **Utilities.** `nav.js` projects fixed groups and computes directional row movement. `app.js` renders at most five cards per row, or three at narrow aspect ratios. Surprise Me lives on Home.

## Library data flow

`services/importing.py` refreshes Steam/Epic/GOG availability at startup, after return and on explicit refresh. It publishes detection snapshots independently of saved records. New store records are appended only with the auto-import setting on. Manual import uses a checklist. Local folder scanning is bounded and skips links and common support executables. User selection is required. The folder to scan is picked from a controller tree (D-81): `services/folderpick.py` numbers each listed folder for one tree (`_ftree_token`, `_ftree_paths`, under `_ftree_lock`) and re-checks a number before listing or returning that folder; `folders.py` holds the pure parts (drive letters, local drive filter, bounded `subfolders`, `chain` for opening down to the last scanned folder); `web/foldertree.js` is the page's pure tree state (rows, open/close, paging), tested in Node. The setting `game_drive` ("" or "G:") chooses where the tree opens.

`_visible_tiles` applies explicit Hide. Effective categories drive Games/Apps placement and reordering. The item store keeps aliases, categories, favourites and history keyed by stable ID. `PageApi.rename_item` resolves an existing shortcut and validates display text before saving an alias. Artwork and launch targets continue to derive from the original record. Availability labels do not affect saved visibility. Surprise Me excludes Games tiles whose `installationMissing` field is explicitly true.

## Launching and watching (`launcher.py`, `services/session.py`)

Launch admission and the updater’s transition to restarting share `_activate_lock`. A launch sets `_activating` before resolving a running process or starting a program, and releases that reservation after session state is recorded or the attempt fails. The updater waits while it is set. After reserving restart, the updater checks the session and tracked processes again outside the lock. A busy result returns the updater to its waiting phase.

`launcher.launch(tile)` returns `(is_running probe, appear_timeout)`. `RunWatch` turns True once the app has been seen and then stays gone for a grace period, or never appears. The probes are:
- Steam: the `RunningAppID` registry value plus the install folder (Big Picture: its window title);
- Store apps: the package folder;
- Edge profiles: the command line (`cmdline_probe`);
- programs: pid or folder.

Tile kinds (`config.KINDS`):
- `BIG_PICTURE`, `STEAM`, `PROGRAM`, `WEB`, `STORE` (AppUserModelID), `TV` (YouTube TV in Edge with a TV user agent) and `URI` (Epic and other launcher links).

**Steam cover (issue #24 Stage A, D-67).** `hidden` is the logical "an app is in front" state; it no longer always means the native window is hidden. After `_steam_launch_step` confirms the game window (or `_steam_ontop_step` sees it late, after a #33 time limit), `_cover_game` sets `hidden` and `_cover` (a `steamcover.Cover`: game hwnd and pid, the top-level windows that existed then, timing) but leaves the window shown and non-topmost; the page shows `gn.covered(name)`, which blocks all page input and stops painting the rest of the page (audio continues). The hidden loop calls `_cover_step`, which samples diagnostics, makes GameNow the active window once the game window has been gone for two samples and `steamcover.early_focus_decision` allows it (`_cover_early_focus`, so Windows drops the taskbar behind it; never topmost; then `allow_any_foreground`), waits for the unchanged `RunWatch` decision, restores the page underneath (`gn.covered(null)`, `gn.restored(id)`), then calls `_restore` only when `steamcover.focus_decision` says the foreground is safe. `_restore` skips `window.show()` for a covered window. `_hide` (for example from the quick menu) and `_close_auxiliary_windows` drop the cover. One timing line is logged per session (`steam return timing ...`), with offsets from the handoff and `unknown` for anything not observed. Since #42 (D-72) the same cover serves games outside Steam: for `PROGRAM` and `URI` tiles that `launcher.identifiable` can match, `_start_splash` lowers GameNow and `_local_launch_step` waits for `_stable_game_window` (shared with the Steam step) to see a visible window of `launcher.handoff_pids` in front for two polls, then calls `_cover_game` (no app id or Steam folder). `_nudge_local_game` brings the game's window forward if GameNow is still active 2.5 s after the game is seen. Back and `SPLASH_MAX` still hide natively; a program seen and then gone before its window returns through `_restore`. Non-Steam coverage disables the Steam-only early-focus step. The cover stores the window process creation time to distinguish PID reuse. After RunWatch finishes, an unconfirmed exit is given five seconds; then the page is restored underneath without raising the window. Explicit recall or selecting GameNow re-enables input. An ordinary confirmed exit still uses the foreground check. Store-app frame hosts keep the existing native hide path and controller mapping. Stage B (#24, D-74): while RunWatch is still inside its grace, `_steam_exit_confirmed` asks `steamcover.exit_confirmed` (window gone, handoff process ended by pid and creation time, `win.steam_running_app` no longer this app, `Cover.folder_clear` positively clear, GameNow or the shell in front); two agreeing samples in a row end the cover early through the same path as a RunWatch exit (timing mark `exit_confirmed`). Steam covers now record the process creation time too.

Stock tiles (`stock.py`) are Steam Big Picture, Plex HTPC, YouTube Music, YouTube and Netflix.

**Process ownership (`system.own_pids_from`, D-79).** `system.own_pids()` builds GameNow's own PID set from a single `psutil.process_iter(["pid", "ppid", "name", "create_time"])` snapshot via `own_pid_identities_from`: foreground/input authority (`strict=True`) admits only GameNow itself, its frozen-only bootloader parent verified by exact normalized exe path and positive earlier creation time (never walking siblings), and its own `msedgewebview2.exe` child chain with positive creation-time ordering and a 256-node cap, while conservative Close protection (`include_unverified=True`) separately guards unreadable matching-name frozen parents and missing-timestamp WebView2 children from termination. `_gamenow_in_front()` reads one coherent `_own_snapshot` (failing closed on missing timestamps), requires a verified launcher/menu HWND for host foreground (rejecting unknown handles and native file pickers), validates refreshed WebView2 PIDs positively with `pid_matches`, reconfirms foreground after handle/identity lookups, and `_cover_step` applies the same verified foreground check to covered return. Deferred local exits record play once, hold an explicit `_deferred_return_pending` state without pre-charging blank settle time from before the exit, evaluate continuous post-exit blank settling (`>= steamcover.BLANK_SETTLE`, resetting on any prompt or unreadable sample) and shell/GameNow foreground across subsequent ticks, and resolve host handles before final foreground/shutdown reconfirmation prior to restoring z-order or focus. Quick Menu protects token minting, single-use action verification, pending-close reservation (`_menu_pending_close`), timer claim, and generation retirement under `_menu_lock`, binds `(action, snapshot)` only while `menu_open` and not shutting down, retires the generation synchronously in `on_launcher_closing()` as well as `_close_menu`, `_on_menu_closed`, and auxiliary cleanup, prevents refreshes before timer delivery from rearming Close/Force close, suppresses unsafe options when positive identity (`pid_matches` + `window_pid`) is missing, stops 4 s escalation permanently on the first lost window/identity observation, passes `started_at` into `kill_tree`, and redacts raw window titles from logs. `InputLoop` determines final recipient before stepping any mapper, keeps splash cancellation and watch polling active on every tick, blocks ordinary nav while `_activating` is set, consumes the first launcher transition sample when returning from hidden, website, menu, splash, prep, or deferred states (including combo-button releases), and holds input until all buttons, both sticks, and both triggers are neutral.

**YouTube player and VacuumTube (D-80).** Per-profile `youtube_player` (`edge_tv`, `website`, `vacuumtube`) and `youtube_vacuumtube_path` control `stock-youtube` while preserving legacy `youtube_tv` at its last browser value when `vacuumtube` is selected. `launcher.validate_vacuumtube_path` uses strict `os.path.realpath(..., strict=True)` by default so OS resolution failures fail closed, rejects unknown/non-local drive types, overlong expansions, or any canonical destination whose basename is not `VacuumTube.exe` (allowing apostrophes in local paths since `shell=False`), returning one canonical path with reason codes only; `launcher.program_command` builds exact `[canonical, "--fullscreen"]` argv. Startup discovery (`vacuumtube_probe`) matches any running process at the canonical path regardless of creation time, while covered lifetime (`vacuumtube_cover_probe`, preserving pre-handoff play time via `RunWatch(..., seen=True, first_seen=...)`) tracks the verified window owner by PID and creation time, promotes only a qualifying visible-window replacement, and ignores lingering windowless Electron helpers; `_stable_game_window` enforces the 0.5 s retry cadence on both empty misses and exceptions, guards `top_windows()` errors, and requires two fresh stable samples. `_activate_vacuumtube` warms unambiguous already-open windows under the lowered local cover, reusing its initial window scan and finishing all target/host handle and child-identity lookups before reconfirming target owner, foreground pair, active launch, token, and shutdown immediately prior to raising (`_safe_to_raise_local`), `_pad_mode` forces `padmodes.OFF`, and sparse `padModeLocked` hides the inert X-menu cycle alongside Quick Menu. Launch attempts are reserved atomically under `_activate_lock` without overwriting another session's `_focus_after` until a launch or web session passes admission checks and commits, and setup (`action:youtubetv`, `action:youtube-player:*`, server-side `action:youtube-vacuumtube-browse`, `action:youtube-vacuumtube-detect`, numbered `action:youtube-recovery-dismiss:<attempt>`, and numbered one-shot `action:youtube-open-browser:<attempt>`) keeps `PageApi`/`MenuApi` unchanged, clears recovery immediately on Hide/Remove/mode change/dismissal/shutdown (retiring with feedback if another app is active without clearing unrelated watches or their return tile), and pairs with `web/youtube.js` for the 3-choice recovery modal.

## Data on disk (`%APPDATA%\GameNow-Preview`)

| File | Notes |
|---|---|
| `config.json` | Tiles, settings, per-item state (`items`), play log. Schema `SCHEMA_VERSION = 4`. Older files are copied to `config.v<N>.json` before upgrading. |
| `config.bak.json` | Last good copy; written only from a file that parsed. A damaged file is quarantined as `.corrupt-<ts>` and the backup used (`config.open_config` → `Loaded(status ok/new/restored/reset)`). |
| `profiles.json`, `profiles\<id>\config.json` | Profiles. The first profile is the root `config.json`. `profiles.data_dir()` maps any profile back to the shared folder. |
| `podcasts.json`, `podcast_cache.json`, `podcast_art\` | Per profile. Subscriptions and local listening progress; last good feed results; checked podcast pictures (`<feed id>.<type>`). Removing the podcast list clears all three. |
| `plex.json`, `plex_art\` | Per profile (sits next to that profile's config). Tokens are DPAPI-sealed. |
| `steam_store.json` | Shared within the current isolated build via `Api.data_dir`. |
| `steamgriddb_key.txt`, `art\`, `webview\`, `edge-tv\`, `edge-apps\<id>\`, `boot.mp4`, `gamenow.log` | Shared. |
| `updates\` | Preview updater (D-71): `state.json` (channel, failed builds, last result), `candidate.exe`, `last-known-good.exe`, `plan.json`, the copied helper and Home-ready acks. Cleared after a healthy start. |

**Writing and secrets:**
- All writes go through `safeio`: unique temp file, fsync, atomic `os.replace`, a per-path lock.
- `read_json` reports OK / MISSING / UNREADABLE.
- Secrets use `secret.protect/reveal` (DPAPI, `dpapi:` prefix; legacy plain values are still read).

## Current delivery build, CI and release

`.github/workflows/build-obsidian-preview.yml` runs for qualifying code, test, tooling and build-input pushes to `ui-obsidian-chatgpt`, or manual dispatch with that ref. The pinned Windows job uses Python 3.12, hash-locked dependencies and checksum-verified SDL3. It runs both suites, stamps the commit, run number and UTC build time (`build_info.py`, shown under the logo by D-70), packages `GameNow-Obsidian-Preview.exe` and runs its self-test. The test covers imports, web assets, SDL, DPAPI, config and a complete build stamp without bundling the supervisor; the report includes the stamp as `buildInfo`.

The dependent release job verifies the checksum and publishes `obsidian-preview-<run-id>-<sha7>` (notes name the build number) as a prerelease with GitHub's latest flag disabled. It attaches the executable, checksum and self-test report. Only the release job needs write permission. The current build has manual updates and isolated data. See [HANDOFF.md](HANDOFF.md) for the verified artifact.

Pre-merge CI is defined separately in `.github/workflows/validate-obsidian-pr.yml`. Its `Obsidian Windows Validation` job runs the Python and JavaScript suites on GitHub-hosted Windows against the PR merge ref. It has read-only repository permissions and skips packaging and publishing. [Validation](VALIDATION.md#pre-merge-windows-ci)

In-app update confirmation uses one pending token paired with the immutable offer. Under the update lock, an identical feed refresh leaves the token valid, an offer or channel change clears it, and accepting consumes it before starting the worker. The worker re-reads the same channel and requires the confirmed offer to match before it downloads. The page sends the token through the existing confirmation action.

### Compatibility identifiers

| Identifier | Reason retained |
|---|---|
| `ui-obsidian-chatgpt` | Authorized delivery branch and existing workflow trigger. |
| `.github/workflows/build-obsidian-preview.yml`, `GameNowObsidianPreview.pyw`, `gamenow/preview_mode.py` | Existing workflow, packaging entry point and isolated launch policy. |
| `GameNow-Obsidian-ChatGPT.exe` | Earlier download asset and a recognized process name in the launch preflight. |
| `chatgpt-<run-id>-<sha7>` | Existing prerelease tags and published download links. |
| `%APPDATA%\GameNow-Preview`, `Local\GameNow-Obsidian-Preview` | Existing app data location and single-instance protection. |

Historical names and commit references in the changelog and decision log identify the original work and releases. The preview packaging rename does not rename the delivery branch or migrate app data.

### Library import saves

Manual shortcuts, folder scans, store imports and automatic imports prepare a candidate config under the library state lock. They use the same numbered, atomic write as other saves. The library publishes new tiles and changes to hidden keys only after the write succeeds. A failed folder import keeps its scan token so the same selection can be retried. Background availability results are independent of writes.

## Module map

| Path | Purpose |
|---|---|
| `GameNowObsidianPreview.pyw`, `gamenow/web_app.py` | Entry point: `main()` (profile config path, window, `--self-test`, restart when unsupervised) |
| `GameNowSupervisor.pyw`, `gamenow/supervisor.py`, `gamenow/supervision.py` | Watchdog, safe mode, rollback; GameNow's side of it |
| `gamenow/api.py`, `gamenow/services/*` | Back end (see the table above); `services/common.py` holds shared constants |
| `gamenow/config.py`, `items.py`, `safeio.py`, `secret.py`, `profiles.py` | Storage model, per-item state, crash-safe IO, DPAPI, profiles |
| `gamenow/win.py`, `system.py`, `display.py`, `audio.py`, `hotkey.py`, `telemetry.py` | Windows APIs via ctypes: XInput, Steam registry, windows/processes, SendInput, power, refresh/resolution/HDR, Core Audio, Ctrl+Alt+G recall, perf counters |
| `gamenow/gamepads.py` | XInput + SDL3 controllers |
| `gamenow/navinput.py`, `padmodes.py` | Pure input logic: navigation, presence, swap A/B; mouse/keyboard modes, combo labels |
| `gamenow/layouts.py` | Pure: the Home layouts (Classic, Orbit), checked and cycled (D-85) |
| `gamenow/services/layoutsvc.py` | `LayoutMixin`: the Layout card's cycle, the layout's stick switch and the cover sampler (D-85) |
| `gamenow/clockprefs.py` | Pure: the Clock setting's choices (time format, date, size), checked and cycled (D-84); `web/clockfmt.js` turns them into the clock's words |
| `gamenow/steamcover.py` | Pure: the Steam cover state, return-focus rule and return timing (issue #24) |
| `gamenow/launcher.py`, `stock.py`, `shortcuts.py`, `providers/` | Launching and probes; stock tiles; Start-menu `.lnk` parser for the program picker; item sources (Steam, Epic, GOG, RetroArch, custom, stock) |
| `gamenow/steam_library.py`, `vdf.py`, `steamstore.py` | Steam manifests (games, sizes, download state); VDF parser; store metadata cache |
| `gamenow/podcasts.py`, `safefetch.py`, `podcast_audio.py` | Podcasts: pure OPML/RSS parsing, URL and image checks; public-address-only bounded HTTP(S); loopback audio relay for the page's player |
| `gamenow/plex.py`, `griddb.py`, `icons.py` + `make_icon.ps1` | Plex API; SteamGridDB; icon extraction |
| `gamenow/wifi.py`, `bluetooth.py`, `captures.py` | `netsh wlan` + WlanScan; paired Bluetooth devices; capture folders |
| `gamenow/remote.py` | Phone remote HTTP server (home-network only, 16-connection cap, 10 s timeouts, strict Content-Length) |
| `gamenow/lightres.py` | Pure: Settings → Light on resources, the five settings it sets and what it puts back (D-83) |
| `gamenow/sections.py`, `stats.py`, `qr.py` | Rail sections and Home shelves; play-time stats; pure-Python QR encoder |
| `gamenow/updater.py`, `build_info.py`, `buildmeta.py`, `log.py` | Updates; build stamp (CI-written) and its checked page form `state().build` (issue #32); `gamenow.log` |
| `gamenow/update_offer.py`, `update_feed.py`, `update_policy.py`, `update_install.py`, `services/updates.py`, `tools/update_lab.py` | Preview in-app updater (issue #22, D-71): which GitHub release is a build for which channel (tag `obsidian-preview-b<build>-<sha7>`, full release = Stable, pre-release = Preview), `SHA256.txt` parsing and classification; `GitHubFeed` (API release list and release downloads through `safefetch`, https only) or `FolderFeed` for the lab via `GAMENOW_UPDATE_LAB`; check schedule; staging with the Mark of the Web, waiting on games GameNow started until they close, helper swap (`--update-helper`), new build started through the Windows shell for SmartScreen, Home-ready trial (`--update-trial`, page sends `action:home-ready`), rollback and startup recovery (`--after-pid`); Settings cards Update GameNow (`action:update-check`) and Update channel (`action:update-channel`); lab tool that writes a fake release list |
| `gamenow/web/` | `index.html`, `style.css` (design tokens + components), `app.js` (main page, about 2,150 lines), `nav.js`, `osk.js`, `foldertree.js` (folder tree, D-81), `clockfmt.js` (clock text, D-84), `layouts.js` (Home layout registry, D-85), `orbitcore.js` + `orbit.js` + `orbit.css` (Obsidian Orbit, D-85, spec in `docs/design/orbit.md`), `spines.js` + `spinesview.js` + `spines.css` (Spines Home layout: pure shelf model, its view registered with `layouts.js`, and its tokens, D-86), `search.js`, `pick.js`, `escape.js` (Escape tap/hold, D-69), `buildinfo.js` (build stamp under the logo, D-70), `youtube.js` (YouTube player & 3-choice recovery helpers, D-80), `cursor.js` (auto-hide mouse cursor on boot, idle, and controller input), `ccgrid.js` (pure, Node-tested), `menu.html/.css/.js` (Control Centre), `pad.js` (website controller layer), `remote.html` (phone), `preview.html` + `mock.js` and `menu-preview.html` (browser previews only) |
| `tools/fetch_sdl.ps1` | Pinned SDL3 download |
| `tests/`, `tests/js/` | unittest suites; Node tests |

**Obsidian refinement:** `nav.js` owns the Games library projection, grid/toolbar navigation and card signatures. `app.js` recomputes the projection on data/filter changes, remembers selected IDs on section changes and refreshes, and retains section-card DOM when its rendering signature is unchanged. `zone: 'tools'` identifies the toolbar; saved game ordering remains backend-owned.

Home and Settings retain DOM references to the focused item; Home updates only old/new focused cards and active shelf markers. Control Centre uses targeted focus updates on normal movement and rebuilds when data or confirmation state changes. Its load sequence rejects superseded snapshots and refreshes clear pending confirmations.

Media is a frontend projection (`nav.mediaShelves`) of expanded Home shelves. `nav.shelvesFor` selects the view, while Home and Media share a single shelf renderer. Backend sections, provider state, universal search and launch contracts remain unchanged.

Control Centre uses a pure category projection (`ccgrid.dockGroups`) of the existing quick-menu contract. The native window uses `system.dock_bottom`/`place_bottom`; no separate overlay process or injection. The dock and panel are distinct focus zones. CI release publication is a dependent job with contents:write; the Windows build retains read-only permissions.

## Podcasts (issue #23)

- **Data flow.** Media → Podcasts is `state().podcasts`, a shelf built by `PodcastMixin._podcast_shelf` (episode cards `pod:<episode id>`, plus `action:podcasts-*` cards). `nav.mediaShelves` adds it after Music; Home never shows it.
- **Import.** `action:podcasts-setup` lists `.opml` files (top level of Downloads, Documents, Desktop; at most 20, 1 MB each). The page sends back the list number; Python rechecks path, size and time before reading.
- **Refresh.** One thread fetches each feed through `safefetch.fetch` and `podcasts.parse_feed`, keeps the last good result when a feed fails, then fetches missing artwork. Only pictures whose bytes check out are written to `podcast_art\`; cards get a `file:` URL for those and `icon: null` otherwise.
- **Playback.** `activate("pod:<id>")` returns `{"podcast": {session, src, title, show, art, position, duration, volume}}`. `src` is the audio relay's `http://127.0.0.1:<port>/a/<token>`; the relay serves only the current token, passes through Range requests and audio content types only, and checks the Host header. The page reports `PageApi.podcast_status({session, state, position, duration, seekable})`; stale sessions are ignored. Progress is saved on pause, at the end and every 15 s.
- **Prism.** `menu_state` adds a `podcast` item while a session exists; `ccgrid.dockGroups` gives it its own group. `menu_action("podcast", toggle|back|fwd|vol-up|vol-down|mute|stop)` runs `window.gn.podcast(cmd, {session, ...})` in the launcher page. It never calls media keys or Core Audio.
- **Exit.** The audio stops with the launcher page; `on_launcher_closed` shuts the relay down.
