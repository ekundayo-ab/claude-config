#!/usr/bin/env python3
"""no_design_history — code says what it does, not how the decision was made.

Design-canvas numbers ("canvas 57", "56c"), "user rule 2026-10-26", "row 52"
and tables of rejected options belong on the canvas, never in code, tests,
migrations, docs, the API spec or text the app shows. The code names the
feature itself ("Buy it for me", the handover_receipt flag).
Fails on any such line except in CLAUDE.md, docs/LESSONS.md and
docs/WORKING-RULES.md (rules files, where each rule's origin is the point),
and on a commit message: no_design_history.py <msg file>.
Fix: delete the reference; if the reason matters to a reader, say the reason
itself in plain words.
"""
import pathlib
import re
import sys

ROOTS = ["internal", "web/src", "api", "cmd", "tests", "web/e2e", "scripts", "infra", "ui", "db/queries", "db/migrations", "docs", "main.go", "README.md", "COMPLIANCE.md"]
EXT = {".go", ".ts", ".tsx", ".js", ".mjs", ".py", ".sh", ".sql", ".yaml", ".yml", ".tf", ".css", ".md"}
SKIP = ("node_modules", "/dist/", ".sql.go", "openapi.d.ts", "no_design_history", "no-design-history", "LESSONS.md", "WORKING-RULES.md")
BAD = re.compile(
    r"\bcanvas (?:screens? |row |page )?\d+[a-z]?\b"  # canvas 57, canvas screen 18
    r"|\buser rule\b|\bowner's rule\b|\buser's go\b"  # how a decision was made
    r"|\brow \d{2}\b(?! of)"  # canvas row 52
    r"|\bbuild[- ]vs[- ]adopt\b"  # the rejected-options table
    r"|\|\s*Pick\s*\|",
    re.I,
)


def files():
    for r in ROOTS:
        p = pathlib.Path(r)
        for f in [p] if p.is_file() else p.rglob("*"):
            s = str(f)
            if f.is_file() and f.suffix in EXT and not any(k in s for k in SKIP):
                yield f


def main():
    bad = []
    if len(sys.argv) > 1:  # a commit message (scripts/commit-msg)
        lines = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
        label = re.compile(r"\b\d{2}[a-e]\b")  # a bare board label: "56a"
        bad = [ln for ln in lines if not ln.startswith("#") and (BAD.search(ln) or label.search(ln))]
        if bad:
            print("The commit message names a design-board number or how it was decided:")
            print("\n".join(bad))
            print("Say what the change does instead, then commit again.")
            sys.exit(1)
        return
    for f in files():
        for n, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if BAD.search(line):
                bad.append(f"{f}:{n}: {line.strip()[:100]}")
    if bad:
        print("Design history in code. Delete it, or say the reason itself in plain words:")
        print("\n".join(bad))
        sys.exit(1)
    print("no design history in code")


if __name__ == "__main__":
    main()
