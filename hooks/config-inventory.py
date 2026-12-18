#!/usr/bin/python3
"""
UserPromptSubmit: shows the config inventory on config talk.

A prompt about the Claude config (CLAUDE.md, hooks, skills, lessons, settings,
"change the config", "globally for Claude") gets hook_common.config_inventory()
as context, so every suggestion starts from what the config already has. The
user keeps it lean and should never have to say "check what exists" again.
(Voice dictation spells Claude as cloud / cloth / clod: those count too.)

  stdin  : {"prompt", ...}
  stdout : the additionalContext JSON, or nothing
  exit 0 : always (never blocks a prompt)
"""
from __future__ import annotations

import json
import re
import sys
from hook_common import config_inventory, hook_payload

_C = r"(?:claude|cloud|cloth|clod)"
_PARTS = r"(?:config\w*|settings|setup|hooks?|skills?|lessons?|rules?|global\w*|standardi[sz]\w*)"
CONFIG_TALK = re.compile(
    rf"\b{_C}\b.{{0,40}}\b{_PARTS}\b|\b{_PARTS}\b.{{0,40}}\b{_C}\b|~/\.claude|CLAUDE\.md"
    r"|\bchange\s+(?:the\s+)?config\b", re.I | re.S)


def main() -> int:
    payload = hook_payload()
    if not payload:
        return 0
    if CONFIG_TALK.search(str(payload.get("prompt") or "")):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": config_inventory()}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
