# Changelog

Newest first. Every push to `ccr-116640f8-8ttxpi` publishes a release tagged `build-<run>-<sha7>`. The commit hashes here identify each change. Add an entry under **Unreleased** with every change, and move it to a dated heading when it is pushed.

## Unreleased
On branch `podcasts`, waiting for the owner's approval.
- Owner test of build 80 (a manual, unreleased CI build of `a5e515a`): signing in, the lists and listening during a game work on the TV PC. Podcast artwork was broken. Fixed in the next commit:
  - Artwork asked for 480 px JPEGs, a size Pocket Casts' image server doesn't have for any podcast (404). It now uses 400 px (`pocketcasts.ART_SIZE`), which every podcast tried has.
  - A picture that still fails shows the podcast's initials (cards), the podcast icon (hero, Control Centre) or nothing (top-bar pill), never a broken image.
  - Pre-existing bug: the page's start-up error handler treated any picture that failed to load as a script failure and wrote "GameNow could not start" over the title (Plex posters could do it too). It now reacts only to script errors.
  - Initials skip symbols ("Signal & Noise" gives "SN", not "S&").
- **Podcasts with Pocket Casts** (DECISIONS D-53 to D-58; README "Podcasts"):
  - Sign in with a code approved on the phone at pocketcasts.com/pair (works with Google sign-in), or with email and password. Tokens are DPAPI-sealed per profile; the password is never kept.
  - A Pocket Casts card in Apps opens a podcasts screen: Up Next, Continue Listening, New Episodes, Your Podcasts (each opens its latest episodes). Home gets a "Podcasts: Up Next" shelf.
  - Episodes play inside GameNow, so they keep going during a game. The top bar shows what's playing, and Windows' media overlay knows it too (MediaSession).
  - The Control Centre gets the podcast's controls (back 10 s, play/pause, forward 30 s) and its own volume, separate from the system volume (`podcast_volume`).
  - Progress is saved to Pocket Casts every minute and on pause. A finished episode is marked played, leaves Up Next, and the next one starts.
  - New: `gamenow/pocketcasts.py`, `services/podcastsvc.py`, and tests `test_pocketcasts.py` and `test_podcasts.py` (32 tests) plus nav and Control Centre JS tests.
  - GameNow's WebView2 may start audio without a click (`--autoplay-policy`). `win.child_env` keeps that setting from programs GameNow starts.

## 2026-12-10: GameNow Obsidian (release "GameNow Obsidian - Claude")
Merged from branch `ui-obsidian` into `ccr-116640f8-8ttxpi` as a fast-forward. Not yet validated on Windows.
- CI: a `Release-Name:` line in the pushed commit's message sets the release title. Tags are unchanged.
- Fix, in the commit after `b891d94`: the first version of that step left the title empty. A second PowerShell `-match` overwrote `$Matches`, so build 78 (`build-78-b891d94`, the same app) has no name. The step now uses a single .NET regex. The fix commit's release (build 79) carries the name "GameNow Obsidian - Claude". This session can't edit existing releases, so build 78 stays unnamed.
- **GameNow Obsidian interface redesign** (`840e4fa`, `8f8cd9b`, `438c3f0` and the release commit): the same features with a new look. See README "Look" and DECISIONS D-44 to D-52.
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

## Obsidian refinement (experimental)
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
