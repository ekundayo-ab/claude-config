---
triggers:
  - '/dev/design|design (page|canvas|board|system|gallery)s?'
  - '\b(screen|e2e|browser|playwright|axe|viewport) (sweep|check|test|coverage)s?\b'
---
[rule:design-pages-no-tests] **The design pages get no automated checks.** `/dev/design` (tokens, components, canvas, canvas full size, explore) is a dev-only drawing tool that never ships. No entry in the app's screen sweep, no e2e or axe test, no nightly run, and the viewport-coverage lint skips those routes. Before sending a board, open it once in light and dark; that look is the check. Once a board is built, the design pages need nothing more.

Why: each design page draws every part or board at once, so a full-page screenshot and an axe scan of it are slow. On one app (2026-11-28) they timed out on the busy CI machine and turned `main` red on an unrelated sheet change, while every app change paid for them.

Apply: when starting work in an app, check its screen sweep and coverage lint for design-page entries and remove them in one commit (a `DEV_ONLY` list in `scripts/lint-checks/viewport_coverage.py`).

Related: a push checks only the screens it touches; the full sweep runs nightly ([[ui-checks-fast]]).
