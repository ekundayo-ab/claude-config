#!/usr/bin/env python3
"""Go code a browser test runs that no faster test runs.

    covdiff.py <browser.out> <lower.out>

Both files are Go coverage profiles (`go tool covdata textfmt` or `go test -coverprofile`).
Prints each file with the line ranges the browser test covers and the faster tests miss.
Exit 0 = no gaps (safe to move the test down), 1 = gaps listed, 2 = can't read a profile.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path


def covered(profile: Path) -> set[str]:
    """Blocks ("file:start,end") run at least once."""
    hits: set[str] = set()
    for line in profile.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("mode:"):
            continue
        block, _stmts, count = line.rsplit(" ", 2)
        if int(count) > 0:
            hits.add(block)
    return hits


def gaps(browser: set[str], lower: set[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    for block in sorted(browser - lower):
        file, span = block.rsplit(":", 1)
        start, end = span.split(",")
        out[file].append(f"{start.split('.')[0]}-{end.split('.')[0]}")
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: covdiff.py <browser.out> <lower.out>", file=sys.stderr)
        return 2
    try:
        browser, lower = covered(Path(argv[1])), covered(Path(argv[2]))
    except (OSError, ValueError) as e:
        print(f"✗ can't read a coverage profile: {e}\n"
              "  fix: make both with `go tool covdata textfmt -i=<dir> -o <file>` "
              "or `go test -coverpkg=./... -coverprofile=<file> ./...`", file=sys.stderr)
        return 2
    found = gaps(browser, lower)
    if not found:
        print("✓ every line this browser test runs is also run by a faster test")
        return 0
    for file, spans in found.items():
        print(f"{file}: lines {', '.join(spans)}")
    print(f"✗ {sum(map(len, found.values()))} blocks only the browser test runs: "
          "write a faster test for each, or show it is not worth checking")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
