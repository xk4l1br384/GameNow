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

## Bugs and limitations

| Area | Issue | Notes |
|---|---|---|
| Wi-Fi | On non-English Windows, netsh may translate authentication values (for example "Ouvert" for Open). Such a network then looks unjoinable unless it's saved. | `wifi.parse_networks` / `auth_settings` recognise English prefixes only. |
| Wi-Fi | Windows 11 24H2 may hide network names unless location access is on. The status bar then shows just "Wi-Fi". | Windows policy. |
| Wi-Fi | The network list comes from netsh's cache after a best-effort scan, so it can be a few seconds stale. | |
| Accessibility | Swap A/B swaps the hints on the main page, but not in the quick menu overlay's text (`menu.js`). The buttons themselves are swapped everywhere in GameNow. | Cosmetic. |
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

- `gamenow/web/app.js` (about 2,000 lines) is one file. Every new dialog touches 5–6 `modal.kind` branches (`runEffect`, `renderModal`, `handleModal`, `modalHints`, the wide-card list, `closeModal`). A dialog registry is the planned fix (DECISIONS D-29).
- `gamenow/web/mock.js` / `preview.html` (the browser preview) don't include the newer screens (Storage, Wi-Fi, Bluetooth, Captures, Profiles, Recently Added).
- `gamenow/web/menu-preview.html` is a static preview that isn't kept in sync with the quick menu.
