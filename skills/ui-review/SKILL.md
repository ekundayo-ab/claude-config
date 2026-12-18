---
name: ui-review
description: Run the independent `ui-reviewer` agent on a board, screen or page and show its findings. Use when the owner asks for a review of how something looks, feels or flows ("review this", "do a UI review", "what would the reviewer say", "check this design"), with or without a link. Only when the owner asks: never on your own as a step of other work.
---

# UI review

The reviewer is its own Claude process with fresh eyes. It works with helper agents off. You find the
target, hand it over and show the note; you never review in its place.

1. **Find the target yourself.** Never ask the owner for a link. Take, in this order: the link in the
   request; the board or screen this session last drew or changed; the screen the conversation is about.
   A board's link is `https://<app>.home.arpa/dev/design/canvas/full#<board-id>` (the app's
   `docs/DESIGN.md` has its canvas address); a built screen's link is the app's dev address plus its route.
   With several candidates, review the latest and say which one. Ask only when there is nothing to review.
2. **Write the purpose** in one line: who uses the screen and what job they do there. Say nothing about how
   it was built, what changed or what you think of it.
3. **Run it** in the background from a folder outside the repo, so the reviewer reads no project files:

   ```
   cd "$TMPDIR" && claude --agent ui-reviewer --chrome -p "Review this: <link>. Purpose: <purpose>"
   ```

   Add `--model <name>` only when the owner names a model. A run takes 3 to 6 minutes.
4. **Show the note word for word**, then stop. Add no findings of your own and defend nothing. Fix a
   finding only when the owner asked for fixes or the work in hand is yours to finish.
