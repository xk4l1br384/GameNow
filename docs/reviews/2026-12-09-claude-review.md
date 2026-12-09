# GameNow — Independent Code Review

**Repository:** xk4l1br384/GameNow · **Branch:** `ccr-116640f8-8ttxpi` · **Commit:** `53f1b8cb861c033314714bd4aa28759648f666c0` (55 commits)
**Date:** 2026-12-09 · **Scope:** whole repository, read-only (no source changes, no commits)

## What was and was not done

**Done**
- Read the Python, JavaScript, HTML and CSS, the build script, the CI workflow and the requirements.
- Ran both test suites: Python `unittest` passed (323 tests, 1 skipped, on Linux with Python 3.13). The Node test suite passed (46 tests).
- Reproduced several findings with small scripts, shown below with their output.

**Not done**
- **Nothing was executed on Windows.** No Win32, COM, WebView2, XInput, PDH, display or audio code was run, apart from what the CI's Windows runner does during unit tests, and those tests mock most Windows calls.
- No controller hardware, TV, Plex account, Steam, Epic or GOG install was used.
- No CPU, memory or latency measurements on Windows.

**Bias disclosure:** the reviewer also wrote most of this code. Findings were checked against the code and reproduced where possible to offset that, but an outside review is still worthwhile.

---

## A. Executive summary

GameNow is a capable controller-first launcher. It has:
- a clean pure-logic core: navigation, on-screen keyboard, search, picker, stats, QR and providers;
- broad feature coverage: Steam, Epic, GOG and RetroArch import; Plex; the quick menu; a phone remote; and the screensaver.

The automated tests are reasonable for that logic.

**It is not yet ready to be the only interface on a dedicated living-room PC.** The blockers are about reliability and recovery, not features:

1. **A corrupted config file silently wipes the library.** Confirmed: GN-01.
2. **Saves are not durable and can race each other.** Confirmed: GN-02, GN-03.
3. **There is no watchdog, safe mode or update rollback.** With "Replace Windows desktop" on, a crash or a bad update leaves a black screen, and recovering needs a keyboard. Confirmed: GN-04, GN-06.
4. **Update authenticity rests on a checksum published next to the file.** Every push to the branch becomes the "latest" release. Confirmed: GN-05.
5. **Controller support is XInput only.** DualSense and DualShock work only through Steam Input or third-party drivers.

None of these need a rewrite. The Python + pywebview/WebView2 architecture is adequate for the vision. Two big files, `web/app.js` (1,665 lines) and `services/library.py` (828 lines), should be split before the next feature wave.

---

## B. Existing strengths (evidence-based)

| Area | Evidence | Why keep it |
|---|---|---|
| Pure, testable logic | `web/nav.js`, `osk.js`, `search.js`, `pick.js`; `stats.py`, `qr.py`, `navinput.py`, `padmodes.py`, `items.py` | No DOM or Win32 dependencies. They run in Node and Python on Linux, and 46 + 323 tests cover them. |
| Provider model | `gamenow/providers/` (Steam, Epic, GOG, RetroArch, stock, custom) and `Registry` | Each provider is self-contained. GOG and RetroArch reuse the `program` tile type, so older builds still load them. |
| Config migration | `config.backup_before_upgrade` and `SCHEMA_VERSION`; `ItemState.from_dict` is lenient | A one-time copy is taken per old version, and bad fields fall back to defaults instead of failing. |
| Website isolation | `services/session.py` `_open_web`: websites get their own window with **no `js_api`** | GameNow's bridge is never reachable from a website. |
| Output escaping | Every outside value in `app.js` passes through `esc()` before reaching `innerHTML`. A scan found no unescaped values in templates (only numbers and fixed strings). | Important, because the page bridge can launch programs. |
| Updater hygiene | `updater.py` sends the GitHub token only to api.github.com, never to the redirect host (lines 93–117). Installs only when the user asks (`settings_actions._check_and_update`, line 171). Has a bounded swap script. | Avoids token leaks and surprise installs. |
| Phone remote design | Off by default. Checks the key in constant time (`remote.py`). The key is in the URL `#fragment`, not the query. Requires a custom `X-GameNow-Key` header, which blocks browsers on other websites from sending commands. Only private and local addresses are answered. Body size capped at 4 KB. | A sound threat model for a home network. |
| Fallbacks | Volume falls back to media keys (`quickmenu.menu_action`). HDR falls back to Win+Alt+B. Plex keeps the last list when offline. Steam store lookups stop on HTTP 429. | Undocumented APIs fail softly. |
| QR encoder | `qr.py` Reed-Solomon matches the ISO/IEC 18004 worked example (`tests/test_remote.py`). Output was decoded by jsQR for versions 1–10 and all 8 masks during development. | No dependency added. |

---

## C. Confirmed code findings

Severity scale: High (data loss, security compromise or lock-out); Medium (likely user-visible failure or meaningful risk); Low (robustness or hygiene).

### GN-01 · High · A corrupted config silently replaces the library with defaults
- **Where:**
  - `gamenow/config.py`, `load()`, lines 78–88;
  - `gamenow/services/library.py`, `_save()`, lines 752–760.
