---
triggers:
  - '\b(screenshots?|snapshots?|visual (test|check|regression)|pixel|re-?render)\b'
  - '\b(ui|ux|e2e|browser|playwright) (test|check|walk|sweep|audit)s?\b'
  - '\b(walk|audit|check) (every|all|the whole) (screen|page|app)\b'
---
[rule:ui-checks-fast] **Check UI with code; look at pictures only when a check fails.** A full re-render of locked screenshots costs minutes. Both add up fast.

Browser tests (the walker, screenshots, the full suite) run in CI after a push, never during dev or on a commit.

| Step | What runs | When |
|---|---|---|
| 1. Rules as code | One walker test opens every screen at 390, 768 and 1280 px and prints faults as text: one h1, controls ≥ 44 px, no sideways scroll, main button in view near its field, axe, no 404 or console error. | CI, after each push |
| 2. Screenshots | Locked screenshots of every screen. A rewrite names only the screens a change reached: `--grep 'account\|wallet'` or the spec file. | CI; a rewrite only for a visual change |
| 3. Fix a CI failure | Locally, only the failed spec or `--grep` the failed test. Fix from the text output first. | On a CI failure |
| 4. Look | Only the diff picture of a failed shot, one at a time. Never read a whole set to "check it looks right". | On a CI failure |

- The one exception to "never read a set of pictures": the `ui-reviewer` agent looks at one target by eye when a session or the owner asks ([[ui-review-criteria]]). It saves no picture and adds no test.
- Before a commit: lint plus the unit, integration and API tests of the changed files (the commit hook runs them).
- During dev, check a screen in Chrome (`read_page`/`get_page_text` text over screenshots). At a set size (iPad, phone, any width): a saved tablet or phone browser profile resized as needed, never a Chrome resize. Signed-in pages: the user signs in once in that window; save it with `await page.context().storageState({ path: '/Users/you/.config/claude-browsers/<tool>-signin.json' })` and every later session starts signed in.
- A project without the walker gets one in its first UI change, as `e2e/screens.spec.ts` (the screen sweep in [[browser-tests-minimal]]): use the shape of a `web/e2e/ux.spec.ts` (`walk()` over a list of paths per role). The locked screenshots live in the same file.
