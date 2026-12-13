# GameNow - Obsidian handoff

Start with [AGENTS.md](AGENTS.md). GameNow is the parent brand and repository name. GameNow - Obsidian is the Windows product. GameNow - Delta is a potential future mobile companion outside active development. New builds use GameNow Obsidian Preview; see the branding milestone below. Use `ui-obsidian-chatgpt` as the current isolated delivery base and open scoped PRs against it. The proposed unified branch structure in AGENTS.md awaits owner approval and migration validation.

## Faster tab switching (#35, candidate PR on top of PR #40)

Branch `claude/issue-35-tab-switching-k5t5he`: PR #40's head `c63e53a`, merged with `ui-obsidian-chatgpt` at `4fc95fb` (CHANGELOG/HANDOFF conflicts kept both sides), then the speed fix. Merging it also merges PR #40. Cause, from reading `web/app.js`: each tab switch emptied `#row` (Games, Utilities) or rebuilt `#shelves` (Home vs Media, whose key includes the section), so the next tab was rebuilt from HTML, its lazy covers reloaded, and Home's shelf track slid from the top; `renderHero` also forced a layout (`offsetWidth`) of the outgoing tab before the row was rebuilt. Fix: `parkRow`/`unparkRow` and `parkShelves`/`unparkShelves` keep each tab's elements in a fragment and put them back when its contents key still matches (D-73); `restartEntrance` replays animations by switching keyframe names. Input timing is unchanged: LB/RB still act on release (the quick-menu chord rule in `navinput.py`). Not measured: the cloud session had no browser. Tests: `tests/js/tab-park.test.js`. Pending: Windows CI, owner's TV/controller comparison with build 29 (VALIDATION.md).

## Navigation and TV readability (PR #40)

Wraparound, left-aligned Games filters and one Media & Apps tab. Reordering the Apps shelf uses the visible neighbour’s shortcut ID; the backend rejects stale or cross-shelf requests. Use the exact-revision Windows package and the 65-inch 4K TV checklist in VALIDATION.md before delivery. No controller latency change is claimed.

## Issue #45 mouse click on the screensaver (candidate PR)

Branch `claude/issue-45-screensaver-click` from `ui-obsidian-chatgpt` at `b8f9cac`. Cause: `#ambient` and `#dim` cover the page, so a click landed on the overlay, which had no handler; only `mousemove` (idle clock only), keys and controller input reached `wake()`. Fix in `web/app.js`: a click on either overlay calls the shared `wake()` and stops there, and a capture-phase guard drops `click`/`dblclick` for 400 ms after a click wake so a double click can't launch the tile underneath. Mouse movement, keyboard and controller wake are unchanged. Tests: `tests/js/wakeclick.test.js` (runs the production code with stand-ins) and the optional Chromium check `tests/browser/screensaver_click.py` (not run in the cloud session: browser download disabled there). Pending: Windows CI, independent review, owner check on the mini PC with mouse, keyboard and controller.

## Issue #42 non-Steam desktop flash (candidate PR)

Branch `claude/issue-42-local-game-cover` from `ui-obsidian-chatgpt` at `2573940`. Cause: for non-Steam tiles `_launch_step` hid GameNow 2.5 s after the process appeared, or as soon as any non-GameNow window was in front, before the game had a window; during play GameNow was natively hidden, so the RunWatch grace after quitting showed the desktop. Fix: `_local_launch_step` lowers GameNow (not topmost) and hands over to the #24 cover (`_cover_game`) once `_stable_game_window` sees the game's own visible window in front for two polls; ownership comes from `launcher.handoff_pids` (exact exe, or a process started from its folder since launch, like `program_probe`). The Steam step now uses the same `_stable_game_window` helper (no behaviour change). Decision D-72, architecture note under Steam cover. Scope after review: Store tiles keep the pre-PR handoff.