- **Evidence:**
  ```python
  except (OSError, ValueError, AttributeError):
      return default_tiles()          # config.py:87-88, no copy of the unreadable file
  ```
- **Reproduced:**
  1. Saved 3 games.
  2. Truncated `config.json` to half its size, as a power cut during a write could.
  3. Started the `Api` and saved once.
  ```
  tiles after corrupt load: ['Steam Big Picture', 'Plex', 'YouTube Music', 'YouTube', 'Netflix']
  files: ['config.json']
  games left in config: ['Steam Big Picture', 'Plex', 'YouTube Music', 'YouTube', 'Netflix']
  ```
  No copy of the original was kept.
- **Impact:**
  - **Lost:** every added and imported game, all settings and favourites, the play history and the session log.
  - **Not lost:** Plex, SteamGridDB and the remote key, which are stored in separate files.
- **Fix:**
  1. If parsing fails, rename the file to `config.corrupt-<timestamp>.json` and log it.
  2. Load `config.bak.json`, a last-known-good copy written after each successful load.
  3. Tell the user with a toast.
  4. Never overwrite an unreadable config without keeping a copy.
- **Regression test:** write a truncated config, construct `Api`, trigger a save, then check two things:
  - the corrupt file is preserved;
  - tiles are restored from `.bak` when one exists.

### GN-02 · Medium · Saves are not durable (no flush to disk before replace)
- **Where:**
  - `config.py:247–249` (`save`);
  - also `plex.save`, `steamstore.StoreCache.save` and `remote.save_key`.
- **Evidence:**
  ```python
  tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
  os.replace(tmp, path)
  ```
  There is no `flush()` or `os.fsync()` before the replace. The rename can reach the disk before the data, so a power cut can leave an empty or truncated `config.json`, which then triggers GN-01.
