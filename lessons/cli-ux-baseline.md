---
triggers:
  - '\b(cli|command[- ]line|terminal|shell script|bash script|zsh|tui|subcommand|flag|flags|argparse|click|typer|cobra|clap|bubble ?tea|textual|ratatui|curses)\b'
  - '\b(script|scripts|~/bin|task runner|make target|prompt the user|stdout|stderr|exit code)\b'
---
[rule:cli-ux] A CLI, script or TUI gets the same top-tier bar as a web app — the terminal is a UI. Every command ships:

| Area | Baseline |
|---|---|
| Help | `-h/--help` short, with 2–3 real copy-pasteable examples, on every subcommand. Typos get "did you mean …". Shell completion where the framework offers it |
| Version | `--version` |
| Errors | On stderr, exit non-zero, saying what happened + the exact command that fixes it. Never a raw stack trace for an expected failure |
| Output | Human by default, `--json` (or `--plain`) for scripts. Aligned tables. Success names the next step |
| Colour | Only when stdout is a TTY, never when `NO_COLOR` is set; meaning never carried by colour alone |
| Prompts | Only on a TTY; every prompt has a flag (`--yes`, `--name …`) so pipes/CI never hang. Destructive ops: `--dry-run` by default or a confirm that names the target |
| Progress | Anything >1s shows a spinner/bar on a TTY, stays quiet when piped. Ctrl-C stops cleanly |
| Defaults | Sensible defaults, nothing required that can be inferred; config file + env vars for repeat use; fast startup (`--help` < 100ms) |
| TUI | `?` lists every key; `q`/Esc/Ctrl-C quit and restore the terminal; reflows on resize; works in 80×24; mouse optional |

Adopt, don't build: Python → argparse (stdlib) or Typer + Rich; Go → stdlib `flag` or Cobra, lipgloss/Bubble Tea for TUIs; Rust → clap + ratatui; shell → `getopts`, `[ -t 1 ]` checks.

Enforced on every repo by the `ux_baseline.py` commit check — one rule source: `~/.claude/lint-checks-library/stack-conformance/ux_baseline.py`.
