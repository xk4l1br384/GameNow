# Handoff

A snapshot of where development stands, for the next session. Rewrite the **Current state** and **Next steps** sections whenever you stop. The history lives in `CHANGELOG.md`.

_Last updated: 2026-12-09, during the Obsidian interface redesign._

## In flight: the Obsidian redesign (branch `ui-obsidian`)

- **What:** the owner asked for a full interface glow-up ("GameNow Obsidian") with the same features. The brief is summarised in DECISIONS D-44 to D-52. Stages A–F are done and committed on `ui-obsidian`.
- **Why a separate branch:** the owner chose it so half-finished looks never install on the TV. `ui-obsidian` doesn't trigger CI or releases (the workflow builds only `ccr-116640f8-8ttxpi` and `main`).
- **State:**
  - all tests pass (Python and Node, including new `ccgrid` and navigation tests);
  - checked in headless Chromium at four resolutions, three themes, high contrast and larger text, with empty, single-game and large libraries;
  - not seen in WebView2 on the TV.
- **Next:**
  1. Review the follow-up branch `ui-obsidian-chatgpt` and run full tests before merging.
  2. Confirm isolated preview testing or use a safe test machine. Do not run an experimental exe alongside production.
  3. Only with owner approval, merge the reviewed changes into the release branch and watch CI.
  4. Complete the Obsidian and refinement sections of `VALIDATION.md` on the TV.
- **How screenshots were made:** a script serialises real `Api(...).state()` and `menu_state()` output with synthetic art, then a Playwright harness drives the page with `window.gn.onInput` and the menu with `window.ov.onInput`. It is described in CLAUDE.md, "Commands". The harness itself lived in the session scratchpad and is not in the repo.

## Current state (release branch)

- **Branch:** `ccr-116640f8-8ttxpi`, which is also the repo's HEAD branch and the release branch. Working tree clean; everything is pushed.
- **Last application commit:** `61f6588` (milestone 39). CI build and release passed. Then `fe6f6c5` and its follow-up add the documentation set (docs only; each push still publishes a release, by design).
- **Tests:** 462 Python tests (2 skipped on Linux) and 46 Node tests, all passing.
- **Uncommitted or unfinished work:** none. Every milestone in the review roadmap (18–39) is implemented. There are no half-done features or stashed changes.
- **Not yet validated on Windows:** milestones 18–39 (see `KNOWN_ISSUES.md`, first section). The owner was asked to update in-app and work through `VALIDATION.md`. No results have come back yet.

## What the owner wants

- A PS5-like experience on a Windows PC: controller only, as little Windows as possible.
- The owner installs every build through the in-app updater and reports problems with `%APPDATA%\GameNow\gamenow.log`.
- They have used other AI reviewers (Gemini, ChatGPT) to cross-check the work. Their findings are the source of milestones 18–39 (IDs GN-xx, PR-x and CG-xx in commit messages). The full reviews are in `docs/reviews/`.
- They don't use Home Assistant.

## Next steps

1. Wait for, or ask for, the owner's `VALIDATION.md` results. Treat every failure as top priority.
2. Small known fixes, listed in `KNOWN_ISSUES.md`:
   - non-English Wi-Fi authentication values;
   - preview mock data.
3. Then the `app.js` dialog-registry refactor (`ROADMAP.md`, D-29).
4. Raise the owner decisions in `ROADMAP.md` ("Needs an owner decision"): code signing, WinRT, per-profile web sign-ins.

## Gotchas for a new session

- `Api(...)` in tests must use `start_threads=False` and a temp `config_path`. Otherwise it would touch the real `%APPDATA%`.
- `profiles.FILE` points at the real `%APPDATA%\GameNow\profiles.json`. In tests, set `api.profiles_file` to a temp path.
- Windows-only functions return early or `None` off Windows (`win.IS_WINDOWS`). Tests patch them with `unittest.mock`.
- When the page's state changes shape, `tests/test_web_api.py` pins the bridge allow-list and the Utilities card set.
- Shelves arrive at the page as ids. In Python tests, use `api.expand_shelves(api.state())` to get full cards.
- `vendor/` (the SDL3 download), `build/` and `dist/` are git-ignored build outputs.

