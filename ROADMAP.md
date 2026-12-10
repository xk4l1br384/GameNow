# Roadmap

Where GameNow is going and what is left. Completed work is recorded in `CHANGELOG.md`, and the reasons behind choices in `DECISIONS.md`.

## Status at a glance

- Milestones 1–39 are implemented, pushed, and pass CI. Their release builds are published.
- Milestones 18–39 are **not yet validated on the owner's Windows PC/TV**. Validation, using `VALIDATION.md`, is the next step and blocks larger refactors.
- **Interface redesign (GameNow Obsidian):** approved by the owner from screenshots, merged into the release branch and released on 2026-12-10 as "GameNow Obsidian - Claude". Not yet seen on the TV.
- **Podcasts (Pocket Casts):** built on branch `podcasts` (DECISIONS D-53 to D-58) and waiting for the owner's approval from screenshots before it's merged and released.

## Completed milestones

| Phase | Milestones | Theme |
|---|---|---|
| 1 | 1–6 | Item registry and providers; session manager; controller mapping and focus stack (3a); Home shelves (3b); on-screen keyboard and program picker (3c); quick settings (4); mouse fallback (5); hardware controls in the quick menu (6) |
| 2 | 7–10 | Universal search (7); Epic and GOG import (8); RetroArch and per-system shelves (9); Plex Continue Watching (10). Milestone 11 was dropped (DECISIONS D-03). |
| 3 | 12–17 | Play time and stats (12); "What should I play?" (13); couch co-op shelf (14); ambient screensaver (15); phone remote (16); Plex Watchlist (17). The original Home Assistant milestone was dropped (D-04). |
| Review roadmap | 18–23 | Data safety (18); security hardening and Plex races (19); supervisor, safe mode, safe updates and rollback (20–21); performance (22); library service split (23) |
| Review roadmap | 24–39 | SDL3 controllers (24); disconnected banner (25); accessibility (26); app switcher (27); media keys (28); resolution with revert (29); storage and Steam downloads (30); YouTube website fallback (31); Wi-Fi (32); Bluetooth (33); notifications (34); captures (35); profiles (36); Plex Recently Added (37); Control Centre Wi-Fi/Bluetooth (38); final validation checklist (39) |

The numbering of milestones 18–39 follows the consolidated roadmap from the external reviews in `docs/reviews/`: Claude's review GN-01..12 / PR-1..8, and ChatGPT's CG-01..08 plus its milestones 18–37.

## Next (in order)

1. **Pocket Casts:** the owner reviews the screenshots. Once approved, merge `podcasts` into the release branch and release it, then the owner works through "Podcasts (Pocket Casts)" in `VALIDATION.md` with their account.
2. **The Obsidian release on the TV:** the owner updates in-app and works through the "Obsidian redesign" section of `VALIDATION.md`. Fix whatever it finds first.
3. **Owner validation on Windows.** Work through `VALIDATION.md` on the TV PC. Fix whatever it finds before anything else, and record the results in `CHANGELOG.md` and `KNOWN_ISSUES.md`.
4. **Small fixes already known** (see `KNOWN_ISSUES.md`):
   - non-English Wi-Fi authentication values;
   - bring the browser preview mock up to date.
5. **Split `web/app.js` into a dialog registry** (D-29), after validation and with no behaviour change. The JS tests need to grow first, to cover dialog routing.

## Needs an owner decision

| Item | Decision needed | Unblocks |
|---|---|---|
| Code signing (D-43) | Buy a certificate; decide who holds the key and whether CI may use it | No SmartScreen warning |
| WinRT dependency (D-12) | Allow a WinRT package or helper exe? | Track name and artwork in Media; Bluetooth pairing in GameNow; modern Wi-Fi API |
| Control Centre bottom dock (D-50) | Build the horizontal dock as a separate change? It needs the quick-menu window moved and resized over games. | The dock layout from the brief |
| Per-profile website sign-ins | Separate WebView2/Edge profiles per GameNow profile? Costs disk space and sign-ins. | Private website sessions per person |

## Ideas not scheduled

- Per-app automatic HDR or resolution changes.
- Pocket Casts extras: playback speed, a sleep timer, search and Discover, Plus "Files", downloads for offline listening (`KNOWN_ISSUES.md`).
- Rollback of every profile's settings, not just the first (`KNOWN_ISSUES.md`).
