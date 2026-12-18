#!/usr/bin/env python3
"""design_lock — the approved look (docs/DESIGN.md) can't drift.

The design the owner approved on the canvas stays,
"one year, two years, three years from now". Fails on:
  1. a token in :root of the token sheet that docs/DESIGN.md doesn't list
     (every visual decision is written down);
  2. a staged change to the look's sources (`look` in .design-lock.toml: the
     token sheet, the primitives) without docs/DESIGN.md
     staged too (its "Last approved" line is the record of the owner's OK);
  3. docs/DESIGN.md losing the one design canvas link (an app whose canvas is
     not drawn yet leaves `canvas` out and says so on a "Design canvas:" line);
  4. a "Last approved by the owner:" line holding more than the latest
     approval (older ones are their canvas rows and git log).
Fix: approve the change on the canvas, then update docs/DESIGN.md (tokens
table + "Last approved by the owner:" line) in the same commit.
"""
import os
import re
import subprocess
import sys
import tomllib

DOC = "docs/DESIGN.md"
CONF = ".design-lock.toml"


def config():
    """The repo's token sheet, design canvas and look sources (.design-lock.toml):
    tokens = "web/src/index.css"
    canvas = "https://claude.ai/artifact/<id>"   (left out until the canvas is drawn)
    look = ["web/src/index.css", "web/src/components/ui/"]
    """
    with open(CONF, "rb") as f:
        c = tomllib.load(f)
    return c["tokens"], c.get("canvas", ""), tuple(c.get("look", [c["tokens"], "web/src/components/ui/"]))



# Rewording a comment changes neither the look nor how sign-in or money works,
# so a file counts as changed only when its code (comments removed) differs.
_BLOCK = re.compile(r"/\*.*?\*/", re.S)  # /* … */ and JSX {/* … */}
_LINE = re.compile(r"(?m)(?<![:\"'`])//.*$")  # // … (not inside https://)
_HASH = re.compile(r"(?m)^\s*#(?!!).*$")  # # … in Python and shell


def _code(path, rev):
    # errors="replace": a staged picture (PNG) is bytes, not text; it still compares
    text = subprocess.run(["git", "show", f"{rev}{path}"], capture_output=True, text=True, errors="replace").stdout
    if path.endswith((".py", ".sh")):
        text = _HASH.sub("", text)
    else:
        text = _LINE.sub("", _BLOCK.sub("", text))
    return [ln.strip() for ln in text.splitlines() if ln.strip()] or None


def staged():
    try:
        out = subprocess.run(["git", "diff", "--cached", "--name-only"], capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    return [p for p in out.splitlines() if p and (_code(p, "HEAD:") is None or _code(p, "HEAD:") != _code(p, ":"))]


def root_tokens(css):
    m = re.search(r"^:root\s*\{(.*?)^\}", css, re.S | re.M)
    return re.findall(r"^\s*(--[a-z0-9-]+)\s*:", m.group(1), re.M) if m else []


APPROVED_MAX = 300  # one date and a short note on what changed


def approval_line(doc):
    """The error for a missing or overgrown "Last approved" line, else None."""
    m = re.search(r"^Last approved by the owner: .*$", doc, re.M)
    if not m:
        return f'{DOC} has no "Last approved by the owner:" line'
    line = m.group(0)
    dates = re.findall(r"\b20\d\d-\d\d-\d\d\b", line)
    if len(dates) > 1 or len(line) > APPROVED_MAX:
        return (f'the "Last approved" line in {DOC} holds {len(dates)} dates and {len(line)} characters: '
                f"keep only the latest approval, at most {APPROVED_MAX} characters (git log keeps the rest)")
    return None


def canvas_line(doc, canvas):
    """The error for a missing canvas link, else None."""
    if canvas:
        return None if canvas in doc else f"{DOC} must link the one design canvas ({canvas})"
    if re.search(r"^Design canvas:", doc, re.M):
        return None
    return f'{DOC} has no "Design canvas:" line: link the canvas, or say it is not drawn yet'


def main():
    global DOC
    os.chdir(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip() or ".")
    # The rules live in docs/DESIGN.md, or in DESIGN.md at the repo root.
    DOC = next((p for p in ("docs/DESIGN.md", "DESIGN.md") if os.path.exists(p)), DOC)
    if not os.path.exists(DOC):
        sys.exit(0)  # not a UI repo
    if not os.path.exists(CONF):
        print(f"{DOC} exists but {CONF} doesn't: write it with tokens, canvas and look (see design_lock.py).")
        sys.exit(1)
    tokens, canvas, look = config()
    doc = open(DOC, encoding="utf-8").read()
    errors = []
    if err := canvas_line(doc, canvas):
        errors.append(err)
    if err := approval_line(doc):
        errors.append(err)
    missing = [t for t in root_tokens(open(tokens, encoding="utf-8").read()) if f"`{t}`" not in doc]
    if missing:
        errors.append(f"tokens not written down in {DOC}: {' '.join(missing)}")
    files = staged()
    if DOC not in files:
        hit = [p for p in files if p.startswith(look) and not p.endswith((".test.ts", ".test.tsx"))]
        if hit:
            errors.append(f"this commit changes the look ({', '.join(hit)}) but not {DOC}")
    if errors:
        print("The approved design would drift:")
        for e in errors:
            print("  - " + e)
        print(f"  ↳ approve the change on the canvas first ({canvas or 'draw it first'}), then in this commit update {DOC}:")
        print('    list every token, and set "Last approved by the owner:" to today and what changed.')
        sys.exit(1)
    print("✓ the look matches the approved design record")


if __name__ == "__main__":
    main()
