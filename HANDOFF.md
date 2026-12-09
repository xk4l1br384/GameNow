# Handoff

A snapshot of where development stands, for the next session. Rewrite the **Current state** and **Next steps** sections whenever you stop. The history lives in `CHANGELOG.md`.

_Last updated: 2026-12-09, after milestone 39 and the documentation set._

## Current state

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
   - quick menu hints with Swap A/B;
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
