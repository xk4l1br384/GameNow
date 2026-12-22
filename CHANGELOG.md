# Changelog

## Unreleased - intro video (pending merge)

- The owner's Obsidian intro video (`web/intro.mp4`, 10 s, used as provided) plays full screen on Obsidian's first start, then not again unless Settings → **Intro video every start** is on (D-92). Any button skips it. If it cannot play, the normal start screen shows instead. Reduce motion stops the one-time play; Every start still plays it.

## Unreleased - merged 2026-12-16/17

- #72 Orbit controls: LT/RT filters (Most played default, A to Z, Favourites, Colour), LB/RB tab switching, Start tap vs 2 s hold, auto-hiding tip (D-88).
- #73 Obsidian Brutalist logo and icon picker in Settings > Appearance (D-89).
- #74 Fixed the brand modal staying stuck after a successful save.
- #75, #79 Orbit Control Centre and Menu hints moved to the bottom left, with corrected spacing.
- #76 Read-only Steam owned catalog with DPAPI-protected credentials and an "Owned on Steam" library filter.
- #77 Short-lived, single-use LAN QR setup for Steam credentials, kept alongside manual entry.
- #78 Cover art for owned Steam games and a confirmed install handoff to the Steam client.
- #80 Inactive layout roots are hidden so the Classic or Spines header no longer shows through Orbit home.

## Unreleased - pending merge

- The boot screen now shows the owner's 4A Precision artwork (`web/boot-logo.jpg`) full screen in place of the drawn ring and lockup (D-91). The Logo & Icon setting still changes the top bar and page icon. A custom `boot.mp4` still replaces it.
- #55 Separate portrait, wide and hero artwork plus the SteamGridDB artwork picker (D-87).

## Unreleased (Steam phone setup, merged in #77)

- Added a short-lived, single-use local QR setup for Steam Library, retaining manual entry and the existing protected credential store.


Current delivery entries are newest first. Historical release names are retained for traceability. Record completed milestones under Unreleased. When released, record the exact delivery commit, CI run and prerelease.

## Unreleased

