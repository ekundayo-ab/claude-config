#!/usr/bin/env python3
"""no_test_sleep: a test waits for a state, never for a fixed time.

Example of what fails:
    await page.waitForTimeout(800);
    await new Promise((r) => setTimeout(r, 50));
    time.Sleep(300 * time.Millisecond)   // in a Go test, then an assert
    time.sleep(0.5)                       # in a Python test, then an assert

A fixed sleep guesses how fast the machine is. On a busy CI box the guess is
wrong and the test fails at random; on a quiet one it wastes the time.

What passes:
- a poll loop: a sleep inside a `while`, or a `for` with a condition, that checks
  the state each round, the way testify's Eventually works. A loop over items
  (`for (const x of xs)`, Go `range`, Python `for x in xs`) polls only when its
  body leaves on the state (`break` / `return`); otherwise it is a sleep per item;
- `setTimeout(r, 0)`: one turn of the event loop, not a guess at speed;
- a method of a fake (Go `func (f *fake) ...`) or a network stub (Playwright
  `page.route`, MSW `http.get`) that is slow on purpose;
- fake timers, `test.setTimeout(...)` (a limit, not a wait), and
  `setTimeout(() => resolve(value), N)` (a stub that answers late).

Scans tracked test files: *.spec.* and *.test.* (TS/JS), anything under e2e/ or
tests/, *_test.go, test_*.py and *_test.py. Exits 1 on a hit.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

TEST_FILE = re.compile(
    r"(\.(spec|test)\.[cm]?[jt]sx?$|(^|/)(e2e|tests?)/.*\.[cm]?[jt]sx?$|_test\.go$|(^|/)test_[^/]*\.py$|_test\.py$)"
)
SKIP_DIR = re.compile(r"(^|/)(node_modules|vendor|dist|build|test-results|\.claude|\.venv|__pycache__)/")

JS_SLEEP = [
    re.compile(r"\bwaitForTimeout\s*\("),
    # a promise that only resolves after N ms: setTimeout(r, N) with the resolver itself
    re.compile(r"new\s+Promise\s*(?:<[^>]*>)?\s*\(\s*\(?\s*(\w+)\s*\)?\s*=>\s*setTimeout\s*\(\s*\1\s*,"),
]
# setTimeout(r, 0) yields one turn so pending promises settle; it guesses no speed
JS_TICK = re.compile(r"setTimeout\s*\(\s*\w+\s*,\s*0\s*\)")
# a network stub (Playwright route, MSW handler) may answer late on purpose
JS_STUB = re.compile(r"\.route\s*\(|\bhttp\.(get|post|put|patch|delete|all)\s*\(")
GO_SLEEP = re.compile(r"^\s*time\.Sleep\(")
PY_SLEEP = re.compile(r"^\s*(?:await\s+)?(?:time|asyncio)\.sleep\(")
GO_FAKE_METHOD = re.compile(r"^func\s*\(")

FIX = (
    "Fix: wait for the state, not the clock.\n"
    "  Playwright  await expect(locator).toBeVisible() / toHaveText(...), or await expect.poll(() => ...)\n"
    "  Vitest      await vi.waitFor(() => expect(...)), or vi.useFakeTimers() + vi.advanceTimersByTimeAsync(ms)\n"
    "  Go          wait on a channel the code under test closes, or poll the state in a for loop with a deadline\n"
    "  Python      poll the state in a while loop with a deadline"
)


def indent(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


def block_opener(lines: list[str], i: int) -> int:
    """The nearest line above i with less indent: the line that opens i's block (-1: none)."""
    depth = indent(lines[i])
    for j in range(i - 1, -1, -1):
        if lines[j].strip() and indent(lines[j]) < depth:
            return j
    return -1


# A loop over items: JS for-of / for-in, Go range, Python for-in.
FOR_EACH = re.compile(r"\s*for\b(.*\b(of|in)\b|.*\brange\b)")
LOOP = re.compile(r"\s*(for|while)\b")
LEAVES = re.compile(r"\b(break|return)\b")


def body(lines: list[str], j: int) -> list[str]:
    """The lines of the block opened at j: more indented than j, up to the first that is not."""
    out = []
    for line in lines[j + 1 :]:
        if line.strip() and indent(line) <= indent(lines[j]):
            break
        out.append(line)
    return out


def is_poll(lines: list[str], i: int) -> bool:
    """Line i sleeps inside a loop that checks the state each round."""
    if LOOP.match(lines[i]) and not FOR_EACH.match(lines[i]):
        return True  # `for (let i = 0; i < 200 && !ready(); i++) await sleep(10)` on one line
    j = block_opener(lines, i)
    if j < 0 or not LOOP.match(lines[j]):
        return False
    return not FOR_EACH.match(lines[j]) or any(LEAVES.search(x) for x in body(lines, j))


def opener(lines: list[str], i: int) -> str:
    j = block_opener(lines, i)
    return lines[j] if j >= 0 else ""


def hits_in(path: str, text: str) -> list[str]:
    lines = text.splitlines()
    found = []
    for i, line in enumerate(lines):
        code = line.split("#", 1)[0] if path.endswith(".py") else line.split("//", 1)[0]
        if path.endswith(".go"):
            if GO_SLEEP.search(code) and not is_poll(lines, i) and not GO_FAKE_METHOD.match(opener(lines, i)):
                found.append(i)
        elif path.endswith(".py"):
            if PY_SLEEP.search(code) and not is_poll(lines, i):
                found.append(i)
        elif any(p.search(code) for p in JS_SLEEP) and not JS_TICK.search(code):
            if not is_poll(lines, i) and not JS_STUB.search(opener(lines, i)):
                found.append(i)
    return [f"{path}:{i + 1}: {lines[i].strip()[:120]}" for i in found]


def main() -> int:
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False)
    if top.returncode != 0:
        return 0
    root = Path(top.stdout.strip())
    files = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True, check=False).stdout.splitlines()
    hits: list[str] = []
    for f in files:
        if not TEST_FILE.search(f) or SKIP_DIR.search(f):
            continue
        try:
            text = (root / f).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        hits += hits_in(f, text)
    if not hits:
        return 0
    print(f"{len(hits)} fixed sleep(s) in tests:")
    for h in hits:
        print(f"  {h}")
    print(FIX)
    return 1


if __name__ == "__main__":
    sys.exit(main())
