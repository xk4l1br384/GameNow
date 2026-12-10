# CLAUDE.md: start here

GameNow is a controller-first, full-screen Windows launcher meant to feel like a games console on a TV. It's written in Python 3.12 with pywebview/WebView2 and ships as a PyInstaller exe. This file holds the working rules. Everything else is in the documents below; read them in this order before changing code:

1. `HANDOFF.md`: the current state, what's in flight, what to do next.
2. `ARCHITECTURE.md`: processes, the `Api` mixins, threads, data files, CI, the module map.
3. `DECISIONS.md`: settled choices and rejected approaches. Don't re-propose a rejected one without new information.
4. `KNOWN_ISSUES.md`: open bugs, unvalidated code, technical debt.
5. `ROADMAP.md`: what's next and what needs an owner decision.
6. `README.md` (user guide), `VALIDATION.md` (Windows test checklist), `CHANGELOG.md` (history), `docs/reviews/` (the reviews behind milestones 18–39 and the GN-/PR-/CG- finding IDs).

## Hard rules

- **Branch:** work on the branch the session designates (historically `ccr-116640f8-8ttxpi`, the repo's HEAD branch). Create a PR only when asked.
- **Every push is a release:** each push to `ccr-116640f8-8ttxpi` or `main` builds and publishes a release that the owner's in-app updater installs. Push only work that's tested and whole. To give a release a name (when the owner asks), put a `Release-Name: <name>` line in the message of the last commit pushed.
- **Commits:** end each message with the attribution lines the session provides. Never put AI model version identifiers in commits, code, comments or docs. Naming the tool that wrote a review, as `docs/reviews/` does, is fine.
- **Privacy:** never write the owner's personal details (name, email, network names, tokens) into the repo, logs or outside requests.
- **Security:** never disable or bypass UAC, Defender, SmartScreen or DRM, and never edit undocumented registry keys (D-02).
- **Dependencies:** no new Python packages; use the standard library plus ctypes (D-11). A new native binary needs a pinned version and a SHA-256 check in CI, as SDL3 has.
- **Validation:** development happens on Linux. Don't call Windows behaviour validated until the owner has tried it (D-14). Add new Windows-facing behaviour to `VALIDATION.md`.

## Commands

```bash
python -m unittest discover -s tests            # Python tests (Windows parts are faked)
node --test tests/js/*.test.js                  # pure JS: nav, osk, search, pick
python -m unittest tests.test_wifi              # one module
```

CI (`.github/workflows/build-exe.yml`) also builds both exes on Windows and runs `GameNow.exe --self-test report.json`.

To check the page by eye in a headless browser (Chromium and Playwright are preinstalled in cloud sessions):
1. Load `gamenow/web/index.html?boot=off` with a fake `window.pywebview.api`.
2. Make `state()` return `Api(config_path=<tmp>, start_threads=False).state()` dumped to JSON.
3. Drive the page with `window.gn.onInput('left'|'down'|'a'|...)` and take screenshots.

## Conventions

- **Back end:** a new feature goes in a mixin under `gamenow/services/`, which is added to `Api`'s bases in `api.py`. Pure logic goes in a separate module with no Windows calls, so it can be tested anywhere. Windows calls go through ctypes in `win.py`, `system.py`, `display.py` or a feature module, guarded by `win.IS_WINDOWS`.
- **New page-callable method:**
  1. Add it to `PageApi` or `MenuApi` in `services/facades.py`.
  2. Update the allow-list in `tests/test_web_api.py` (`test_page_bridge_exposes_only_page_methods`).
  3. Prefer `activate("action:<name>[:arg]")` over new bridge methods.
- **New Utilities card:** update the expected set in `tests/test_web_api.py::test_state_shape`.
- **New setting:**
  1. Add it to `config.DEFAULT_SETTINGS`.
  2. Validate it in `config.settings_from`; bad values fall back to the default.
  3. Expose it in `LibraryMixin._state` if the page needs it.
  4. Add a test.
- **The page must never send paths, window handles or arbitrary ids to act on.** It sends a number or id that Python looks up and re-checks (D-37).
- **Dialogs in `web/app.js`:** a new `modal.kind` needs branches in:
  - `runEffect` (`r.open === ...`);
  - `renderModal`;
  - `handleModal`;
  - `modalHints`;
  - and, if it's wide, the `card.classList.toggle('wide', ...)` list.
- **Styling (GameNow Obsidian):** use the tokens at the top of `style.css` (colours, `--s-*` spacing, `--r-*` radii, `--fs-*` type, `--ring`, `--t-*` motion). Don't add one-off values; add a token. Sizes are multiples of `--px`, and type sizes include `var(--ts)`. Every focusable element needs a visible focus state that isn't colour alone (ring, scale or background). Prism colours live in `prism.css`; the Control Centre (`menu.css`) scales by its own `--u` unit. Check new screens in both palettes (Obsidian, Light), with high contrast, an accent other than Prism, and with Larger text at 1280×720.
- **Control Centre:** a new quick-menu item from `menu_state()` gets a place automatically (`ccgrid.js` puts unknown ids after the known tiles). Give it an icon in `menu.js` `ICONS`, and a slot in `TILE_ORDER` if it belongs elsewhere. Extend `tests/js/ccgrid.test.js`.
- **Files:** every write goes through `safeio.write_json` / `safeio` helpers. Secrets go through `secret.protect` / `secret.reveal`.
- **Logging:** use `log.write(...)`. Never log secrets, passwords or network names.
- **Wording:** UI and docs use short, plain English, written for someone on a sofa with a controller.
- **Tests:** `unittest`, with temp dirs for config (`Api(config_path=..., start_threads=False)`) and `unittest.mock` for Windows calls.

## Keeping the documents current (part of every change)

| When you... | Update |
|---|---|
| finish any change | `CHANGELOG.md` (Unreleased, then dated with the commit hash once pushed) and `HANDOFF.md` |
| add or move a module, thread, data file or CI step | `ARCHITECTURE.md` |
| make or reverse a design choice, or reject an approach | `DECISIONS.md` (new entry; mark the old one superseded) |
| find or fix a bug or limitation | `KNOWN_ISSUES.md` |
| finish or reorder planned work | `ROADMAP.md` |
| change user-visible behaviour | `README.md`, plus `VALIDATION.md` when it needs checking on Windows |

Don't copy the same facts into several files; link to the document that owns them.
