---
name: handoff
description: Move this session's work into a fresh Claude session. Writes what is done, in progress and left (plus the key context) as text in the reply, never to a file, then starts a fresh session whose first message is that text — a new session in the Claude desktop app, or through ~/bin/claude-handoff in a terminal or a background job.
---

# Handoff

One command: write the handoff, show it, restart on it. Do no other work.

## 1. Write the handoff

Never write it to a file, anywhere. The text goes in the reply and, word for word, into the fresh session's first message. That is its only home.

The reader is a fresh Claude that has seen none of this chat. Plain words. Use real paths, commands and commit hashes, never "the file we discussed". Never write a secret's value; name where it lives instead.

```markdown
# Handoff — <one-line goal, in the user's words>

## Goal
The goal is the whole plan. Finish the current task and push it, then take the next open line in the repo's plan whose `after:` is done and that is not **[you]**. Never wait for a go between tasks. Stop only when every open line is **[you]**, blocked or parked, or the user says "stop".

## Done
- <thing> — how it was verified (test, command, commit `abc1234`)

## In progress
- <thing> — exact state: which file:line, what is half-made, what was being tried

## Left to do
1. <step> — done when <check>

## Key context
- Decisions and why
- Every go, rule and correction the user gave, quoted word for word; a go is never narrowed or asked again
- Dead ends: what was tried, why it failed, don't retry
- How to verify: the test / lint / run commands

## Next step
One concrete action to start with.
```

Re-read the chat from the start before writing, not only the last turns. Every open request from the user goes in "Left to do".

Open work lives in the repo, not in the handoff. Before writing, put every open request and every part not yet built as a `- [ ]` line in the repo's plan (`docs/NEXT.md` + `docs/PLAN.md` if present, else `.claude/PLAN.md`) and commit it. "Left to do" lists only the lines for this task; never list unrelated older plan lines. Never point the next session at a scratch file of "deviations" or "differences", and never write "every X is built" in Goal or Done while a line is open. The next session counts the open lines again before it trusts "Done".

## 2. Print it

Put the whole handoff in your reply as text, so it stays in this chat's scrollback.

## 3. Start the fresh session

**In the Claude desktop app** (the `mcp__ccd_session__start_session` tool exists, loaded or deferred): the user typing /handoff is the request, so start it now. Load the tool with ToolSearch if needed, then call it with:

- `initiation`: `"user_asked"`, `context`: `"fresh"`, `use_worktree`: `false` (same folder)
- `title`: the handoff's one-line goal
- `prompt`: `Continue the work in the handoff below from the last session. Do the next step it names, then keep going toward its goal.`, a blank line, then the whole handoff
- `background`: two or three sentences: the project, the goal, where the decisions live.

Then tell the user, in one line with a link to the new session, that it's running and this one can be left. Don't run `claude-handoff`.

**Anywhere else** (a terminal, a background job): as the very last tool call, pipe the handoff in:

```bash
claude-handoff restart <<'HANDOFF'
<the whole handoff>
HANDOFF
```

- In a terminal started by the zsh `claude` function, this session ends and the fresh one starts in the same pane.
- A claude started some other way can't restart in its tab: nothing starts, and the error names the fix. Never start a background session instead.
- A non-zero exit prints a `Fix:` line. Show it word for word.
