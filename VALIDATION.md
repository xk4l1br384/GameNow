# GameNow - Obsidian validation

Track results by executable commit, Windows build, controller, resolution, DPI and GameNow text size. Record pass, fail or untested with repro steps. Linux and Chromium check logic and rendering. Windows Actions tests packaging. The owner verifies actual WebView2, TV output and physical input.

## Pre-merge Windows CI

`Validate Obsidian PR` runs on opening, reopening, updating or marking a PR ready for review against `ui-obsidian-chatgpt`. All file paths are covered, including docs-only changes. One GitHub-hosted `windows-latest` job installs Python 3.12 packages using `--require-hashes` and runs the existing Python and Node 24 LTS suites. Failed tests fail the job. New runs for the same PR cancel superseded runs. This job validates the source through tests. Executable packaging, release validation and physical playtesting have separate evidence.

On the implementation PR, check **Obsidian Windows Validation** in the Checks tab. Confirm the run's event and base branch, current PR revision, completed dependency installation and result of both suites. Record the run URL and SHA. If GitHub requires approval before running the workflow, leave it pending and report the approval requirement.

### Active ruleset configuration

**Obsidian - Delivery Protection** (ID `29310022`) requires **Obsidian Windows Validation** from **GitHub Actions** (integration `15368`) on `ui-obsidian-chatgpt`. Strict up-to-date validation is enabled, with no bypass actors. The active ruleset requires a PR, blocks force pushes and branch deletion, and requires zero approving reviews. [Ruleset](https://github.com/xk4l1br384/GameNow/rulesets/29310022)

A check name and app source identify the result but do not secure the workflow definition. A contributor who can change workflows, manifests, test discovery or tests could weaken what runs or report the same check name from another GitHub Actions job. Require trusted review of those paths and keep automated workers away from delivery writes, merge privileges and workflow administration. GitHub's separately managed required-workflow rules may provide stronger isolation where supported. PR enforcement and a required check alone do not establish owner-only merge authority. Verify repository roles and independent review gates before granting unattended write access.

The validation workflow requests `contents: read`, disables checkout credential persistence and supplies no secrets to the tests. It uses the `pull_request` event and GitHub-hosted runners. Retain those limits for untrusted PR code.

## Live owner approval validation

The prior interactive owner-approved merge and mobile test notification establish separate parts of the process. Permanent approval monitoring is owner-reported as configured. A test notification alone does not verify notification delivery and approval handling for a live PR.

1. Open the non-draft docs-only PR against `ui-obsidian-chatgpt`. Record the exact head and base SHAs and verify that they stay fixed during the validation.
2. Observe both the required check status and GitHub's merge eligibility through the read-only PR and check views. Record whether pending CI blocks merging. If the pending interval is missed, mark that observation unverified.
3. Confirm both test steps pass and that **Obsidian Windows Validation** reports success from GitHub Actions for the same revision. Record the run URL and whether GitHub reports the PR as eligible to merge.
4. Leave the PR open for ChatGPT technical review and Dotto independent review. The owner validates receipt of the live mobile notification and the explicit approval path for that PR and revision. Approval and sole-owner merge enforcement require separate evidence.

A docs-only PR runs Windows validation. Its eventual docs-only merge does not match the packaging workflow's push path filters.

## Verified automated baseline

For commit `0e33e949c50d4eeb957d820758a4de40cd51feef`, Linux had 495 Python passes, one Windows-only skip and 75 JavaScript passes. Chromium verified Utilities navigation, optional importing and X → Rename. Windows Actions passed both suites and the packaged executable self-test. The published artifact and checksum are recorded in [HANDOFF.md](HANDOFF.md). The physical checklist below remains open for this build. [Windows CI](https://github.com/xk4l1br384/GameNow/actions/runs/48695911781)

For Games grid changes, run the optional Chromium regression with `python tests/browser/games_grid.py` (Python Playwright and Chromium required). It verifies top-gutter row alignment and visible focus in short and large libraries, plus focus restoration, resize, sort and filtering. It does not replace a physical controller test.

## Prepare the isolated playtest

- [ ] Use the verified GameNow - Obsidian prerelease listed in [HANDOFF.md](HANDOFF.md). Confirm the build in `self-test.json` and run `Get-FileHash -Algorithm SHA256` on the downloaded executable and compare the result to `SHA256.txt`. Use the exact filename listed there.
- [ ] Close all GameNow builds and supervisors before starting. If another launcher is configured as the Windows shell, use a separate test environment. Launch the verified executable manually from an ordinary Windows desktop.
- [ ] Use only the isolated playtest data at `%APPDATA%\GameNow-Preview`. Use test shortcuts and copies of non-sensitive fixtures. Keep credentials and identifying details out of screenshots and logs shared for diagnosis.

## Release acceptance

- [ ] **Steam handoff.** Launch a Steam game from a cold Steam start on the target Windows PC. GameNow should remain behind any legitimate Steam prompt and should not hide on a transient Steam window. Confirm no desktop flash before a fullscreen/borderless game appears. Repeat with a slow or failed launch, Back, and switching to an already-running game. After the wait cap, GameNow should remain visible with Retry/Back; do not kill any process. On quit, confirm focus returns to the originating tile. Normal windowed game borders and intentional Windows prompts are not hidden by GameNow.
- [ ] **Steam prompt at the time limit ([#33](https://github.com/xk4l1br384/GameNow/issues/33)).** Use a Steam game with a launch prompt (Hades shows a DirectX picker) and a controller only. (a) Leave the prompt for more than 25 seconds: it stays in front and usable, and GameNow's "Check Steam for a prompt" sits underneath. Pressing A must not choose Retry in GameNow, including the press that closes the prompt. (b) Answer the prompt: the game starts in front of GameNow (never under it), GameNow's Retry prompt is gone, and quitting the game returns to GameNow on the game's tile with the taskbar hidden. (c) Repeat and cancel the prompt: note whether GameNow comes to the front by itself, and whether Retry and Back work from the controller. If GameNow stays behind, open the quick menu and choose Back to GameNow. Note whether the taskbar shows before always-on-top returns (at most about 2 minutes after launch). (d) Repeat, leave the prompt up, and use the quick menu's Back to GameNow: GameNow comes forward over the prompt.

- [ ] **Steam quit cover (#24 Stage A).** Use the exact candidate in the isolated preview profile on GAMENOW-DEV. Start Hades from GameNow with Steam closed; take the normal Steam prompt, open Options, back out, and quit from Hades without loading a save. Repeat with Steam already open. Record desktop coverage during launch and quit, and separately the time until the Hades tile is usable (`steam return timing` line in `gamenow.log`). Stage A passes on coverage and safe focus, not on a one-second return. Then: an exclusive-fullscreen Steam title; Alt-Tab and minimize during play and back; a real Steam prompt after quitting if one can be produced (GameNow must stay underneath it until it closes or you recall); recall and Guide → Back to GameNow during play; podcast audio and Prism podcast controls during play with a controller; one non-Steam tile (unchanged behaviour). Check that the taskbar is hidden during the quit wait as well as the wallpaper. Change the game's display mode or resolution in game (window recreation) and confirm the game keeps focus. Check for focus theft, desktop flashes and new display flicker, and compare background CPU/GPU with the current preview in Task Manager. Keep window-sampling results, camera/TV observations and controller results separate, and don't record scenarios that were not run.
- [ ] **Shutdown.** Open Prism → Power from the dashboard and from a harmless running app. Cancel **Exit GameNow** once, then confirm it. Check that GameNow-owned processes and windows close, the other app stays running, and immediate relaunch succeeds. Repeat with Alt+F4 on the main window.
- [ ] **Categories and aliases.** Add a non-Steam shortcut, set Shelf to Game, find it in Games, then set it back to App. Verify focus and ordering. Open X → Rename on both game and app shortcuts. Cancel once, then save via controller keyboard and restart. Confirm the display name persists, the original name restores it, and the launch target, artwork, favourites and history stay with the shortcut.
- [ ] **Surprise Me.** From Home, use a fixture library with a missing co-op game. Check Anything and Couch co-op, then restore the installation and refresh. Verify the game remains on its library shelf throughout and returns to the picker after refresh.
- [ ] **Discovery and offline entries.** With a test profile or data copy, confirm auto-import starts Off. Refresh with a known new store title, verify availability updates, and import one title explicitly. Enable auto-import and refresh twice, checking duplicates and explicit Hide. Turn it off and relaunch. Check that an already unavailable shortcut retains its metadata and that a direct missing executable gives a clear message.
- [ ] **Folder scan.** Use a small, known local test folder. Cancel once, then choose one candidate, rescan and verify deduplication. Check that only the selected shortcut is added.
- [ ] **Utilities.** Check Game library, Artwork & captures, and System & activity. Verify at most five cards per row, vertical movement between groups, shoulder/page inputs, Back, mouse activation and distinct refresh, restore and scan icons.
- [ ] **Games grid.** Advance beyond the first row, change sort and filter, leave and return to Games, and verify restored focus and readable, unclipped active cards. Include 720p and the actual TV resolution at normal and larger text sizes.
- [ ] **Prism and media.** Read labels, values and confirmation text from the couch in both dashboard and external modes. Check focus, Back, contrast and motion settings and, when available, a second controller family. Test ordinary volume and media navigation, Media shelves, and launch/return with a harmless app.

- [ ] **Podcasts (issue #23).** With a test OPML file in Downloads: Media → Podcasts → Set up podcasts, import it, and wait for episodes. From a cold launcher (no mouse or keyboard input since start), choose an episode with the controller only. Record whether audio starts, or the "Audio could not start from the controller" message appears (that is the autoplay finding). Launch a game; audio keeps playing. Open Prism over the game: pause, resume, skip back and forward (or confirm skip is hidden for a stream that can't skip), change the podcast volume and mute. Close Prism and confirm the game has focus and input again. Negative control: play something in another media app first; its playback and volume, the game's volume and the Windows volume stay unchanged throughout. Exit GameNow from Prism Power and confirm the podcast stops.
- [ ] **Podcast artwork.** In both the episode list and Prism, at the TV resolution with normal and Larger text: normal artwork shows; a feed whose picture is missing, 404, not an image or slow shows initials in the same square, with no layout jump, focus loss or blocked playback. Restart GameNow and confirm the episode resumes where it stopped.

Keep this checklist to routine and reversible playtest actions. Leave destructive power, display, shell, update/rollback and other system-effect paths to isolated automated checks or a separately authorized test plan.

## Record evidence

Add an owner-confirmed result to [HANDOFF.md](HANDOFF.md) and remaining failures to [KNOWN_ISSUES.md](KNOWN_ISSUES.md). Record a fix and its verified scope in [CHANGELOG.md](CHANGELOG.md). Until the owner reports a result for a specific build, leave the corresponding physical check open.
