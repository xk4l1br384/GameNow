# Handoff

A snapshot of where development stands, for the next session. Rewrite the **Current state** and **Next steps** sections whenever you stop. The history lives in `CHANGELOG.md`.

_Last updated: 2026-12-10, after releasing branch `prism` as "GameNow Obsidian-Claude"._

## Latest: "GameNow Obsidian-Claude" released (branch `prism` = Pocket Casts + Prism interface)

- **What the owner asked:** "I really like the styling of the ChatGPT build (the interface and prism colour theory) … take everything you learn from reviewing the ChatGPT build and implement it into your build plus all the fixes and any quality of life features."
- **How it was done** (DECISIONS D-59 to D-64):
  1. `prism` branched from `podcasts`.
  2. `ui-obsidian-chatgpt` at `382b1e5` merged (`afc4c77`), keeping Pocket Casts.
  3. The separate ChatGPT distribution removed (`dc0a396`).
  4. The review's findings fixed: library visibility and opt-in adding, Control Centre size and style, icons.
  5. Pocket Casts added to the dock and the Media tab.
- **State:**
  - all tests pass (Python and Node);
  - checked in headless Chromium (both palettes, high contrast, Larger text, Ember accent, 1080p and 720p, and the Control Centre window at 921×486);
  - nothing seen on Windows yet.
- **Released:** the owner approved; `ccr-116640f8-8ttxpi` was fast-forwarded to `prism` with `Release-Name: GameNow Obsidian-Claude`.
- **Next:** the owner works through "Podcasts" and "Prism interface" in `VALIDATION.md`; fix what they find first.
- **The review** of the ChatGPT build (scores, findings H1 to L7) was given to the owner in chat; its conclusions are in CHANGELOG (Unreleased) and DECISIONS D-63.
- **`ui-obsidian-chatgpt`** on the remote stays as it is; ChatGPT may still be developing it. Later commits there are not in `prism`.

## Before that: Pocket Casts (branch `podcasts`, now inside `prism`)

- **What:** the owner asked for Pocket Casts inside GameNow: play podcasts during a game, controlled from the Control Centre with a podcast-only volume, and it "can't feel like a website tacked on". DECISIONS D-53 to D-58 cover the choices.
- **Owner's choices:** use their own Pocket Casts account; offer email/password and Google; build on a separate branch and show screenshots before merging.
- **Google sign-in:** there is no "Sign in with Google" button (D-54). The phone-code sign-in (Pocket Casts' TV flow) works with a Google account, and the email form explains how a Google account adds a password.
- **State:**
  - all tests pass (Python and Node);
  - checked in headless Chromium at 1920×1080 and 1280×720, in all three themes, high contrast and Larger text;
  - the owner tried test build 80 (a manual CI run on `podcasts`, no release): sign-in, the lists and listening during a game work. Podcast artwork was broken (480 px JPEGs don't exist on Pocket Casts' image server); fixed with 400 px and a fallback, plus the start-up error handler no longer reacts to failed pictures. The fix needs a new test build for the owner;
  - still unconfirmed: the Control Centre podcast controls, progress sync, auto-advance (KNOWN_ISSUES "Pocket Casts").
- **Next:**
  1. The owner reviews the screenshots and approves (or asks for changes).
  2. Superseded: Pocket Casts ships inside `prism`.
  3. The owner signs in and works through "Podcasts (Pocket Casts)" in `VALIDATION.md`.
- **Test builds without a release:** run the workflow by hand on the branch (`gh api -X POST repos/xk4l1br384/GameNow/actions/workflows/build-exe.yml/dispatches -f ref=podcasts`). The release job runs only on push, so the build ends as a "GameNow" artifact on the run's page. The owner downloads it from there (signed in to GitHub).
- **Screenshots:** the scratchpad harness (not in the repo) builds state from a real `Api` with a fake Pocket Casts server, then drives the page and the Control Centre with a silent audio clip so the player really plays.

## Before that: the Obsidian redesign is released

- **What:** the owner's interface glow-up ("GameNow Obsidian"; DECISIONS D-44 to D-52), built on branch `ui-obsidian` and approved from screenshots.
- **Release:** merged into `ccr-116640f8-8ttxpi` as a fast-forward.
  - Build 78 published without a name, because of a bug in the new naming step.
  - Build 79 (the fix commit, same app) is the release named "GameNow Obsidian - Claude".
  - The name comes from a `Release-Name:` line in the tip commit's message; see ARCHITECTURE "Build, CI and release".
  - This session type cannot create, edit or delete releases through the API. Only CI publishes.
- **Branches:** `ui-obsidian` is kept. `ui-obsidian-chatgpt` (another tool's redesign) was merged into `prism` at the owner's request, at commit `382b1e5`.
- **Not yet seen in WebView2 on the TV.** The owner is to work through "Obsidian redesign" in `VALIDATION.md`.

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

1. Ask for the owner's results on "Podcasts" and "Prism interface" in `VALIDATION.md`.
2. Wait for, or ask for, the owner's `VALIDATION.md` results. Treat every failure as top priority.
3. Small known fixes, listed in `KNOWN_ISSUES.md`:
   - non-English Wi-Fi authentication values;
   - preview mock data.
4. Then the `app.js` dialog-registry refactor (`ROADMAP.md`, D-29).
5. Raise the owner decisions in `ROADMAP.md` ("Needs an owner decision"): code signing, WinRT, per-profile web sign-ins.

## Gotchas for a new session

- `Api(...)` in tests must use `start_threads=False` and a temp `config_path`. Otherwise it would touch the real `%APPDATA%`.
- `profiles.FILE` points at the real `%APPDATA%\GameNow\profiles.json`. In tests, set `api.profiles_file` to a temp path.
- Windows-only functions return early or `None` off Windows (`win.IS_WINDOWS`). Tests patch them with `unittest.mock`.
- When the page's state changes shape, `tests/test_web_api.py` pins the bridge allow-list and the Utilities card set.
- Shelves arrive at the page as ids. In Python tests, use `api.expand_shelves(api.state())` to get full cards.
- `vendor/` (the SDL3 download), `build/` and `dist/` are git-ignored build outputs.
