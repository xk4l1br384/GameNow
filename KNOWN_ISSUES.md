# Known issues

Open bugs, limitations, risks and technical debt. Remove an entry when it's fixed and say so in `CHANGELOG.md`. User-facing limitations are also summarised in `README.md` ("Limitations").

## Not yet validated on Windows (highest priority)

- **Milestones 18–39 have never run on the owner's PC.** The last owner-validated build predates milestone 18. CI runs the unit tests and starts both built exes in `--self-test` mode, which covers imports, the bundled supervisor, SDL3 initialisation, DPAPI and a config round trip. Everything else in `VALIDATION.md` is unverified on real hardware: controllers, Wi-Fi, Bluetooth, display changes, captures, profiles, supervisor recovery and rollback.
- Code that was never executed against real Windows APIs and should be treated as suspect until validated:
  - `bluetooth.py`: struct layouts were checked by reasoning only (`BLUETOOTH_DEVICE_INFO` should be 560 bytes on x64);
  - `wifi.request_scan`: hand-computed `WLAN_INTERFACE_INFO_LIST` offsets (8-byte header, 532-byte entries);
  - `display.set_mode` / `ResolutionTrial`;
  - `captures._known_folder`;
  - `system.top_windows` (the cloaked and tool-window filtering);
  - `network.settings_window_probe`;
  - restarting after a profile switch when unsupervised (`web_app._restart_unsupervised`).

## The Obsidian redesign (branch `ui-obsidian`, not merged)

- **Checked only in a Linux headless Chromium** at 1280×720, 1920×1080, 2560×1440 and 3840×2160, in all three themes, high contrast, larger text, and with an empty, single-game and 150-game library. Not yet seen in WebView2 on the TV.
- **Newer CSS features to watch on Windows:** `@property` (the glow colour fade), `mask-composite`, `color-mix()` and the "Segoe UI Variable Display" font. Current WebView2 supports all of them. If a font or effect looks wrong, these are the places to check.
- **Control Centre window size:** checked at 576×1080 (and with larger text). The real window is sized by `system.place_right` (30% of the screen width, at least 460 px), so on an unusual monitor the grid may need a scroll. It scrolls to keep focus visible.
- **Settings rows can no longer be rearranged** (DECISIONS D-47). An old `action_order` for Settings is ignored; the one for Utilities still applies.
- **PlayStation glyphs are ready but dormant:** the back end does not report the controller family yet (D-52).
- **Bottom dock not built** (D-50).

## Bugs and limitations

| Area | Issue | Notes |
|---|---|---|
| Wi-Fi | On non-English Windows, netsh may translate authentication values (for example "Ouvert" for Open). Such a network then looks unjoinable unless it's saved. | `wifi.parse_networks` / `auth_settings` recognise English prefixes only. |
| Wi-Fi | Windows 11 24H2 may hide network names unless location access is on. The status bar then shows just "Wi-Fi". | Windows policy. |
| Wi-Fi | The network list comes from netsh's cache after a best-effort scan, so it can be a few seconds stale. | |
| Accessibility | Text size scales body text only. Headlines (2.5vw and up) stay fixed so nothing overflows. | By design. |
| Quick menu | Opening Wi-Fi or Bluetooth from the menu while a game runs restores GameNow, which ends the play-time watch for that game, the same as "Back to GameNow". | `quickmenu._open_page_screen` → `_restore`. |
| Media | No track name or artwork for what's playing. | Needs WinRT (DECISIONS D-12). |
| Bluetooth | No pairing inside GameNow. | D-34. |
| Captures | Win+PrtScn captures the whole desktop (all monitors). Opening a capture leaves GameNow hidden until the quick menu's "Back to GameNow". | |
| Profiles | Update rollback restores only the first profile's settings. Other profiles fall back on their own `config.bak.json`. | `supervisor.roll_back` uses `config.pre-update.json` in the shared folder. |
| Profiles | Website sign-ins (the WebView2 and Edge profiles) are shared by all profiles. | D-39. |
| Notifications | Windows' own toasts can still appear over games. | D-06. |
| Steam | Download status comes from appmanifest files, which Steam rewrites only every few seconds. | |
| Steam | Big Picture is detected by the window title `Steam Big Picture Mode` (`win.BIG_PICTURE_TITLE`). | |
| Controllers | The Guide button is read through the undocumented `XInputGetStateEx`. | Choose other quick menu buttons if it's not reported. |
| YouTube | The TV interface depends on YouTube accepting Edge's TV user agent (`launcher.TV_USER_AGENT`). | Use the Website setting as the fallback. |
| Plex | The Watchlist uses two undocumented plex.tv addresses. The web-player token hand-over writes `myPlexAccessToken` into the page's storage. | Fragile if Plex changes them. |
| Release | The exe is unsigned, so SmartScreen warns. | D-43. |
| Release | Every push to `ccr-116640f8-8ttxpi` or `main` publishes a release that the owner's in-app updater installs, including documentation-only pushes. | Harmless, but each push is a real release. |
| Records | The milestone 39 commit message says 465 Python tests. The correct count at that commit is 462. | History is not rewritten. |

## Technical debt

- `gamenow/web/app.js` (about 2,150 lines after the redesign) is one file. Every new dialog touches 5–6 `modal.kind` branches (`runEffect`, `renderModal`, `handleModal`, `modalHints`, the wide-card list, `closeModal`). A dialog registry is the planned fix (DECISIONS D-29).
- `gamenow/web/mock.js` / `preview.html` (the browser preview) don't include the newer screens (Storage, Wi-Fi, Bluetooth, Captures, Profiles, Recently Added). `menu-preview.html` was rebuilt for the Control Centre and is current.

## Obsidian refinement
- Browser and WebView2 verification pending for the Games grid, toolbar, sorting, focus restoration and rendering-cache changes. Windows performance has not been measured.
- Experimental exe still shares production app data. Separate preview mode and build-only CI remain open. The full browser fixture update, dialog refactor and bottom dock remain separate tasks.
