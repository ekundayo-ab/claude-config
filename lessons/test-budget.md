---
triggers:
  - '\b(add|write|new|more)\b.{0,20}\btests?\b'
  - '\btests?\b.{0,20}\b(bloat|too many|pile|prune|cut)\b'
  - '\bregression test\b'
  - '\b(remove|delete|drop|rip out)\b.{0,30}\b(feature|code|button|screen|field|endpoint|hook|skill)\b'
  - '\b(useless|stupid|unnecessary|pointless|worthless|junk)\b.{0,20}\btests?\b'
---
[rule:test-budget] **A new test is the last resort, not the default.** Tests cost time and a slower build. Each one must earn its place. This holds in every repo, ~/.claude (hooks, skills, guards) included.

Before any new test case, in this order:

1. **Removing code?** Delete or edit the tests that covered it. Never add a test that checks the removed thing is gone. The code is gone; nothing can call it.
2. **Search the existing tests** for the behaviour (Grep the test folder, read the nearest test file).
3. **An existing test reaches it?** Change that test: add a row to its table, an assertion to its flow, or fix its expected value. That is the normal path.
4. **No test reaches it**, and it is new behaviour or a bug that really happened → one new test. Put one line in your message first: `Test-gap: <behaviour> — <test file I checked> can't cover it because <why>; fails when <the bug>`. Plant that bug, run only the new test, see it fail, undo. No bug a user or the money would feel means no test.

Never a new test for a rename, a refactor, a removed feature, "the bug class" when one test of it exists, or anything on the list below.

## A worthless test

Never written, and trashed on sight. A test is worthless when it:
- checks code that no longer exists, or an idea the owner turned down;
- re-checks what the type checker, linter or compiler already catches;
- checks a constant, a config value, copy text, a style or a class name instead of behaviour;
- checks a mock or a stub instead of the real code;
- guards nothing a user or the money depends on (a private helper's shape, a log line);
- stays green with its code broken.

At most 3 new test cases in one edit. More cases of one rule → one table-driven test (Go table, `it.each`, `pytest.mark.parametrize`, `subTest` rows).

A new test case needs a test search and a `Test-gap:` line naming its bug (`fails when …`); at most 3 at once, and none while the change only deletes code, unless the user says "PIN" or asks for a test.

Why: Google's testing guide: test behaviour through the public interface, and change a test only when behaviour changes. A test for code that no longer exists tests nothing. Duplicate tests make every later change pay twice.

Source: abseil.io/resources/swe-book/html/ch12.html

## Culling a suite that already bloated

One repo per session, biggest first. Only when the user asks: "shrink the tests in <repo>". It covers every kind of test: Go, Vitest, pytest, browser. Trash first, then fold.

0. **Trash the worthless tests** (list above). One row per test file: file | kind | cases | verdict (keep, fold, trash) | why, in one line. A test whose worth the row can't show by reading gets a planted bug in what it claims to guard (flip a condition, drop a line): run only that test, undo; still green means trash. One commit per kind, `test: trash tests that guard nothing`; the body lists each file with its reason.
1. Measure per-test coverage (Vitest `--coverage` per file). Go: `python3 ~/.claude/playbook/test-shrink/measure_go.py <repo>` runs each test function alone (with `TEST_DATABASE_URL` set to one running Postgres) and lists the tests whose covered blocks another test covers. Python: `uv run --no-project --with coverage python ~/.claude/playbook/test-shrink/measure.py <test file> <source dir>` gives each table row and test function its own coverage, hook subprocesses included.
2. A test whose covered lines are a subset of another test's is a candidate. Fold candidates of one rule into one table test. Line coverage cannot tell apart rows that feed one regex different inputs: those rows stay unless two hit the same branch of the pattern.
3. Copied setup goes to one shared helper (for ~/.claude hooks: `hooks/hooktest.py`'s `load`, `run`, `bash`), and hand-rolled pass counters become `unittest` with `subTest` rows.
4. Keep money-rule tests ([[money-tests-budget]]) and browser flows ([[browser-tests-minimal]]) as they are.
5. Proof: covered lines of the kept code before = after, and one planted bug per folded rule still fails. The commit body gives cases and lines before → after.
