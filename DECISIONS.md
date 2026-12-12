# Decisions

Settled choices, with their reasons. Rejected approaches are included so they are not proposed again without new information. To reverse a decision, add a new entry that supersedes it; don't silently edit the old one.

Status: **Active** (in force), **Rejected** (considered and turned down), **Deferred** (wanted, needs an owner decision or a dependency).

## Product and scope

| ID | Decision | Status | Reason |
|---|---|---|---|
| D-01 | The goal is a PS5-like console experience on a Windows PC, controller first, with minimal direct interaction with Windows. Every feature needs a controller path, and keyboard and mouse still work. | Active | The owner's primary objective. |
| D-02 | Never disable or bypass UAC, Defender, SmartScreen, DRM or other Windows security features. Don't edit undocumented registry keys (for example to silence notifications or turn on Do Not Disturb). | Active | Safety and supportability. Set by the owner's review guidance. |
| D-03 | Milestone 11 (a TV-style web UI for more services) was dropped. | Rejected | Only YouTube offers a TV interface (youtube.com/tv). |
| D-04 | Home Assistant integration (the original milestone 18) was dropped. | Rejected | The owner doesn't use Home Assistant. |
| D-05 | Netflix stays the Microsoft Store app and isn't played in GameNow's WebView2. | Active | WebView2 lacks the DRM Netflix needs, and DRM must not be worked around (D-02). |
| D-06 | Windows' own notifications are not suppressed. GameNow shows only its own notifications. | Active | There's no documented API for Do Not Disturb (D-02). |

## Platform and dependencies

| ID | Decision | Status | Reason |
|---|---|---|---|
| D-10 | Stack: Python 3.12, pywebview 6 (WebView2), psutil; Windows APIs through ctypes; a PyInstaller one-file exe. | Active | One portable exe, with no installer. |
| D-11 | No new Python dependencies. Use the standard library plus ctypes. Runtime dependencies are pinned with hashes in `requirements-lock.txt`, and `requirements.txt` gives the supported ranges. | Active | Supply-chain risk and exe size. The one native exception is SDL3 (D-30). |
| D-12 | No WinRT dependency for now. This blocks the track name in the media controls, Bluetooth pairing inside GameNow and the Wi-Fi APIs newer than netsh. | Deferred | It would need a new package (for example `winrt-*`) or a helper exe; that is an owner decision. |
| D-13 | Tests are `unittest`-style in `tests/`. Pure JavaScript is tested with `node --test` in `tests/js/`. Windows-only code is faked in tests. | Active | They run in CI and on Linux. |
| D-14 | Nothing Windows-specific counts as validated because the Linux tests pass. It counts only once the owner has tried it on the PC (`VALIDATION.md`). | Active | Development happens in a Linux container. |

## Architecture

| ID | Decision | Status | Reason |
|---|---|---|---|
| D-20 | `Api` is built from single-purpose service mixins (`gamenow/services/`). The pages call only the `PageApi`/`MenuApi` allow-list facades. | Active | pywebview exposes every public attribute of the js_api object, so a narrow facade prevents accidental exposure. |
| D-21 | Website windows get no js_api. Controller commands are pushed in with `evaluate_js`. | Active | Untrusted sites must never reach Python. |
| D-22 | One state lock (`_state_lock` RLock) plus numbered, ordered saves (snapshot under the lock, write under `_write_lock`, stale snapshots dropped). | Active | It fixed GN-03: 169 of 600 concurrent saves were lost before. Chosen over per-field locks for simplicity. |
| D-23 | `config.json` is never overwritten from a file that failed to parse. A damaged file is quarantined and `config.bak.json` restored. All writes are atomic (`safeio`). | Active | It fixed GN-01, where a corrupt file wiped the library. |
| D-24 | Secrets (the Plex token, SteamGridDB key and remote key) are DPAPI-encrypted. Legacy plain values are still read. | Active | Review PR-7. |
| D-25 | The supervisor is a separate, standard-library-only exe, bundled in GameNow.exe and installed to LOCALAPPDATA. The updater never replaces it in the same step as GameNow. | Historical for the current delivery line (D-54) | A bad update must not break its own recovery. |
| D-26 | Updates: tags `build-<run>-<sha7>`; never downgrade; SHA-256 required; the old exe is kept until the new one has run for 120 s; 3 crashes in 120 s → rollback, else safe mode. | Historical for the current delivery line (D-54) | Recovery from bad builds without the owner touching Windows. |
| D-27 | The page is loaded as a plain `file://` URL with no query string. | Active | WebView2 treats `?…` as part of the file name, and a plain path would start pywebview's HTTP server. |
| D-28 | Home shelves are sent as ids and icons as `gnicon:` references fetched once. Status isn't polled while a game is in front. | Active | Performance (milestone 22). |
| D-29 | Splitting `web/app.js` (about 2,000 lines, with long `modal.kind` if-chains) into modules or a dialog registry. | Deferred | Recommended by the review. Postponed until milestones 18–39 are validated on the TV, so a big refactor doesn't mix with first-time testing. |

