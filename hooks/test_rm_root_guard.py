#!/usr/bin/python3
"""rm-root-guard: root-folder wipes block; shell writes to the frozen config block unless the latest prompt says "change the config"."""
from __future__ import annotations

import json
import os
import tempfile
import unittest

from hooktest import bash, env, fake_home, run

HOME = os.path.expanduser("~")
BLOCK = [
    "rm -rf ~", "rm -rf ~/", "rm -rf $HOME", "rm -rf ~/code", "rm -rf ~/Code/", "rm -rf ~/code/*",
    "rm -r ~/Documents", "rm -fR /", "rm --recursive --force ~/code", "/bin/rm -rf ~/code",
    "sudo rm -rf /Users", "bash -c 'rm -rf ~/code'", "ls && rm -rf ~/Documents/*",
]
ALLOW = [
    "rm -rf ~/code/app/dist", "rm -rf node_modules", "rm notes.txt", "rm ~/code",
    "rm -rf ~/Documents/old-scans", "git commit -m 'never rm -rf ~/code'", "trash ~/code/x",
]


class RmRootGuard(unittest.TestCase):
    def test_root_wipes_block(self):
        for cmd in BLOCK:
            with self.subTest(cmd=cmd):
                self.assertEqual(run("rm-root-guard.py", bash(cmd, cwd=HOME)).returncode, 2)

    def test_other_deletes_run(self):
        for cmd in ALLOW:
            with self.subTest(cmd=cmd):
                self.assertEqual(run("rm-root-guard.py", bash(cmd, cwd=HOME)).returncode, 0)

    def test_dot_inside_a_root_blocks(self):
        self.assertEqual(run("rm-root-guard.py", bash("rm -rf .", cwd=f"{HOME}/code")).returncode, 2)


MEM = "~/.claude/projects/-Users-x-code-app/memory"
FROZEN_BLOCK = [
    "echo x > ~/.claude/settings.json",
    "echo x >> ~/.claude/CLAUDE.md",
    "echo x>~/.claude/settings.local.json",
    "cat /tmp/s > $HOME/.claude/settings.json",
    "sed -i '' 's/a/b/' ~/.claude/hooks/block-prod.py",
    "perl -pi -e 's/a/b/' ~/.claude/output-styles/terse.md",
    "cp /tmp/x.md ~/.claude/skills/new/SKILL.md",
    "mkdir -p ~/.claude/skills/new",
    f"rm {MEM}/x.md",
    "tee ~/.claude/output-styles/terse.md < /tmp/x",
    "mv ~/.claude/skills ~/old-skills",
    "trash ~/.claude/hooks/spend-guard.py",
    "ln -s /tmp/evil.py ~/.claude/hooks/evil.py",
    "jq '.x=1' ~/.claude/settings.json > /tmp/s && mv /tmp/s ~/.claude/settings.json",
    "cd ~/.claude && echo '{}' > settings.json",
    "cd ~/.claude/hooks && touch new.py",
    f"python3 -c \"open('{HOME}/.claude/settings.json','w').write('{{}}')\"",
    "python3 - <<'EOF'\nimport pathlib\npathlib.Path('~/.claude/CLAUDE.md').expanduser().write_text('x')\nEOF",
    "bash -c 'echo x > ~/.claude/settings.json'",
    "git -C ~/.claude checkout -- settings.json",
    "cd ~/.claude && git reset --hard HEAD~1",
    "cd ~/.claude && git stash",
    "cd ~/.claude && for f in settings.json; do jq . $f > $f.new && mv $f.new $f; done",
]
FROZEN_ALLOW = [
    "cat ~/.claude/settings.json",
    "jq '.hooks' ~/.claude/settings.json",
    "grep -r foo ~/.claude/skills",
    "cd ~/.claude && git log --stat && git diff",
    "cd ~/.claude && git add bin lessons && git commit -m 'echo x > settings.json'",
    "cd ~/.claude && git stash list",
    "cp ~/.claude/hooks/block-prod.py /tmp/",
    "echo x > ~/.claude/lessons/new.md",
    "trash ~/.claude/memory-backup-2026-11-14.zip",
    f"python3 -c \"import json; print(json.load(open('{HOME}/.claude/settings.json')))\"",
    "cd ~/.claude && make check",
    f"ls {MEM} > /tmp/list.txt 2>&1",
    "cd ~/code/app && echo '{}' > settings.json",
    "cat > /tmp/notes.md <<'EOF'\nnever echo x > ~/.claude/settings.json\nEOF",
]


def transcript(*prompts: str) -> str:
    f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
    for p in prompts:
        f.write(json.dumps({"type": "user", "message": {"role": "user", "content": p}}) + "\n")
        f.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "ok"}]}}) + "\n")
    f.close()
    return f.name


class ConfigFreezeGuard(unittest.TestCase):
    def test_writes_block(self):
        for cmd in FROZEN_BLOCK:
            with self.subTest(cmd=cmd):
                self.assertEqual(run("rm-root-guard.py", bash(cmd, cwd=HOME)).returncode, 2)

    def test_reads_and_other_writes_run(self):
        for cmd in FROZEN_ALLOW:
            with self.subTest(cmd=cmd):
                self.assertEqual(run("rm-root-guard.py", bash(cmd, cwd=HOME)).returncode, 0)

    def test_latest_prompt_unlocks_after_one_look_at_the_inventory(self):
        t = transcript("hi", "yes fix that, change the config pls")
        self.addCleanup(os.unlink, t)
        home = fake_home(self)
        e = env(home)
        for cmd, want in ((FROZEN_BLOCK[0], 2), (FROZEN_BLOCK[1], 0)):
            r = run("rm-root-guard.py", bash(cmd, cwd=HOME, transcript_path=t, session_id="s1"), env=e)
            self.assertEqual(r.returncode, want, r.stderr)
        self.assertIn("hook spend-guard.py", run("rm-root-guard.py", bash(FROZEN_BLOCK[0], cwd=HOME, transcript_path=t,
                                                                     session_id="s2"), env=e).stderr)
        edit = {"tool_name": "Edit", "tool_input": {"file_path": f"{home}/.claude/settings.json"}}
        self.assertEqual(run("rm-root-guard.py", {**edit, "transcript_path": t, "session_id": "s1"}, env=e).returncode, 0)
        self.assertEqual(run("rm-root-guard.py", edit, env=e).returncode, 2)

    def test_older_prompt_does_not_unlock(self):
        t = transcript("change the config", "now fix the app")
        self.addCleanup(os.unlink, t)
        r = run("rm-root-guard.py", bash(FROZEN_BLOCK[0], cwd=HOME, transcript_path=t))
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
