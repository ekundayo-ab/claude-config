---
triggers:
  - 'fix (them |it )?all'
  - '\bdo (it |them )?all\b(?!\s+(those|these|the|of|that|this)\b)'
  - 'all of them'
  - 'full sweep'
  - 'go all in'
  - 'nothing (must )?remain'
  - 'no cheating'
  - 'do not stop'
  - 'game (the|my) tests?'
  - '\bfinish(ed)?\b'
  - '\bcomplete (it|them|the|every)'
  - '\bbuild (it|them|all|every)'
  - '\b(every|all) (the )?(screen|board|page|feature|item)s?\b'
  - '\bapproved\b'
  - '\bnot done\b'
  - 'left undone'
---
[rule:completeness-binary] Completeness is binary — 0% or 100%, no middle ground. Protocol: (1) FIRST enumerate the complete target list with an explicit count ("N items found") — that count is the completion contract; (2) work the list; (3) END by verifying count-done == count-enumerated, shown in the report. Partial = not done; "most of them" = failed. NEVER game the verifier: no weakening tests/lint rules to pass, no skipping "hard" items silently, no downgrading scope as an escape hatch. An item that genuinely can't be done is a named ❌ row with the reason — visible, not vanished.

The count lives in the repo: one `- [ ]` line per item in `.claude/PLAN.md`, removed only once built and tested, in the commit that builds it, so the plan holds only open work and the commit is the record. An open line is never deleted by hand. "Can't be done" means only a person's decision, a third party's fixed rule or physics blocks it (`- [ ] BLOCKED(<who>): <part>: <why>`). A missing server field, table, endpoint or migration is never a reason: it is more of the same job, so build it. Never log a cut as a "deviation" or a "difference from the board".
