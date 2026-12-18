#!/usr/bin/python3
"""
Prod data never leaves prod — hard guard, no bypass.

myapp, 2026-10-12: Claude proposed "reproduce customer bugs on real data",
built `make sandbox-from-prod` (prod's nightly dump piped into the sandbox DB)
and asked the user to run it. Real users' posts, chats and push subscriptions
landed in the sandbox. block-prod.py never fired: the prod container was named
`myapp-backup`, no "prod" in sight. Non-prod data is ALWAYS generated
(seeds, factories, Testcontainers) — never copied, scrubbed or sampled from prod.

One file, three hook events (the two PreToolUse ones run inside block-prod.py):
  PreToolUse Write|Edit|MultiEdit — blocks authoring a script, Makefile target,
                                     doc or config that moves prod data into a
                                     non-prod environment (exit 2).
  PreToolUse Bash                  — same, plus the structural shape: a dump of
                                     one database piped into another's restore.
  Stop                             — blocks a final message that RECOMMENDS
                                     loading prod data anywhere else.

Lines that state the rule ("never", "not", "removed", "blocked"...) are skipped,
so writing the prohibition itself passes. A false positive means fix THIS file
(its own path is exempt), never reword content to slip past it.

Self-test: python3 ~/.claude/hooks/test_prod_data_guard.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOKS))
from hook_common import elide_prose, hook_payload, last_assistant_text

ENV = r"(sandbox|staging|stage|dev|develop(ment)?|local(host)?|tests?|e2e|qa|ci|fixtures?|seeds?|demo|preview|mocks?)"
PROD = r"prod(uction)?"
DATA = r"(dump|backup|snapshot|data(base)?|db|copy|export|rows|records)"

# (label, regex) — matched per line, case-insensitive.
INTENT = [
    # identifier shape only: in prose "keep dev separate from prod" is the rule, not a copy
    ("<env>-from-prod name", rf"\b{ENV}[-_]?from[-_]?{PROD}\b"),
    ("fill <env> from prod",
     rf"\b(cop(y|ies|ied)|refresh|clon|restor|load|fill|populat|sync|seed|hydrat)\w*\s+(the\s+|a\s+)?{ENV}\s+({DATA}\s+)?from\s+(the\s+)?{PROD}\b"),
    ("prod-to-<env> name", rf"\b{PROD}[-_ ]?(to|2|into|→|->)[-_ ]?{ENV}\b"),
    ("prod dump/backup into <env>",
     rf"\b{PROD}('s)?\b[^\n]{{0,60}}\b{DATA}\b[^\n]{{0,60}}(\b(into|to|onto|in)\b|→|->)[^\n]{{0,20}}\b{ENV}\b"),
    ("backup of prod into <env>",
     rf"\b{DATA}\s+(of|from)\s+{PROD}\b[^\n]{{0,80}}(\b(into|to|onto|in)\b|→|->)[^\n]{{0,20}}\b{ENV}\b"),
    ("reproduce/debug on real data",
     rf"\b(reproduc|repro|debug|test|tri?age)\w*\b[^\n]{{0,60}}\b(on|with|against|using)\s+(the\s+)?(real|{PROD}|live|customer|actual)\s+(customer\s+|user\s+)?data\b"),
    ("real/customer data in <env>",
     rf"\b(real|live|customers?'?|users?'?|{PROD})\s+(users?'?\s+|customers?'?\s+)?data\b[^\n]{{0,40}}\b(in|into|to|onto)\s+(the\s+|a\s+)?{ENV}\b"),
]

# Bash-only: the mechanics, whatever the names. A dump read from one place and
# restored into another database is a cross-environment copy.
STRUCTURAL = [
    ("dump piped into another DB",
     r"\b(pg_dump(all)?|mysqldump|mongodump|redis-cli\s+--rdb)\b[^\n]*\|[^\n]*\b(psql|pg_restore|mysql|mariadb|mongorestore)\b"),
    ("cross-container DB copy",
     r"\bdocker\s+exec\s+[^|\n]*\|[^\n]*\bdocker\s+exec\s+-i[^\n]*\b(psql|pg_restore|mysql|mariadb|mongorestore)\b"),
    ("backup file streamed into a restore",
     r"\b(cat|gzip\s+-cd?f?|zcat|gunzip\s+-c)\s+[^|\n]*\b(backups?|dumps?)/[^|\n]*\|[^\n]*\bdocker\s+exec\s+-i\b"),
]

# A line that states the prohibition, or records a removal, is not intent.
NEGATION = re.compile(
    r"\b(never|not|no|nor|don'?t|doesn'?t|must\s?n[o']t|cannot|can'?t|without|forbid\w*|ban\w*|"
    r"block\w*|refus\w*|prohibit\w*|remov\w*|delet\w*|drop(ped)?|reverted?|wrong|compromise)\b",
    re.IGNORECASE,
)

SELF = {"prod-data-guard.py", "test_prod_data_guard.py"}


def scan(text: str, structural: bool = False) -> list[str]:
    hits: list[str] = []
    if structural:  # a pipeline split across lines is still one pipeline
        text = re.sub(r"(\||\\)[ \t]*\n", r"\1 ", text)
    for line in text.splitlines():
        if not NEGATION.search(line):
            hits += [label for label, rx in INTENT if re.search(rx, line, re.IGNORECASE)]
        if structural:
            hits += [label for label, rx in STRUCTURAL if re.search(rx, line, re.IGNORECASE)]
    return sorted(set(hits))


REASON = (
    "Prod data never leaves prod — not into sandbox, staging, dev, local, tests, "
    "e2e, fixtures or seeds, scrubbed or not. Every non-prod environment gets "
    "GENERATED data (the app's seed/demo command, factories, Testcontainers). "
    "Reproduce a customer bug from its error report (Bugsink event, logs) plus "
    "generated data that recreates the shape. Do not propose, build or hand the "
    "user a prod→non-prod copy. False positive? Fix ~/.claude/hooks/prod-data-guard.py, "
    "never reword the content."
)


def _pretool(payload: dict) -> int:
    tool = payload.get("tool_name")
    ti = payload.get("tool_input") or {}
    if Path(str(ti.get("file_path") or "")).name in SELF:
        return 0
    if tool == "Bash":
        cmd = ti.get("command") or ""
        for name in SELF:
            cmd = cmd.replace(name, "HOOKFILE")
        hits = scan(elide_prose(cmd), structural=True)
    elif tool in ("Write", "Edit", "MultiEdit"):
        parts = [str(ti.get("file_path") or ""), ti.get("content") or "", ti.get("new_string") or ""]
        parts += [e.get("new_string") or "" for e in ti.get("edits") or []]
        hits = scan("\n".join(parts))
    else:
        return 0
    if not hits:
        return 0
    sys.stderr.write(
        "BLOCKED by ~/.claude/hooks/prod-data-guard.py — moves prod data into a non-prod place:\n"
        + "".join(f"  • {h}\n" for h in hits)
        + "\n" + REASON + "\n"
    )
    return 2


def _stop(payload: dict) -> int:
    if payload.get("stop_hook_active"):
        return 0
    hits = scan(last_assistant_text(payload.get("transcript_path", "")))
    if hits:
        print(json.dumps({
            "decision": "block",
            "reason": "PROD-DATA GUARD: your message recommends moving prod data "
            f"elsewhere ({', '.join(hits)}). Withdraw it. {REASON}",
        }))
    return 0


def main() -> int:
    payload = hook_payload()
    if not payload:
        return 0
    if payload.get("hook_event_name") == "Stop":
        return _stop(payload)
    return _pretool(payload)


if __name__ == "__main__":
    sys.exit(main())