Focus-safety follow-up for [PR #43](https://github.com/xk4l1br384/GameNow/pull/43), based on `bb39d9c`: non-Steam coverage stays in place, but automatic focus return waits for both RunWatch and confirmation that the process which owned the game window exited. A new foreground dialog stays above GameNow. Steam keeps its existing early focus behavior. Both new regressions failed on the original head and passed with this follow-up. Mini PC: 36/36 transition tests and 95/95 JavaScript tests passed. Full Python: 657 passed, six skipped, and one Bluetooth failure (reproduced on the untouched PR head on the same PC). See [VALIDATION.md](VALIDATION.md) for the Windows launch, display-mode and quit replay; packaged and physical checks for the follow-up are pending.

Independent-review fixes prepared against PR #43 at `0e00398`: non-Steam exit checks use PID plus process start time; if the watcher says the game is done but identity is still uncertain after five seconds, the library comes back underneath and waits for explicit recall or selection without taking focus. Store tiles stay on their original handoff, because a Store window may belong to a frame host. Mini PC: 40/40 transition tests and 95/95 JavaScript tests passed; full Python was 661 passed, six skipped, and one Bluetooth failure independently reproduced on untouched 0e00398 on this PC. Exact CI, independent review, and physical checks are pending on this implementation.

## Issue #23 podcast player (candidate PR)

Branch `claude/project-thread-iwjblo` from `ui-obsidian-chatgpt` at `090b11a436902bfa33250721ab8218fdf01895b0`. First slice per the issue: public RSS feeds, one-time OPML import, GameNow's own player in the launcher page, Prism podcast controls, local resume, checked artwork with a stable fallback. Ported selectively from historical build-83 (`a5e515a` player and Prism controls, `b4358bd` artwork fallback and image-error handling); the Pocket Casts API, sign-in and global autoplay setting were not ported. Design in [ARCHITECTURE.md](ARCHITECTURE.md#podcasts-issue-23), decisions D-63 to D-65.

Linux: full Python suite and Node suite pass (counts on the PR). Headless Chromium with a real `Api` behind a fake bridge: import, refresh, artwork fallback for 404/malformed/slow pictures, play through the loopback relay, Prism pause/volume, at 1280×720 with normal and Larger text, Light and high contrast. Headless Chromium allowed `play()` from a script; that says nothing about WebView2's autoplay policy. Not run: Windows, WebView2, controller, TV. Next: Dotto review, Windows CI on the PR, then the owner's playtest using the two podcast items in [VALIDATION.md](VALIDATION.md).

## Issue #11 local pilot

On GAMENOW-DEV, branch `pilot/issue-11-surprise-me` at base `3ae113ccbbb5b45fada5d4188a701be8363aa3bb` has a local change for review. The Games tile payload exposes `installationMissing`. Home's Surprise Me picker excludes a title while that flag is true and includes it again when detection recovers.

Two picker regressions and one Python payload regression reproduced the defect before the fix. With temporary profile directories, `node --test (Get-ChildItem tests/js/*.test.js).FullName` passed 77/77. `.venv/Scripts/python.exe -m unittest discover -s tests` ran 498 tests, with 491 passes, six skips and the existing Windows Bluetooth failure in `test_bluetooth.KindTests.test_not_windows` (expected None, received an empty list). A headless Home shortcut check activated the production picker action and selected the detected game from two saved fixtures. Physical controller and WebView2 checks are pending. The patch is unstaged and unpublished.

## Verified delivery baseline

Verified on 2026-12-11. The latest playable prerelease from the authorized delivery line points to `0e33e949c50d4eeb957d820758a4de40cd51feef`. The published `GameNow-Obsidian-ChatGPT.exe`, `SHA256.txt` and `self-test.json` are attached.

**Automated validation.** Windows CI passed the test suites, packaging and packaged self-test. The delivery session verified the downloaded executable against the published checksum. Linux had 495 Python passes, one Windows-only skip and 75 JavaScript passes. Chromium exercised Utilities row limits and vertical movement, optional importing and X → Rename.

**Physical validation.** The owner has tested an earlier build. Windows, TV and physical controller validation of this exact build are pending. [Integration PR](https://github.com/xk4l1br384/GameNow/pull/3) · [CI](https://github.com/xk4l1br384/GameNow/actions/runs/48695911781) · [Prerelease](https://github.com/xk4l1br384/GameNow/releases/tag/chatgpt-48695911781-0e33e94)

## Implemented in the published build

- Controller-first Obsidian dashboard, separate Media tab, Prism appearance controls and an inline Control Centre with a bottom-docked external window.
- Isolated application data, protective startup preflight and manual prerelease delivery. [Architecture](ARCHITECTURE.md)
- Manual Steam and non-Steam shortcuts, store discovery, bounded folder checklist, persistent offline entries and metadata, and optional automatic store import. Categories control library placement and aliases change only the displayed name.
- Power → Exit GameNow uses complete launcher shutdown. Utilities groups have up to five cards per row, distinct refresh, restore and scan icons, and vertical controller navigation.

## Development process status

Step 4 is complete. PR #4 merged to `ui-obsidian-chatgpt` at `65d327b93a8df508027544411f0def7f9c648ab3`. The merge changed only documentation and triggered no workflow runs. The published build above is still the playable baseline. [Documentation PR](https://github.com/xk4l1br384/GameNow/pull/4)

Step 5 is complete. PR #5 merged to `ui-obsidian-chatgpt` at `00c618afd14807ed157fc95d5fe3241f14cd28f7`. The permanent session procedures are in AGENTS.md and the [session-start](docs/development/session-start.md) and [session-handoff](docs/development/session-handoff.md) templates. [Session procedures PR](https://github.com/xk4l1br384/GameNow/pull/5)

Step 6 phases A and B are established. GitHub Issues is the durable development queue with explicit owner approval, scoped assignments, and review gates. Phase C investigation is documented and pending validation. Continue owner-directed sessions while availability of scheduled polling and native dispatch is unverified. Branch migration remains future work. [Queue and approval rules](https://github.com/xk4l1br384/GameNow/issues/6) · [Phase C findings](docs/development/phase-c-feasibility.md)

## Delivery protection and owner approval

The repository owner merged PR #15 to `ui-obsidian-chatgpt` at `0ebec350278196089a820fedf796a009d36d8067`. The final implementation run passed the hash-locked dependency install and both suites on Windows. The owner reported that this was a successful interactive, owner-approved merge. [Implementation PR](https://github.com/xk4l1br384/GameNow/pull/15) · [Windows run](https://github.com/xk4l1br384/GameNow/actions/runs/48853568010)

Ruleset **Obsidian - Delivery Protection** (ID `29310022`) is active. It requires PRs and the **Obsidian Windows Validation** check from GitHub Actions (integration `15368`), with strict up-to-date validation, zero required approving reviews and no bypass actors. It also blocks force pushes and branch deletion. The owner retains final merge approval. GitHub enforcement that only the owner can merge is pending. [Ruleset](https://github.com/xk4l1br384/GameNow/rulesets/29310022) · [Validation](VALIDATION.md#pre-merge-windows-ci)

## Step 18 — End-to-end infrastructure validation

The owner reported a successful mobile test notification and that permanent approval monitoring was configured. Those prior setup results do not establish delivery or approval handling for a live PR. GN-INFRA-018 uses a docs-only PR to observe the mandatory check and GitHub merge eligibility. Capture the base and head SHAs and check transitions on the PR. Then leave the PR open for ChatGPT technical review, Dotto independent review and explicit owner approval through the mobile workflow. Live notification delivery, approval against the exact reviewed revision and owner-only merge enforcement remain outstanding. [Validation procedure](VALIDATION.md#live-owner-approval-validation)

## Games grid scroll fix ([#8](https://github.com/xk4l1br384/GameNow/issues/8))

The feature branch starts at delivery commit `0ebec350278196089a820fedf796a009d36d8067`. Games navigation aligns a newly focused row to the top gutter when it needs to scroll, including the last row in a short, scrollable library. It does not change card dimensions, artwork fit, library data, or Utilities navigation.

The optional Chromium regression fails on the baseline and passes with the fix at 720p and 1080p, with normal and larger text, using 8 and 150 mock games. Linux unit tests: 495 Python passed (one Windows-only skip) and 75 JavaScript passed. Review the PR for required Windows CI and exact revision. Packaging, publication, and a physical WebView2/TV/controller check are not part of this local validation.

## Preview branding candidate

The branding PR renames the preview window and menu and uses `GameNow-Obsidian-Preview.exe` and `obsidian-preview-` release tags for new packages. It does not change the delivery branch, preview profile, single-instance guard, or release permissions. Existing download URLs remain intact. [PR #18](https://github.com/xk4l1br384/GameNow/pull/18) delivered the earlier header cleanup at `0495a63` ([Windows packaging and self-test](https://github.com/xk4l1br384/GameNow/actions/runs/48875377095)). Candidate checks on Linux: 496 Python passes, one platform-only skip and 75 JavaScript passes. A local workflow fixture checked the new names, mocked release creation/upload, and verified checksum failure blocks publication. Windows CI, independent review, packaging and physical playtesting are tracked separately. The candidate has not been published.

## Issue #24 Stage A: cover the desktop on Steam quit (candidate PR)

Branch `claude/project-thread-ydw1cc` from `ui-obsidian-chatgpt` at `88cad01c711e564b41a80c983c39cb6b4069bc84`. After a confirmed Steam handoff GameNow stays shown behind the game with a still "Playing" screen instead of hiding, so a quitting game reveals GameNow, not the desktop. The exit decision (RunWatch, `RunningAppID`, folder probe, 4 s grace) is unchanged, so return time is unchanged; a per-session timing line in `gamenow.log` measures the real breakdown. Return focus follows D-67 (owner chose "take focus over windows open before play"). Design in [ARCHITECTURE.md](ARCHITECTURE.md#launching-and-watching-launcherpy-servicessessionpy).

Linux: full Python and Node suites pass (counts on the PR); 22 new tests in `tests/test_steamcover.py`; optional Chromium check `tests/browser/steam_cover.py` (input blocked while covered, podcast and Prism podcast commands still work, tile kept) at 1280×720 and 1920×1080, normal and larger text; `tests/browser/games_grid.py` still passes. Owner run on `1b5008b` (GAMENOW-DEV, Hades, keyboard/mouse): wallpaper covered, same tile returned, taskbar still visible during the wait; the follow-up commit activates GameNow (not topmost) once the game window is gone so Windows hides the taskbar. Not run on the follow-up: Windows, WebView2, Steam, controller, TV. Next: Windows CI on the PR, Gemini review of the exact head/base (foreground-stealing restore paths, regressions from keeping the window shown), then the owner's playtest in [VALIDATION.md](VALIDATION.md). Stage B (faster return on a verified exit) starts only after that and a separate scope decision.

## Issue #33 Steam prompt at the time limit (candidate PR)

[PR #34](https://github.com/xk4l1br384/GameNow/pull/34), branch `claude/project-thread-xyxa9t` from `ui-obsidian-chatgpt` at `88cad01`. On the Steam time-limit path GameNow stays lowered while it watches the launch, takes page input only when positively in front (and after every button is released), steps aside if the game's window appears late, returns when Steam reports the game ended, and forces nothing when Steam never reported it (quick menu Back to GameNow or Ctrl+Alt+G recover). D-68. Revised twice after Dotto's reviews on the PR. Regression tests in `tests/test_session.py`. Linux: full Python suite (one existing failure, `test_preview_mode` preflight, also on the base) and Node suite pass. Not run: Hades on Windows, controller. Next: re-review, owner playtest with the #33 item in [VALIDATION.md](VALIDATION.md). Touches the same files as PR #29; merge #34 first.

## Issue #28 Escape tap and hold (candidate PR)

Branch `claude/project-thread-l7veu7` from `ui-obsidian-chatgpt` at `fd89ca4`. On the launcher page, tapping Escape opens the Control Centre on release (`action:controlcentre`, which opens it only while GameNow itself is on screen) and holding it 3 s calls the existing `action:exit` once. Gesture logic is the pure `web/escape.js` (D-69). Supersedes the proposal in issue #10. Tests: `tests/js/escape.test.js`, `tests/test_escape_keys.py`, optional Chromium check `tests/browser/escape_keys.py` (tap, early release, auto-repeat, focus loss, dialog, hold, controller navigation, Backspace) at 1280×720 normal and Larger text and 1920×1080 Light with high contrast. Linux: full Python and Node suites pass (counts on the PR); `steam_cover.py` and `games_grid.py` still pass. Not run: Windows, WebView2, a real keyboard on the TV PC. Next: Windows CI on the PR, review, then the owner's playtest with the #28 item in [VALIDATION.md](VALIDATION.md).

## Issue #32 build number under the logo (candidate PR)

Branch `claude/project-thread-ldmvgy` from `ui-obsidian-chatgpt` at `b2d7d26`. One line under the wordmark: build number (the preview workflow's run number) and build time (UTC, stamped when the package is built, shown in local time with the zone). Pure `gamenow/buildmeta.py` validates the stamp and `state().build` carries it; pure `web/buildinfo.js` formats it; D-70. Tests: `tests/test_buildmeta.py`, `tests/js/buildinfo.test.js`, optional Chromium check `tests/browser/build_stamp.py` (real `Api` state; 720p, 1080p, 1440p, 4K and 150% scaling; normal and Larger text, Light with high contrast; inside the top bar, no overlap with the tabs, no overflow, tabs unmoved, never focused). Linux: full Python and Node suites pass (counts on the PR). Not run: the new stamp step itself (PowerShell, runs only on the post-merge preview build), Windows, WebView2, TV. Next: check the first preview built from this against its release notes and `self-test.json`, then the #32 item in [VALIDATION.md](VALIDATION.md).

## Issue #22 in-app updater (candidate PR)

Branch `claude/issue-22-in-app-updater` from `ui-obsidian-chatgpt` at `c6541cf`, draft PR #38. On Dec 12, 2026 the owner chose updates straight from GitHub releases with no signing keys, replacing the signed offline-key design of the updater handoff plan; the rest of that plan stays. Modules: `update_offer.py` (which release is a GameNow build: tag `obsidian-preview-b<build>-<sha7>`, the exe and SHA256.txt at this repository's release download address; full release = Stable, pre-release = Preview, Preview also takes a newer full release), `update_feed.py` (`GitHubFeed` through `safefetch`, https only; `FolderFeed` lab via `GAMENOW_UPDATE_LAB`, never a network path), `update_policy.py` (12 h schedule, one active check, stale results), `update_install.py` (staging checked against size and checksum, plan, helper swap, Home-ready trial, rollback, startup recovery that finishes a trial that already reached Home, PID-reuse guard) and `services/updates.py` (Settings cards, now first in Settings; the release is read again just before installing). Dec 12 follow-up from Dotto's Windows test at 6507301 (GameNow restarted while Hades still ran after returning Home): the updater now follows every item GameNow starts or switches to until its processes are verifiably gone, and waits (cancellable) when it can't tell. The download gets the Mark of the Web, the mark is carried onto the installed exe, and the helper starts the new build through the Windows shell so SmartScreen checks it; no mark means no install, a declined prompt rolls back. The Settings card is now **Update GameNow** and the notice says "New update available". Pull requests build four disposable test packages (`TEST_PROFILE` test-stable/test-preview at builds 900 and 901, own data folders) as artifacts; nothing is published. The build workflow's only change is the release tag format; it already publishes each tested build as a pre-release with SHA256.txt. The packaged self-test checks that the updater reads this repository's releases and that the release parser picks the right build per channel. D-71. Tests: `tests/test_in_app_updater.py` (release parsing, channel picks, checksum file, GitHub feed with a fake network, helper swap and rollback with fake processes, Settings flow). Linux: Python suite has the same two psutil import errors as the base branch, Node suite passes. Not run: a real helper swap, the SmartScreen prompt, a controller (Windows CI runs the unit tests, including real NTFS stream checks, and packages the test builds). Next: the #22 lab item in [VALIDATION.md](VALIDATION.md) on GAMENOW-DEV, the owner's merge decision, then the first updater build installed by hand and small releases to try the updater against.

## Resume in this order

Steam launch transition candidate ([#24](https://github.com/xk4l1br384/GameNow/issues/24)): keep the existing splash as the background while Steam starts a game, then yield to the matching game window. Existing preview launch behavior for non-Steam tiles is unchanged. The foreground regression failed on 090b11a and passed with this candidate. The full local suites passed (502 Python, one skip; 77 JavaScript). Windows CI and physical Steam playtesting are separate gates.

1. Verify the live delivery SHA and the latest preview prerelease against its CI run (new `obsidian-preview-` tags, historical `chatgpt-` tags). Ask the owner to playtest the exact build using [VALIDATION.md](VALIDATION.md). Record controller, resolution, scaling and reproducible failures. Prioritize shutdown and immediate relaunch, category placement, rename persistence, and manual/offline imports.
2. Verify the Games clipping fix in real WebView2 with a controller on the owner's TV. Reproduce Prism legibility in Chromium at the reported resolution and text size, then fix it in a separate focused PR.
3. Continue the library work in [ROADMAP.md](ROADMAP.md). Review the local Surprise Me fix, then address provider filters and folder scanning. Keep unknown availability distinct from absent installations.
4. Have Dotto independently review each milestone. Record review, checks and next actions in the docs before seeking owner delivery authorization.

## Historical context

The owner reported that Power → Desktop hid the launcher and left its process active, and that a manually classified game remained under Apps. [PR #2](https://github.com/xk4l1br384/GameNow/pull/2) addressed both and added Rename and the Utilities redesign. [PR #1](https://github.com/xk4l1br384/GameNow/pull/1) made importing opt-in. PR #3 integrated both and updated the exact page bridge test for Rename.

Earlier Obsidian design and foundation milestones are indexed in [CHANGELOG.md](CHANGELOG.md) and [DECISIONS.md](DECISIONS.md). Original reviews and finding IDs live in [docs/reviews/](docs/reviews/). Legacy branch instructions in older documents describe historical work.

The [pre-consolidation documentation at the verified delivery commit](https://github.com/xk4l1br384/GameNow/tree/0e33e949c50d4eeb957d820758a4de40cd51feef) preserves the original session notes, legacy architecture details and historical checklists.

## Header branding polish

The top-left header displays the GameNow icon and wordmark without the model badge. This is a visual-only change; the internal preview flag, data isolation, executable filename and release workflow are unchanged. Verify the PR check and resulting executable before Windows playtesting.
