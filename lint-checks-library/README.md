# `~/.claude/lint-checks-library/`

Lint-check packs. Each project keeps its own copy in `scripts/lint-checks/`, run by
`scripts/lint-anti-patterns.sh`; this folder is the source those copies came from.

## Library structure

```
~/.claude/lint-checks-library/
├── _template/                          ← copied INTO each project
│   ├── lint-anti-patterns.sh           (orchestrator template)
│   ├── Makefile
│   └── pre-commit
├── universal/                          ← always applied
│   ├── pack.toml
│   ├── file_growth.sh                  (fail) — >250 lines in one commit
│   ├── section_markers.py              (fail) — multi-line section titles
│   ├── codemap_drift.py                (warn) — needs docs/CODE_MAP.md
│   ├── no_ls_in_pipelines.sh           (fail)
│   ├── todo_without_ref.sh             (warn)
│   ├── no_repeated_text.py             (fail) — one rule sentence in two docs
│   └── no_copied_code.py               (fail) — 10+ copied code lines (jscpd via bunx)
├── playwright/                         ← if @playwright/test detected
├── python/                             ← if pyproject.toml or *.py
├── node/                               ← if package.json
├── go/                                 ← if go.mod
├── design/                             ← if docs/DESIGN.md or DESIGN.md: locks the app's OWN look
│                                         (paths in the app's .design-lock.toml; no design values here)
├── rust/                               ← if Cargo.toml
└── shell/                              ← if scripts/*.sh
```

Each pack: a `pack.toml` (metadata + check list with severities) + one file per check.

## Adding a new pack

1. `mkdir ~/.claude/lint-checks-library/<name>/`
2. Write `pack.toml`:
   ```toml
   [pack]
   name = "<name>"
   version = "1"
   description = "..."
   applies_when = "<name>"          # or "always" for universal-style
   detect_globs = ["<manifest>"]    # globs that signal this stack
   detect_substring = "<optional>"  # required substring in any matched file

   [[checks]]
   file     = "my_check.sh"
   severity = "fail"                # or "warn"
   needs    = "docs/CODE_MAP.md"    # optional precondition
   ```
3. Add the check file(s). Each:
   - Exits 0 on clean, 1 on hard violation (warn-only checks always exit 0).
   - Prints findings to stdout as `file:line: message`.
   - (Escapes are banned project-wide by no_escape_comments — checks must NOT honor bypass comments.)
   - Bounds its scope (`git ls-files` preferred over recursive walks).
4. Copy it into the project's `scripts/lint-checks/` and call it from `scripts/lint-anti-patterns.sh`.

## Adding a check to an existing pack

Drop the file in the pack dir + add a `[[checks]]` entry to its `pack.toml`, then copy it into each project that uses the pack.
