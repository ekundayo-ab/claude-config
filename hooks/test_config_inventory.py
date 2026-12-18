#!/usr/bin/python3
"""Locks config-inventory.py: config talk shows the inventory; other prompts get nothing."""
from __future__ import annotations

import unittest

from hooktest import run


class ConfigInventory(unittest.TestCase):
    def test_config_talk_gets_the_inventory(self):
        for prompt, shown in [("should we standardize it globally for claude?", True),
                              ("keep my cloud configuration lean", True), ("change the config, do all 6", True),
                              ("add a hook to ~/.claude", True), ("fix the useEffect hooks in the form", False)]:
            p = run("config-inventory.py", {"prompt": prompt, "session_id": "me", "cwd": "/tmp"})
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual("config inventory" in p.stdout, shown, prompt)

    def test_other_prompts_change_nothing(self):
        for prompt in ["build the next screen", "who is the owner?", ""]:
            p = run("config-inventory.py", {"prompt": prompt, "session_id": "me", "cwd": "/tmp"})
            self.assertEqual((p.returncode, p.stdout.strip()), (0, ""), prompt)


if __name__ == "__main__":
    unittest.main()