- Separate portrait, wide Home, and hero artwork plus an in-app SteamGridDB artwork picker (`X` → **Change artwork**). SteamGridDB fetching now downloads three distinct highest-resolution assets per tile instead of one square grid: `2:3` portrait covers (`600×900` preferred) for the **Games** grid, landscape capsules (`920×430` preferred, or Steam's `header.jpg`) for **Home** cards so Home tiles no longer duplicate the hero backdrop behind them, and highest-resolution heroes (`3840×1240` / `1920×620`) for the background. Existing installs with older automatic non-portrait Games covers (`schema < 2` and `width >= height`) automatically upgrade their `grid` slot to a verified `2:3` portrait when a SteamGridDB key is configured and online, without touching `wide`, `hero`, or manual picks (preserving existing art if offline or no portrait exists). From any eligible tile's `X` **Options** menu, **Change artwork** opens a controller-navigable SteamGridDB picker with `LB`/`RB` tabs for **Games cover (2:3)**, **Home card (Wide)**, and **Hero backdrop**, resolution badges, full-resolution apply (`A`), and per-slot reset (`Y`); shared ownership metadata (`art\artwork_meta.json`) and per-slot generations protect custom picks across profiles and in-flight refreshes. Decision D-87.


- New **Obsidian Brutalist** logo lockups and icon marks plus **Settings → Appearance → Logo & Icon** picker (D-89). Replaces the legacy marks across Classic, Orbit, Spines, the boot screen, and page icon with crisp theme-aware vector SVGs of the 8-segment Obsidian ring: four logo styles (**Precision**, **Plate**, **Tokyo Masthead**, **Compact**) and four square icon styles (**Obsidian Ring**, **Signal Plate**, **Archival Core**, **Target Reticle**). Move with the D-pad to preview live, press `A` to keep, or `B` to cancel. Pure validation in `gamenow/brandprefs.py`; rendering in `gamenow/web/brand.js` and `brand.css`; tests in `tests/test_brand.py` and `tests/js/brand.test.js`.

- **Obsidian Orbit controls** (D-88, from the owner's TV playtest): **LT** and **RT** now change the filter, in the order **Most played** (now the default), **A to Z**, **Favourites** (shown only while you have a favourite; shows just your favourites) and **Colour**. If you unfavourite your last favourite while on Favourites, Orbit goes back to Most played. **LB** and **RB** switch tabs (Home, Games, Media & Apps, Utilities, Settings) as on Classic, except while the dial is open. **Start** opens the Control Centre; **hold Start for two seconds** for Orbit's dial, and tap Start or press B to close it. The tip at the bottom left fades after seven seconds and hides when **X** shows details, so they no longer overlap. `gamenow/navinput.py` (`StartHold`), `services/inputloop.py`, `web/orbitcore.js`, `web/orbit.js`, `web/orbit.css`, `web/app.js`; tests in `tests/test_layouts.py`, `tests/js/orbitcore.test.js` and `tests/js/layouts.test.js`. Not yet tried on Windows with a controller.

- Fixed a race between launching a game and restarting to install an update. If launch preparation is already in progress, the updater waits. Once a restart is reserved, a new game launch is declined.

- Obsidian Orbit follows the **Night Shift** and **Signal Run** themes: its room, text, lines and focus ring take the theme's colours, and the current arrangement is outlined in the theme's accent. High contrast still wins. `gamenow/web/orbit.css` (D-85).
- New Home layout, **Spines**, in **Settings → Layout** (after Orbit; Classic stays the default). Home becomes one shelf of narrow spines: **Playing** (the game GameNow started, while it runs), **Recent**, **A to Z** (every game, with letter markers), **Apps**, **Utilities** and **Settings**. The selected spine opens wide to show its art and logo; a strip of colour bars at the top shows the sections and where you are. Left and right move along the shelf, LB and RB (or up and down) jump a section, **Y** jumps to a letter, **X** opens the game's options, **View** goes to Settings and back, **B** goes back to the start, and **Start** opens the Control Centre, which drops from the top. It takes the colours of whichever theme you pick, and works with High contrast, Larger text and Reduce motion. Decision D-86; `gamenow/web/spines.js`, `spinesview.js`, `spines.css`; tests in `tests/js/spines.test.js`, `tests/js/spinesview.test.js` and `tests/test_layouts.py`. Not yet tried on Windows or checked in a browser.

- **Obsidian Orbit**, a new look for Home: choose it in **Settings → Layout** (first under Appearance); Classic stays the default. Every game sits on one round field: the middle is now, and the further out a game is, the longer since you played it. Move the lens with the left stick or step with the D-pad; LB and RB arrange the circle by cover colour, A to Z or hours played; A plays, X shows details, Y favourites, View opens options, B goes back to the middle. Start opens a dial with Back to game, Search, Media & Apps, Wi-Fi and Bluetooth, the Control Centre, Settings, Utilities and All games. Follows Light, High contrast, Text size, Reduce motion and Light on resources. Decision D-85; spec `docs/design/orbit.md`; `gamenow/layouts.py`, `gamenow/services/layoutsvc.py`, `gamenow/web/layouts.js`, `orbitcore.js`, `orbit.js`, `orbit.css`; tests in `tests/test_layouts.py`, `tests/js/layouts.test.js` and `tests/js/orbitcore.test.js`.
- **Settings → Appearance → Theme** now offers Obsidian, Light, Night Shift and Signal Run. Move to preview, A to keep, B to cancel. New themes change colour tokens, not layouts or brand assets. Existing settings and the selected theme are retained on upgrade.

- **Update & Restart** confirms the build and release file shown when the dialog opens. If that offer changes while the dialog is open, check again and confirm the new offer.

- Clock options in **Settings → Clock** (Appearance). Press A, then use up and down to pick a row and left or right to change it: **Time format** (Automatic, 12-hour or 24-hour), **Show the date** (Off, the day, or the day and date) and **Clock size** (Normal or Large). The choices apply to the clock at the top right, the dim screen and the screensaver. Nothing changes until you pick something: the defaults are the old clock. Decision D-84; `gamenow/clockprefs.py`, `gamenow/web/clockfmt.js`; tests in `tests/test_clock.py`, `tests/js/clockfmt.test.js` and `tests/js/preview.test.js`.

- New **Settings → Light on resources** switch, first in Appearance, for a smaller PC like the mini PC (ConsolePC plan, Round 1). On turns off the heavier effects together: moving and zooming backgrounds (Reduce motion on), Dynamic background, the startup animation, the artwork screensaver (Idle screen becomes Dim) and the focus glow. Off puts each one back as it was, unless you changed it yourself while the switch was on. The five settings keep their own cards. Pure logic in `gamenow/lightres.py`, D-83, tests in `tests/test_lightres.py` and `tests/js/preview.test.js`.

- When GameNow cannot save a library addition, the form or import checklist stays open for a retry. Failed additions stay out of the library, and failed store restores leave existing entries hidden.

- Retry no longer starts a second copy of a game outside Steam ([#42](https://github.com/xk4l1br384/GameNow/issues/42) follow-up from Gemini's PR #50 review). When a game was running but its window never came forward, the "isn't showing" prompt's **Retry** started the game again, so two copies could run, and if GameNow then found a window it hid itself the old way, so the desktop showed when the game closed. Now Retry (and choosing the same tile again after Back) keeps watching the copy that is already running: the launch screen comes back with a fresh 25 s limit, the game's window is brought forward straight away if it is behind GameNow, and GameNow stays behind it once it shows. If nothing from the first try was ever seen running, Retry starts it again as before. Picking a program or Epic/GOG game that is already running also uses the launch screen and stays behind it instead of hiding (D-82). `services/session.py` `_resume_unconfirmed`, `_switch_to_running`; `launcher.RunWatch.restart`.

- Fixed GameNow freezing for good after **Back to GameNow** in the Control Centre over a running app (owner report on Preview build 39, VacuumTube open in a window; the log ends at the Control Centre's `home` and Windows later ended GameNow as hung). Two changes. GameNow's always-on-top state is now changed with an asynchronous `SetWindowPos` (`system.set_topmost`, used by `SessionMixin._set_on_top`) instead of pywebview's `on_top` setter, which sets WinForms' `TopMost` from a worker thread and waits for the window's thread while holding Python's lock, so the two could wait on each other. And Back to GameNow, Close and Force close no longer restore GameNow from the menu's own thread; they hand the return to the controller loop through its recall signal, so it can't race the loop's own return. If the controller loop ever stops for 30 seconds, every thread's stack is written to `gamenow.log` (`log.arm_hang_dump`, standard-library `faulthandler`). Not yet tried on Windows.

- Auto-hide the mouse cursor inside GameNow's launcher and Prism Control Centre (`gamenow/web/cursor.js`, `prism.css`). Starts hidden on boot, hides immediately on controller input or game return (`restored`), ignores initial/same-coordinate synthetic `mousemove` jitter (`< 4 px`), and reveals immediately on deliberate mouse movement, click, or scroll wheel before auto-hiding again after 2 s of pointer inactivity. Not yet tried on Windows.

- Choose a game folder with the controller instead of typing it. In **Utilities → Scan folder** and **Utilities → Add game → Non-Steam game → Scan a folder**, A on the folder box now opens a folder tree: your drives, with ▸ on folders that can open. Right opens a folder (it drops down underneath, indented), Left closes it or goes up, A uses the selected folder, LT/RT page, Y types a path with the on-screen keyboard instead, and B goes back. X on the folder box still opens the keyboard. A new **Settings → Game drive** card (A cycles Not set, then each local drive) picks the drive the tree opens on, already open; if you've scanned a folder on that drive before, the tree opens down to it. Network drives, CD/DVD drives, links, junctions and hidden or system folders aren't shown. The page only sends back numbers that Python gave it, and Python checks each folder again before listing or using it. Decision D-81. Not yet tried on Windows or in a browser.

- Fixed simultaneous dual controller input and focus misclassification when launching programs outside GameNow (`own_pids()` restricted via strict allowlist for foreground authority with separate conservative Close protection; coherent fail-closed identity snapshot, verified host launcher/menu HWND, and live refreshed WebView2 identity checks including covered return with post-lookup foreground reconfirmation; per-tick input gating during deferred launch state; recipient-first mapper synchronization; uninterrupted splash cancellation and watch polling; ordinary nav blocked while launch preparation is in flight; first-frame transition consumption when returning from hidden, website, menu, splash, prep, or deferred states plus neutral-control hold across all buttons, both sticks, and both triggers; explicit pending deferred local exit with post-exit continuous `BLANK_SETTLE` settling and post-handle-resolution foreground validation staying underneath foreign prompts; Quick Menu Switch/Close restored and hardened with lock-protected one-use action-bound tokens, pending-action tracking blocking refresh rearming and concurrent dispatch, synchronous generation retirement in `on_launcher_closing()` as well as every close/shutdown path, positive `pid_matches`/`window_pid` checks before Close/Force close/4 s escalation, permanent stop on first window/identity loss, `kill_tree` start-time re-check, shutdown re-checks inside an already-running close worker and its 4 s wait, and redacted window-title logs; the post-exit blank interval now starts only at the first blank observed after exit detection and is reset by prompts or unreadable reads between watch polls, success logging is deferred until after the return transition, and recall after a pending exit selects the origin tile once; the blank interval starts only at a per-frame observation that shares one foreground read with page-input coverage, explicit and automatic returns claim the pending return exactly once, dismissing the Quick Menu while GameNow is lowered no longer raises it over a prompt, the closing native menu never counts as GameNow being in front, menu time never counts toward a blank, Back to GameNow is serialized through the input loop, a rejected frame never lets the controller mapper drive GameNow, and a button held through menu dismissal is not a fresh press for the app underneath, nor does it later produce an unmatched button-up). Decision D-79. Not yet tried on Windows.

- Added optional fullscreen VacuumTube player support under **Settings → YouTube** (`TV interface (Edge)`, `Website`, or `VacuumTube (optional)`) on the existing `stock-youtube` tile. Uses strict `realpath(..., strict=True)` so OS resolution failures fail closed alongside non-local/unknown drives and non-`VacuumTube.exe` link targets while allowing apostrophes in local paths, launches with canonical `[path, "--fullscreen"]`, separates startup discovery from covered-lifetime tracking (carrying over pre-handoff play time) so lingering Electron helpers cannot hold the cover forever, enforces bounded retry cadence on both empty misses and exceptions while guarding `top_windows()` errors, switches to unambiguous already-running instances under the lowered cover after finishing handle/identity lookups and reconfirming target owner, foreground pair, launch state, token, and shutdown immediately prior to raising, forces native controller mode (`OFF`) and hides the inert X-menu/Quick Menu mode cycle, reserves launch attempts atomically without disturbing another active session's return tile until launch/web admission succeeds, preserves last browser preference in `youtube_tv`, keeps `PageApi`/`MenuApi` unchanged, and presents a controller-first 3-choice recovery prompt (**Set up VacuumTube**, **Open in browser**, **Back**) with mandatory attempt tokens, immediate Hide/Remove invalidation, honest feedback if another app is active, and no silent browser fallback. Decision D-80. Not yet tried on Windows.

- Home and Games tweaks after the owner's build 35 test. Home's cards are larger and a little taller (about 324 by 202 at 1080p, was 284 by 160), with bigger icons inside Surprise me, All Games and icon-only cards; Media & Apps keeps its size. The Games tab now shows the selected game's artwork behind the library, as Home does, once the selection rests for about a fifth of a second, so holding the D-pad doesn't load every picture; it follows the Dynamic background setting and High contrast as before. The shelf counter (1/7 with its dots) on Home and Media & Apps moves from the right edge to the left, in its own strip so cards never slide under it; shelf titles still line up with the hero. Decision D-78. Not yet tried on Windows.

- Home's new look (Home Option B, part 2). Home now shows one shelf at a time under a taller hero: the hero takes the rest of the screen, so the title and buttons sit just above the shelf with room for the artwork above them, and it gets shorter with Larger text or a small window instead of cutting anything off. A quiet line under the shelf names the next one ("▼ Next: Favorites") and disappears on the last shelf; it is never selectable. On the dark theme, icon cards, Surprise me, All Games and initials cards are dark slate tiles with a faint glow in their colour instead of flat coloured fills, and All Games has a grid icon. A soft dark shade sits behind the hero text and under the top bar, and bright brand logos such as Plex sit in a dark vignette, so text stays readable over bright artwork. Light and high contrast keep their own tiles. Media & Apps is unchanged. Decision D-77. Not yet tried on Windows or checked in a browser.

- Home leads with one main row (Home Option B, part 1). Once you've played anything, Home no longer shows a separate Your Games shelf under Jump Back In: Jump Back In is the main row, and it ends with **Surprise me** (when you have two or more games) and a new **All Games** card that opens the Games tab. B from there comes back to Home on the All Games card. Before anything has been played, Your Games is the main row and ends the same way; a library with only emulator games gets a short **Browse Games** row holding just those two cards. Couch Co-op, Plex and Watchlist now sit below the main row instead of above it, and the main row is found by its name rather than by being first, so Surprise me no longer lands on whichever shelf happens to be on top. The rest of Home (Favorites, Movies & TV, Music, Apps and the other shelves) is unchanged, and so is the look: the larger hero and darker cards from the proposal are a separate change. Decision D-76. Not yet tried on Windows.

- Add a non-Steam game straight to Games and Home → Your Games from Utilities → Add game ([#41](https://github.com/xk4l1br384/GameNow/issues/41)). Review its executable and display name before saving. Steam, program and website shortcuts remain available.

- Games outside Steam no longer hide GameNow at the 25-second limit ([#42](https://github.com/xk4l1br384/GameNow/issues/42), first fix). When GameNow can't confirm the game's own window, it used to hide itself at 25 s, so quitting the game showed the desktop, taskbar and Explorer until GameNow came back. Now GameNow clears the launch screen and stays open underneath, not always-on-top, still watching the game: when the game closes you see GameNow and the same tile, as for a confirmed game. It takes no focus while the game, a dialog or any other window is in front, and the controller stays with the game (its mouse or keyboard mode still applies). If GameNow itself is in front at 25 s (the game's window never came forward), a prompt says the game isn't showing and offers Retry or Back. A game that quits just before 25 s (still in the 4 s exit wait) gets no failure prompt and no nudge, just the normal return. Back on the launch screen now clears it and stays in GameNow without hiding (it never closes the game), and Back is ignored while another window is in front, because that press belongs to the game. `gamenow.log` gets change-only lines on why the game's window wasn't confirmed, what the nudge did, the started process, and what was in front when the window went; no window titles, paths or arguments. Steam, Store apps, websites and switching to a running app are unchanged. Decision D-75. Not yet tried on Windows.

- Quicker return after quitting a Steam game ([#24](https://github.com/xk4l1br384/GameNow/issues/24), Stage B). GameNow used to wait a fixed 4 s after the last sign of the game before the library was usable again; the owner measured about 6.5 s from the Hades window closing to GameNow having focus. Now, once every check agrees on two samples in a row (about a quarter of a second apart), GameNow comes back without that wait: the game's window is gone, the exact process GameNow saw at the handoff has ended (checked by its start time, so a reused process number doesn't count), Steam no longer reports the game as running, no readable process runs from the game's install folder, and GameNow or the desktop is in front. Anything uncertain keeps the old wait: a window that is only hidden or minimised, a process or Steam value that can't be read, an unknown install folder, a game that starts again from its folder, or any other window in front (a Steam prompt, Steam's library, a dialog). Steam usually clears its running flag about 2 s after the game window closes, so expect the tile back roughly 2.5 s after quitting instead of about 6.5 s. Games outside Steam keep their exit wait (D-72). Decision D-74. Not yet tried on Windows.

- Tab switching is quicker ([#35](https://github.com/xk4l1br384/GameNow/issues/35)). Every LB/RB press used to throw away the tab you were leaving and build the next one from scratch: every Games card was made again and its cover loaded again (they popped in a moment after the tab appeared), Home and Media rebuilt every shelf, and Home slid down from its first shelf. Each tab now keeps the cards it built while another tab shows, so going back puts the same cards, with their covers already loaded, back at once; a tab is only rebuilt when its contents changed or the window size changed. Coming back to Home or Media shows the current shelf straight away, and the hero's entrance animation no longer makes the page lay out the old tab once more before it goes. LB/RB still act when the button is let go, so View + LB + RB can open Control Centre without switching tabs. Not yet timed on the mini PC; D-73.

- Top tabs wrap with LB/RB; Games filters move to the left with larger labels and the Y Search shortcut stays visible. Media and Apps share a top tab; Move on the Apps shelf swaps the visible shortcuts without changing the positions of media shortcuts. See #35 / PR #40.

- A mouse click wakes the screensaver ([#45](https://github.com/xk4l1br384/GameNow/issues/45)). One click on the artwork screensaver or the dark screen now brings the launcher back, like a key or a controller button already did. The waking click does nothing else: the tile under the pointer isn't launched, the selection stays where it was, and a second click within 0.4 s (a double click) is dropped. Moving the mouse still only resets the idle timer.

- Games outside Steam keep GameNow visible during recognized launch and exit handoffs ([#42](https://github.com/xk4l1br384/GameNow/issues/42)). For a program shortcut or an Epic or GOG game with a known folder, the launch screen now stays up (no longer always-on-top, so the game's own dialogs can show above it) until the game's own window is in front for two checks in a row. GameNow then stays open behind the game, and restores the same tile after exit. For non-Steam, automatic focus waits for RunWatch, confirmed exit of the game-window process and a safe foreground. If exit cannot be confirmed after five more seconds, the library is restored underneath without taking focus. A temporary fullscreen window change does not trigger an early return. Another window coming to the front (Explorer, a stub launcher, a console) or the process merely running no longer hides GameNow. A game counts as the program itself or anything started from its folder after launch, so a launcher stub's game is recognised. If GameNow is still the active window 2.5 s after the game starts, it brings the game's window forward. Back and the 25-second limit still step aside as before, and a program that closes before its window appears returns to the library. Steam games, Big Picture, Store apps, websites and switching to an already running app are unchanged. The quit still takes the usual 4 s grace before the library is usable. Decision D-72. Physical Windows/controller playtest pending.

- In-app updates from GitHub releases ([#22](https://github.com/xk4l1br384/GameNow/issues/22)). **Update GameNow** and **Update channel** now sit at the top of Settings. Stable (the default) gets full releases; Preview (opt-in) gets pre-releases and any newer full release. GameNow checks quietly once after Home opens and every 12 hours, or when you ask, and switching channel clears any offer and checks again. A new build is only announced ("New update available"); **Update & Restart** asks first, downloads it inside GameNow with progress (it can be cancelled), checks it against the release's SHA256.txt, waits for a game GameNow started to close (it keeps following the game after you return to Home, and waits when it can't tell), then restarts quickly into the new build. A small helper keeps the old exe until the new build's Home has loaded; if it doesn't within two minutes, the old build is put back and that build is skipped. Build numbers rise in one sequence across both channels, so GameNow never downgrades. There are no signing keys: a release on this repository is trusted as it is. The download is marked as coming from the internet and the new build starts through Windows, so SmartScreen checks it as it would a browser download. Pull requests also build four disposable test packages with their own data folders. The build workflow's release tag now carries the build number (`obsidian-preview-b<build>-<sha7>`). Builds up to 25 need the first updater build installed by hand. Decision D-71. Not yet tried on Windows or with a controller.

- Build number under the GameNow logo ([#32](https://github.com/xk4l1br384/GameNow/issues/32)). The top-left corner now shows one small line such as "Build 142 · Dec 12, 2026, 10:40 AM EST": the preview workflow's run number and the time this package was built, in your local time with the zone. Both come from the stamp CI writes into the package, so they stay the same offline and after a restart. A source run says "Development build"; a missing or malformed stamp leaves that part out instead of guessing. The stamp is not a focus target. The preview workflow now stamps the run number and UTC build time (it stamped 0 before), puts the build number in the release notes, and the packaged self-test fails if the stamp is incomplete and writes it to `self-test.json` as `buildInfo`. Decision D-70.

- Escape on the GameNow screen ([#28](https://github.com/xk4l1br384/GameNow/issues/28)): tap and let go to open the Control Centre; hold for three seconds to exit GameNow. A bar appears after a moment ("Keep holding Esc to exit GameNow") and fills towards the three seconds. Exit uses the same path as Settings → Exit GameNow (other apps and games keep running; Explorer is started first if GameNow is the shell and Explorer isn't running) and is asked for once. The tap acts on release, keyboard auto-repeat is ignored, and switching away (focus loss) cancels a hold. Inside the Control Centre Escape still goes back or closes it, and in a dialog it still cancels. Backspace stays Back on the main screens (Escape used to be Back there too). Escape pressed in a game or another app never reaches GameNow: no global key hook. Controller buttons are unchanged (Menu still opens the Control Centre). Not yet tried on Windows or WebView2.

- Steam games no longer leave the Windows desktop showing when you quit ([#24](https://github.com/xk4l1br384/GameNow/issues/24), Stage A). Once GameNow confirms the game is in front, it stays open behind it (full screen, not always-on-top, no focus) with a still "Playing <game>" screen that ignores every input, instead of hiding. When the game closes you see GameNow, not the desktop. GameNow still decides that the game has ended the same way as before (Steam's running flag, the install folder and the 4 s grace), so the time until it is usable again is unchanged in this stage. On return it takes focus only over itself, the desktop, or a window that was open before you started playing (for example Steam's library); if a window that appeared during play is in front (such as a Steam prompt), GameNow is ready underneath and comes forward when that window closes or when you recall it. Windows keeps its always-on-top taskbar above a full-screen window that isn't active, so as soon as the game window has been gone for two checks (about half a second) and nothing that appeared during play is in front, GameNow becomes the active window (still not always-on-top, input still blocked) and Windows puts the taskbar behind it; it then lets any app take the front back, and follows the game if it shows a new window. A timing line in `gamenow.log` records when each exit signal was seen. Podcast audio and Prism's podcast controls keep working. Non-Steam launches are unchanged. Not yet tried on Windows, WebView2 or a controller.

- Fixed a Steam prompt hidden by GameNow ([#33](https://github.com/xk4l1br384/GameNow/issues/33)). When a Steam launch reaches the 25-second limit and GameNow isn't the window in front (for example Hades' DirectX picker is), GameNow shows "Check Steam for a prompt" underneath instead of jumping back on top. Controller presses go to the window in front, never to GameNow's hidden Retry, and the press that closes a prompt is ignored until every button is let go. GameNow keeps watching the launch: if the game starts, GameNow steps aside as for any game and comes back when it quits. It doesn't go back on top while Steam may still start the game. If Steam reported the game and then stopped, GameNow comes back by itself. If Steam never reported it (for example the prompt was cancelled), nothing is forced: use GameNow once it's in front, or the quick menu's Back to GameNow (Ctrl+Alt+G on a keyboard). Found while testing PR #29. Not yet tried on Windows.
- Keep the GameNow launch screen visible during Steam game startup until the selected game has a stable foreground window. Back and timeout leave GameNow visible without closing the game.
- Built-in podcast player (issue #23, first slice). Media → Podcasts lists new and in-progress episodes from public RSS feeds. Import your list once from an OPML export (for example Pocket Casts' "Export podcasts") saved to Downloads, Documents or Desktop. Episodes play inside GameNow, keep going while a game is in front, and resume where you left off. Prism gets a Podcast group: back 10 s, play/pause, forward 30 s (hidden when the stream can't skip), a podcast-only volume and Stop. Podcast commands never use Windows media keys or the Windows/game volume. Artwork is downloaded and checked by GameNow; missing, 404, malformed, oversized or slow pictures show the podcast's initials in the same square, so nothing jumps. Feeds, artwork and audio are fetched only from public internet addresses with bounded size, time and redirects. No Pocket Casts sign-in, private API, Up Next or cross-device sync in this slice. Not yet tried on Windows, WebView2 or a controller.

- Surprise Me skips games whose installation was last reported missing. Games with unknown status stay eligible, and rediscovered games return to the picker.

- Use GameNow Obsidian Preview for new Windows preview builds, including app and release titles, the executable, and new release tags. Preserve earlier downloads, preview data and launch protections.
- Fixed Games grid navigation ([#8](https://github.com/xk4l1br384/GameNow/issues/8)): when the focused portrait row needs scrolling, align it at the top gutter rather than cutting the preceding row in half. Artwork size and navigation order are unchanged.
- Recorded PR #15 integration, mandatory Windows PR validation and the owner-reported mobile approval setup. GN-INFRA-018 tracks live PR validation and owner-only merge enforcement.

- Added a test-only Windows pull request workflow for the authorized Obsidian delivery branch. It runs hash-locked Python and Node test suites under a read-only token and publishes no artifacts or releases.

- Recorded the Phase C communication bridge feasibility findings, dispatch safeguards and remaining validation. Updated the handoff to reflect the merged session procedures and established issue queue.

- Made AGENTS.md authoritative for all coding agents, archived the superseded instructions and added reusable session-start and milestone handoff templates.

- Record the approved GameNow parent brand and GameNow - Obsidian product identity, with application rebranding pending. Document the mandatory context recovery protocol for new sessions.

- Record the unified GameNow product direction, contributor roles and proposed branch structure while preserving the currently authorized delivery line.

- Consolidated the development guide, handoff, architecture and playtest checklist.

- Removed the model badge from the top-left header. The GameNow icon and wordmark, preview data isolation, executable name and release identifiers are unchanged.

## 2026-12-11 — GameNow Obsidian - ChatGPT (published prerelease)

Commit `0e33e949c50d4eeb957d820758a4de40cd51feef`. Windows CI and packaged self-test passed. Physical validation is tracked in VALIDATION.md. [CI](https://github.com/xk4l1br384/GameNow/actions/runs/48695911781) · [Prerelease](https://github.com/xk4l1br384/GameNow/releases/tag/chatgpt-48695911781-0e33e94)

- Confirmed Exit GameNow replaces Desktop in Prism Power and reuses full launcher shutdown.
- Saved categories determine tab placement. X → Rename adds a persistent display alias while retaining the original shortcut identity.
- Utilities uses labeled groups, at most five columns, vertical controller movement and distinct refresh, restore and scan icons.
- Optional per-profile automatic store import defaults to Off. Manual and offline entries, favourites and history remain available.
- The launcher bridge contract pins the intended rename method and the exact surface exposed to the launcher page.

Historical entries below describe their state at the time and are retained for commit and decision references.

## Historical Obsidian redesign notes
- **GameNow Obsidian interface redesign** (`840e4fa`, `8f8cd9b` and the commit that adds this entry): the same features with a new look. See README "Look" and DECISIONS D-44 to D-52.
  - Design tokens in `style.css` that scale from 720p to 4K. Obsidian is the default theme (an existing "dark" setting moves to it once), and Classic and Light remain as variants.
  - Top section tabs replace the left rail. The hero shows facts we already have, with a Play/Launch/Resume button.
  - The background takes on the selected game's art and colour (Settings → Dynamic background turns it off).
  - Cards use 16:9 edge-to-edge art. Utilities use one SVG icon family on neutral surfaces.
  - Settings are grouped rows with a detail panel (rows can no longer be rearranged).
  - The hint bar is context-sensitive, with a PlayStation glyph set ready.
  - Every dialog is restyled with the same tokens.
  - The quick menu becomes the Control Centre panel (`ccgrid.js`, tested), following the launcher's theme and accessibility settings.
  - Fixes found along the way:
    - Text size had no effect in the new stylesheets;
    - the last Settings row sat under the bottom fade;
    - hidden sections kept stale focus, so the A-press feedback went to an invisible card;
    - app logos washed out in Light;
    - the empty library showed its message twice.
- Swap A and B now also swaps the Control Centre's hints (was KNOWN_ISSUES).

## 2026-12-09: documentation
- `4dbb74c` Docs: the independent reviews (Claude's review, ChatGPT's review notes, and Claude's response to it) are saved in `docs/reviews/`, so the finding IDs (GN-, PR-, CG-) can be traced.
- `fe6f6c5` (dated in a later commit, `61be20d`) Docs: a project knowledge and handoff set: `CLAUDE.md`, `AGENTS.md`, `ARCHITECTURE.md`, `ROADMAP.md`, `DECISIONS.md`, `KNOWN_ISSUES.md`, `HANDOFF.md` and this changelog. The README's file table moved to `ARCHITECTURE.md`. No application changes.

## 2026-12-09: review roadmap, milestones 24–39
CI passed for every commit below, and the last one (`61f6588`) passed build and release. None of it has been validated on Windows yet.
- `61f6588` M39: final validation. Adds `VALIDATION.md`, the Windows checklist.
- `1ac95f5` M38: quick menu "Wi-Fi and Bluetooth" opens GameNow's screens.
- `de3aff3` M37: "Recently Added on Plex" Home shelf (`/library/recentlyAdded`; ids `plexr:`).
- `44005f6`: profiles keep shared data (rollback, remote key, store cache) in the shared folder (`profiles.data_dir`).
- `5b62b69` M36: profiles (up to 8; switching restarts; per-profile config and Plex).
- `8976626` M34–35: notification centre (battery low, Steam download finished, screenshot, update). Quick menu Screenshot (Win+PrtScn). Utilities → Captures.
- `a9af5b6` M33: Settings → Bluetooth (paired devices; pairing in Windows' page with the controller as a mouse).
- `0d086b0`: Wi-Fi netsh errors are logged without network names.
- `5587de9` M32: Settings → Wi-Fi (scan, list, join with on-screen-keyboard password; temporary profile XML deleted at once).
- `10d0c4d` M31: Settings → YouTube: TV interface or website; website fallback when Edge is missing.
- `73c2d8a` M30: Utilities → Storage (drives, biggest Steam games, Steam download/update progress).
- `e0aeeca` M29: quick menu Resolution with 15-second auto-revert unless kept.
- `73aaa69` M28: quick menu Media (play/pause, next, previous via media keys).
- `82858d5` M27: quick menu "Switch to" (Alt+Tab-style list of other apps).
- `8dfcc71` M26: accessibility: text size, high contrast, reduce motion, swap A/B.
- `da6332a` M25: "Controller disconnected" banner.
- `d59a1ba` M24: SDL3 for PlayStation, Switch and other pads (pinned 3.4.20, SHA-256 checked, bundled; self-test initialises it).

## 2026-12-09: review roadmap, milestones 18–23
- `d8c4123` M23: `services/library.py` split into cards, artwork, importing, playtime, coop and ambient. `nav.py` and the old `import_steam` were removed.
- `ad28cbf` M22: performance: shelves sent as ids, icons fetched once (`gnicon:`), no status polling while a game is in front.
- `47d5801` M20–21: `GameNowSupervisor.exe` (crash and hang recovery, safe mode, View+Menu escape), safe updates with rollback, `--self-test` in CI.
- `ae509b5` / `8261c01` M19: DPAPI secrets; Plex race fixes (CG-05/06/07); phone-remote hardening (timeouts, connection cap, length checks, home-network only); actions pinned by SHA; least-privilege workflow; hash-locked dependencies.
- `debc00a` M18: data safety: atomic writes, quarantine and restore of a damaged config (GN-01), ordered saves under one lock (GN-03).

## 2026-12-08 to 2026-12-09: phases 1–3, milestones 1–17
- `53f1b8c` M17 Plex Watchlist · `3ea7de3` M16 phone remote · `bc02978` M15 screensaver · `76a1181` M14 couch co-op · `62728e7` M13 picker · `19bc78d` M12 play time and stats.
- `e7f145b` M10 Plex Continue Watching · `0267dfd` M9 RetroArch · `5574bd4` M8 Epic/GOG import · `aa20f82` M7 universal search.
- `fa10abd` M6 hardware controls · `2658960` M5 mouse fallback and on-screen keyboard · `ce27abc` M4 quick settings · `8e95ce4` M3c on-screen keyboard and program picker · `cfd943a` M3b Home shelves · `2b15435` M3a controller mapping and focus stack · `6ab1244` session manager · `c5e8ad7` item registry, providers, config schema 3 · `514f551` `web_app.py` split into services.

## 2026-11-20 to 2026-12-08: foundation
- The initial launcher, then a move to an HTML/CSS front end in pywebview.
- Stock tiles, SteamGridDB artwork, in-app updates from GitHub Releases, a CI exe build.
- Websites in their own window with controller support.
- The quick menu, controller mouse/keyboard modes, the launch screen and the Recent shelf.
- See `git log` before `514f551` for details.

## Historical ChatGPT development notes
- Portrait Games grid, controller toolbar, session-only sorting and favourites, square Apps, favourite markers, stable section selection, cached row rendering, corrected shelf cache, clickable Options and reduced-motion scrolling. Existing backend contracts unchanged.
- Retired Classic palette, retaining Light as a colour variant. Corrected hardcoded Control Centre confirmation wording, reset confirmation when mouse selection changes and ignored repeated Enter confirmation presses.
- Clarified filtered empty-library state, avoided identical tab/hint HTML rewrites, and aligned preview defaults and project docs. Full preview fixtures still need updating.

- Obsidian Home/Settings focus rendering, cinematic shelf proportions and Control Centre focus/confirmation refinement; added submenu identity test. No new dependencies.

- Browser preview: deterministic local sample art, adjustable library size and appearance/accessibility settings. Coalesced resize rendering; Home card proportions remain 16:9.

- Fix stock streaming-logo clipping reported during TV testing. Use explicitly centered image boxes and width-based sizing for wide wordmarks; soften tile brand glow. Browser preview now includes the actual bundled streaming logos.

- Independent ChatGPT build identity; fixed vertical shelf rail with one set of nodes, restrained ambient glow and featured streaming logos. Existing preview data retained; no changes to Claude or production branches.

- Added Media navigation tab as a projection of existing video, music and Plex shelves. Shares Home rendering, vertical indicator and controller navigation; no new APIs or duplicate backend state.

- Reworked Control Centre as a horizontal bottom dock with category panels, retaining existing volume, media and safe action handling. Added geometry and dock grouping tests.
- ChatGPT builds publish tested executables to GitHub Releases as isolated prereleases, not the production latest release.

- Automatic installed-store library sync, metadata retention, manual refresh and local drive/folder candidate scanning. Local games appear in Games; Steam portrait artwork fallback.

- Fix likely lingering process after Exit by closing cached auxiliary WebViews and stopping input. Compact bottom Control Centre, inline telemetry, persistent Hide from library and Remove shortcut from X options; restore hidden items in Utilities.

- Prism: floating dock and anchored popovers in the dashboard, narrower external-game fallback, universal focus rim glow, volume gradient, capability-specific controls and primary focus, detached telemetry. Shared renderer and existing actions.

- Graduate the ChatGPT distribution from restricted system-control preview: enable Network, Power, Display, desktop and application controls, Wi-Fi connection and Bluetooth pairing. Keep existing independent storage, startup/shell/updater/supervisor/remote protections and release channel.

- Add controller-friendly Prism colour palettes, glow strength, background intensity and cover artwork fit settings.

- Fix saved Steam shortcuts disappearing after installed-game scans; retain saved Steam history and show an undetected-installation label while preserving Steam handoff and explicit Hide. Regression tests added; non-Steam offline states remain a follow-up.


## ChatGPT: saved offline library shortcuts
- Keep saved local, Epic and GOG games visible independently of installation detection; show a missing-installation label and fail cleanly for missing direct executables. Add regression coverage for favourites, recents, returning drives and explicit Hide. CI pending.


## ChatGPT: owner playtest fixes
- Replace Desktop with confirmed Exit GameNow in the independent Prism Power panel; reuse the established complete shutdown routine, retaining ordinary distribution's existing desktop escape. Keep game/app processes alive rather than explicitly closing them.
- Route manually classified game shortcuts to Games, other categories to Apps; use effective categories consistently for reordering and remote grouping; retain identities, launch commands and history. Add Python and browser regression checks. Windows verification pending.

- Add Rename to game/app X Options with persistent per-profile display aliases and existing controller keyboard; original name remains available in the form. Reject blank, multiline and oversized names.

- Organize Utilities into grouped five-wide rows with controller vertical navigation, distinct refresh/restore/scan icons and clearer names; retain Surprise me on Home.

## ChatGPT: optional automatic importing

- Added a per-profile **Add new games automatically** switch, off by default. Store scans still update availability. Manual imports, saved shortcuts and their metadata remain available.

- Combined the owner playtest fixes and optional importing in the ChatGPT playtest candidate. Updated the exact launcher bridge contract test for shortcut renaming.


### Unreleased: Steam catalog

- Add opt-in, read-only Steam owned-games browsing with protected credentials and a profile-local cache.
