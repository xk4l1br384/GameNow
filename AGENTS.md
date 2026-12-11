# GameNow Obsidian — ChatGPT Edition

These instructions apply to all agents working on the independent ChatGPT edition of `xk4l1br384/GameNow`. Start with [HANDOFF.md](HANDOFF.md), then read [ARCHITECTURE.md](ARCHITECTURE.md), [DECISIONS.md](DECISIONS.md), [KNOWN_ISSUES.md](KNOWN_ISSUES.md), and [ROADMAP.md](ROADMAP.md). [VALIDATION.md](VALIDATION.md) defines the playtest. This file is the edition's operating guide.

## Ownership and delivery

- The owner sets direction, authorizes delivery, and performs physical Windows, TV, and controller playtesting. ChatGPT leads architecture and scope. Codex implements and tests. Dotto independently reviews the diff, risk, and evidence. Record review and owner results only when received.
- Fetch the current `ui-obsidian-chatgpt` tip, check for local edits, and create a feature branch from that tip. Use the existing cloud checkout. Open PRs only against `ui-obsidian-chatgpt`. Keep them unmerged until authorized and respect GitHub review and status requirements.
- Keep `main`, Claude's branches, and production release operations outside this workflow. Never push to them, use them as merge sources, or run their release workflows.
- The ChatGPT delivery workflow can publish a prerelease after a qualifying push to `ui-obsidian-chatgpt`. Keep documentation-only PRs on feature branches for review. When delivery is authorized, verify the exact merge SHA, Windows workflow, packaged self-test, independent prerelease and downloadable checksum.

## Product requirements

- Build a controller-first, premium Obsidian interface with television-readable type, visible focus and predictable D-pad movement, Back behavior, and focus restoration. Preserve keyboard and mouse access, large text, high contrast and reduced motion.
- Group Utilities into Game library, Artwork & captures, and System & activity. Use at most five cards across, fewer on narrow layouts, and support vertical controller movement. Give refresh, restore and scan distinct icons.
- Respect user-defined categories across library views and display aliases across refreshes and restarts. Keep stable shortcut identity, launch targets, artwork, favourites and history. Explicit Hide remains independent of installation availability.
- Keep manual and offline entries visible. Availability detection is separate from persistence. Automatic importing is per-profile and opt-in. Manual import remains available.
- Confirm Exit GameNow from Prism Power and reuse the complete launcher shutdown path. Close GameNow-owned windows and stop input handling while leaving unrelated apps and games running.

## Safety and implementation

- Use `GameNowObsidianPreview.pyw` for the independent edition. Preserve `%APPDATA%\GameNow-Preview`, its existing mutex and the co-running preflight. Never install this edition as the Windows shell or run it alongside another launcher or supervisor.
- Preserve current startup, shell, updater, supervisor and phone-remote isolation. Interactive system controls exist and require the existing safety checks. Never bypass Windows security, DRM, confirmations, or display reversion. Keep secrets and owner data out of logs, commits and test fixtures.
- Reuse the service mixins, bounded discovery and atomic config writes. Preserve dependency hashes and avoid new dependencies. Keep the exact `PageApi` and `MenuApi` allow-lists tested. Website windows get no bridge. Actions should resolve and validate stable IDs server-side before acting.
- Use existing CSS tokens, navigation reducers and UI components. Test focus and visibility across 720p and 1080p or larger, including larger text and high contrast when changing layouts.

## Verify and document

Use Python 3.12, Node and headless Chromium with Playwright for browser smoke tests. From the checkout:

```sh
python -m unittest discover -s tests
node --test tests/js/*.test.js
python -m http.server 3000 --bind 127.0.0.1 --directory gamenow/web
```

Use `/preview.html?boot=off` and `/menu-preview.html` for simulated UI. For real page contracts, serve `index.html` with a fake bridge backed by `Api(config_path=<temporary path>, start_threads=False)`. Isolate profile files in tests and mock Windows or destructive calls. Report Linux, browser, Windows CI and physical testing separately.

Every completed development milestone must update HANDOFF.md and CHANGELOG.md before review. Update VALIDATION.md for changed behavior, ARCHITECTURE.md for changed contracts or components, DECISIONS.md for new or superseding decisions, KNOWN_ISSUES.md for remaining or closed issues, and ROADMAP.md when priorities or status change. Include exact revision, test results, pending work and release links when verified.