## Features

| ID | Decision | Status | Reason |
|---|---|---|---|
| D-30 | Non-Xbox controllers are read through SDL3 3.4.20, downloaded by CI, checksum-checked and bundled. Xbox types are skipped (XInput reads them). SDL is read-only: no enhanced reports, rumble or LED changes. If it fails, GameNow uses XInput only. | Active | DualSense, DualShock 4 and Switch Pro work without Steam, and games and Steam see unchanged pads. |
| D-31 | Steam Controller support goes through Steam Input → XInput; there's no direct driver. | Active | Steam already provides it. |
| D-32 | Swap A/B applies only to GameNow's own navigation, never to games. | Active | It's an accessibility preference for the launcher. |
| D-33 | Wi-Fi uses `netsh wlan` (parsed by the shape of each value, so it works with translated labels) plus a best-effort `WlanScan`. New networks are added as a profile XML in a private temp folder, deleted at once. Network names and passwords are never logged. | Active | Simpler than driving WlanConnect through ctypes, and the same result as Windows' own menu. Enterprise and WEP networks are refused and sent to Windows settings. |
| D-34 | Bluetooth: GameNow lists paired devices (Win32 Bluetooth API, read-only). Pairing happens in Windows' own page, opened with the controller as a mouse. | Active | Pairing in-app needs WinRT (D-12) and PIN dialogs. |
| D-35 | A resolution change is on trial (not saved to the registry) and reverts after 15 s unless kept. | Active | A mode the TV can't show must never leave a black screen. |
| D-36 | Screenshots use Win+PrtScn, not Game Bar's shortcut. | Active | Game Bar may be disabled, while Win+PrtScn always saves to Pictures\Screenshots. Game Bar clips are still listed. |
| D-37 | The page refers to captures, notifications and switch targets by number or id, never by path or handle, and Python re-checks each one. | Active | The page must not be able to open arbitrary files or windows. |
| D-38 | Switching profile restarts GameNow (through the supervisor; directly when unsupervised) instead of hot-swapping state. | Historical for the current delivery line (D-54) | It can't leak state between profiles, and it reuses the restart path. |
| D-39 | Profiles: config, play history and Plex link are per profile. Art, the SteamGridDB key, remote pairing, the Steam store cache, website sign-ins and update/rollback data are shared (`profiles.data_dir`). | Active | Each person's Continue Watching is their own; machine-level data stays single. |
| D-40 | YouTube opens youtube.com/tv in Edge with a TV user agent, or the regular site inside GameNow (a setting, and automatic when Edge is missing). | Active | The TV interface suits a controller, but it's fragile. |
| D-41 | Plex playback uses Plex's web player in a GameNow window, signed in by handing over the token. | Active | Plex HTPC has no documented deep link. |
| D-42 | Media controls are sent as Windows media keys. | Active | Windows routes them to the current media session without WinRT. |
| D-43 | Code signing. | Deferred | It needs a certificate, a key-custody decision and permission for CI to use the key. |

## Interface (GameNow Obsidian redesign)

