#!/usr/bin/env python3
"""PostToolUse (Write|Edit|MultiEdit): format the file Claude just wrote.

Uses the project's own formatter, so commits never fail on formatting:
  .go                        gofmt -w
  .ts .tsx .js .jsx .json .css  the nearest node_modules/.bin/biome (biome format --write)
  .sh                        shfmt -w
  .py                        ruff format (only when ruff is on PATH)
A missing formatter or a formatter error never blocks: the hook always exits 0.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

BIOME_EXT = {".ts", ".tsx", ".js", ".jsx", ".json", ".css"}


def nearest_biome(path: Path) -> str | None:
    for folder in path.parents:
        exe = folder / "node_modules" / ".bin" / "biome"
        if exe.exists():
            return str(exe)
    return None


def formatter(path: Path) -> list[str] | None:
    ext = path.suffix
    if ext == ".go" and shutil.which("gofmt"):
        return ["gofmt", "-w", str(path)]
    if ext in BIOME_EXT and (biome := nearest_biome(path)):
        return [biome, "format", "--write", str(path)]
    if ext == ".sh" and shutil.which("shfmt"):
        return ["shfmt", "-w", str(path)]
    if ext == ".py" and shutil.which("ruff"):
        return ["ruff", "format", "--quiet", str(path)]
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    raw = (payload.get("tool_input") or {}).get("file_path") or ""
    path = Path(raw)
    if not raw or not path.is_file():
        return 0
    cmd = formatter(path)
    if cmd:
        try:
            subprocess.run(cmd, cwd=path.parent, capture_output=True, timeout=20, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
