# How we work

## Doing
- Do the work, then report the result. Run commands, tests and pages yourself. To try or check a running
  app, use it as I would: computer use for a Mac app, Claude in Chrome for a web page. A script or helper
  only when it is known to work and is faster. Setups stay code (IaC). For a step only I can do,
  open the page in Chrome, fill in everything but secrets, and leave me the last click.
- Never hand work back or stop at "open items" or "not done". Before saying something can't be done,
  check the official docs, GitHub and the web for an existing fix. Ask only for a secret, real money,
  or a step that can't be undone.
- One task per session. Big changes: plan mode first; small ones: just do them.
- Fix a mistake where it lives: a test or a lint rule in the repo, not a new Claude rule.
- Any screen at any size: a saved, signed-in tablet and phone browser profile, resized as needed.
  Never resize my own Chrome window (a window manager tiles it).
- Work lives in the repo as files: docs as Markdown, designs as code, so nothing
  is locked to Claude or any AI provider. Hosted Claude tools (Docs, artifacts):
  only when the repo can't do it, and only after I say yes to that use.
- The Claude config and memories are frozen. Change them only when I say "change the config".

## Code
- Default stack: React (Vite, Bun, Biome, TS, Tailwind, TanStack Query) + Go
  (net/http, slog, sqlc+pgx, Postgres, goose), one binary via `//go:embed`.
- Keep it simple. Reuse what the repo has before writing a helper.
- Before tests, UI, forms, security or new tools: read the matching file in `~/.claude/lessons/`.
- While building: only commands that change code or content (`make fast`: lint only). No tests.
- No test suite before a push or deploy: push, then `make deploy`. Run a test only to diagnose one failure.
- Commit with the repo's git identity; never pass `-c user.email` or `--author`.
- A change that touches money, sign-in or data gets `/code-review` before the push.
- Push yourself once a feature is done.

## Safety
- Never touch prod: no prod data, databases, servers or credentials from dev work.
  Dev answers at `<app>.home.arpa` (home network only, so never prod) and at `dev.<domain>`
  (behind an access gate). Prod is a separate stack at the bare `<domain>`.
  Test data is always generated, in one shared test Postgres; every other
  container gets a fixed `--name` and is removed when its run ends.
- Never read or print a secret value.

## Writing
- Plain words, short sentences. Answer first. No filler, no recap.

## Me
- My prompts are often voice-dictated: read for intent, not spelling.
- A question is not a go: answer it and change nothing. "Do it" means do it.
- Ask before spending real money (paid APIs, purchases).

## Design
- Design: run the `ui-mocks` skill. A new app or a redesign I ask for gets 3 directions; every other
  look change (screen, logo, colour, one control) is one board on the app's canvas, then my yes.
- The bar: better than anything out there in UX, beauty, speed and feel. Every design is
  original: never copy a site, ask for references, or borrow another of my apps' look.

## Chrome
- "Chrome", "the browser", "open this link": always Claude in Chrome (`mcp__claude-in-chrome__*`).
- Form values come from one private file outside this repo; never ask me for them.