## Obsidian refinement follow-up
- Independent branch `ui-obsidian-chatgpt` from `438c3f0`. Grid, toolbar, focus and cache changes are frontend-only. No production merge or release. Pure navigation assertions and JavaScript syntax checked in a standalone V8 harness; full Node/Python suites, browser rendering and WebView2 validation pending. Preview isolation and build-only CI remain open. Do not run experimental exe alongside production.
- Follow-up: Classic retired; Light retained. Swapped A/B confirmation text corrected; mouse selection resets arming; repeated keyboard Enter no longer confirms. Python migration tests updated but not executed here.

- Second Obsidian pass: Home has more shelf space, targeted focus updates and disabled background artwork when static/high contrast; Settings keeps its rows on focus changes. Control Centre uses targeted focus updates, clear group labels, full confirmation text, and clears stale confirmations on refresh/open. No overlay geometry change. Browser, full Node/Python and Windows validation still required.

- Browser preview now has configurable library sizes, synthetic artwork and working appearance toggles, independent of Windows or actual user data. This is a partial fixture update, not the entire API contract. Added Node-compatible fixture tests; still requires actual browser rendering. The preview can be used before any executable testing.

## Isolated executable preview
`GameNowObsidianPreview.pyw` enables process-local preview mode before imports. `GameNow-Obsidian-ChatGPT.exe` uses `%APPDATA%\\GameNow-Preview` for configs, profiles, credentials, logs, artwork and WebView storage. No supervisor is bundled, no production updater, startup or shell changes, remote server, taskbar manipulation, power/display/network changes or closing/switching unrelated apps. Real game and media launching is enabled. Exit installed GameNow and its supervisor before testing; the process-name preflight is not a security sandbox or a guarantee that another launcher cannot start later. Never use this preview as the Windows shell. Build-only Actions uploads a ZIP artifact; no release publication. Windows runtime validation pending.

- TV feedback: streaming logos were misaligned/clipped. Fixed CSS sizing without replacing assets or launch behavior; added representative stock-logo fixtures and regression test. Confirm actual TV rendering before accepting.

- Owner requested independent model builds. ChatGPT identity: `GameNow-Obsidian-ChatGPT.exe`, `ui-obsidian-chatgpt`, build-only artifact `GameNow Obsidian - ChatGPT`. Preserve `%APPDATA%\\GameNow-Preview` and the existing mutex for continuity. Do not inspect, merge or modify Claude's branch until authorized. Vertical Home shelf rail and featured stock logos; no changes to launch paths or providers.

- Media is now an independent frontend tab between Games and Apps. It projects existing Home video, music, Continue Watching, Recently Added on Plex and Watchlist shelves in a stable order; it shares the Home renderer, vertical rail, focus restoration and backend launch methods. Apps remains the complete app library; media entries are shortcuts, not duplicated records. No new data requests, APIs, authentication or player. Automated navigation regression added; browser and real Windows layout tests pending.

## ChatGPT milestone: bottom Control Centre and independent releases
The existing topmost WebView2 window now docks on the lower portion of the active monitor. `ccgrid.dockGroups` projects only backend-provided controls into categories; no actions or privileges added. A separate least-privilege CI release job publishes only after tests and packaged self-test pass, using `chatgpt-<run>-<sha>` tags, ChatGPT asset names, prerelease and latest=false. Claude's branch and release channel are not modified. Real fullscreen/monitor/DPI behavior still needs TV testing.

- Installed library milestone: background Steam/Epic/GOG provider scan, unavailable records filtered rather than deleted; hidden titles restore through Import games. Bounded local-folder scanner reuses checklist, with no automatic selection and a scan-specific token. Only last scan path saved; recurring multi-folder scans and store/local install-directory deduplication remain follow-ups. Steam manifests may include utilities; hide explicitly. No production or Claude branch changes. Full Windows tests and real scan/launch validation pending.

