# GameNow - Obsidian validation

## Phase 1A — Windows switcher previews

Use an isolated Preview build with other launcher editions and supervisors stopped. Use harmless test
windows since previews can reveal content on the TV. Confirm the default switcher first, then exit.
For a single test session, open PowerShell in the build folder and run

```powershell
$env:OBSIDIAN_DWM_PREVIEW = '1'
try {
    & '.\GameNow-Obsidian-Preview.exe'
} finally {
    Remove-Item Env:OBSIDIAN_DWM_PREVIEW -ErrorAction SilentlyContinue
}
```

- Open two ordinary apps with changing content. From Home and again over a game, open Control Center,
  Running app, Switch. Only the focused eligible row should display a live, aspect-correct image.
- Check scrolling, a long title, rapid up/down, B to go back, A to switch and repeated open/close.
  Confirm no stale image over another panel and no new close behavior. Test source exit and minimize.
  If the source is unavailable the label and icon must remain usable. Refocus after restoring a window.
- Check 720p, 1080p and 4K, mixed DPI, high contrast and larger text. Inspect thumbnail layering against
  WebView2 and the focus outline. Check that the game receives no simultaneous menu input.
- Repeat with Steam, a non-Steam game and VacuumTube. Record controller, scaling, host and any blank or
  misplaced thumbnails. Exit and relaunch without the flag to restore the baseline.
- Browser smoke test with Python Playwright and Chromium: `python tests/browser/switch_preview.py`.
  This simulates both bridge shapes with menu markup. It cannot validate native compositing.

## Merged 2026-12-16/17 (#72-#80, #55): hardware status

