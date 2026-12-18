# Personal Claude Playbook

Patterns I've discovered that produce great output. Reuse on every project.

## Pattern: 3 design directions before any app code

Before writing any screen, build 3 fundamentally different, fully clickable
directions as a round in the app's own `design/explore/`, shown on
`/dev/design/explore` (one link, phone/tablet/desktop, auto/light/dark). Pick by
feel on the target device; the round stays frozen, the other two included. Then the app is built against the real server with generated dev data, and
every later feature is drawn on the app's `/dev/design/canvas` from its real parts
first. Never a side server. How-to: the `ui-mocks` skill.

## Pattern: SESSION.md for autonomous runs

Use SESSION.md (not CLAUDE.md) for "what to do this session" briefs.
CLAUDE.md stays the architectural constitution; SESSION.md is per-run.

Always include in SESSION.md:
- "No interrupts — full autonomy" with the explicit short list of
  things that DO warrant stopping (live payments, DNS, destructive
  git, decisions the AI can't make)
- Out-of-scope list (concrete, not aspirational)
- "I will not be available until you're done" framing
- Quality gates per unit shipped
- End-of-run report requirements

## Pattern: Three-pass architecture

For autonomous builds:
1. Risk-first phase (the hardest technical piece first)
2. Glue phases (auth, payment, UI, deploy)
3. Hardening phase (tests, docs, MAINTENANCE.md)

Commit after every green phase. Three-strikes rule on any single
failure (stop after 3 attempts, summarize, don't try a 4th).

## Pattern: Parallel sub-agents for symmetric work

When work decomposes into N independent units (10 cities × 1 form,
20 SKUs × 1 importer), launch parallel sub-agents — one per unit.
Antragsheld did this with 8 cities at once and finished in ~15 min
what would've taken 2 hours serially.

## Add new patterns as you find them

Keep this file. Reference it at the start of every new project. The
patterns compound.
