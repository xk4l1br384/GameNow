# GameNow - Obsidian development guide

GameNow is the parent brand and repository name. GameNow - Obsidian is its controller-first Windows gaming and entertainment product. GameNow - Delta is a possible future mobile companion outside active development. Older model names identify historical builds and delivery infrastructure. These instructions govern the currently authorized isolated delivery line of `xk4l1br384/GameNow`. Start with [HANDOFF.md](HANDOFF.md), then read [ARCHITECTURE.md](ARCHITECTURE.md), [DECISIONS.md](DECISIONS.md), [KNOWN_ISSUES.md](KNOWN_ISSUES.md), and [ROADMAP.md](ROADMAP.md). [VALIDATION.md](VALIDATION.md) defines the playtest. This file is the current development operating guide. It is the authoritative repository instruction file for all coding agents.

## Recover context at the start of every session

1. Verify the checkout is `xk4l1br384/GameNow`. Record the local branch and commit, inspect tracked and untracked changes, and verify the current authorized remote tip of `ui-obsidian-chatgpt`.
2. Read AGENTS.md and HANDOFF.md from the verified baseline.
3. Review KNOWN_ISSUES.md and ROADMAP.md, then inspect recent commits, relevant PRs and validation evidence on the authorized delivery line.
4. Identify unfinished work and the next owner-approved assignment before starting implementation. Roadmap priority alone grants no authorization. Recover context from the repository and current assignment.
5. Use the [session-start template](docs/development/session-start.md) to capture the baseline and blockers when handing off or resuming work.

## Ownership and delivery

- The owner sets direction, approves major product and architecture changes, authorizes delivery and provides physical Windows, TV and controller playtesting.
- ChatGPT leads development, design, architecture and roadmap planning. It investigates issues, prepares bounded implementation assignments, implements when appropriate, and reviews significant changes before release when practical.
- Codex implements and tests milestones, resolves integration issues, prepares PRs and validated builds, and updates the durable record with results and exact blockers.
- Claude independently reviews architecture, security and implementation. Gemini researches alternatives and reviews technical choices. Both may implement when authorized. Dotto independently reviews quality, security, architecture, performance and regressions. Evaluate findings on evidence and technical merit.
- Fetch the current `ui-obsidian-chatgpt` tip, check for local edits, and create a feature branch from that tip. Use the existing cloud checkout. Open PRs only against `ui-obsidian-chatgpt`. Keep them unmerged until authorized and respect GitHub review and status requirements.
- Preserve legacy branches and releases. Keep `main`, Claude's branches and production release operations outside the current workflow. Never force-push, overwrite unrelated work or automatically merge legacy implementations. Deleting, renaming or merging existing branches requires separate authorization. Keep approved branding separate from executable naming, app-data migration and release infrastructure.
- The target unified structure is `main` for stable releases, `develop` for active development and playtesting, and `feature/*`, `fix/*` and `docs/*` for scoped work. This is a proposal. Continue using `ui-obsidian-chatgpt` until the owner approves and validates migration.
- The current delivery workflow can publish a prerelease after a qualifying push to `ui-obsidian-chatgpt`. Keep documentation-only PRs on feature branches for review. When delivery is authorized, verify the exact merge SHA, Windows workflow, packaged self-test, isolated prerelease and downloadable checksum.

## Product requirements

- Build a controller-first, premium Obsidian interface with television-readable type, visible focus and predictable D-pad movement, Back behavior, and focus restoration. Preserve keyboard and mouse access, large text, high contrast and reduced motion.
- Group Utilities into Game library, Artwork & captures, and System & activity. Use at most five cards across, fewer on narrow layouts, and support vertical controller movement. Give refresh, restore and scan distinct icons.
- Respect user-defined categories across library views and display aliases across refreshes and restarts. Keep stable shortcut identity, launch targets, artwork, favourites and history. Explicit Hide remains independent of installation availability.
- Keep manual and offline entries visible. Availability detection is separate from persistence. Automatic importing is per-profile and opt-in. Manual import remains available.
- Keep Surprise Me on Home. Preserve accepted layouts, artwork proportions and the distinctive Obsidian identity. Prioritize responsiveness and couch-distance readability.
- Confirm Exit GameNow from Prism Power and reuse the complete launcher shutdown path. Close GameNow-owned windows and stop input handling while leaving unrelated apps and games running.

