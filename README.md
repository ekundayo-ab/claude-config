# claude-config

> A snapshot from 18 December 2026. My live setup keeps moving; take ideas, not a current copy.

My Claude Code setup: global rules, guard hooks, skills, an agent, rule cards, lint packs, an output style and a status line.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/flow-dark.svg">
  <img alt="One Claude Code session through this config: your prompt, the guards before every tool call, the tool, formatting after an edit, and the checks before Claude stops. A guard hit blocks the call; plan-gate sends Claude back to work while the plan has open lines." src="docs/flow-light.svg" width="100%">
</picture>

<sub>Drawn by [docs/flow.py](docs/flow.py) (`python3 docs/flow.py`). Icons: [Lucide](https://lucide.dev), ISC license.</sub>

| Path | What |
|---|---|
| [CLAUDE.md](CLAUDE.md) | Global working rules, loaded every session |
| [hooks/](hooks/) | Guards wired in [settings.json](settings.json), each with its tests: no prod access, no secrets, no wiping a root folder or the frozen config, no unapproved git identity, no spending money, prod data stays in prod, finish the plan before stopping, format on edit |
| [skills/](skills/) | `/handoff`, `/rubber-duck`, `/ui-mocks`, `/ui-review` |
| [agents/ui-reviewer.md](agents/ui-reviewer.md) | Reviews a screen by eye in Chrome and returns findings |
| [lessons/](lessons/) | Rule cards: testing budgets, security, forms, UI craft, evidence, CLI UX… |
| [playbook/](playbook/) | Reusable pieces: a forms UI kit (React + Go), security scan, browser-test budget, test-shrinking tools, templates |
| [lint-checks-library/](lint-checks-library/) | Lint packs a project copies into `scripts/lint-checks/` |
| [terse.md](output-styles/terse.md) | Terse output style |
| [statusline.py](statusline.py) | Status line: model, context, limits, cost, credits |

## Install

Everything expects to live at `~/.claude`. Back up yours first, then copy in only what you want:

```bash
cp -R ~/.claude ~/.claude.backup
git clone https://github.com/ekundayo-ab/claude-config.git /tmp/claude-config
cp -R /tmp/claude-config/{hooks,skills,agents,lessons,playbook,lint-checks-library,output-styles} ~/.claude/
cp /tmp/claude-config/{statusline.py,prod-patterns.txt,secret-patterns.txt} ~/.claude/
```

[settings.json](settings.json) wires every hook. Merge its `hooks` and `statusLine` blocks into your own `~/.claude/settings.json`; don't overwrite it.

Then make it yours:

- [git-identity-allow.txt](hooks/git-identity-allow.txt): replace the placeholders with your git name and email.
- [prod-patterns.txt](prod-patterns.txt) / [secret-patterns.txt](secret-patterns.txt): add your production hosts and secret file names.
- [CLAUDE.md](CLAUDE.md): my personal rules. Keep what fits.

Run the hook tests after installing:

```bash
cd ~/.claude/hooks
for t in test_*.py; do
  python3 "$t" >/dev/null && echo "ok $t" || echo "FAIL $t"
done
```
