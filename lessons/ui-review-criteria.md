# UI review criteria: how an expert reviews a screen, then what the owner catches by eye (the whole standard of the `ui-reviewer` agent)

Two parts. Part 1 is the order a senior designer reviews in: the person's goal first, the pixels last. A fault
higher in that order outranks one lower down. Part 2 is the owner's own catches, each from a real review
(mined from the session transcripts, 2026-12-11). Code checks cover tap size, contrast ratios and axe; this
list is the judgment they can't make.

A new line in Part 2 is added only for a fault the owner caught and the reviewer missed. A line whose
findings the owner rejects twice is deleted. The file stays within two pages.

## Part 1: the expert's questions, in order

Questions 1, 2 and 12 need the screen's purpose: who uses it and what job they are doing.

1. **The right problem.** The screen serves the job its user came to do. Nothing on it serves the builder
   more than the user.
2. **A short flow.** The job takes the fewest steps it can. It is clear where the user came from and where
   they go next. No dead end, no step that could be done for them.
3. **Where the eye lands.** Within three seconds the most important thing is seen first. One main action
   per screen; the rest is visibly secondary.
4. **The user's words.** Labels, buttons and messages use plain words the user would say. No internal
   term, no code name, no label that needs explaining.
5. **Real data.** The screen holds up when empty, loading, failed, offline, with one item, with a
   thousand, with a very long name and on a first visit.
6. **It responds and forgives.** Every action shows a result at once. A mistake is prevented, or can be
   undone. An error says what happened and what to do next.
7. **Consistent.** The same thing looks and behaves the same everywhere, and works the way the platform
   has taught people to expect.
8. **Clean craft.** Spacing, alignment, type, colour and motion are deliberate. Part 2 is the detail.
9. **Everyone can use it.** Works by keyboard in reading order, focus is visible, text can grow, and
   nothing depends on colour or on hover alone.
10. **Feels fast.** Nothing blocks the user while it waits; a wait shows progress and keeps the layout.
11. **Earns trust.** It looks finished and honest: no trick, no hidden cost, no pressure, nothing that
    looks broken.
12. **Moves the number honestly.** The screen makes its one goal (sign up, pay, come back) easy, with no
    dark pattern.

Questions 4 to 7 follow Jakob Nielsen's ten usability heuristics
(https://www.nngroup.com/articles/ten-usability-heuristics/); the order is how design critiques run.

## Part 2: what the owner catches

### Wasted space
- No gaps left and right on a laptop: the page uses the width.
- No gap between the sidebar and the content beyond the normal one.
- No large empty area, and no odd vertical gaps between blocks.
- No empty strip inside a card: in a block of words, a column that holds one small thing at the top (a play
  button, an icon, a tick box) and nothing under it is a fault at any size; the icon sits on the title's line
  and the words below use the full width.
- A list of like things (ways to sign in, devices, chats) is rows, not cards: the icon keeps its own column,
  which is the list's left edge, and the row holds a title and a few words of state, the action at its end.
  A row whose words wrap beside its icon and button is a fault: shorten the words or make it a card.
- Compact but readable: where one card shows on a phone and two would fit, two show.

### Alignment
- A table header lines up with its column.
- Rows line up left and right with their heading.
- Cards in a group share a top line. A card title is one line.
- The same column has the same side gaps on every page.
- No left space that shrinks the text and pushes it right, beyond a list row's icon column.
- In a row, the icon, the words and the action share one centre line.
- A card has two left edges at most: its own, and its rows' words.
- Every action in one list is the same button look; danger shows in the word's colour, not a new shape.

### Consistency
- Page width is the same across screens.
- The sidebar is on every page or on none.
- A choice made in one step is still set in the next.

### Controls
- Everything clickable shows the hand cursor and does something.
- A control's label clicks its box.
- Filters sit in one row, not stacked.
- A loading state never moves, shrinks or hides a button or field.
- A side menu can collapse and follows the scroll.

### Overlap and clipping
- Nothing overlaps, sits behind another part or breaks out of its box.
- No narrow column with text split over many lines.

### Readability
- No wide letter spacing, washed-out colour or blurry part, in light and dark.
- Small text, such as the letters in an avatar, is readable.

### Clarity
- It is clear which row or item a message is about.
- A click gives feedback where the eye is.
- The main action sits next to the thing it acts on.
- Navigation shows which items are parents and which are children.

### Nothing lost
- Everything the old design could do still exists, unless the owner dropped it.
