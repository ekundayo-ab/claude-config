"""Shared setup for hook tests: load a hook, run it, give each test its own home.

    from hooktest import load, run, bash, fake_home, env
    g = load("block-prod.py")                 # the hook as a module, to call its functions
    r = run("block-prod.py", bash("ls"))      # the hook as Claude Code runs it: JSON on stdin
    r.returncode                              # 0 allow, 2 block; r.stderr is the message
    run("x.py", payload, env={"CLAUDE_X": "1"}, unset=("CLAUDE_SKIP_X",))

A hook reads and writes state under ~/.claude/state. Run against the real
home, a test would read whatever a live session left there, and could
overwrite the user's own files. fake_home() gives each test a fresh folder
to use as HOME; env() passes it to the hook.

    home = fake_home(self)                    # trashed after the test
    subprocess.run([...], env=env(home, CLAUDE_X="1"))

The folder sits in ~/.cache, not /tmp: hooks treat temp folders as scratch
and skip them, so a test there would never see the hook fire.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType

HOOKS = Path(__file__).resolve().parent


def load(hook: str) -> ModuleType:
    """Import hooks/<hook> (a dashed file name) as a module."""
    spec = importlib.util.spec_from_file_location(Path(hook).stem.replace("-", "_"), HOOKS / hook)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def bash(command: str, **extra) -> dict:
    """A PreToolUse payload for one Bash command."""
    return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}, **extra}


def run(hook: str, payload: dict | str | None = None, *args: str, env: dict | None = None, unset: tuple = (),
        cwd: str | Path | None = None, timeout: float = 30) -> subprocess.CompletedProcess:
    """Run hooks/<hook> with the payload as JSON on stdin (a str goes as is), as Claude Code does.
    `unset` names variables to drop from the environment: a name ending in `_` drops every one it starts."""
    e = {k: v for k, v in os.environ.items() if not any(k == u or u.endswith("_") and k.startswith(u) for u in unset)}
    stdin = payload if isinstance(payload, str) else json.dumps(payload or {})
    return subprocess.run([sys.executable, str(HOOKS / hook), *args], input=stdin, capture_output=True, text=True,
                          env={**e, **(env or {})}, cwd=cwd, timeout=timeout)


def fake_home(test: unittest.TestCase) -> Path:
    base = Path(os.path.expanduser("~/.cache"))
    base.mkdir(parents=True, exist_ok=True)
    home = Path(tempfile.mkdtemp(prefix="hooktest-", dir=base))
    (home / ".claude" / "state").mkdir(parents=True)
    test.addCleanup(lambda: subprocess.run(["trash", str(home)], capture_output=True))
    return home


def env(home: Path, **extra: str) -> dict[str, str]:
    return {**os.environ, "HOME": str(home), **extra}
