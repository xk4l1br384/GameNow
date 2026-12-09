# AGENTS.md

These instructions apply to any AI coding agent working in this repository.

The rules, commands, conventions and documentation duties are in **`CLAUDE.md`**. They apply to every agent, whatever the tool. Read it first, then `HANDOFF.md`.

In short:
- Read `HANDOFF.md` → `ARCHITECTURE.md` → `DECISIONS.md` → `KNOWN_ISSUES.md` → `ROADMAP.md` before changing code.
- Test with `python -m unittest discover -s tests` and `node --test tests/js/*.test.js`.
- Every push to the release branch publishes a build that the owner installs.
- Add no new dependencies. Never weaken Windows security or bypass DRM.
- Keep the documents current with every change.