- Owner reported leftover process after Quit, oversized dock and missing Hide/Remove on Home. Likely shared cause: cached hidden Control Centre WebView remains after main window destruction. Explicit exit and native main-window close now stop input and close auxiliary windows; no killing external games. Dock target 66% screen width / 34% height at normal TV resolutions, compact header and scrollable controls. X offers persistent Hide on every tile, including Recent-only Steam titles; Remove shortcut on saved non-store shortcuts. Restore hidden items under Utilities. Windows process lifecycle and layout require real testing. Claude branch untouched.

- Prism milestone: shared CSS tokens and scoped renderer, inline dashboard HUD with compact native fallback for external apps; bottom-first controls, caret anchoring, detached telemetry and capability-only categories. Existing preview guards, shutdown teardown and menu actions retained. Capture gallery routed through existing screen. No fabricated now-playing metadata, clip recorder or cross-application blur. F2 in browser preview opens simulated Prism. Browser and Windows verification pending.

- ChatGPT graduation: legacy preview_mode.ENABLED now means independent distribution, not restricted interactive system controls. Existing config path/mutex, manual update policy, no supervisor, startup/shell/taskbar guards and no simultaneous-launch policy remain. Real system controls are enabled, including Wi-Fi bridge and Bluetooth pairing. Tests mock destructive dispatch, not actual PC operations. Existing UI confirmations preserved; Windows hardware validation still required. No Claude branch changes.

- Obsidian Personalization: five curated Prism palettes, four glow strengths, three background intensities and cover fill/fit. Controller settings persist through validated configuration and reach both HUD hosts. Custom arbitrary colours, shelf customization and real TV checks remain follow-ups.

- Claude review stability step 1: saved Steam shortcuts stay visible even when absent from the installed snapshot, with a truthful detection label and existing Steam launch handoff. Steam history keeps saved shortcuts; explicit Hide still wins. Local/Epic/GOG offline states, optional auto-import and TV readability remain next. Added regression tests; full CI and real Steam behavior pending.


## ChatGPT increment: saved offline games
Saved local, Epic and GOG shortcuts stay visible across missing-installation snapshots. Direct local/GOG executable launch checks the actual path and gives a reconnect message. Epic/Steam launcher handoff remains available. CI and real Windows hardware verification pending.


## ChatGPT playtest fixes — 2026-12-10
Owner tested build c3e6ff1 on Windows and reported two failures: Power > Desktop hid GameNow but left its process alive (relaunch refused), and a manually added Mario Kart World shortcut set to Game still appeared only in Apps. Fixes reuse Settings > Exit lifecycle with confirmation for the independent distribution; effective saved categories now determine library tabs, ordering, and remote library grouping. Existing shortcut identities and launch commands are retained. Regression tests added; full CI and repeat Windows validation pending.

- Follow-up owner request: X Options > Rename opens the existing controller text-entry form, prefilled with the current name. Save stores a display alias by stable item ID; original provider title, executable, artwork identity, launch parameters and history remain unchanged. Enter original name to restore default. Full CI and physical controller verification pending.

- Utilities playtest: replace ten-wide scrolling strip with labelled Game library, Artwork & captures, System & activity groups, max five cards per row (three on narrow screens), geometry-based directional navigation, fixed group placement and distinct icons. Keep Surprise me on Home; underlying action retained. Compact hero, multiline labels. Existing manual utility order is intentionally superseded by group ordering. Browser mock shows all ten source actions. No application launch semantics changed. Full browser/Windows tests pending.

## ChatGPT increment: optional automatic importing

**Settings → Add new games automatically** defaults to Off. Refresh still checks availability, and manual imports remain available. See the Windows checklist in `VALIDATION.md`. Next, validate the setting with real store installations and assess whether separate provider switches are needed.

## ChatGPT playtest integration

The playtest candidate combines PR #1 and PR #2. The exact launcher bridge allow-list includes the validated display-alias method. Linux validation passed with 495 Python tests, one Windows-only skip and 75 JavaScript tests. Chromium checked Utilities grouping, row limits, vertical navigation and the import switch. Use the existing independent ChatGPT workflow for Windows packaging and the checklist in VALIDATION.md for the owner playtest.
