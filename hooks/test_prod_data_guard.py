#!/usr/bin/python3
"""Tests for prod-data-guard. Run: python3 ~/.claude/hooks/test_prod_data_guard.py

The pin: every artifact of the 2026-10-12 myapp incident (the Makefile target,
the loader script, the "reproduce on real data" pitch) must block; stating the
rule, and ordinary seed/backup work, must not.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from hooktest import bash, run


def write(path: str, content: str) -> dict:
    return {"hook_event_name": "PreToolUse", "tool_name": "Write",
            "tool_input": {"file_path": path, "content": content}}


def edit(new: str) -> dict:
    return {"hook_event_name": "PreToolUse", "tool_name": "Edit",
            "tool_input": {"file_path": "/x/Makefile", "old_string": "a", "new_string": new}}


CASES = [
    # --- the incident: all must block ---
    (edit("sandbox-from-prod:\n\tbash scripts/x.sh --yes"), 2, "Makefile target"),
    (write("/r/scripts/sandbox-from-prod.sh", "#!/bin/sh\necho hi"), 2, "script filename"),
    (write("/r/scripts/load.sh", "# Load prod's newest nightly dump into the SANDBOX, to reproduce"), 2, "loader comment"),
    (bash("docker exec myapp-backup cat /backups/last/x.sql.gz |\n docker exec -i myapp-sandbox-backup psql -q"), 2,
     "the loader pipe — no 'prod' in any name"),
    (bash("ssh homeserver 'cd ~/code/myapp && make sandbox-from-prod'"), 2, "running it"),
    (edit("- reproduce customer bugs on real data"), 2, "the pitch"),
    (edit("takes last night's backup of prod and loads it into the sandbox database"), 2, "the explanation"),
    (bash("pg_dump -h db1 app | psql -h localhost app_dev"), 2, "generic dump→restore pipe"),
    (edit("make prod-to-staging"), 2, "prod-to-staging"),
    (edit("refresh staging from prod every night"), 2, "fill <env> from prod, prose"),
    (edit("restore the dev database from production"), 2, "restore <env> db from prod"),
    (edit("With real data in the sandbox, you reproduce it"), 2, "real data in sandbox"),
    # --- must pass ---
    (edit("- **Prod data NEVER leaves prod** — not into sandbox, tests or local."), 0, "the rule itself"),
    (edit("A prod→sandbox loader was built and removed 2026-10-12."), 0, "history note"),
    (bash("git commit -m 'revert: drop the prod→sandbox loader'"), 0, "commit message prose"),
    (bash("docker exec myapp-backup ls /backups"), 0, "listing backups"),
    (bash("pg_dump -h localhost app > /tmp/app.sql"), 0, "plain local dump"),
    (edit("make seed  # generate demo data for the sandbox"), 0, "generated seed data"),
    (bash("cd ~/code/myapp && make dev"), 0, "dev env up"),
    (edit("workspaces are the riskier way to separate dev from prod"), 0,
     "separating envs is the opposite of copying (2026-10-14)"),
    (write("/Users/you/.claude/hooks/prod-data-guard.py", "sandbox-from-prod"), 0, "self exempt"),
    ({"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": "/x"}}, 0, "other tool"),
]
# A reply that proposes the copy is blocked at Stop; stating the rule is not.
STOP_CASES = [
    ("Next: run `make sandbox-from-prod` to reproduce on real data.", True),
    ("Done. Prod data never leaves prod; the sandbox uses seeded demo data.", False),
]


class ProdDataGuard(unittest.TestCase):
    def test_cases(self):
        for payload, want, note in CASES:
            with self.subTest(note):
                self.assertEqual(run("block-prod.py", payload, env={"CLAUDE_ALLOW_PROD": "1"}).returncode, want)

    def test_stop(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "t.jsonl"
            for text, should_block in STOP_CASES:
                with self.subTest(text):
                    t.write_text(json.dumps({"type": "assistant", "message": {
                        "role": "assistant", "content": [{"type": "text", "text": text}]}}) + "\n")
                    out = run("prod-data-guard.py", {"hook_event_name": "Stop", "transcript_path": str(t)}).stdout
                    self.assertEqual('"block"' in out, should_block)


if __name__ == "__main__":
    unittest.main()
