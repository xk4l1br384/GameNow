# GameNow - Obsidian roadmap

## Delivered baseline

The current GameNow - Obsidian prerelease includes Prism and Media, grouped Utilities, safe exit, saved categories and display aliases, availability indicators, manual and offline shortcuts, and opt-in automatic importing. [Verified baseline](HANDOFF.md)

## Next in order

1. Validate the current prerelease on the owner's Windows PC with a physical controller. Record hardware, display settings, and reproducible results against [VALIDATION.md](VALIDATION.md).
2. Fix Games grid clipping and Prism typography in focused PRs. Start from the owner's reproduction, verify focus and scroll in Chromium across resolutions and text sizes, then verify in WebView2 on the TV.
3. Complete the next library improvements:
   - Review and playtest the local issue #11 fix for known-unavailable Surprise Me candidates.
   - Scope provider filters with the owner. Existing manual import source labels and the global auto-import switch are already implemented.
   - Improve folder scanning. Preserve explicit selection and bounds; evaluate multiple remembered roots and deduplication of store and local copies against real library layouts. The controller folder tree and Game drive setting (D-81) are a candidate PR; possible follow-ups: drive labels and free space in the tree, picking an .exe from the same tree for Enter an .exe path, and network shares (owner decision).
4. Podcast player, first slice (issue #23): candidate PR open for review. Next, after the owner's Windows playtest: decide on the autoplay result, then a Pocket Casts provider (sign-in, Up Next, sync) behind the same contract if the owner still wants it.
5. Home layouts (D-85): Obsidian Orbit candidate PR, TV test pending; Obsidian Spines to follow as a second layout through `web/layouts.js`.
6. Scope Universal Now Playing, then a broader Plex Media Hub. Existing media keys and Plex shelves are the baseline. Decide platform dependencies with the owner before implementation.

Dotto independently reviews each milestone. Update the documentation before seeking delivery approval.

## Long-term product direction

| Phase | Direction |
|---|---|
| Foundation and reliability | Stable shutdown, controller navigation, game discovery and categorization, persistent offline entries, optional importing and repeatable releases. |
| Premium interface | TV-readable Prism, artwork and grid polish, accessibility, customization, custom shelves and measured responsiveness. |
| Intelligent game library | Store and local integration, search, recommendations, Surprise Me, play time, history, favourites and storage management. |
| Entertainment hub | Universal Now Playing, Windows media sessions, controller-friendly Plex and supported streaming. Use supported authentication and delegated playback, with DRM safeguards intact. |
| Complete gaming environment | App switching, downloads, captures, notifications, controller management, profiles and owner-approved Windows integration and recovery. |

The owner's latest approved priorities govern sequencing. Repository consolidation and any broader system integration require separate approval and validation.

## GameNow Obsidian Preview branding

The Windows product name is GameNow - Obsidian under the GameNow parent brand (D-60). Apply preview branding in a dedicated PR while preserving installations, saved data and release safeguards. GameNow - Delta remains a possible future mobile companion outside the active roadmap.

## Deferred decisions

- Code signing and key custody (D-43).
- WinRT or a helper for media metadata, Bluetooth and newer Wi-Fi APIs (D-12).
- Separate website sign-ins per profile and dialog modularization (D-39, D-29).

## Historical milestone map

| Phase | Milestones | Theme |
|---|---|---|
| 1 | 1–6 | Item registry and providers; session manager; controller mapping and focus stack (3a); Home shelves (3b); on-screen keyboard and program picker (3c); quick settings (4); mouse fallback (5); hardware controls in the quick menu (6) |
| 2 | 7–10 | Universal search (7); Epic and GOG import (8); RetroArch and per-system shelves (9); Plex Continue Watching (10). Milestone 11 was dropped (DECISIONS D-03). |
| 3 | 12–17 | Play time and stats (12); "What should I play?" (13); couch co-op shelf (14); ambient screensaver (15); phone remote (16); Plex Watchlist (17). The original Home Assistant milestone was dropped (D-04). |
| Review roadmap | 18–23 | Data safety (18); security hardening and Plex races (19); supervisor, safe mode, safe updates and rollback (20–21); performance (22); library service split (23) |
| Review roadmap | 24–39 | SDL3 controllers (24); disconnected banner (25); accessibility (26); app switcher (27); media keys (28); resolution with revert (29); storage and Steam downloads (30); YouTube website fallback (31); Wi-Fi (32); Bluetooth (33); notifications (34); captures (35); profiles (36); Plex Recently Added (37); Control Centre Wi-Fi/Bluetooth (38); final validation checklist (39) |

The legacy numbering of milestones 18–39 follows the consolidated roadmap from the external reviews in `docs/reviews/`: Claude's review GN-01..12 / PR-1..8, and ChatGPT's CG-01..08 plus its milestones 18–37.
