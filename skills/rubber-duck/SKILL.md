---
name: rubber-duck
description: Rubber-duck a plan and return the improved plan. Use when the owner types /rubber-duck, or asks to "rubber duck", "poke holes in", "sanity-check" or "stress-test" a plan. Takes the plan from the args, a file path, or the latest plan in the conversation. Changes nothing outside the reply.
---

# Rubber duck a plan

Read-only. Output is the improved plan in the reply, nothing else written.

## 1. Get the plan
- Args hold the plan text, or a path to it: use that.
- No args: use the most recent plan in this conversation (plan mode output, a numbered list of steps).
- Nothing found: ask for the plan in one line and stop.

## 2. Ground it
Before judging, check the plan's claims against reality, with read-only tools only:
- Files, functions, commands, flags, make targets and config it names: do they exist? (`ls`, `grep`, read.)
- Repo conventions it should follow: the repo's CLAUDE.md, `~/.claude/CLAUDE.md`, matching `~/.claude/lessons/` file.
- Reuse: is there already a helper, script or pattern in the repo that does a step?
Never run anything that changes files, data, git state or services.

## 3. Walk it step by step, out loud to the duck
For each step, explain it in one plain sentence as if to someone new. Where that sentence is hard to say, there is a gap. Then ask:
1. **Goal** — does the step serve the stated goal? Is the goal itself clear and checkable?
2. **Missing** — what has to be true before this step that no earlier step makes true?
3. **Order** — would a different order be safer or cheaper (riskiest unknown first)?
4. **Wrong** — any fact, path or API that step 2 showed false?
5. **Risk** — data loss, prod, money, sign-in, secrets, irreversible steps. Is there a rollback?
6. **Edges** — empty, large, concurrent, offline, failure and retry cases.
7. **Done** — how will we know it worked? A concrete check (command, test, screen), not "should work".
8. **Simpler** — can a step be cut, merged, or replaced by something that already exists?
9. **Scope** — anything not asked for that should go.

## 4. Return
Reply in this shape, terse:

**Verdict:** one line — sound / sound with fixes / rethink.

**Changes** (most important first, max ~8):
| # | Issue | Fix |
|---|---|---|

**Open questions** — only ones the owner must answer (secrets, money, irreversible, real taste calls). Omit if none.

**Improved plan** — the full plan, rewritten as numbered steps with every fix folded in, each step with its done-check. Ready to execute as-is.

Do not execute the plan. Do not pad: if the plan is already good, say so and return it with only the small fixes.