- **Fix:** write with `open(tmp, "w")`, then call `f.flush()` and `os.fsync(f.fileno())` before `os.replace`. Keep the previous file as `.bak`. Reference: Python [`os.fsync`](https://docs.python.org/3/library/os.html#os.fsync); Win32 [FlushFileBuffers](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-flushfilebuffers).
- **Regression test:** patch `os.fsync` and check it's called once per save. Add a durability test on Windows CI.

### GN-03 · Medium · Concurrent saves collide on one temp file; failures are dropped silently
- **Where:**
  - `config.py:247` (`path.with_suffix(".tmp")`, shared by every save);
  - `library.py:752–760`, which swallows `OSError`.
- **What saves at the same time:**
  - the page bridge threads (item options, settings);
  - the input loop (`_restore` → `_record_play` → `_save`).
  
  There is no lock.
- **Reproduced:** two threads × 300 saves each.
  ```
  saves that failed (silently dropped by Api._save): 169 {'FileNotFoundError'}
  ```
- **Impact:** a setting or a play session is occasionally lost without any message. On Windows the failure appears as `PermissionError` (sharing violation) instead.
- **Fix:**
  1. Put a `threading.Lock` around `_save`.
  2. Use a unique temp name (`tempfile.NamedTemporaryFile(dir=path.parent, delete=False)`).
  3. Log failures.
  4. Consider batching saves on a single writer thread.
- **Regression test:** the two-thread stress test above must finish with zero failures and a valid final file.

### GN-04 · Medium · No update rollback
- **Where:**
  - `gamenow/web_app.py:59` → `updater.cleanup_old()` (`updater.py:263–270`);
  - `updater.swap_in_place` (`updater.py:190–211`).
- **Evidence:** the new build deletes `GameNow.old.exe` as the first thing it does at startup. It never checks that it starts properly first.
- **Impact:**
  - A build that crashes after that point can't be reverted without a keyboard and manual file work.
  - With shell replacement on (GN-06), the PC boots to a black screen.
- **Fix:**
  1. Keep the previous exe until the new one records a "healthy" flag, for example after the page loads and 2 minutes pass.
  2. A launcher stub, or the watchdog from GN-06, starts the previous exe if the new one crashes repeatedly within that window.
- **Regression test:**
  - unit-test the health-flag state machine;
  - Windows CI smoke test: replace the exe with a deliberately crashing build and confirm the old one comes back.

### GN-05 · Medium (security) · Update authenticity depends on a checksum stored next to the file
- **Where:**
  - `updater.py:58` (parse the `SHA256:` line from the release notes);
  - `updater.py:131–135`;
  - `.github/workflows/build-exe.yml` (publish on every push).
- **Evidence:**
  ```python
  if info.sha256 and actual != info.sha256:   # updater.py:132, a missing checksum is accepted
  ```
  The workflow publishes `build-<sha7>` as the newest release on **every push** to `ccr-116640f8-8ttxpi` or `main`. `is_newer()` treats any different tag as an update (line 62–64), so a downgrade is also accepted.
- **Impact:** anyone who can write to the repository, or misuse its Actions token, can deliver code that runs on the console PC, and the checksum doesn't stop that. A broken push reaches users as soon as they press Update.
- **Fix:**
  1. Refuse updates that have no checksum.
  2. Sign the exe:
     - Authenticode, verified with [WinVerifyTrust](https://learn.microsoft.com/en-us/windows/win32/api/wintrust/nf-wintrust-winverifytrust); or
     - a detached signature checked against a public key built into the app.
  3. Publish to users only from tags or a "stable" channel; branch pushes go to a pre-release.
  4. Compare build numbers so updates are never downgrades.
  5. Pin Actions to commit SHAs.
- **Regression tests:**
  - `parse_release` without a checksum, so `download()` raises;
  - an older tag isn't offered.

### GN-06 · Medium · Desktop replacement has no watchdog, safe mode or recovery path
- **Where:**
  - `system.set_shell` (`system.py:466–479`);
  - `settings_actions` `shell` / `shell-confirm`.
- **Evidence:** `HKCU\…\Winlogon\Shell` is set to the GameNow exe path. Nothing restarts GameNow after a crash, and nothing falls back to Explorer. No `watchdog` or safe-mode code exists (search found none). The confirmation text tells users to press Ctrl+Alt+Delete and use Task Manager, which needs a keyboard.
- **Impact:**
  - **Crash, failed update or moved exe:** the PC boots to a black screen.
  - **Leaving it:** needs keyboard and mouse, which defeats the console goal.
- **Fix:**
  1. **Watchdog:** a `GameNow.exe --watchdog` mode that starts the UI as a child, restarts it on exit, and after 3 crashes in 2 minutes starts Explorer and shows a recovery page.
  2. **Escape hatch:** a controller chord held during boot (for example View+Menu for 3 s) starts Explorer.
  3. **Path check:** check that the exe exists before writing the Shell value, and again at login. If it's missing, the watchdog starts Explorer.
- **Regression tests:**
  - unit-test the crash counter;
  - Windows VM test: kill GameNow three times, then check that Explorer starts.

### GN-07 · Medium (performance, partly measured) · The page data is large and grows with the library
- **Where:**
  - `services/common.py:85–90` (`_icon_data_uri`);
  - `library.py:542–556` (`_tile_icon`);
  - `_state()` sends `items` for every section plus `shelves`, which repeat the same cards.
- **Evidence:**
  - Measured on Linux with 305 tiles and **no icons**: `state()` produced **298 KB of JSON in 43 ms**.
  - On Windows, every tile without SteamGridDB art also carries a base64 copy of a 512×512 PNG, and each card appears in two or three lists, so the data grows by roughly icon size × number of tiles × 2–3.
  - The page reloads `state()` after most actions.
  - There's a contradiction: icons are inlined because "file:// images are not reliable", while `_art_uri` already serves art as `file://` links.
- **Impact:** with large libraries (hundreds of Steam games), each refresh could push several megabytes through the pywebview bridge, causing visible lag. **Not measured on Windows.**
- **Fix:**
  - **Icons:** serve them like art, as `file://` links with a version parameter. If WebView2 really does refuse them, map a virtual host to the folder.
  - **Shelves:** send each item once and make shelves reference item ids.
  - **Updates:** send small changes instead of the whole state where possible.
- **Regression test:** for 500 tiles, `state()` JSON stays under an agreed budget (for example 300 KB) and contains no `data:image`.

### GN-08 · Low · Phone remote server: no connection timeout; malformed lengths not handled
- **Where:**
  - `remote.py:83–91` (no handler `timeout`);
  - `remote.py:165` (`int(Content-Length)`).
- **Reproduced:**
  - `Content-Length: abc` produced an unhandled `ValueError`; the connection dropped without a reply.
  - An idle connection was still open after 5 s, and has no limit at all.
  - A negative length would make `rfile.read(-1)` read until the connection closes.
- **Impact:** a device on the home network can hold many threads open. The length problem only happens after the key check. No remote code execution.
- **Fix:**
  - set `Handler.timeout = 10`;
  - accept only lengths of 0 to `MAX_BODY`;
  - cap concurrent connections.
- **Regression tests:**
  - a malformed length gets a 400;
  - an idle socket is closed within the timeout.

### GN-09 · Low · Phone remote uses plain HTTP
- **Where:** `remote.py` (design).
- **Impact:** the pairing key and typed text cross the home network unencrypted, readable by anyone already on the same Wi-Fi. That's acceptable for the threat model, but users should be told.
- **Fix:** document it, and offer key rotation, which already exists as "New code". Self-signed TLS gives phones certificate warnings and isn't recommended.

### GN-10 · Low · Unused code
- **What's unused:**
  - `gamenow/nav.py`, used only by `tests/test_core.py:80`;
  - `LibraryMixin.import_steam` (`library.py:561`), no callers since Milestone 8;
  - `sections.UTILITY_ACTIONS` (`sections.py:25`), no references.
- **Fix:** remove them and their tests.

### GN-11 · Low · Program arguments are joined into one command string
- **Where:** `launcher.py:345`:
  ```python
  command = [path] if not tile.args else f'"{path}" {tile.args}'
  ```
- **Impact:** a game file path containing `"` (from RetroArch playlists or `.lnk` arguments) breaks the quoting. The input comes from the user's own files, so this isn't remote-exploitable.
- **Fix:** store arguments as a list and build the command with `subprocess.list2cmdline`.

### GN-12 · Low · CI and supply chain
- **Where:**
  - `.github/workflows/build-exe.yml`;
  - `requirements.txt` (`pywebview>=5.0`, `psutil>=5.9`, PyInstaller `--upgrade`).
- **Evidence:**
  - The 46 Node tests aren't run in CI.
  - Dependencies aren't pinned or hash-checked.
  - Actions are pinned by tag, not by commit SHA.
  - The job runs with `contents: write`.
- **Impact:** builds can't be reproduced, a dependency update can break or compromise a release, and front-end regressions aren't caught.
- **Fix:**
  - add `node --test tests/js/*.test.js` to CI;
  - pin exact versions with `--require-hashes`;
  - pin Actions by SHA;
  - grant `contents: write` only to the release step's job.

### Potential risks and unverified assumptions (not confirmed defects)

| ID | Risk | Where | Status |
|---|---|---|---|
| PR-1 | Status polling may continue while games run. The quick menu polls every 3 s (`menu.js:151–154`) and the main page every 30 s (`app.js:293`), and both rely on `document.hidden`. It's unverified whether a hidden pywebview window reports hidden. If not, each poll can run psutil, PDH, XInput battery reads and `netsh` (every 30 s, a new process). | `menu.js`, `quickmenu.status` | Needs a Windows trace with Process Monitor. |
| PR-2 | Undocumented or fragile integrations, all with fallbacks except YouTube TV (see the list after this table). | as listed | Can break with Windows, Plex or YouTube updates. |
| PR-3 | Shared state (`tiles`, `ItemStore`, `settings`) is changed from several threads: page bridge, input loop, icon and art workers, Plex loop, phone remote and the co-op checker. Python's lock prevents memory corruption, but one thread can hit "dict changed size during iteration" while another changes it, for example `ItemStore._prune` against `to_json`. | `items.py`, `library.py` | Not reproduced; plausible. |
| PR-4 | Windows' On-Screen Keyboard runs with special UI permissions and may ignore GameNow's simulated mouse clicks. | `system.toggle_osk` | Needs a hardware test. |
| PR-5 | Simulated input can't reach elevated windows or the UAC secure desktop. This affects mouse mode, the remote's typing and Keys mode. Windows prevents it by design ([SendInput remarks](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput)). | `system._send`, `type_text` | A Windows limitation; document it. |
| PR-6 | Memory: the main and menu WebView2 windows stay loaded while games run. Each is often 100–200 MB. | `web_app.py`, `quickmenu.py` | Not measured. |
| PR-7 | Secrets are stored as plain text in `%APPDATA%\GameNow`: `plex.json` (the Plex account token), `steamgriddb_key.txt`, `update_token.txt` and `remote.json`. Any process running as the user can read them. | `plex.py`, `griddb.py`, `updater.py`, `remote.py` | Recommend encrypting them with DPAPI [CryptProtectData](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata). |
| PR-8 | Plex artwork URLs carry `X-Plex-Token` over HTTP on the LAN (`plex.image_url`). This is normal Plex client behaviour, and the token never reaches the page. | `plex.py` | Low. |

**PR-2 in detail.** These depend on undocumented or fragile behaviour:
- **YouTube TV:** pretends to be a Samsung TV browser (`launcher.py:171`), with no fallback.
- **Plex web player sign-in:** writes the token to its `myPlexAccessToken` storage (`plexsvc.py:241`).
- **Plex Watchlist:** two undocumented addresses.
- **Sound output switching:** `IPolicyConfig` (`audio.py:161`).
- **Guide button:** `XInputGetStateEx` ordinal 100 (`win.py:179`).
- **HDR:** `DISPLAYCONFIG_SET_ADVANCED_COLOR_STATE` (`display.py:24`). Windows 11 24H2 adds new HDR calls and recommends them, and the older call may not switch HDR on every system.

---

## D. Architectural recommendations

**Keep**
- Python + pywebview/WebView2. The UI is web technology and the system work is ctypes calls to Win32 and COM. Nothing in the requirements calls for a native rewrite.
- The provider registry.
- The pure-logic modules and their tests.
- Isolated website windows.
- Fallback-first integrations.

**Improve or refactor**
1. **Split `web/app.js` (1,665 lines).** Use ES modules or plain scripts by area: rendering, modals (forms, picker, search, import, stats, remote, Plex), and the bridge. Today every dialog shares one `modal` object and long `if` chains in `renderModal`, `handleModal` and `modalHints`, so each new dialog touches 5–6 places. Use a small dialog registry: `{render, handle, hints}` per kind.
2. **Split `services/library.py` (828 lines).** Separate the card builders (Utilities and Settings), artwork, play time, co-op, the screensaver and import into separate modules.
3. **Give state one owner.** Add a small store with a lock and a single save thread. This fixes GN-03 and PR-3.
4. **Process monitoring:** keep polling but make it adaptive (slower while a game is focused). Event-driven tracking, such as WMI process start and stop events, isn't needed yet.
5. **Input backend:** put a `Controller` interface in front of XInput so SDL3 or GameInput can be added (see section 6).
6. **Watchdog and recovery:** a supervisor mode of the same exe, with no new dependency (GN-04, GN-06).

**Replace:** nothing at this stage.

---

## E. Feature gap analysis (PS5 as a functional reference)

| PS5 area | GameNow today | Gap |
|---|---|---|
| Startup and shutdown | Boot animation, Start with Windows, optional desktop replacement. Sleep, Restart, Shut down and Lock in the quick menu. | No watchdog (GN-06). Windows sign-in still needs a PIN or password unless auto-login is set up. Resume from sleep is untested. |
| Home | Hero banner, shelves (Jump Back In, Continue Watching, Watchlist, co-op, systems), screensaver | Good. Nothing is personalised beyond play history. |
| Game library | Steam, Epic, GOG, RetroArch, programs; search; picker | No sorting or filters (installed, size, last played), no "installed but not added" alerts, no uninstall. |
| Media library | Plex Continue Watching and Watchlist; Netflix, YouTube and YouTube Music as app tiles | No unified browsing; those services offer no public APIs (see section 8). |
| Control centre | Quick menu: volume, output, refresh rate, HDR, performance stats, close or force close, on-screen keyboard, power | No resolution, no Bluetooth, no Wi-Fi choice, no notifications list. |
| App switching | One active app; switches back to a running app | No list of open apps, so you can't move between two running apps. |
| Background music | None | Could control Windows' system media controls (see section 11). |
| Notifications | GameNow toasts only | No system notifications; Windows toasts can appear over games. |
| Downloads | None | Steam, Epic and GOG download progress isn't shown. |
| User profiles | None | Single user. |
| Controller management | Battery, quick-menu button combination, per-app mode, mouse settings | XInput only. No pairing. No remapping beyond the menu combination. |
| Audio, display, network | Volume, output, refresh rate, HDR; network status and Wi-Fi name | No resolution. No network setup (Wi-Fi password). |
| Storage | None | Free space per drive, largest games. |
| Captures | None | Could start Game Bar's capture shortcut; there's no gallery. |
| Achievements | None | Needs the Steam Web API (a key) or local Steam data. |
| Search | Y anywhere | Good. |
| System updates | GameNow updates | No rollback or signing (GN-04, GN-05). Windows Update is outside GameNow's control. |
| Error recovery | Retry/Back prompt for launches that fail | No crash recovery or safe mode. |

**Situations that still need a keyboard or mouse**
- Windows sign-in (password or PIN) without auto-login.
- UAC prompts: the secure desktop can't be driven by simulated input.
- Installers.
- Leaving a crashed desktop-replacement session (GN-06).
- Wi-Fi password entry and Bluetooth pairing (not built).
- Launcher sign-ins (Steam, Epic, EA, Ubisoft), with only mouse mode as help.
- Plex web player sign-in, if the token hand-over fails.
- **Browse files…** in Add program (deliberately mouse-only).
- Windows "Not responding", crash and Windows Update restart dialogs.
- Installing Netflix through the Microsoft Store.
- Clicking keys on the On-Screen Keyboard, if simulated clicks are blocked (PR-4).

---

## 6. Controller experience (summary of the section 6 review)

**Strengths**
- Navigation is consistent (A, B, X, Y, LB/RB, LT/RT, View, Menu).
- A focus stack returns you to the exact tile.
- Combinations fire when the buttons are released, unless they were part of a chord.
- Every dialog shows its own button hints.
- The on-screen keyboard covers all GameNow text boxes.
- The phone remote gives a second way to type.

**Gaps**
- **XInput only** (`win.Controller`). DualSense and DualShock 4 work only while Steam (Steam Input) or DS4Windows is running. There are at most 4 pads, and the Guide button needs the undocumented ordinal 100.
- **Recommendation: an SDL3 gamepad backend** (zlib licence, about 2–3 MB DLL, loaded with ctypes). It gives native DualSense, DualShock 4 and Switch Pro support, plugging controllers in and out, PlayStation and Home buttons, and gyro and rumble if wanted ([SDL3 gamepad API](https://wiki.libsdl.org/SDL3/CategoryGamepad)).
- **GameInput** is Microsoft's newer input API. It needs the GameInput redistributable on Windows 10 and has narrower third-party pad support today. SDL3 is the more practical first step; keep XInput as the fallback.
- Not yet available:
  - remapping beyond the quick-menu combination;
  - accessibility options (text size, high contrast, hold-to-confirm timings);
  - a "controller disconnected" prompt.

---

## 7–8. Media integration

| Service | Today | Assessment |
|---|---|---|
| Plex | Plex HTPC tile (native app). Continue Watching and Watchlist via the Plex API, with PIN sign-in. Playback in Plex's web player inside a GameNow window. | **Supported:** PIN link, resources, Continue Watching. **Fragile:** the Watchlist address and the web-player token hand-over. A Plex HTPC deep link would be preferable if Plex ever documents one. |
| Netflix | Microsoft Store app tile, controller as mouse | Works through the official app. There's no public API, so a GameNow-made Netflix browser isn't possible; launching the app is the right approach. DRM needs the official app or browser. |
| YouTube | youtube.com/tv in Edge, pretending to be a Samsung TV browser | It works but is **undocumented and fragile**: YouTube can block the trick, and it's against YouTube's intended use. Keep it, with a "regular YouTube" fallback. |
| YouTube Music | Website tile | Mouse-oriented. There's no TV interface on the web. |

**Could GameNow have its own media browser with playback in the official apps?**
- **Plex:** yes, because it has an API. Playback handover is the weak point: Plex HTPC has no documented deep link, so the web player is the fallback.
- **Netflix, Disney+, Prime:** no. They have no public APIs, and scraping would break their terms.
- **Universal music controls:** possible through Windows' system media controls (the [GlobalSystemMediaTransportControlsSessionManager](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssessionmanager) API). This needs WinRT from Python (a `winrt` package, a new dependency) or a small helper program.
- **Not recommended:** anything that bypasses DRM or sign-in requirements.

---

## 9. Windows independence

| Area | Feasible approach | Limitation |
|---|---|---|
| Desktop replacement | Exists. Add a watchdog and safe mode (GN-06). | Explorer must stay available for recovery. |
| Wi-Fi setup | The documented Native Wifi API ([WlanConnect](https://learn.microsoft.com/en-us/windows/win32/api/wlanapi/nf-wlanapi-wlanconnect), WlanScan, profile XML) via ctypes. Passwords typed on the on-screen keyboard or the phone. | Windows 11 24H2 restricts Wi-Fi details to apps with location access. |
| Bluetooth pairing | Windows' device-pairing API (WinRT `Windows.Devices.Enumeration` DevicePairing) | Needs a WinRT dependency. Pairing PIN prompts vary. Medium-high complexity. |
| Resolution | `ChangeDisplaySettingsEx` (already used for refresh rate) | Straightforward. |
| Storage | `GetDiskFreeSpaceEx`; game sizes from Steam's `appmanifest` SizeOnDisk | Read-only overview; uninstalling stays with each store. |
| Notifications | Turning on Windows' Do Not Disturb has no documented API. | Show a GameNow banner for GameNow's own events. Don't edit undocumented registry keys. |
| Power | Exists (sleep, restart, shut down, lock). Power plans via `powercfg`. | After resume, re-check controllers and restore the GameNow window. Untested. |
| HDMI-CEC | Not possible on most PC graphics cards (no CEC line). Needs a USB-CEC adapter (Pulse-Eight with libCEC). | Optional, hardware-dependent. |
| Sign-in | Auto-login (Sysinternals Autologon stores the password with LSA protection) | A security trade-off. Offer it as documented guidance, not a default. |
| Updates and maintenance | Show the Windows Update status read-only, with a "Maintenance mode" that opens the desktop | Windows Update restarts and UAC can't be hidden. Never disable them. |

Complete independence isn't realistic for these, which Windows controls: sign-in, UAC, Windows Update, driver installs and crash dialogs. Aim for "Windows only appears for maintenance", with a controller-reachable Maintenance mode.

---

## 10. Testing and release readiness

**What exists**
- 323 Python tests (`unittest`). CI runs them on `windows-latest`.
- 46 Node tests. Not run in CI (GN-12).
- Struct-size tests for hand-written Win32 structures.
- A real local HTTP server test for the phone remote.

**What's missing**
- **Recovery:** a corrupted config (GN-01), save races (GN-03), update rollback (GN-04).
- **Windows integration:** no tests that use the real Windows services, for example:
  - WebView2 page load;
  - XInput with a virtual controller (ViGEmBus in a VM, for tests only);
  - display and audio queries returning sane data;
  - a shell-replacement VM scenario.
- **Performance budgets:** `state()` size and the input loop's CPU use while hidden.
- **Security:**
  - the phone remote's request handling (lengths, timeouts, malformed requests);
  - updates without a checksum;
  - escaping in the page, for example a test that renders a tile named `<img onerror>`.
- **Hardware matrix:** Xbox controller (USB and Bluetooth), DualSense via Steam Input, 2–4 pads, sleep and resume, HDR TV, multiple monitors.
- **Media:** Plex link and playback with a real server; YouTube TV still loading.
- **Release:** an exe smoke test in CI that launches the built exe headless with `--self-test` and checks that it exits cleanly.

**Validation status:** none of the Windows-specific features have been validated on Windows by this review.

---

## 11. New feature recommendations

| Feature | Benefit | Approach | Dependencies | Complexity | Risks | Priority | Existing? |
|---|---|---|---|---|---|---|---|
| Watchdog and safe mode | Never lands on a black screen | `--watchdog` supervisor mode; crash counter; boot chord; recovery page | none | M | False triggers | **P0** | No |
| Config safety | No library loss | `.bak`, quarantining corrupt files, fsync, a save lock | none | S | none | **P0** | Partial (upgrade backup) |
| Signed and staged updates | Safe updates | Authenticode or a signature; stable channel; keep the previous exe until healthy | Code-signing certificate (cost) or a signing key | M | Key management | **P0** | Partial (checksum) |
| SDL3 controller backend | DualSense and others without Steam | ctypes binding to a bundled `SDL3.dll`; XInput fallback | SDL3.dll (zlib) | M–L | DLL bundling, licence notice | P1 | No |
| App switcher | Console-style multitasking | Recent running GameNow-launched apps in the quick menu | none | M | Focus rules | P1 | Partial (single app) |
| Wi-Fi setup | No desktop needed for networks | Native Wifi API via ctypes; on-screen keyboard or phone for the password | none | M | 24H2 location prompt | P1 | Status only |
| Display resolution | Complete display controls | `ChangeDisplaySettingsEx` resolution list in the quick menu, with a 15 s auto-revert confirmation | none | S | Unsupported modes | P1 | Refresh and HDR only |
| Storage overview | Space management | `GetDiskFreeSpaceEx` plus Steam `SizeOnDisk` | none | S | none | P2 | No |
| Download status | Know when games are ready | Steam `appmanifest` StateFlags and BytesDownloaded | none | M | Format changes | P2 | No |
| Universal media controls | Music and video control from the quick menu | Windows system media controls via WinRT helper | `winrt` package or a helper exe | M | Dependency | P2 | Volume only |
| Captures | Screenshots | Trigger Game Bar (Win+Alt+PrtScn) and show the Captures folder | none | S–M | Game Bar disabled | P3 | No |
| Profiles | Shared family PC | Per-profile config folders | none | M | Migration | P3 | No |
| Accessibility | Wider audience | Text-size scale, high contrast, hold timings | none | S–M | none | P2 | Tile size only |

---

## F. Proposed development roadmap (continuing after Milestone 17)

The last milestone completed in code is 17 (Plex Watchlist, `53f1b8c`). It hasn't been validated on Windows by the user yet.

### Milestone 18 — Data safety
- **Objective:** a crash, power cut or overlapping save never loses user data.
- **Tasks:**
  - GN-01: quarantine corrupt configs and restore from `.bak`;
  - GN-02: flush to disk before replacing;
  - GN-03: a save lock or single writer thread, with unique temp files;
  - apply the same to `plex.json`, `steam_store.json` and `remote.json`;
  - PR-3: protect `ItemStore` iteration.
- **Modules:** `config.py`, `library.py`, `plex.py`, `steamstore.py`, `remote.py`, `items.py`.
- **Acceptance:** truncated, empty and invalid-JSON configs never cause data loss; a stress test of 1,000 overlapping saves has 0 failures.
- **Regression tests:** those three cases, plus the stress test.
- **Windows validation:** power-cut simulation in a VM (hard reset during save).
- **Done when:** all of the above pass, and a toast explains any recovery.

### Milestone 19 — Recovery and safe updates
- **Objective:** GameNow can be the desktop without risk of locking the user out.
- **Tasks:**
  - GN-06: watchdog, boot chord and recovery page;
  - GN-04: keep the previous exe until the new one is healthy, and roll back automatically;
  - GN-05: refuse updates without a checksum, a stable channel, no downgrades and signature checks;
  - pin Actions and dependencies (GN-12).
- **Modules:** `web_app.py`, `updater.py`, new `watchdog.py`, `system.py`, the workflow.
- **Dependencies:** Milestone 18.
- **Acceptance:**
  - a crashing build rolls back without a keyboard;
  - 3 crashes start Explorer with a GameNow recovery prompt;
  - an unsigned or unchecked release is refused.
- **Windows validation:** a VM with shell replacement on, a deliberately broken build, and recovery using only a controller.

### Milestone 20 — Performance hygiene
- **Objective:** almost no cost while games run; fast refreshes with big libraries.
- **Tasks:**
  - GN-07: icons as `file://` links (check on WebView2 first), items sent once;
  - PR-1: stop status polling unless the menu is actually open (a backend-owned flag);
  - adaptive input and process polling while a game is focused;
  - measure the WebView2 windows' memory and consider unloading the quick menu page while it's closed.
- **Acceptance (budgets):**
  - `state()` ≤ 300 KB for 500 tiles;
  - under 1% CPU and no process spawns while a game runs (measure with Process Monitor and perfmon).
- **Windows validation:** a 500-game library and a GPU-heavy game, measuring frame times with and without GameNow.

### Milestone 21 — Controller foundation
- **Objective:** any common controller works without Steam running.
- **Tasks:**
  - an input backend interface;
  - an SDL3 backend (hot-plug, PlayStation/Home button, battery);
  - an XInput fallback;
  - a "controller disconnected" overlay;
  - per-player indicators.
- **Dependencies:** bundling SDL3.dll, with its licence file in the build.
- **Acceptance:** Xbox (USB and Bluetooth), DualSense (USB and Bluetooth) and DualShock 4 all navigate GameNow and open the quick menu with Steam closed.
- **Windows validation:** a matrix of each pad × each connection, including plugging in and out.

### Milestone 22 — Windows independence I
- **Tasks:**
  - Wi-Fi setup (Native Wifi);
  - display resolution with auto-revert;
  - a storage overview;
  - re-checking state after sleep;
  - a controller-reachable Maintenance mode (opens the desktop, with Back returning to GameNow).
- **Acceptance:** you can join a new Wi-Fi network, change resolution and reach the desktop for maintenance with only a controller.

### Milestone 23 — Console polish
- **Tasks:** app switcher, download status, universal media controls (a decision about the WinRT dependency is needed), captures shortcut, accessibility settings.

### Milestone 24 — Code health (can run alongside 20–23)
- **Tasks:**
  - split `app.js` and `library.py` (section D);
  - remove unused code (GN-10);
  - run the Node tests in CI;
  - argument lists for programs (GN-11);
  - remote server timeouts (GN-08);
  - encrypt secrets with DPAPI (PR-7).

---

## G. Quick wins (small effort, real benefit)

1. Run the Node tests in CI (one workflow step). (GN-12)
2. A save lock plus a unique temp file, with failures logged. (GN-03)
3. Keep a copy of an unreadable config before saving defaults. (GN-01, minimal version)
4. Flush to disk before replacing in `config.save`. (GN-02)
5. Refuse updates that have no checksum. (GN-05, one line)
6. Remote server: a 10 s timeout and length checks. (GN-08)
7. Remove `nav.py`, `import_steam` and `UTILITY_ACTIONS`. (GN-10)
8. Pin `pywebview`, `psutil` and `pyinstaller` versions.

---

## H. Features to avoid or postpone

- Anything that bypasses DRM, scrapes Netflix, Disney+ or Prime, or reverse-engineers their private APIs.
- Disabling UAC, Defender, SmartScreen or Windows Update, or forcing auto-login by default.
- Undocumented registry tweaks to silence notifications or Do Not Disturb.
- Kernel-level input drivers, such as virtual-controller drivers for emulation, in the shipped product.
- Self-signed HTTPS for the phone remote (warnings on every phone; little gain on a home network).
- Rewriting in Electron, C# or C++. There's no evidence the current stack can't meet the goals.
- More undocumented Windows APIs beyond the current set, each needing a fallback, until the recovery work (Milestone 19) is in.
- User profiles, until the data-safety work is done.

---

## I. Final assessment

| Category | Score | Reason | To improve |
|---|---|---|---|
| Architecture | 6/10 | Clean providers and pure-logic modules. However, one Api object assembled from mixins with shared unlocked state; two oversized files. | Single state owner, split `app.js` and `library.py`, input backend interface. |
| Code quality | 7/10 | Consistent style, docstrings, escaping, fallbacks. Some unused code; string-built commands. | GN-10, GN-11; a dialog registry in the page. |
| Security | 6/10 | Good remote design and website isolation. Updates trust a checksum stored with the file; secrets in plain text; plain-HTTP remote. | GN-05 signing and channel; DPAPI; GN-08. |
| Reliability | 4/10 | Confirmed data loss on corruption, save races, no watchdog or rollback. | Milestones 18–19. |
| Performance | 6/10 | Light polling design and caching. Data size grows with the library; possible hidden polling; nothing measured on Windows. | Milestone 20 with measured budgets. |
| Controller experience | 6/10 | Consistent navigation and focus, on-screen keyboard, phone remote. XInput only; keyboard still needed in the situations listed in section E. | Milestone 21; recovery reachable by controller. |
| Media integration | 5/10 | Plex is strong (PIN sign-in, Continue Watching, Watchlist). The others are app or website launchers; YouTube TV is fragile. | Universal media controls; a Plex HTPC handoff if it becomes possible. |
| Windows independence | 4/10 | Desktop replacement, taskbar hiding, quick-menu system controls. No Wi-Fi, Bluetooth, resolution or storage controls; no recovery. | Milestones 19 and 22. |
| Maintainability | 6/10 | Modular Python, but `app.js` grows with every dialog; dependencies unpinned. | Milestone 24. |
| Test coverage | 6/10 | 369 automated tests over logic, providers and the remote server. No Windows integration tests, JS tests not in CI, no recovery or performance tests. | Section 10 additions. |
| Console experience | 5/10 | Feels console-like inside GameNow: shelves, quick menu, search, screensaver. It breaks down at failures, sign-in, UAC and setup. | Recovery first, then the controller backend and Windows-independence features. |

**Guiding answer:** in-app features are no longer the main obstacle to a console experience. The obstacle is that failures, updates and Windows-level events still push the user back to a keyboard and a desktop. Milestones 18–19 (data safety, watchdog, rollback, signed updates) remove the biggest risks. Milestone 21 (SDL3) removes the dependency on Steam for controllers. Milestone 22 handles the remaining everyday Windows tasks.
