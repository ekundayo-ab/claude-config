#!/usr/bin/python3
"""Tests for hook_common. Run: python3 ~/.claude/hooks/test_hook_common.py

Two things this pins:
  1. elide_prose blanks heredoc bodies and `git commit -m` text, nothing else.
  2. Every guard that imports hook_common still starts when run by path
     from a folder outside hooks/. A guard that fails to import exits 1, which Claude
     Code treats as "allow", so a broken import silently turns a guard off.
"""
from __future__ import annotations

import subprocess
import sys
import unittest

from hooktest import HOOKS, load

hc = load("hook_common.py")

# (command, words that must be gone, words that must stay, note)
ELIDE = [
    ("git commit -F - <<'EOF'\nun-truncate the thing\nEOF", ("truncate",), (), "heredoc body elided"),
    ("git commit -F - <<'EOF'\nprose\nEOF\npsql -c 'TRUNCATE x'", (), ("TRUNCATE",), "shell after the heredoc survives"),
    ("git commit -m 'fix: un-truncate'", ("truncate",), ("git commit",), "commit -m elided, prefix kept"),
    # a '-qm' message naming secrets.env was blocked as a secret read, 2026-10-14
    ('git commit -qm "copy infra/secrets.env"', ("secrets.env",), ("commit",), "combined -qm flag"),
    ("git commit --message='un-truncate'", ("truncate",), ("commit",), "--message="),
    ('git -C x commit -am "un-truncate"', ("truncate",), ("commit",), "-am after git -C"),
    # a body naming a verb was scanned as a command, 2026-10-16
    ("git commit -q -m 'feat: x' -m \"body: un-truncate 'it' safely\" -m 'more: un-truncate'",
     ("truncate",), ("git commit",), "every -m paragraph is prose"),
    # trash-guard blocked a commit whose body quoted '(rm' after an escaped quote, 2026-10-25
    ('git commit -q -m "fix: x\n\nssh homeserver \'grep -E \\"(rm|clu)\\" f\' was blocked" && ls',
     ("rm|",), ("&& ls",), "an escaped quote does not end the message"),
    ("git commit -m 'a\\' && psql -c 'TRUNCATE x'", (), ("TRUNCATE",), "single-quoted message does not swallow the rest"),
    ("git commit -m 'a' -m 'b' && psql -c 'TRUNCATE x'", (), ("TRUNCATE",), "command after the messages survives"),
]

GUARDS_USING_HELPER = [
    "block-prod",
    "block-secrets",
    "prod-data-guard",
    "rm-root-guard",
    "git-identity-guard",
    "spend-guard",
]


class HookCommon(unittest.TestCase):
    def test_elide_prose(self):
        self.assertEqual(hc.elide_prose("ls -la"), "ls -la")
        for cmd, gone, kept, note in ELIDE:
            with self.subTest(note):
                got = hc.elide_prose(cmd)
                for w in gone:
                    self.assertNotIn(w, got)
                for w in kept:
                    self.assertIn(w, got)

    def test_home_path_resolves_from_another_repo(self):
        # `cd ~/.claude && git commit` from myapp was read as myapp, 2026-11-12
        home = hc.Path.home()
        self.assertEqual(hc.start_dir("cd ~/.claude && ls", "/tmp/repo"), (home / ".claude").resolve())
        self.assertEqual(hc.commit_files("git -C ~/.claude commit -m x", hc.Path("/tmp"))[0],
                         hc.repo_of((home / ".claude").resolve()))

    def test_guards_start_from_any_cwd(self):
        # Started the way settings.json starts them, from a folder outside hooks/.
        for g in GUARDS_USING_HELPER:
            with self.subTest(g):
                r = subprocess.run(
                    [sys.executable, str(HOOKS / f"{g}.py")],
                    input="{}", cwd=HOOKS.parent.parent, capture_output=True, text=True,
                )
                self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