| ID | Decision | Status | Reason |
|---|---|---|---|
| D-44 | The interface is restyled ("GameNow Obsidian") on the existing HTML/CSS/JS front end. There is no new framework (no React or Electron) and no back-end rewrite. | Active | The owner's brief: a glow-up with the same functionality and architecture. |
| D-45 | Obsidian is the sole interface; Light is an optional palette. Legacy dark/Classic preferences fall back to Obsidian. | Active (updated by owner) | The owner chose Obsidian only; maintain one layout. |
| D-46 | The left rail is replaced by section tabs across the top. LB/RB still switch; Up from the first row reaches the tabs; Left on the first tile no longer leaves the row. | Active | Matches the owner's mockups and modern console layouts. |
| D-47 | Settings are grouped rows (Appearance, Accessibility, Controller, Network and devices, Apps and media, Profile and system), ordered by group, with a detail panel. Settings rows can no longer be rearranged with Move; Utilities still can. | Partially superseded by D-55 | The brief asks for meaningful groups. User ordering conflicts with fixed groups. |
| D-48 | The background uses only artwork already on the PC (the item's `hero`) and the item's existing colour for the glow. There is no image analysis, no new downloads and no full-screen blur. Settings → Dynamic background turns it off. | Active | Brief: no new network requests or expensive effects. Colours are already curated per item. |
| D-49 | App logos (`stock/` art) always sit on a dark tile, in every theme. | Active | The logos are made for dark backgrounds. On Light they washed out. |
| D-50 | The Control Centre is the modernised right-hand panel (the owner's first mockup) in the existing quick-menu window. A bottom dock that opens panels was not built. | Superseded by D-56 | The owner chose the panel. A dock needs the quick-menu window moved and resized over games, which the brief says to treat as a separate approved change. |
| D-51 | Cycle controls in the Control Centre (refresh rate, resolution, sound output) step forward with A. Left/right move between tiles. | Active | A two-column grid needs left/right for movement. The choices wrap round, so nothing is out of reach. |
| D-52 | Controller glyphs are monochrome. A PlayStation glyph set exists and is chosen by `data.padStyle`, which the back end does not send yet. | Active | Brief: prepare PlayStation glyphs without building controller identification in this task. |
| D-53 | Games uses a portrait grid and controller toolbar; sorting/filtering is a session-only projection of the saved library. Move is limited to unfiltered My order. Apps use square tiles. | Active | Fast browsing with no new backend or duplicated ordering state. |

## Isolated delivery and playtest decisions

| ID | Decision | Status | Reason |
|---|---|---|---|
| D-54 | Deliver only from `ui-obsidian-chatgpt` through the isolated executable and preview prerelease workflow (naming in D-62). Preserve the separate data directory, mutex and co-running preflight. Startup, shell, supervisor, updater, phone remote and profile-switch integration remain disabled on the current delivery line. | Active | Protect separate installs and allow manual owner playtesting. Interactive system capabilities follow their existing checks. |
| D-55 | Utilities uses fixed Game library, Artwork & captures, and System & activity groups, with five columns maximum, vertical navigation and distinct action icons. Supersedes the Utilities ordering portion of D-47. | Active | Shorter, predictable controller paths. |
| D-56 | Prism renders inline and in a bottom-docked fallback window. Confirmed Exit GameNow replaces Desktop in Prism Power and shares the complete shutdown routine. Supersedes D-50. | Active | Let the owner relaunch immediately and preserve unrelated apps. |
| D-57 | Saved category and display alias are user choices keyed by stable item ID. Effective category controls tab placement. Alias changes leave launch and artwork identity intact. | Active | Organize and label shortcuts without losing metadata. |
| D-58 | Installation detection annotates the saved library. Automatic store import is opt-in per profile and manual import stays available. Offline shortcuts retain their favourites and history. | Active | Preserve owner-curated entries and distinguish detection from deletion. |
| D-59 | TV readability and predictable focus are acceptance requirements. Validate at actual couch distance with the owner and retain keyboard access, high contrast, larger text and reduced motion. | Active | Browser rendering alone cannot validate the living room experience. |
| D-60 | GameNow remains the parent brand and repository name. GameNow - Obsidian is the unified Windows product. GameNow - Delta is a possible future mobile companion outside active development. Model names identify collaborators and historical builds. | Approved, implementation pending | Unify product identity while keeping the current executable, app data, safeguards and release identifiers intact until separately authorized work. Delivery remains on `ui-obsidian-chatgpt`. |
| D-61 | Run pre-merge Windows validation in a dedicated `pull_request` workflow on `ui-obsidian-chatgpt`, including docs-only PRs. Require the stable `Obsidian Windows Validation` check from GitHub Actions with strict up-to-date validation. Use GitHub-hosted Windows and read-only permissions. | Active (ruleset 29310022) | Exercise the current test suites before integration while preserving existing delivery and release controls. See VALIDATION.md for check source and review safeguards. |
| D-62 | New preview releases use GameNow Obsidian Preview, `GameNow-Obsidian-Preview.exe` and `obsidian-preview-` tags. Earlier tags and assets are preserved. | Approved | Brand the product without crediting a single collaborator or changing branch, storage or release controls. |
| D-63 | Podcasts play in GameNow's own player: an `<audio>` element in the launcher page, controlled through a session id that Python issues and rechecks. The page never receives a feed or audio address; it plays a random-token loopback URL from `podcast_audio.AudioRelay`. Prism podcast commands never fall back to Windows media keys and never change the Windows or game volume (`podcast_volume` is the player's own). | Active (issue #23), Windows playtest pending | Keeps audio running behind games without a helper process (prior art: build-83 `a5e515a`), while keeping untrusted addresses and global media controls out of the bridge. |
| D-64 | Podcast feeds, OPML files, artwork and audio are untrusted. `safefetch` allows only http(s) URLs without credentials, resolves each hop and requires every address to be public, connects to the checked address (no DNS rebinding), follows at most four checked redirects, and caps time and size. Documents with a DOCTYPE or entity declaration are refused. Only pictures whose bytes are JPEG, PNG, GIF or WebP are cached and shown. | Active (issue #23) | Issue #23 requires bounded parsing and fetches and blocked private destinations. Standard library only (D-11). |
| D-65 | First podcast slice: public RSS feeds and a one-time OPML import only. No Pocket Casts sign-in, private endpoints, tokens, Up Next or phone progress sync, and no change to the WebView2 autoplay policy. If controller-started playback is refused on Windows, the player reports it (log line and on-screen message) and the owner decides the next step. | Active (issue #23) | Scope set by issue #23. The owner earlier accepted the unofficial Pocket Casts API; that is a possible later provider behind the same provider-neutral cards, session and Prism contract. |
| D-67 | After a confirmed Steam handoff, GameNow stays shown behind the game (full screen, not always-on-top, never foreground) instead of hiding, with a still backdrop that ignores input. The exit decision stays the RunWatch one. On return GameNow takes focus only over itself, the desktop/taskbar, a window that already existed at the handoff (Steam's library), or an empty foreground that lasts 1 s. Once the game window has stayed gone for two samples, GameNow may already become the active window (never always-on-top, page input still blocked) under the same rule without the 1 s settle, so Windows hides the taskbar; it then calls `AllowSetForegroundWindow(ASFW_ANY)` and follows a game window that reappears. A window that appeared during play, or one whose class can't be read, keeps GameNow ready underneath (controller still not routed to it) until that changes or the player recalls GameNow. Other launch types keep the native hide. | Active (#24 Stage A), Windows playtest pending | Covers the desktop gap without guessing when a game has ended. The owner chose the "windows open before play" rule so Steam's library window cannot strand GameNow underneath after every quit, while new prompts stay reachable. Stage B (faster return on a verified exit) is a separate decision. |
| D-66 | Keep final delivery approval with the owner via the mobile approval workflow. Track CI eligibility, review, owner approval and technical enforcement as distinct states. | Active policy, live validation and owner-only enforcement pending | A test notification and a prior manual merge provide evidence for individual steps. Live PR evidence is required for the end-to-end result. |
| D-68 | After a Steam launch time limit, GameNow stays lowered (not always-on-top) while it still watches the launch, even if it is in front, because Steam may start the game a moment after a prompt is answered. The page takes controller input only while GameNow's own process is positively in front (an empty or unreadable foreground doesn't count), and after that only once every button is released. If the game's window comes to the front, GameNow steps aside into the normal running state. If Steam reported the game and it stopped, GameNow returns. If Steam never reported it and the watch runs out, nothing is forced: GameNow goes back on top once it is positively in front, and Ctrl+Alt+G or the quick menu's Back to GameNow bring it forward at any time. | Active (issue #33), Windows playtest pending | The limit fired over Steam's own launch prompt (Hades' DirectX picker). Two reviews of PR #34 asked for positive focus evidence, a working return after a late launch, and no forced focus without a reliable cancel signal. Same rule as D-67 in PR #29: GameNow stays under new windows such as prompts. (D-67 is taken by PR #29.) |