All merged with passing CI. Not yet verified on the TV: Orbit controls and hints (#72, #75, #79, #80), brand picker (#73, #74), Steam catalog, QR setup and install handoff (#76-#78) including Windows firewall and phone scanning, and the artwork picker (#55). Record results by commit, as below.

## Steam phone setup checks

On a trusted LAN, open Steam Library in Settings, scan the QR from a phone, connect, and verify status refresh. Repeat with Cancel/B and expiry; verify the URL no longer works. Check controller focus and readability at 720p and 1080p, larger text, and high contrast. Verify Windows firewall behavior and real DPAPI storage on the target PC.


Track results by executable commit, Windows build, controller, resolution, DPI and GameNow text size. Record pass, fail or untested with repro steps. Linux and Chromium check logic and rendering. Windows Actions tests packaging. The owner verifies actual WebView2, TV output and physical input.

## Separate portrait/wide/hero artwork & SteamGridDB picker (D-87)

- With a SteamGridDB API key configured privately on an existing install that has legacy square `.grid` files, launch GameNow (no manual refresh required) and confirm legacy automatic Games covers upgrade to crisp `2:3` portraits (e.g. Sea of Stars, Phantom Blade Zero), **Home** cards fetch wide landscape capsules distinct from the hero backdrop behind them (e.g. Queen's Domain), and existing `wide`, `hero`, or already-portrait covers stay untouched.
- Press `X` on a Steam title and a non-Steam title (from **Games** or **Home → Jump Back In**) and choose **Change artwork**. Confirm the picker opens on **Games cover (2:3)** from Games or **Home card (Wide)** from Home, `LB`/`RB` switches cleanly across **Games cover (2:3)**, **Home card (Wide)**, and **Hero backdrop**, D-pad navigates with visible focus rings and resolution badges, `A` applies the chosen artwork without altering the other two slots, `Y` resets one slot to automatic, `B` closes, and picks persist after restart and across **Utilities → Refresh artwork** (and across profiles). Repeat at 720p/1080p with Larger text, Light theme, and High contrast. Never include the API key in logs or evidence.

## Obsidian Brutalist logo & icon picker (D-89)

- Open **Settings → Appearance → Logo & Icon** with the controller only. Confirm the live preview box and top-bar lockup update immediately as you move Left/Right across **Precision**, **Plate**, **Tokyo Masthead**, and **Compact** on the Logo row, and across **Obsidian Ring**, **Signal Plate**, **Archival Core**, and **Target Reticle** on the Icon row.
- Press `B` to cancel and confirm the previously saved logo and icon return unchanged. Reopen, pick a new logo and icon, press `A` to keep, restart GameNow, and verify the boot splash and top bar preserve the choice across Classic, Orbit, and Spines.
- Check readability at 720p, 1080p, and 4K across Obsidian, Light (archival dark-on-light Precision mark), Night Shift, Signal Run, High contrast, and Larger text.

## Intro video on the first start (D-92)

- Update to a build with the intro. On the next start the Obsidian intro plays full screen with sound, then fades to Home. Note whether the sound plays (WebView2 may start it muted).
- Restart: the intro does not play again; the Startup animation (logo, your `boot.mp4`, or nothing) shows as before.
- Settings → Appearance → **Intro video every start** on, restart: it plays. Restart again: it plays again. Turn it off, restart: it does not.
- While it plays, press A, B and Start (one per start): each skips it straight to Home. Watch for it skipping by itself in the first second with the Steam Controller (the startup input burst seen on Dec 13).
- With Startup animation off and Every start on, the intro still plays; with both off, nothing shows.
- At 1080p and 4K, note whether the 720p clip looks soft from the sofa.

## Orbit filters, tabs, Start hold and tip (D-88)

- Automated: `python -B -m unittest tests.test_layouts` (`StartHoldTests`, and `StartInputLoopTests` driving the real controller loop with a fake clock: tap, 2 s hold, Classic unchanged, a press begun behind a dialog). `node --test tests/js/orbitcore.test.js tests/js/layouts.test.js` (filter order, Favourites only with favourites, fallback, input routing, and Orbit itself on a stand-in page: LT/RT badges, filters, LB/RB, Start tap/hold/close, the 7 s tip and Details).
- Settings → Layout → Orbit, on the TV with a controller. Home opens on **Most played** (with no saved choice). The filter bar shows LT and RT badges. Without favourites the pills are Most played, A to Z, Colour. RT and LT step through them, a message names each, and the choice is kept after a restart.
- Y on a game to favourite it: a **Favourites** pill appears between A to Z and Colour. RT to Favourites: only favourite games are on the field. Unfavourite each in turn: when the last one goes, the filter is Most played and every game is back. Restart with Favourites saved and no favourites: Most played.
- LB and RB on Orbit switch to the other tabs (Games, Media & Apps, Utilities, Settings) and back to Home, where Orbit is as you left it. With the dial open, LB and RB do nothing.
- Start pressed and let go quickly: the Control Centre opens. Start held: the dial opens at two seconds, and letting go then does not also open the Control Centre. With the dial open, tap Start (or B): it closes and the Control Centre does not open. Holding Start in a dialog or the Control Centre and letting go after it closes does nothing on Orbit. On Classic and Spines, Start opens the Control Centre at once as before; the quick menu buttons (View + LB + RB by default) still open the Control Centre everywhere.
- The two-line tip at the bottom left fades about seven seconds after Orbit appears (no fade with Reduce motion), and shows again the next time Home is opened. Press X within the first seven seconds: the tip goes at once and Details never overlaps it. Check at 720p, 1080p and 4K.
- Browser preview: `preview.html?layout=orbit`: M opens and closes the dial, Escape tapped opens the Control Centre, PageUp/PageDown step the filters, Tab/Shift+Tab switch tabs.

## Launch and update restart race

- Run `python -m unittest discover -s tests -p test_in_app_updater.py`. Two deterministic cases use a temporary feed and mock process starts and exit. One holds the launch before process tracking and verifies waiting and cancellation. The other resumes tile resolution after restart is reserved and verifies that the launch is refused.
- For a separately authorized Windows update lab, use the disposable packages in the checklist below. Confirm that a launch already under way holds the update, including after coming Home with the game still running. After the update commits to restarting, a new launch must not start. Record the candidate SHA and actual Windows results.

## Spines layout (D-86)

- Settings → Layout: A cycles Classic → Orbit → Spines → Classic, and the choice is kept after a restart. With Classic, Home looks exactly as before.
- On Spines with the controller only: left and right move one spine at a time; LB and RB (and up and down) jump to the next or previous section and the colour-bar map at the top follows; B goes back to the start of the shelf.
- The selected spine opens wide with its art and the game's logo (or its name when there is no logo). Games with no art show the name, not a blank spine. Check a light logo, a dark logo and a game with no artwork.
- Start a game, press the Guide or menu combo to come back: it is first on the shelf under Playing, marked Running, and A goes back to it. Quit the game: Playing goes away and the game is selected again.
- Y opens the letter jump; left and right pick a letter (letters with no games are dimmed), A jumps there, B closes it.
- X on a game opens the usual options dialog (favourite, hide, rename, artwork). A on an Apps, Utilities or Settings spine does what the same card does in Classic; a switch shows On or Off and changes.
- View jumps to Settings and View or B comes back to where you were.
- Start opens the Control Centre, dropping from the top while the shelf slides down and dims; B closes it.
- The clock, controller and network icons stay at the top right and don't overlap the map, at 720p, 1080p and 4K.
- Repeat a quick pass with Light, High contrast, Larger text and Reduce motion (no sliding, nothing cut off).
- Spines takes the theme's colours: change Settings → Theme and the shelf, text, focus ring and switches follow it (after the Themes picker lands, also Night Shift and Signal Run). High contrast still wins.

## Obsidian Orbit (D-85)

- Settings → **Layout** (first under Appearance) reads Classic. Press A: it reads Orbit and a short message says so. Press A again: Spines (D-86), and once more: Classic. Leave it on Orbit and restart GameNow: it's still Orbit.
- Home in Orbit: covers on a round field, the most recently played nearest the middle, the clock in the middle when nothing runs. The game under the lens fills the panel on the left (logo or name, last played, play time). Check at 720p, 1080p and 4K: nothing is cut off and the field is round, not stretched.
- Left stick: the lens moves smoothly with no lag you can feel; games near it grow; let go and it settles on one game. Push only a little: it moves slowly. D-pad: one game at a time in that direction. The stick no longer jumps between items in Orbit, and still works as before on the other tabs.
- LT and RT (LB and RB before D-88): the covers glide between the filters, a message names each, and the choice is kept after a restart. In Colour, covers of the same colour sit together (it may take a few seconds after the first start while the covers are read).
- A on a game starts it; when it's running, A on it switches back to it. X shows details, and X or B hides them. Y favourites (the star shows, Unfavourite next time). View opens the same options as on Classic. B with no details goes to the game nearest the middle.
- Start held for two seconds (Start tapped before D-88) opens the dial. With nothing running, Back to game is greyed out. Point with the stick at each of the eight wedges, and with the D-pad. Wi-Fi and Bluetooth opens a second dial; B goes back. Each wedge opens what it says: Search, Media & Apps, the Control Centre, Settings, Utilities, All games, the Wi-Fi and Bluetooth screens. B from the first dial or Start closes it.
- From Games, Media & Apps, Utilities or Settings (opened from the dial), B on the top tabs comes back to Orbit. LB and RB still switch tabs there.
- With a game running, go back to GameNow: the game is in the middle with Playing now, Back to game is on the dial and works. The Control Centre still opens from the Xbox button and the quick menu as before.
- Settings → Theme Light, High contrast on, Text size Larger, Reduce motion on, Light on resources on: Orbit follows each (no glide with Reduce motion or Light on resources; a yellow ring with High contrast). The focus ring shows on bright and dark covers.
- Settings → Theme Night Shift, then Signal Run: Orbit's background, panel text, rings, dial and focus ring take the theme's colours, and the current filter pill (LT/RT) has the theme's accent outline. With High contrast on, it's black and yellow whatever the theme.
- With Orbit on, watch GameNow's CPU in Task Manager while moving the stick, and compare with Classic.
- In `gamenow.log`, the switch shows `layout: orbit`; no errors from the page.

## Clock options (D-84)

- With the controller only, open Settings → Clock. Up and down move between the rows, left and right change the value, A on Close or B closes. The Settings row shows the new choice.
- Time format: Automatic shows the clock as before. 12-hour shows AM/PM; 24-hour shows 19:05 and 00:05 (check just after midnight if you can).
- Show the date: Day puts the weekday before the time at the top right; Day and date adds the day and month. Off hides both.
- Clock size Large: the time at the top right is bigger and nothing in the top bar overlaps or is cut off, at 720p, 1080p and 4K, with Larger text, Light and High contrast.
- Turn on the dim screen (Settings → Idle screen → Dim, and Screen dimming 5 min) and the screensaver: both show the date line when it's on, and are bigger with Large.
- Restart GameNow: the choices are kept.

## Light on resources (D-83)

- On the TV with the controller: Settings, press Down to **Light on resources** (third under Appearance, after Layout and Theme) and press A. The switch turns on and a short message shows. Without leaving Settings: the background is plain, the selected card has no glow (the outline is still clear), and moving between cards doesn't slide or zoom. Focus glow, Dynamic background, Reduce motion, Startup animation and Idle screen show the new values.
- Leave GameNow idle until the screen dims: a dark screen with a clock, not artwork. Restart GameNow: no startup animation, and the switch is still on.
- Set Focus glow to Soft by hand, then turn Light on resources off: Glow stays Soft, and the other four go back to what they were before.
- Open the Control Centre with the switch on: no glow round its tiles and no sliding.
- Optional, on the mini PC: compare GameNow's CPU and GPU in Task Manager on Home, with the switch on and off.

## Control Centre returns to GameNow without freezing (PR #61, build 39 freeze)

- Open VacuumTube from the YouTube tile, in a window as on build 39. Open the Control Centre and choose **Back to GameNow**: GameNow comes forward on the YouTube tile and the controller moves around Home. Repeat five times, then the same with **Close VacuumTube** and **Force close**.
- Do the same over a non-Steam game and a Steam game: one return each, no freeze.
- Launch a Steam game and a non-Steam game: GameNow still sits behind the game during launch (not over it), and is on top again after the return (the taskbar doesn't cover it).
- In `%APPDATA%\GameNow-Preview\gamenow.log` (Preview builds; `%APPDATA%\GameNow\` otherwise), each return shows one `launch:` timing line and no `Timeout` block. A `Timeout (0:00:30)!` block followed by thread stacks means the controller loop froze: save the log.

## Mouse pointer hides in GameNow (PR #59)

- Start GameNow with the mouse pointer parked in the middle of the TV: no pointer shows. Nudge the mouse a couple of pixels: it stays hidden. Move it properly: it shows, then hides about 2 s after it stops.
- With the pointer showing, press any controller button without touching the mouse: the pointer disappears straight away. If it stays until the mouse moves, note that (WebView2 not repainting the cursor).
- With the pointer hidden, click a tile and scroll a list: the pointer shows and the click and scroll work as before.
- Quit a game back to GameNow: no pointer. Open the Quick Menu over a running game with the pointer over it: no pointer until the mouse moves; then it shows and hides again after 2 s.
- Screensaver and dark screen: a click still wakes them as in #45, with nothing launched.
- Outside GameNow (the desktop, a game, Netflix in mouse mode) the Windows pointer is unchanged.

## Folder tree and Game drive (D-81)

- On the TV with the controller, open Settings → Game drive and press A until it shows the drive your games are on (for example G:). It should list only local drives, not network or DVD drives. Unplug a USB drive you chose: the card says "(not connected)".
- Utilities → Scan folder: press Up to the folder box, then A. The tree opens with that drive open (or open down to the folder you last scanned). Right opens a folder underneath, Left closes it or goes up, LT/RT page through a long list. A on a folder fills the box and moves to Scan; Scan finds the games as before. Y in the tree and X on the box open the keyboard instead.
- Add game → Non-Steam game → Scan a folder: the same tree on the folder box. Back from the tree returns to the box without changing it.
- Check that hidden folders, $Recycle.Bin, System Volume Information and junctions such as Documents and Settings aren't listed, and that a slow or sleeping USB drive doesn't freeze GameNow for more than a few seconds.
- Read it from the couch at 1080p and 4K, with Larger text, Light and High contrast: indentation, the ▸/▾ markers and the focus ring are clear.

## Local-program focus / dual-input fix (D-79) and VacuumTube YouTube player (D-80)

- **Local-program dual-input fix (D-79):** Launch VacuumTube (both as a Program shortcut and via Settings → YouTube) and Castlevania Belmont's Curse with the Xbox Elite Series 2 controller on the 65" 4K TV. Confirm GameNow stops receiving D-pad/A/B/LB/RB/View presses while the app is in front, no 1 s nudge loop appears in `gamenow.log`, B inside the app never dismisses GameNow's splash, returning from the app (including first-frame LB/RB/View releases and held sticks/triggers) ignores residual input until neutral, an intervening prompt during launch or deferred exit is never covered or stolen from, a deferred local game exiting into a brief blank foreground or desktop shell restores GameNow cleanly after `BLANK_SETTLE` (1 s) without staying stuck underneath (while an intervening prompt keeps GameNow underneath until the prompt closes or you recall), Quick Menu shows **Switch to** and **Close app** and performs controller-only exit safely without escalating after the window closes, and Steam cold-start plus Edge TV/Web tiles and native file pickers have no regressions.
- **VacuumTube YouTube player (D-80):** First verify VacuumTube works in a trusted desktop run (guest playback and private sign-in persistence — keep credentials/private details out of logs and screenshots, and confirm it opens a single top-level window since multi-window skips automatic nudge). Configure `VacuumTube.exe` under Settings → YouTube (confirm **Choose VacuumTube.exe** / **Find installed VacuumTube** work without displaying raw local paths, and check UI readability at 720p/1080p/4K with normal, Larger text, and High contrast). Launch YouTube from Media & Apps and from Home → Jump Back In (`recent:stock-youtube`): verify cold launch starts fullscreen with native controller input even if an earlier Edge TV controller override existed (and X-menu hides the inert Controller works as cycle), warm activation when already open fullscreen or minimized leaves it fullscreen without desktop flash on quit, and record the warm-windowed limitation (**known limitation until accepted or resolved**: turn on VacuumTube's own persistent Fullscreen setting and verify warm launch stays fullscreen). Measure elapsed return time and confirm lingering Electron helper processes do not hold the cover after quitting, and exact focus returns to `stock-youtube` or `recent:stock-youtube`. Test missing/moved `VacuumTube.exe`, early exit, and never-seen timeout to verify the 3-choice prompt (**Set up VacuumTube** default, **Open in browser**, **Back**) appears with no silent browser fallback (D-75's 25 s timeout stays Retry/Back while an ordinary local process is still running), verify **Open in browser** opens regular YouTube and returns focus to the originating tile, verify View+LB+RB quick-menu chord does not leak unwanted actions into VacuumTube, and test the Steam Controller via Valve Puck separately (recording Steam Input Desktop configuration behavior honestly).

## Library import save and retry

- Run `python -m unittest discover -s tests -p test_import_saves.py` to exercise write failures with a temporary profile. Check manual shortcuts, folder selection and token reuse, restoring a hidden store entry, automatic import on the next scan, and a cold reload preserving offline shortcuts, aliases, favourites and history.
- Run `python tests/browser/nonsteam_add.py` with Chromium and Playwright. The mock first rejects the save. Confirm the error appears, the form retains its values and retry adds the game once. For the physical Windows playtest, check the same workflow for the non-Steam form and the folder and store checklists in a disposable profile using a simulated write failure.

## Home and Games tweaks after build 35

- Home: cards are larger and a bit taller than in build 35; Surprise me and All Games icons are bigger. Nothing is clipped with Larger text and the next-shelf line still shows.
- Home and Media & Apps: the shelf counter (1/7 and dots) is on the left edge; scroll a long shelf left and right and check no card passes under it.
- Games: move around the grid; the selected game's artwork appears behind the library after a short pause, and holding the D-pad stays smooth. With Dynamic background off or High contrast on, no artwork shows.

## Home look (Home Option B, part 2)

- On the TV from the couch, open Home: one shelf under a tall hero, with the title and buttons just above the shelf and a line under it naming the next shelf. Press Down through every shelf: the line always names the shelf that comes next, and it is gone on the last one. It never takes focus.
- Check that nothing overlaps the button hints at the bottom, the focus ring is fully visible, and the top bar stays readable over bright artwork. Check Surprise me, All Games and an icon-only program card: dark tiles with a faint coloured glow, icons clear.
- Repeat with Larger text, Light theme and High contrast, and at 720p if possible: nothing clipped, cards readable. Switch LB/RB to Media & Apps and back: Media looks as before, and Home returns without a jump.

## Home main row (Home Option B, part 1)

- On the TV with the controller, open Home with some play history. Confirm the top row is Jump Back In and there is no Your Games shelf under it; Couch Co-op (if any) and Plex/Watchlist come after it.
- Move to the end of Jump Back In: Surprise me, then All Games. Press A on All Games: the Games tab opens at its first game. Press B: Home comes back with All Games selected. Also try LB/RB away and back to Home.
- X on All Games shows no options. With a fresh profile (nothing played), confirm Your Games is the top row and ends with the same two cards. Media & Apps shelves are unchanged.

## Adding a non-Steam game (#41)

- With a fresh disposable profile on Windows, open Utilities → Add game → Non-Steam game. Use only the normal controller. Pick a Start-menu shortcut, or scan a local folder and pick an executable. Check readable focus at 10 ft, the target path and editable name, and Back/Cancel before saving. Confirm save does not launch the game.
- Verify the title in Games (and in Home → Your Games on a profile with nothing played yet) immediately and after restarting. Repeat with manual path. Confirm a missing file and alternate casing of the same executable do not add another item. If an existing Program uses that executable, its shelf should stay unchanged.
- Open the new tile to check normal launch and return, without treating this as the separate #42 fix. Confirm Steam, Program and Website still add as before. Record exact Windows CI and packaged/controller results separately.

## Controller navigation and TV focus (PR #40)

- On the 65-inch TV, run at 3840×2160 and sit about 10 feet away. Read the Games filters on the left at Normal and Larger text, identify focused controls without leaning forward, and check for clipping. Up from the first game row → filters; Left/Right through all three, Y opens Search, Back closes it, Down returns to the grid.
- LB from Home wraps to Settings; RB from Settings wraps to Home. Walk the full cycle in both directions. Select a non-first game, switch away and back, verify focus returns to it. Try rapid alternating presses and verify View + LB + RB opens Control Centre without switching tabs.
- Tab speed (#35): with the full library, press RB around every tab twice, then LB back, on this build and on build 29. On the second lap, Games covers should already be there (no pop-in), Home should open on the shelf you left without sliding, and the highlight should move as soon as the button is let go. Then refresh games or add one, and check Games shows the change. Change the resolution in Control Centre and check every tab still lines up.
- Open Media & Apps: launch an ordinary app, then find and relaunch it via Search. Use X → Move on the Apps shelf to swap two visible neighbors. Relaunch and verify the order persists; Movies & TV / Music shortcuts and their positions should remain unchanged. Verify movie/music tiles appear only on their matching shelf and Move does not appear there.

## Pre-merge Windows CI

`Validate Obsidian PR` runs on opening, reopening, updating or marking a PR ready for review against `ui-obsidian-chatgpt`. All file paths are covered, including docs-only changes. One GitHub-hosted `windows-latest` job installs Python 3.12 packages using `--require-hashes` and runs the existing Python and Node 24 LTS suites. Failed tests fail the job. New runs for the same PR cancel superseded runs. This job validates the source through tests. Executable packaging, release validation and physical playtesting have separate evidence.

On the implementation PR, check **Obsidian Windows Validation** in the Checks tab. Confirm the run's event and base branch, current PR revision, completed dependency installation and result of both suites. Record the run URL and SHA. If GitHub requires approval before running the workflow, leave it pending and report the approval requirement.

### Active ruleset configuration

**Obsidian - Delivery Protection** (ID `29310022`) requires **Obsidian Windows Validation** from **GitHub Actions** (integration `15368`) on `ui-obsidian-chatgpt`. Strict up-to-date validation is enabled, with no bypass actors. The active ruleset requires a PR, blocks force pushes and branch deletion, and requires zero approving reviews. [Ruleset](https://github.com/xk4l1br384/GameNow/rulesets/29310022)

A check name and app source identify the result but do not secure the workflow definition. A contributor who can change workflows, manifests, test discovery or tests could weaken what runs or report the same check name from another GitHub Actions job. Require trusted review of those paths and keep automated workers away from delivery writes, merge privileges and workflow administration. GitHub's separately managed required-workflow rules may provide stronger isolation where supported. PR enforcement and a required check alone do not establish owner-only merge authority. Verify repository roles and independent review gates before granting unattended write access.

The validation workflow requests `contents: read`, disables checkout credential persistence and supplies no secrets to the tests. It uses the `pull_request` event and GitHub-hosted runners. Retain those limits for untrusted PR code.

## In-app update confirmation

- The updater suite covers an offer changing to a newer build, a replacement file for the same build, withdrawal, channel changes, an identical refresh and accepting the same confirmation twice. Downloads and process starts are mocked in the confirmation cases.
- In the separately authorized disposable Windows lab below, open the confirmation, let a scheduled check pick up a new offer, and then accept the old dialog. Expect a prompt to check again and no download. Open the dialog again, verify its build and channel, then accept the fresh offer. Check Back before accepting to verify it still cancels the dialog.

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

- [ ] **Local-program dual-input fix and Quick Menu target check (D-79).** Launch VacuumTube and Castlevania Belmont's Curse with the Xbox Elite Series 2 controller on the 65" 4K TV: verify GameNow takes zero controller input while the app is in front, `gamenow.log` shows no 1 s nudge loop, B never dismisses the splash underneath the app, first-frame LB/RB/View releases and held sticks/triggers do not fire on return until neutral, intervening prompts during launch or deferred exit keep focus, a deferred local game exiting into a brief blank foreground or desktop shell restores GameNow once settled (1 s) without leaving input stuck (while a foreign prompt keeps GameNow underneath until dismissed or recalled), Quick Menu Switch/Close performs controller-only exit cleanly on VacuumTube without leaking into unrelated windows, native file pickers do not trigger launcher input underneath, and Steam cold-start + Edge TV/Web launches remain unaffected.
- [ ] **VacuumTube YouTube player (D-80).** Confirm a first trusted desktop run (guest playback and private sign-in persistence, no credentials in logs). Under Settings → YouTube, configure `VacuumTube.exe` (no local paths exposed; check UI at 720p/1080p/4K with Larger text & High contrast), confirm cold launch starts fullscreen with native controller input regardless of any older per-tile Edge override (and X-menu hides the inert mode cycle), confirm warm activation when already fullscreen or minimized leaves it fullscreen without desktop flash on quit, record process cleanup and elapsed return time (no helper-held cover) plus exact focus return on `stock-youtube` and `recent:stock-youtube`, keep the warm-windowed limitation visible and verify persistent Fullscreen inside VacuumTube settings, trigger missing-exe and early-exit states to verify the 3-choice prompt (**Set up VacuumTube** default, **Open in browser**, **Back**) with **Open in browser** returning focus to the origin, check View+LB+RB chord behavior, and record Steam Controller via Valve Puck separately.
- [ ] **Steam handoff.** Launch a Steam game from a cold Steam start on the target Windows PC. GameNow should remain behind any legitimate Steam prompt and should not hide on a transient Steam window. Confirm no desktop flash before a fullscreen/borderless game appears. Repeat with a slow or failed launch, Back, and switching to an already-running game. After the wait cap, GameNow should remain visible with Retry/Back; do not kill any process. On quit, confirm focus returns to the originating tile. Normal windowed game borders and intentional Windows prompts are not hidden by GameNow.
- [ ] **Steam prompt at the time limit ([#33](https://github.com/xk4l1br384/GameNow/issues/33)).** Use a Steam game with a launch prompt (Hades shows a DirectX picker) and a controller only. (a) Leave the prompt for more than 25 seconds: it stays in front and usable, and GameNow's "Check Steam for a prompt" sits underneath. Pressing A must not choose Retry in GameNow, including the press that closes the prompt. (b) Answer the prompt: the game starts in front of GameNow (never under it), GameNow's Retry prompt is gone, and quitting the game returns to GameNow on the game's tile with the taskbar hidden. (c) Repeat and cancel the prompt: note whether GameNow comes to the front by itself, and whether Retry and Back work from the controller. If GameNow stays behind, open the quick menu and choose Back to GameNow. Note whether the taskbar shows before always-on-top returns (at most about 2 minutes after launch). (d) Repeat, leave the prompt up, and use the quick menu's Back to GameNow: GameNow comes forward over the prompt.

- [ ] **Theme picker.** On the isolated candidate, Settings → Appearance → Theme: use the D-pad to preview all four palettes, then B. Verify the prior theme and Theme-row focus return with no write. Reopen, apply Night Shift and relaunch; then apply Signal Run and open Prism, including the separate Control Centre window over a game. Confirm that Obsidian and Light profiles open unchanged, larger text wraps without clipping, high contrast and reduced motion override the palette, and custom Prism colours and Light on resources keep their settings. Check 1080p and the 65-inch 4K TV at 6–10 ft, including bright artwork. No production-profile writes or release from this test. Optional simulated flow: `python tests/browser/theme_picker.py`.

- [ ] **No native hide for games outside Steam (#42, D-75).** On the exact candidate in its isolated profile on GAMENOW-DEV, for Castlevania Belmont's Curse and Over The Hill, cold and warm launch: record whether the wallpaper, taskbar or Explorer shows at launch and at quit, any stale "Launching" frame, and the seconds until the tile is usable. Run once quitting at about 24 s (just before the limit: no "isn't showing" prompt, normal return), once playing well past 25 s, once with File Explorer open in the background, and once switching fullscreen/windowed before quitting (GameNow must not take focus). Press B in the game's menus during the first 25 s: GameNow must not jump in front. Press B on the launch screen while it's in front: it clears and GameNow stays, the game keeps starting. Then recheck Hades, Steam Remote Play and one Store app (unchanged). Copy the `launch:` lines from `gamenow.log` for each run (no titles or paths are logged).
- [ ] **Retry never starts a second copy (#42 follow-up, D-82).** Use a game outside Steam whose window GameNow doesn't confirm (Castlevania Belmont's Curse or Over The Hill on builds where the "isn't showing" prompt appears), or click back to GameNow during the first 25 s so it stays in front. At the prompt, press A (Retry): the launch screen comes back, Task Manager shows one copy of the game, the game's window comes forward and GameNow stays behind it (no wallpaper, taskbar or Explorer on quit). Repeat with Back on the launch screen, then choose the same tile again: same result. Repeat choosing an already running program tile from the library: launch screen, then the game in front, and the tile comes back on quit with no desktop. Copy the `launch:` lines from `gamenow.log` (look for "watching it again instead of starting a second copy").
- [ ] **Non-Steam launch and quit cover (#42).** On the exact candidate in the isolated preview profile on GAMENOW-DEV: start Castlevania Belmont's Curse (program shortcut) cold and warm. Record whether the desktop, taskbar or Explorer shows during launch and during quit, that the same tile comes back, and the time until it is usable. Change fullscreen/windowed modes before quitting; GameNow must not take focus while the game process is still running. Confirm return does not cover a launch or exit dialog. Repeat with one Epic or GOG game and Kodi or another app with its own window. Separately launch a Store app such as Netflix: verify it keeps its previous handoff and controller mouse mode works without the full launch timeout. Then: a game whose launcher stub starts the real game; Back on the launch screen; a game that takes longer than 25 seconds to show a window; Alt-Tab and minimize during play; recall and Guide → Back to GameNow during play. Keep window-sampling, camera/TV and controller results separate, and don't record scenarios that were not run.
- [ ] **Steam quit cover (#24 Stage A).** Use the exact candidate in the isolated preview profile on GAMENOW-DEV. Start Hades from GameNow with Steam closed; take the normal Steam prompt, open Options, back out, and quit from Hades without loading a save. Repeat with Steam already open. Record desktop coverage during launch and quit, and separately the time until the Hades tile is usable (`steam return timing` line in `gamenow.log`). Stage A passes on coverage and safe focus, not on a one-second return. Then: an exclusive-fullscreen Steam title; Alt-Tab and minimize during play and back; a real Steam prompt after quitting if one can be produced (GameNow must stay underneath it until it closes or you recall); recall and Guide → Back to GameNow during play; podcast audio and Prism podcast controls during play with a controller; one non-Steam tile (covered too since #42). Check that the taskbar is hidden during the quit wait as well as the wallpaper. Change the game's display mode or resolution in game (window recreation) and confirm the game keeps focus. Check for focus theft, desktop flashes and new display flicker, and compare background CPU/GPU with the current preview in Task Manager. Keep window-sampling results, camera/TV observations and controller results separate, and don't record scenarios that were not run.
- [ ] **Faster Steam return (#24 Stage B).** On the exact candidate, start Hades from GameNow, quit from its menu, and note how long until the Hades tile is usable (the `steam return timing` line gives `window_lost`, `steam_flag_clear`, `exit_confirmed` and the window-lost-to-focused gap; a line "Steam game exit confirmed" means the faster path ran). Expect roughly 2.5 s instead of about 6.5 s, with no desktop or taskbar during the wait. Repeat with Steam's library window open before launch and in front after the quit (the usual wait is expected then). Then: an exclusive-fullscreen Steam title; changing display mode in game; Alt-Tab and minimize; a game that restarts itself (GameNow must not come back between the two runs); a Steam Cloud prompt after quitting if one can be produced (GameNow must stay underneath it). Keep window-sampling, TV and controller results separate.
- [ ] **Shutdown.** Open Prism → Power from the dashboard and from a harmless running app. Cancel **Exit GameNow** once, then confirm it. Check that GameNow-owned processes and windows close, the other app stays running, and immediate relaunch succeeds. Repeat with Alt+F4 on the main window.
- [ ] **Mouse click wakes the screensaver ([#45](https://github.com/xk4l1br384/GameNow/issues/45)).** Set the idle screen to the artwork screensaver and let it start. Move the mouse: it stays. Left-click on a tile's spot: the launcher comes back with the same tile selected and nothing launches. Click again right away (or double-click): still nothing. Click a moment later: that works normally. Repeat once more with the dark screen (after an hour of artwork, or with the dark screen chosen), then wake with a key and with the controller to confirm neither also activates anything.
- [ ] **Escape tap and hold ([#28](https://github.com/xk4l1br384/GameNow/issues/28)).** With a keyboard on the GameNow screen: tap Escape; the Control Centre opens when you let go, and another tap closes it. In a dialog (search with `/`) Escape cancels without opening the Control Centre. Hold Escape: after a moment the "Keep holding Esc to exit GameNow" bar appears; let go at about 2 s and the Control Centre opens instead (no exit). Hold, Alt-Tab away at about 2 s, come back and let go: nothing happens. Hold for 3 s: GameNow exits once without the Control Centre appearing, other apps stay open, and immediate relaunch works; the app that gets focus afterwards receives no stray Escape. In a running game, Escape behaves as the game expects and GameNow doesn't react. Controller: Menu still opens the Control Centre and navigation is unchanged.
- [ ] **Build number under the logo ([#32](https://github.com/xk4l1br384/GameNow/issues/32)).** Download a preview built after #32. Under the GameNow logo, check that the build number matches the release notes ("Build N") and the date and time match `buildInfo.time` in its `self-test.json`, shown in your local time zone. Restart GameNow with the network off: the same line shows. Check that it is readable from the sofa and not clipped at your TV's resolution and Windows scaling, with Larger text on, and that controller movement never stops on it.
- [ ] **Categories and aliases.** Add a non-Steam shortcut, set Shelf to Game, find it in Games, then set it back to App. Verify focus and ordering. Open X → Rename on both game and app shortcuts. Cancel once, then save via controller keyboard and restart. Confirm the display name persists, the original name restores it, and the launch target, artwork, favourites and history stay with the shortcut.
- [ ] **Surprise Me.** From Home, use a fixture library with a missing co-op game. Check Anything and Couch co-op, then restore the installation and refresh. Verify the game remains on its library shelf throughout and returns to the picker after refresh.
- [ ] **Discovery and offline entries.** With a test profile or data copy, confirm auto-import starts Off. Refresh with a known new store title, verify availability updates, and import one title explicitly. Enable auto-import and refresh twice, checking duplicates and explicit Hide. Turn it off and relaunch. Check that an already unavailable shortcut retains its metadata and that a direct missing executable gives a clear message.
- [ ] **Folder scan.** Use a small, known local test folder. Cancel once, then choose one candidate, rescan and verify deduplication. Check that only the selected shortcut is added.
- [ ] **Utilities.** Check Game library, Artwork & captures, and System & activity. Verify at most five cards per row, vertical movement between groups, shoulder/page inputs, Back, mouse activation and distinct refresh, restore and scan icons.
- [ ] **Games grid.** Advance beyond the first row, change sort and filter, leave and return to Games, and verify restored focus and readable, unclipped active cards. Include 720p and the actual TV resolution at normal and larger text sizes.
- [ ] **Prism and media.** Read labels, values and confirmation text from the couch in both dashboard and external modes. Check focus, Back, contrast and motion settings and, when available, a second controller family. Test ordinary volume and media navigation, Media shelves, and launch/return with a harmless app.

- [ ] **Podcasts (issue #23).** With a test OPML file in Downloads: Media → Podcasts → Set up podcasts, import it, and wait for episodes. From a cold launcher (no mouse or keyboard input since start), choose an episode with the controller only. Record whether audio starts, or the "Audio could not start from the controller" message appears (that is the autoplay finding). Launch a game; audio keeps playing. Open Prism over the game: pause, resume, skip back and forward (or confirm skip is hidden for a stream that can't skip), change the podcast volume and mute. Close Prism and confirm the game has focus and input again. Negative control: play something in another media app first; its playback and volume, the game's volume and the Windows volume stay unchanged throughout. Exit GameNow from Prism Power and confirm the podcast stops.
- [ ] **Podcast artwork.** In both the episode list and Prism, at the TV resolution with normal and Larger text: normal artwork shows; a feed whose picture is missing, 404, not an image or slow shows initials in the same square, with no layout jump, focus loss or blocked playback. Restart GameNow and confirm the episode resumes where it stopped.

- [ ] **In-app updater lab ([#22](https://github.com/xk4l1br384/GameNow/issues/22)).** Separately authorized, on GAMENOW-DEV only, because it replaces an exe. Use the four disposable test packages the pull request's "Validate Obsidian PR" run uploads (`GameNow test-stable build 900`, `... build 901`, `GameNow test-preview build 900`, `... build 901`), each in its own subfolder under `C:\GameNow\GameNow_Test`. They keep their data in `%APPDATA%\GameNow-Preview-test-stable` or `-test-preview`, never the real profile, and show build 900 or 901 under the logo. Close every other GameNow first. Lab feed: `python tools/update_lab.py init C:\UpdateLab`, `python tools/update_lab.py publish C:\UpdateLab <test-stable 901 exe> --build 901 --full-release`, set `GAMENOW_UPDATE_LAB=C:\UpdateLab` for the user, sign out and in, and copy build 900 to a folder you can write to. Controller only, recording each result: (a) **Update GameNow** and **Update channel** are the first two Settings items; Update GameNow says "(test feed)"; (b) after the quiet check once Home opens, one "New update available" notice and "Build 901 is ready to install", with nothing downloaded; (c) A opens "Update & Restart?"; Back cancels it; (d) confirm and watch "Downloading N%"; repeat and cancel mid-download; (e) **game still running:** start Hades from GameNow, come back to GameNow without quitting it, confirm the update and see "Waiting for Hades to close" for as long as Hades runs (switch between Hades and GameNow a few times); cancel once while waiting and check nothing changed; confirm again, quit Hades, and see exactly one restart; (f) **Windows protection:** right-click the installed exe after the update, Properties: the General tab shows the "This file came from another computer" security note; SmartScreen's "Windows protected your PC" may appear when the new build starts (answer it; it is not suppressed); a second run where you choose Don't run must put build 900 back with a notice and skip 901; (g) GameNow comes back on build 901 with "GameNow updated to build 901.", Home, settings and library intact; (h) channels: with the test-preview packages the channel starts on Preview; publish 902 without `--full-release` and Preview offers it while Stable doesn't; switching channel clears the offer and checks again, and an older or equal build is never offered. Negative runs from a fresh build 900: `--break bad-checksum` and `--break checksum-mismatch` give "Update refused: the release's checksum file isn't valid"; `--break changed-bytes` stops at download with nothing replaced; `--break no-checksum` gives no offer; a 901 that never reaches Home (for example the build 900 exe published as 901) is put back to 900 within about two minutes with a notice and 901 isn't offered again. Real download path, controlled: clear `GAMENOW_UPDATE_LAB` on a PC with internet; Update GameNow reads the real releases ("You're up to date" for a 900 or 901 test package, since real builds are numbered lower); test packages never install from GitHub ("Test packages install updates only from the test feed"), so the real download and install path is proven by the first Stable build installed by hand and the tiny follow-up release. Each package's `self-test.json` should list "in-app updates read this repository's GitHub releases; release check works" as passing and name its test profile.

Keep this checklist to routine and reversible playtest actions. Leave destructive power, display, shell, update/rollback and other system-effect paths to isolated automated checks or a separately authorized test plan.

## Record evidence

Add an owner-confirmed result to [HANDOFF.md](HANDOFF.md) and remaining failures to [KNOWN_ISSUES.md](KNOWN_ISSUES.md). Record a fix and its verified scope in [CHANGELOG.md](CHANGELOG.md). Until the owner reports a result for a specific build, leave the corresponding physical check open.
