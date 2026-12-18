#!/usr/bin/python3
"""Fail when a block of 10+ lines of code is copied between or within files.

Blank, comment and import lines don't count toward the 10: no function can
hold them.

A copied block drifts: one copy gets the fix, the other keeps the bug. Move it
into one function both places call. jscpd (pinned) finds the clones across Go,
TypeScript, JavaScript, Python and shell; this script runs it over the
git-tracked source files and prints each clone as `file:line: message`.

usage: no_copied_code.py            (from inside the repo; exit 1 on any clone)
Needs Bun (`bunx`); without it the check fails and names the install command.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

JSCPD = "jscpd@4.0.5"
MIN_LINES = 10
SOURCE = (".go", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".py", ".sh")
SKIP_PARTS = {"node_modules", "vendor", "dist", "build", ".venv", "__pycache__", "testdata", "generated"}


def generated(path: Path) -> bool:
    """A file a tool writes (Go's `// Code generated … DO NOT EDIT.` marker, as sqlc and protoc write it)."""
    try:
        with path.open(errors="replace") as f:
            head = [next(f, "") for _ in range(5)]
    except OSError:
        return False
    return any("Code generated" in line and "DO NOT EDIT" in line for line in head)


IMPORT = re.compile(r"""(import|from)\s|\}\s*from\s|(\w+\s+)?"[^"]+"$""")  # TS/JS, Python, Go import specs


def code_lines(fragment: str) -> int:
    """Lines that hold code: not blank, a comment or an import."""
    return sum(1 for line in fragment.splitlines()
               if line.strip() and not line.strip().startswith(("//", "#", "/*", "*"))
               and not IMPORT.match(line.strip()))


def tracked_sources(root: Path) -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, text=True).stdout
    return [f for f in out.split("\0") if f.endswith(SOURCE) and not SKIP_PARTS & set(Path(f).parts)
            and not f.endswith((".gen.ts", ".pb.go", "_gen.go")) and not generated(root / f)]


def main() -> int:
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if top.returncode:
        return 0
    root = Path(top.stdout.strip())
    files = tracked_sources(root)
    if not files:
        return 0
    if not shutil.which("bunx"):
        print("no_copied_code: bunx not found. Install Bun: brew install oven-sh/bun/bun")
        return 1
    with tempfile.TemporaryDirectory() as out:
        run = subprocess.run(["bunx", JSCPD, "--min-lines", str(MIN_LINES), "--reporters", "json", "--output", out,
                              "--silent", "--absolute", *files], cwd=root, capture_output=True, text=True)
        report = Path(out) / "jscpd-report.json"
        if not report.exists():
            print(f"no_copied_code: jscpd gave no report (exit {run.returncode}): {run.stderr.strip()[-300:]}")
            return 1
        clones = [c for c in json.loads(report.read_text()).get("duplicates", [])
                  if code_lines(c.get("fragment", "")) >= MIN_LINES]

    def rel(f: dict) -> Path:
        return Path(f["name"]).resolve().relative_to(root.resolve())

    for c in clones:
        a, b = c["firstFile"], c["secondFile"]
        print(f"{rel(a)}:{a['start']}: {c['lines']} lines also at {rel(b)}:{b['start']}; "
              "move them into one function both call")
    return 1 if clones else 0


if __name__ == "__main__":
    sys.exit(main())
