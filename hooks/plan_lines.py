"""The repo's plan file and its open lines, for plan-gate.

The plan is <git root>/.claude/PLAN.md, else <git root>/PLAN.md. Open work is a
`- [ ]` line. A line that starts `BLOCKED(<who>):` waits on a person or a third
party, so the gates that keep a session building do not count it.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

PLANS = (".claude/PLAN.md", "PLAN.md")


def git_root(start: str) -> Optional[Path]:
    """The nearest folder holding `.git` (a folder, or a file in a worktree)."""
    p = Path(start or ".").resolve()
    for d in (p, *p.parents):
        if (d / ".git").exists():
            return d
    return None


def plan_of(root: Optional[Path]) -> Optional[Path]:
    if not root:
        return None
    for rel in PLANS:
        if (root / rel).is_file():
            return root / rel
    return None


def sweep(plan: str) -> str:
    """The plan without its finished lines: each `- [x]` line and the notes indented under it.
    The commit that finishes a line is its record, so the plan keeps only open work."""
    out, depth = [], None
    for line in plan.split("\n"):
        indent = len(line) - len(line.lstrip())
        if depth is not None and line.strip() and indent > depth:
            continue
        depth = None
        if re.match(r"^\s*[-*]\s+\[[xX]\]", line):
            depth = indent
            continue
        out.append(line)
    return "\n".join(out)


def open_lines(plan: str) -> int:
    """Open `- [ ]` lines that are not BLOCKED(...)."""
    return sum(1 for line in re.findall(r"^\s*- \[ \](.*)$", plan, re.M) if not line.strip().startswith("BLOCKED("))


def group_part(plan: str, worktree: str) -> str:
    """The plan lines one branch worktree builds.

    The "Who builds which gaps" table names each group's sections in quotes and
    its branch in backticks:

        | Group | Sections | Where |
        | Seller | "Seller" | branch `gaps-seller` |

    In a worktree folder named `gaps-seller`, only the lines under the
    `**Seller**` heading count. Anywhere else (main), main_part counts.
    """
    rows = [r.split("|") for r in re.findall(r"^\|.*\|$", plan, re.M)]
    row = next((r for r in rows if worktree and len(r) > 3 and f"`{worktree}`" in r[-2]), None)
    if row is None:
        return main_part(plan)
    sections = set(re.findall(r'"([^"]+)"', row[2]))
    keep, part = False, []
    for line in plan.splitlines():
        head = re.match(r"^\*\*(.+?)\*\*", line)
        if head or line.startswith("#"):
            keep = bool(head) and head.group(1) in sections
        elif keep:
            part.append(line)
    return "\n".join(part)


def main_part(plan: str) -> str:
    """The lines main builds: all but the sections a group table row gives to a
    branch (`| Seller | "Seller" | branch `gaps-seller` |`). A `#` heading ends a section.
    With no group table, that is the whole plan."""
    rows = [r.split("|") for r in re.findall(r"^\|.*\|$", plan, re.M)]
    given = {s for r in rows if len(r) > 3 and "branch `" in r[-2] for s in re.findall(r'"([^"]+)"', r[2])}
    keep, part = True, []
    for line in plan.splitlines():
        head = re.match(r"^\*\*(.+?)\*\*", line)
        if head or line.startswith("#"):
            keep = not (head and head.group(1) in given)
        elif keep:
            part.append(line)
    return "\n".join(part)
