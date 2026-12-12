# GameNow - Obsidian known issues

## Current playtest priorities

Steam desktop flash: [#24](https://github.com/xk4l1br384/GameNow/issues/24). Launch: PR #25, no desktop seen in the owner's Hades window sampling. Quit: the owner measured about 6.6 s of desktop after Hades closed on preview `5f4e735`. Stage A candidate, first owner run on GAMENOW-DEV (head `1b5008b`, Hades cold, keyboard/mouse): the wallpaper stayed covered and the same tile came back, but the taskbar stayed visible during the quit wait (focus restored 6.48 s after window loss; Steam flag cleared about 2.33 s after window loss). Cause: Windows keeps the always-on-top taskbar above a full-screen window that isn't active, and the covered GameNow was inactive. The follow-up makes GameNow active (not always-on-top) once the game window is gone; it needs the same check again. The taskbar can also show over the non-topmost launch screen while Steam starts a game (PR #25 behaviour, not changed here). The return still takes as long as before (RunWatch grace unchanged). Unvalidated on Windows: exclusive-fullscreen games with a window behind them, Alt-Tab/minimize, focus after a Steam prompt, background CPU/GPU. Stage B (a faster return on a verified exit) waits for Stage A playtesting and a separate scope decision; `system.pid_alive()` reports lookup errors as an exit and `launcher.running_pids()` returns an empty list when the folder or path is unreadable, so neither alone can prove an exit.

| Area | Status | Where to start |
|---|---|---|
| Physical Windows and controllers | The current prerelease passed Windows CI and its packaged self-test. Real shutdown/relaunch, controller input, TV layout and library workflows still need owner confirmation on this build. | VALIDATION.md |
| Games grid clipping | The owner observed a cropped upper row after moving down. PRs for the latest prerelease changed Utilities, while the Games grid clipping remains open. Capture focus, scroll position, resolution and text size before changing layout. | `web/app.js`, `web/style.css`, `web/nav.js` |
| Prism legibility | The owner requested larger or clearer type and icons at couch distance. The inline and external hosts exist. Check both before treating typography as validated. | `web/menu.css`, `web/menu.js`, `web/ccgrid.js` |
| Provider filters | Auto-import has one per-profile switch. The manual checklist carries source labels. Per-provider filters are pending. | `config.py`, `services/importing.py` |
| Folder scanning | Bounded, read-only EXE discovery and explicit selection work. Only the last folder is remembered. Multi-root scanning and store/local cross-source deduplication remain open. The scan time budget cannot preempt a slow filesystem call. | `discovery.py`, `services/importing.py` |
| Podcasts (issue #23) | Unvalidated on Windows. Two things only a real WebView2 and controller can show: whether controller-started audio is allowed without a click (autoplay policy, not changed; a refusal shows "Audio could not start from the controller" and logs it), and whether audio keeps playing while the launcher is hidden behind a game. | `services/podcastsvc.py`, `web/app.js` (player), VALIDATION.md |
| Escape tap and hold (issue #28) | Unvalidated in WebView2 on Windows: the key's auto-repeat and keyup timing, focus loss when another window takes the front mid-hold, and that a held Escape doesn't leak into the next app after exit. Escape is no longer Back on the main screens (Backspace is). | `web/escape.js`, `web/app.js`, VALIDATION.md |
| Build stamp under the logo (issue #32) | The preview workflow's new stamp step (PowerShell) only runs on the post-merge build; its self-test fails if the stamp is incomplete. Unvalidated on the TV: readability at couch distance. The legacy `build-exe.yml` (not on this branch's delivery line) stamps no build time, so such a build would show its number without a time. | `.github/workflows/build-obsidian-preview.yml`, `gamenow/buildmeta.py`, `web/buildinfo.js` |
| In-app updater (issue #22) | Unvalidated on Windows: the helper swap, a locked exe, the one-file bootstrap parent PID, Defender holding a new exe, the Home-ready trial, the Mark of the Web and the SmartScreen prompt need the lab run in VALIDATION.md. For the owner's own use for now. No signing (owner's choice, Dec 12, 2026): anyone who can publish a release on this repository, for example with access to the owner's GitHub account or a workflow token, can push an update to every installed copy; SHA256.txt only catches a damaged download, since it comes from the same release. Downloads get the Mark of the Web and the new build is started through the Windows shell, so SmartScreen checks each update; an unsigned new build may show "Windows protected your PC" every time, and that prompt needs a mouse, keyboard or touch (More info, Run anyway); declining it puts the old build back and skips that build. If the mark can't be written (a drive without NTFS streams), nothing is installed. A game GameNow started is followed until its processes are gone, even after returning to Home; for an item GameNow can't identify by process (Steam Big Picture, a link without an install folder) the update waits until the player cancels, and the next update they confirm doesn't wait on it. Every push to `ui-obsidian-chatgpt` publishes a pre-release, so Preview users get each one. Checks use the GitHub API without signing in (60 requests an hour per network), so many PCs behind one address could see "Update feed unavailable" for a while. Builds up to 25 need the first updater build installed by hand. Recovery covers a helper that dies mid-swap on the next start; a crash of the new build before Home is caught only by the helper's two-minute trial. A source run can check but not install. | `update_install.py`, `update_feed.py`, `services/updates.py`, VALIDATION.md |
| Surprise Me | The local issue #11 fix filters known-missing recommendations. Review and physical validation are pending. | `web/pick.js`, `services/library.py` |

The old Desktop/relaunch and non-Steam classification defects have fixes in the current prerelease. Keep the physical regression checks open until they pass on the owner's hardware.

## Bugs and limitations

| Area | Issue | Notes |
|---|---|---|
| Wi-Fi | On non-English Windows, netsh may translate authentication values (for example "Ouvert" for Open). Such a network then looks unjoinable unless it's saved. | `wifi.parse_networks` / `auth_settings` recognise English prefixes only. |
| Wi-Fi | Windows 11 24H2 may hide network names unless location access is on. The status bar then shows just "Wi-Fi". | Windows policy. |
| Wi-Fi | The network list comes from netsh's cache after a best-effort scan, so it can be a few seconds stale. | |
| Quick menu | Opening Wi-Fi or Bluetooth from the menu while a game runs restores GameNow, which ends the play-time watch for that game, the same as "Back to GameNow". | `quickmenu._open_page_screen` → `_restore`. |
| Media | No track name or artwork for what's playing. | Needs WinRT (DECISIONS D-12). |
| Bluetooth | No pairing inside GameNow. | D-34. |
| Captures | Win+PrtScn captures the whole desktop (all monitors). Opening a capture leaves GameNow hidden until the quick menu's "Back to GameNow". | |
| Profiles | Website sign-ins (the WebView2 and Edge profiles) are shared by all profiles. | D-39. |
| Notifications | Windows' own toasts can still appear over games. | D-06. |
| Steam | After a Steam launch time limit (#33), GameNow stays lowered while it watches the launch (up to Steam's 2-minute appear limit when Steam never reports the game). There's no reliable signal for a cancelled prompt in that case: GameNow is usable once it's in front, goes back on top when the watch ends, and the quick menu's Back to GameNow (or Ctrl+Alt+G) is the controller recovery. Until then the taskbar can show over GameNow. A game started late from the prompt is hidden-mode, not the #29 cover, until the two PRs are combined. | `SessionMixin._steam_ontop_step`, D-68. Windows playtest pending. |
| Steam | Download status comes from appmanifest files, which Steam rewrites only every few seconds. | |
| Steam | Big Picture is detected by the window title `Steam Big Picture Mode` (`win.BIG_PICTURE_TITLE`). | |
| Controllers | The Guide button is read through the undocumented `XInputGetStateEx`. | Choose other quick menu buttons if it's not reported. |
| YouTube | The TV interface depends on YouTube accepting Edge's TV user agent (`launcher.TV_USER_AGENT`). | Use the Website setting as the fallback. |
| Plex | The Watchlist uses two undocumented plex.tv addresses. The web-player token hand-over writes `myPlexAccessToken` into the page's storage. | Fragile if Plex changes them. |
| Podcasts | One list (Media → Podcasts), feed artwork only (not per-episode pictures), no Pocket Casts sign-in or sync, no automatic next episode. Feeds refresh at start and hourly. The OPML file must be in Downloads, Documents or Desktop. Chromium in WebView2 may still answer hardware media keys for its own audio, as any browser does; GameNow itself never sends them for podcasts. | First slice, D-65. |
| Steam | While GameNow sits behind a Steam game it is a normal window, so Alt-Tab lists it. Choosing it shows the "Playing" screen, which ignores input; recall or Guide → Back to GameNow returns to the library. | #24 Stage A, D-67. |
| Steam | The return-timing log is diagnostics only. "folder_clear" ignores processes whose path can't be read, and "coverage_confirmed" is a z-order check, not a screen capture. | `services/session.py` `_cover_sample`. |
| Release | The exe is unsigned, so SmartScreen warns. | D-43. |


## Preview branding compatibility

Earlier downloads keep their original names. Shortcuts to the old executable do not automatically point to the renamed preview; close the old copy and update the shortcut if needed. The new build uses the existing preview data folder and is not intended to run alongside an older build.

## Technical debt and platform notes

- Browser fixtures simulate selected API paths. Use a temp-profile API-backed bridge to exercise real schemas and persistent state. Browser fixtures cannot measure WebView2, controllers or Windows window lifetime.
- Windows WLAN structure offsets, Bluetooth struct layout, resolution trial, capture folders and window enumeration are sensitive to platform behavior. Keep unit coverage and record hardware verification by build. CSS issues in WebView2 may involve `@property`, masks, `color-mix()` or the installed font.
- Dialog routing remains spread across `web/app.js`. A dialog registry is deferred until the current UX is validated (D-29).
