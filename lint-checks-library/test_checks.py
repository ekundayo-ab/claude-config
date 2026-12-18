#!/usr/bin/python3
"""Library checks run against tiny throwaway repos.

    python3 ~/.claude/lint-checks-library/test_checks.py
"""
import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).parent
REACT = {"package.json": '{"dependencies": {"react": "19"}}'}
PARTS = {**REACT, "web/src/index.css": ":root{}", "web/src/components/ui/button.tsx": "b",
         "web/src/components/ui/button.test.tsx": "t"}
RULE = "Every money change runs inside one database transaction so a crash never half applies it.\n"
OTHER = "Refunds go back to the wallet the payment came from, never to a different one.\n"
DEPS = ("type Service struct {\n\tq       *store.Queries\n\thandles *handles.Service\n\tposts   *posts.Service\n}\n\n"
        "// New builds the service.\nfunc New(q *store.Queries, h *handles.Service, p *posts.Service) *Service {\n"
        "\treturn &Service{q: q, handles: h, posts: p}\n}\n\n// Row is one row.\n")
HEAD = ("import { renderApp } from '@/test-utils';\nimport { screen, waitFor } from '@testing-library/react';\n"
        "import userEvent from '@testing-library/user-event';\nimport { describe, expect, test, vi } from 'vitest';\n\n"
        "vi.mock('@/lib/api', async (orig) =>\n  (await import('@/mocks/api')).apiWith(\n    await orig(),\n"
        "    'whoami',\n    'account',\n")
BLOCK = "".join(f"export function step{n}(x: number): number {{\n  return x * {n} + 1;\n}}\n" for n in range(5))

# (label, check, repo files, exit code, text the output holds, text it must not hold)
CASES = [
    ("a copy of 8 code lines padded to 10 by comments passes", "universal/no_copied_code.py",
     {"a.go": "package a\n\n" + DEPS + "type Row struct{ A int }\n", "b.go": "package b\n\n" + DEPS + "type Row struct{ B string }\n"},
     0, (), ()),
    ("a copy of imports and a 6-line header passes", "universal/no_copied_code.py",
     {"a.test.ts": HEAD + "    'site',\n  ),\n);\n", "b.test.ts": HEAD + "    'googleSwitch',\n  ),\n);\n"}, 0, (), ()),
    ("a JS sleep in a unit test or a browser test fails", "universal/no_test_sleep.py",
     {"web/src/a.test.tsx": "await new Promise((r) => setTimeout(r, 50));\n",
      "e2e/b.spec.ts": "await page.waitForTimeout(800);\n"}, 1, ("a.test.tsx:1", "b.spec.ts:1"), ()),
    ("a timeout limit, fake timers and a stub that answers late pass", "universal/no_test_sleep.py",
     {"a.test.ts": "vi.useFakeTimers();\ntest.setTimeout(90_000);\n"
                   "const late = new Promise((r) => setTimeout(() => r([]), 1700));\n"
                   "await page.route(/woff2/, async (route) => {\n"
                   "  await new Promise((done) => setTimeout(done, 400));\n  await route.continue();\n});\n"
                   "await new Promise((r) => setTimeout(r, 0));\n"
                   "for (let i = 0; ; i++) {\n  if (await up()) break;\n  await new Promise((r) => setTimeout(r, 100));\n}\n"},
     0, (), ()),
    ("a bare Go sleep fails; a poll loop and a slow fake pass", "universal/no_test_sleep.py",
     {"x_test.go": "func TestA(t *testing.T) {\n\ttime.Sleep(300 * time.Millisecond)\n}\n\n"
                   "func TestB(t *testing.T) {\n\tfor !done() {\n\t\ttime.Sleep(10 * time.Millisecond)\n\t}\n}\n\n"
                   "func (f *fake) Send() {\n\ttime.Sleep(f.took)\n}\n"}, 1, ("x_test.go:2",), ("x_test.go:7", "x_test.go:12")),
    ("a bare Python sleep fails; a poll loop passes", "universal/no_test_sleep.py",
     {"tests/test_a.py": "def test_a():\n    time.sleep(0.5)\n\ndef test_b():\n    while not ready():\n        time.sleep(0.1)\n"},
     1, ("test_a.py:2",), ("test_a.py:6",)),
    ("a sleep per item in a loop over items fails; one that leaves on the state passes", "universal/no_test_sleep.py",
     {"e2e/a.spec.ts": "for (const key of keys) {\n  await page.keyboard.press(key);\n  await page.waitForTimeout(200);\n}\n"
                       "for (const _ of Array(50)) {\n  if (await ready()) break;\n  await page.waitForTimeout(100);\n}\n"
                       "for (let i = 0; i < 200 && !ready(); i++) await new Promise((r) => setTimeout(r, 10));\n",
      "x_test.go": "func TestA(t *testing.T) {\n\tfor _, c := range cases {\n\t\ttime.Sleep(time.Second)\n\t}\n}\n",
      "tests/test_a.py": "def test_a():\n    for _ in range(50):\n        if ready():\n            return\n        time.sleep(0.1)\n"},
     1, ("a.spec.ts:3", "x_test.go:3"), ("a.spec.ts:7", "a.spec.ts:9", "test_a.py:5")),
    ("a rule sentence in two docs fails", "universal/no_repeated_text.py",
     {"CLAUDE.md": RULE, "docs/money.md": RULE}, 1, (), ()),
    ("a worktree's copy of the docs passes", "universal/no_repeated_text.py",
     {"docs/money.md": RULE, ".claude/worktrees/x/docs/money.md": RULE}, 0, (), ()),
    ("two different sentences pass", "universal/no_repeated_text.py",
     {"CLAUDE.md": RULE, "docs/money.md": OTHER}, 0, (), ()),
    ("a code block copied into a second file fails", "universal/no_copied_code.py",
     {"a.ts": BLOCK, "b.ts": BLOCK}, 1, ("a.ts:", "lines also at b.ts:"), ()),
    ("one hand-written copy and a generated copy pass", "universal/no_copied_code.py",
     {"a.ts": BLOCK, "b.ts": "// Code generated by sqlc. DO NOT EDIT.\n" + BLOCK}, 0, (), ()),
    ("a raw button blocks", "stack-conformance/design_system_components.sh",
     {**PARTS, "web/src/pages/Home.tsx": "<button onClick={go}>Go</button>\n"}, 1, ("web/src/pages/Home.tsx",), ()),
    ("design rules at the repo root need the lock", "design/design_lock.py",
     {"DESIGN.md": "Design canvas: not drawn yet.\n"}, 1, ("DESIGN.md exists but .design-lock.toml",), ()),
    ("an inline style with a runtime value passes", "stack-conformance/no_inline_styles.sh", {**REACT, "a.tsx": (
        "<span style={{ left: `${pct}%` }} />\n"
        "<div style={{ width: size.w * scale, marginTop: 0 }} />\n"
        "<i style={{ background: `var(--${c})` }} />\n")}, 0, (), ()),
    ("an inline style hardcoding a scale value fails", "stack-conformance/no_inline_styles.sh", {**REACT, "a.tsx": (
        "<b style={{ left: `${pct}%` }} />\n"
        "<div style={{\n  width: w,\n  padding: 12,\n}} />\n")}, 1, ("2: <div style={{",), ("1: <b",)),
    ("a style element fails", "stack-conformance/no_inline_styles.sh", {**REACT, "a.tsx": "<style>{CSS}</style>\n"},
     1, (), ()),
    ("golangci skips a module with no go files", "go/golangci_lint.sh",
     {"tools/go.mod": "module example.com/tools\n\ngo 1.24\n"}, 0, (), ()),
]

