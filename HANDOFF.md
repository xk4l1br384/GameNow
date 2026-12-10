# Handoff

A snapshot of where development stands, for the next session. Rewrite the **Current state** and **Next steps** sections whenever you stop. The history lives in `CHANGELOG.md`.

_Last updated: 2026-12-10, after merging and releasing the Obsidian redesign._

## Latest: the Obsidian redesign is released

- **What:** the owner's interface glow-up ("GameNow Obsidian"; DECISIONS D-44 to D-52) was built on branch `ui-obsidian` (stages A–F) and approved by the owner from before/after screenshots.
- **Release:** it was merged into `ccr-116640f8-8ttxpi` as a fast-forward.
  - Build 78 published without a name, because of a bug in the new naming step.
  - Build 79 (the fix commit, same app) is the release named "GameNow Obsidian - Claude".
  - The name comes from a `Release-Name:` line in the tip commit's message; see ARCHITECTURE "Build, CI and release".
  - This session type cannot create, edit or delete releases through the API. Only CI publishes.
- **Branches:**
  - `ui-obsidian` is kept (now equal to the release branch).
  - `ui-obsidian-chatgpt` on the remote is a separate redesign attempt by another tool. It was **not** merged; don't merge it without the owner asking.
- **State:**
  - all tests pass;
  - checked only in headless Chromium (four resolutions, three themes, high contrast, larger text, empty, single and large libraries);
  - not yet seen in WebView2 on the TV.
- **Next:**
  1. The owner works through the "Obsidian redesign" section of `VALIDATION.md` and reports problems.
  2. Fix those first.
- **Screenshots:** a script serialises real `Api(...).state()` and `menu_state()` output with synthetic art, and a Playwright harness drives the page (`window.gn.onInput`) and the menu (`window.ov.onInput`). See CLAUDE.md, "Commands". The harness lived in the session scratchpad and is not in the repo.

## Earlier state (milestones 18–39)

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
