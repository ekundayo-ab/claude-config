#!/usr/bin/python3
"""Fail when the same rule sentence is written in two docs.

A rule written twice drifts: one copy gets fixed, the other keeps the old
rule. Keep the full text in one doc and point to it from the others.

usage: no_repeated_text.py [FILE_OR_DIR ...]   (default: CLAUDE.md docs .claude)
A directory means every *.md under it. A sentence counts when it has
MIN_WORDS or more words; code blocks are skipped. Exit 1 on any repeat.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

MIN_WORDS = 10
SKIP_PARTS = {"node_modules", "dist", "build", ".git", "projects", "state", "plugins", "synced", "worktrees"}
# synced: claude.ai's copies; worktrees: other branches' checkouts of the same docs


def docs(args: list[str]) -> list[Path]:
    out: list[Path] = []
    for a in args:
        p = Path(a)
        if p.is_dir():
            out += [f for f in sorted(p.rglob("*.md")) if not SKIP_PARTS & set(f.parts)]
        elif p.is_file():
            out.append(p)
    return out


def sentences(text: str) -> list[str]:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    out = []
    for part in re.split(r"(?<=[.!?])\s+|\n\s*[-*|#>]|\n\s*\d+\.\s", text):
        words = re.findall(r"[a-z0-9']+", part.lower())
        if len(words) >= MIN_WORDS:
            out.append(" ".join(words))
    return out


def main(argv: list[str]) -> int:
    where: dict[str, set[str]] = defaultdict(set)
    for f in docs(argv or ["CLAUDE.md", "docs", ".claude"]):
        for s in sentences(f.read_text(encoding="utf-8", errors="replace")):
            where[s].add(str(f))
    repeats = {s: fs for s, fs in where.items() if len(fs) > 1}
    for s, fs in sorted(repeats.items()):
        print(f"repeated rule text in {', '.join(sorted(fs))}:\n  \"{s[:120]}…\"")
    if repeats:
        print(f"\n{len(repeats)} sentence(s) written in more than one doc. Keep the text in one doc;"
              " replace the other copies with a pointer to it (\"see <doc>, <section>\").")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
