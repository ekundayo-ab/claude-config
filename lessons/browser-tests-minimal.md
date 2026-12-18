---
triggers:
  - '\b(e2e|end[- ]to[- ]end|playwright|browser) (tests?|specs?|suite|run)\b'
  - '\bflak(y|e|es|iness)\b'
  - '\btest pyramid\b'
  - '\b(flows\.cap|nightly\.max|e2e-budget)\b'
---
[rule:browser-tests-minimal] **A browser test checks only what no faster test can.** Browser tests are slow and flaky. Edge cases, rules, error messages and data handling belong in unit, API and integration tests. Two kinds stay in the browser:

1. **Money flows**, `e2e/flows/`: one file, one `test()` per flow, about 10 at most. A flow belongs here only if, when it breaks, the app makes no money or gives the user no value. One happy path, real server, real database, no mocks. Runs on Chrome (Android phone) and WebKit (iPhone).
2. **One screen sweep**, `e2e/screens.spec.ts`: every screen once at the app's phone width, 768 and 1280 px, light and dark. Nothing cut off, no sideways scroll, contrast passes (axe), nothing jumps after the page draws. Open, check, close. One browser: Chrome unless the app names another in its Playwright config.

Enforced: `scripts/e2e-budget.sh` (copy from `~/.claude/playbook/e2e-budget/`) runs in `make check`. It fails when flows outnumber `e2e/flows.cap`, when `e2e/nightly/` holds a different count than `e2e/nightly.max`, or when a browser test sits anywhere else. A browser check that is neither a money flow nor the sweep moves to a Go or Vitest test.

## Words
- Browser test: drives a real browser (Playwright).
- End-to-end (e2e) test: runs the whole system, browser or API → server → database. An API flow test is e2e without a browser.

## Why these widths
The layout only changes at breakpoints, the widths where the CSS switches layout (Tailwind's `md` = 768, `xl` = 1280). One width per layout covers every width between. The phone width is 390 (today's common iPhone) unless the app's users run smaller phones: then 375 or 360, set once in the app's `screens` project. A cheap sideways-scroll sweep from 320 up guards the smallest phones without a second full pass.

## Playwright config
```ts
retries: 0, // a flaky test is a bug to fix, not a rerun
projects: [
  { name: "android", testDir: "e2e/flows", use: { ...devices["Pixel 7"] } },
  { name: "iphone", testDir: "e2e/flows", use: { ...devices["iPhone 15"] } },
  { name: "screens", testMatch: "screens.spec.ts", use: { ...devices["Desktop Chrome"], viewport: { width: 390, height: 844 } } },
  { name: "nightly", testDir: "e2e/nightly", use: { ...devices["Desktop Chrome"] } },
],
```
Each push runs `android`, `iphone` and `screens`. A nightly CI job runs `nightly`.

## What it costs and what it buys
- Buys: a browser run of minutes, not tens of minutes; fewer reruns; failures that point at the real cause.
- Costs: one-time work moving checks down. Bugs in how the pieces connect are caught only by the flows, so those must stay real.
