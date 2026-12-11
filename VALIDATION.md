# GameNow - Obsidian validation

Track results by executable commit, Windows build, controller, resolution, DPI and GameNow text size. Record pass, fail or untested with repro steps. Linux and Chromium check logic and rendering. Windows Actions tests packaging. The owner verifies actual WebView2, TV output and physical input.

## Verified automated baseline

For commit `0e33e949c50d4eeb957d820758a4de40cd51feef`, Linux had 495 Python passes, one Windows-only skip and 75 JavaScript passes. Chromium verified Utilities navigation, optional importing and X → Rename. Windows Actions passed both suites and the packaged executable self-test. The published artifact and checksum are recorded in [HANDOFF.md](HANDOFF.md). The physical checklist below remains open for this build. [Windows CI](https://github.com/xk4l1br384/GameNow/actions/runs/48695911781)

## Prepare the isolated playtest

- [ ] Use the verified GameNow - Obsidian prerelease listed in [HANDOFF.md](HANDOFF.md). Confirm the build in `self-test.json` and compare `Get-FileHash .\GameNow-Obsidian-ChatGPT.exe -Algorithm SHA256` to `SHA256.txt`.
- [ ] Close all GameNow builds and supervisors before starting. If another launcher is configured as the Windows shell, use a separate test environment. Launch the verified executable manually from an ordinary Windows desktop.
- [ ] Use only the isolated playtest data at `%APPDATA%\GameNow-Preview`. Use test shortcuts and copies of non-sensitive fixtures. Keep credentials and identifying details out of screenshots and logs shared for diagnosis.

## Release acceptance

- [ ] **Shutdown.** Open Prism → Power from the dashboard and from a harmless running app. Cancel **Exit GameNow** once, then confirm it. Check that GameNow-owned processes and windows close, the other app stays running, and immediate relaunch succeeds. Repeat with Alt+F4 on the main window.
- [ ] **Categories and aliases.** Add a non-Steam shortcut, set Shelf to Game, find it in Games, then set it back to App. Verify focus and ordering. Open X → Rename on both game and app shortcuts. Cancel once, then save via controller keyboard and restart. Confirm the display name persists, the original name restores it, and the launch target, artwork, favourites and history stay with the shortcut.
- [ ] **Discovery and offline entries.** With a test profile or data copy, confirm auto-import starts Off. Refresh with a known new store title, verify availability updates, and import one title explicitly. Enable auto-import and refresh twice, checking duplicates and explicit Hide. Turn it off and relaunch. Check that an already unavailable shortcut retains its metadata and that a direct missing executable gives a clear message.
- [ ] **Folder scan.** Use a small, known local test folder. Cancel once, then choose one candidate, rescan and verify deduplication. Check that only the selected shortcut is added.
- [ ] **Utilities.** Check Game library, Artwork & captures, and System & activity. Verify at most five cards per row, vertical movement between groups, shoulder/page inputs, Back, mouse activation and distinct refresh, restore and scan icons.
- [ ] **Games grid.** Advance beyond the first row, change sort and filter, leave and return to Games, and verify restored focus and readable, unclipped active cards. Include 720p and the actual TV resolution at normal and larger text sizes.
- [ ] **Prism and media.** Read labels, values and confirmation text from the couch in both dashboard and external modes. Check focus, Back, contrast and motion settings and, when available, a second controller family. Test ordinary volume and media navigation, Media shelves, and launch/return with a harmless app.

Keep this checklist to routine and reversible playtest actions. Leave destructive power, display, shell, update/rollback and other system-effect paths to isolated automated checks or a separately authorized test plan.

## Record evidence

Add an owner-confirmed result to [HANDOFF.md](HANDOFF.md) and remaining failures to [KNOWN_ISSUES.md](KNOWN_ISSUES.md). Record a fix and its verified scope in [CHANGELOG.md](CHANGELOG.md). Until the owner reports a result for a specific build, leave the corresponding physical check open.