# file_growth on a repo with one commit (head), then a staged move and new files:
# (label, head files, move, new files, exit code, text the output holds)
GROWTH = [
    ("a moved file is not growth", {"old.ts": "x\n" * 300}, ("old.ts", "new.ts"), {}, 0, ()),
    ("a new long file is growth", {"a.ts": "x\n"}, None, {"b.ts": "x\n" * 300}, 1, ("b.ts: +300",)),
    ("a library check copied in verbatim is not growth", {"a.ts": "x\n"}, None, {
        "scripts/lint-checks/big.py": "x\n" * 300,
        "scripts/lint-checks/.installed-versions": hashlib.sha256(b"x\n" * 300).hexdigest() + "\tbig.py\n"}, 0, ()),
]


def run(check: str, files: dict[str, str]) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as d:
        for name, text in files.items():
            p = Path(d) / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
            if p.suffix == ".sh":
                p.chmod(0o755)
        subprocess.run(["git", "init", "-q"], cwd=d, check=True)
        subprocess.run(["git", "add", "-A"], cwd=d, check=True)
        runner = sys.executable if check.endswith(".py") else "bash"
        return subprocess.run([runner, str(LIB / check)], cwd=d, capture_output=True, text=True)


def growth(head: dict[str, str], move: tuple[str, str] | None, new: dict[str, str]) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as d:
        def git(*a):
            subprocess.run(["git", *a], cwd=d, check=True, capture_output=True)
        git("init", "-q")
        for name, text in head.items():
            (Path(d) / name).write_text(text)
        git("add", "-A")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
        if move:
            git("mv", *move)
        for name, text in new.items():
            (Path(d) / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(d) / name).write_text(text)
        git("add", "-A")
        return subprocess.run(["bash", str(LIB / "universal/file_growth.sh")], cwd=d, capture_output=True, text=True)


class Checks(unittest.TestCase):
    def assert_result(self, r, code, has, lacks=()):
        self.assertEqual(r.returncode, code, r.stdout)
        for w in has:
            self.assertIn(w, r.stdout)
        for w in lacks:
            self.assertNotIn(w, r.stdout)

    def test_checks(self):
        for label, check, files, code, has, lacks in CASES:
            with self.subTest(label):
                self.assert_result(run(check, files), code, has, lacks)
        for label, head, move, new, code, has in GROWTH:
            with self.subTest(label):
                self.assert_result(growth(head, move, new), code, has)


if __name__ == "__main__":
    unittest.main()
