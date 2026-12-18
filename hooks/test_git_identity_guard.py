#!/usr/bin/python3
"""Pins git-identity-guard.py. Run: python3 ~/.claude/hooks/test_git_identity_guard.py

Case 1 is the actual 2026-07-12 defect, verbatim.
"""
from __future__ import annotations

import unittest

from hooktest import bash, run

BLOCK, ALLOW = 2, 0

PERSONAL = "you@personal.example"
LAB = "12345678+your-github@users.noreply.github.com"

CASES: list[tuple[int, str, str]] = [
    # --- MUST BLOCK -------------------------------------------------------------
    (BLOCK, "the 2026-07-12 defect, verbatim",
     f'cd /Users/you/code/grip && git add -A && git -c user.email={PERSONAL} '
     f'-c user.name=you commit -q -m "test: disambiguate locator"'),
    (BLOCK, "env-prefix override", f'GIT_AUTHOR_EMAIL={PERSONAL} git commit -m "x"'),
    (BLOCK, "committer env-prefix override", f'GIT_COMMITTER_EMAIL={PERSONAL} git commit -m "x"'),
    (BLOCK, "--author= with name+email", f'git commit --author="you <{PERSONAL}>" -m "x"'),
    (BLOCK, "writing personal identity into config", f'git config --global user.email {PERSONAL}'),
    (BLOCK, "filter-branch env-filter injection",
     f"git filter-branch -f --env-filter 'export GIT_AUTHOR_EMAIL={PERSONAL}' -- --all"),
    (BLOCK, "ANY unapproved identity, not just the personal one", 'git -c user.email=someone@else.com commit -m "x"'),
    (BLOCK, "unapproved name via -c", 'git -c user.name=you commit -m "x"'),
    # --- MUST ALLOW -------------------------------------------------------------
    (ALLOW, "the normal path: plain commit, identity flows from config", 'git add -A && git commit -m "feat: the thing"'),
    (ALLOW, "allowlisted identity passed explicitly (e.g. a sanctioned rewrite)",
     f'git -c user.email={LAB} -c user.name=your-git-user commit -m "x"'),
    (ALLOW, "reading/filtering by author is not injecting one", f'git log --all --author={PERSONAL} --format="%h"'),
    (ALLOW, "auditing history for the leak must not be blocked", f"git log --all --format='%ae' | grep -c '{PERSONAL}'"),
    (ALLOW, "commit message that merely MENTIONS an email (elide_prose)",
     'git commit -m "fix: bounce handling for support@acme.com"'),
    (ALLOW, "unrelated git read", 'git status --short && git show --stat HEAD'),
    (ALLOW, "not a git command at all", 'echo hello && ls -la'),
]


class GitIdentityGuard(unittest.TestCase):
    def test_cases(self):
        for want, label, command in CASES:
            with self.subTest(label):
                r = run("git-identity-guard.py", bash(command))
                self.assertEqual(r.returncode, want, r.stderr[:200])


if __name__ == "__main__":
    unittest.main()