## Safety and implementation

- Use `GameNowObsidianPreview.pyw` for the current isolated build. Preserve `%APPDATA%\GameNow-Preview`, its existing mutex and the co-running preflight. Never install this build as the Windows shell or run it alongside another launcher or supervisor.
- Preserve current startup, shell, updater, supervisor and phone-remote isolation. Interactive system controls exist and require the existing safety checks. Never bypass UAC, Defender, SmartScreen, DRM, confirmations, or display reversion. Avoid undocumented registry keys. Keep secrets and owner data out of logs, commits and test fixtures.
- Reuse the service mixins, bounded discovery and atomic config writes. Preserve dependency hashes and avoid new dependencies. Keep the exact `PageApi` and `MenuApi` allow-lists tested. Website windows get no bridge. Actions should resolve and validate stable IDs server-side before acting.
- Route persistent writes through `safeio` and secrets through `secret.protect` and `secret.reveal`. Use `log.write` and omit passwords and network names. Prefer existing `activate` actions to new bridge methods. When the bridge or Utilities action set changes, update the exact contract tests in `tests/test_web_api.py`.
- Use existing CSS tokens, navigation reducers and UI components. Test focus and visibility across 720p and 1080p or larger, including larger text and high contrast when changing layouts.

## Assign, verify and document

Before implementation, check the current branch, relevant PRs, existing behavior and regression risks. Write assignments with scope, authorized branch, affected components, acceptance tests, safety restrictions and deliverables. Use High reasoning effort for substantial coding when available. Where direct assignment is unavailable, provide a copy-ready assignment. Report submission, progress and completion only when verified.

For releases, record the included changes, exact commit and PRs, test outcomes, CI link, verified download when available, and outstanding manual checks. Keep implementation, local tests, CI, packaging, publication and physical playtesting distinct. Tests must mock shutdown, restart, sleep, network disruption and other destructive effects. Address failing checks before integration.

GitHub is the authoritative development record. Recover current repository state before relying on conversation history. Keep handoffs anchored to commits, PRs, decisions, unresolved issues and exact next actions.

Use Python 3.12, Node and headless Chromium with Playwright for browser smoke tests. From the checkout:

```sh
python -m unittest discover -s tests
node --test tests/js/*.test.js
python -m http.server 3000 --bind 127.0.0.1 --directory gamenow/web
```

Use `/preview.html?boot=off` and `/menu-preview.html` for simulated UI. For real page contracts, serve `index.html` with a fake bridge backed by `Api(config_path=<temporary path>, start_threads=False)`. Isolate profile files in tests and mock Windows or destructive calls. Report Linux, browser, Windows CI and physical testing separately.

Every completed development milestone must update HANDOFF.md and CHANGELOG.md before review. Update VALIDATION.md for changed behavior, ARCHITECTURE.md for changed contracts or components, DECISIONS.md for new or superseding decisions, KNOWN_ISSUES.md for remaining or closed issues, and ROADMAP.md when priorities or status change. Include exact revision, test results, pending work and release links when verified.

## Complete a milestone

Before requesting review, inspect the final diff for scope, security and regressions. Run the applicable tests and record commands, results, skips and unrun checks. Record the exact branch, commit and PR, changed files and components, CI and release status, security and regression risks, documentation changes, remaining blockers and exact next steps. Use the [session-handoff template](docs/development/session-handoff.md). A verified code change, passing CI, a published artifact and an owner playtest are separate outcomes.
