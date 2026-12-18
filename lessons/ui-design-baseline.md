# UI craft: the ground rules for every screen

Each rule names its source. A number with no source is a guess: measure it from the content or look it up, and
write the source next to it in the code or the board.

## Touch and layout
- Tap targets are at least 44 × 44 CSS px on the web (WCAG 2.2 SC 2.5.5,
  https://www.w3.org/WAI/WCAG22/Understanding/target-size-enhanced.html), 48 × 48 dp with 8 dp between on Android
  (https://support.google.com/accessibility/android/answer/7101858). Apple's default control size is 44 × 44 pt
  (HIG Accessibility, "Offer sufficiently sized controls").
- Bars and controls are sized by their content plus the platform's numbers above, each with its source.
- Fixed top and bottom bars sit inside the safe area: `env(safe-area-inset-bottom)` under a bottom bar
  (https://developer.mozilla.org/en-US/docs/Web/CSS/env) and `viewport-fit=cover` in the viewport meta, which
  "scaled to fill the device display", with the safe-area variables keeping content on screen
  (https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/meta/name/viewport).
- Full-height layouts use `dvh`, the dynamic viewport height
  (https://developer.mozilla.org/en-US/docs/Web/CSS/length).

## Navigation and icons
- Each tab has an icon and a short text label, one word where possible (Apple HIG Tab bars: "Include tab labels to
  help with navigation", "Use single words whenever possible").
- Every icon carries a visible text label (NN/g, https://www.nngroup.com/articles/icon-usability/: "always include
  a visible text label").
- Icons come from one open-source set, imported one by one; each row or tab gets a real icon from that set.
- Labels fit their slot with a gap at the narrowest phone width; the screen sweep measures it.
- Titles, headings, labels and menu items use sentence case (Material Design writing guide,
  https://m1.material.io/style/writing.html: "Titles, headings, labels, and menu items should use sentence-style
  capitalization"). All caps is for one or two glanceable words at most (NN/g,
  https://www.nngroup.com/articles/glanceable-fonts/: "We generally don't recommend using all-caps text for longer
  passages").

## Text
- Lines of body text stay within 80 characters (WCAG 2.2 SC 1.4.8,
  https://www.w3.org/WAI/WCAG22/Understanding/visual-presentation.html).
- Body text keeps a contrast of at least 4.5:1 (WCAG 2.2 SC 1.4.3,
  https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html).
- Paragraphs use `text-wrap: pretty`, which keeps orphans to a minimum
  (https://developer.mozilla.org/en-US/docs/Web/CSS/text-wrap); short titles and buttons stay on one line.

## The checklist: kept in mind while drawing, never a separate pass
Sources: WCAG 2.2 AA (https://www.w3.org/TR/WCAG22/), MDN Accessibility (https://developer.mozilla.org/en-US/docs/Web/Accessibility),
ARIA patterns (https://www.w3.org/WAI/ARIA/apg/patterns/). The kit's `design-check rules`, Biome and axe catch what code can; the rest is this list.
- **Real controls:** a `button` acts, a link goes somewhere; real `select`, radio, checkbox. Never a clickable `div`.
- **Names:** every control, icon button and image has a name a screen reader says; decoration is `aria-hidden`.
- **Keyboard:** everything works by Tab, Enter, Space, Esc and arrows, in reading order; no trap.
- **Focus:** a visible `:focus-visible` ring at 3:1 on every control; never `outline: none` alone.
- **Contrast:** text 4.5:1, controls and rings 3:1, in light and dark.
- **Not colour alone:** errors and states also carry text or an icon.
- **Structure:** one `h1`, headings in order, `header`/`nav`/`main`, `lang`, a title per screen.
- **Forms:** label tied to its field, error linked by `aria-describedby` and `aria-invalid`, `autocomplete`, the right input type.
- **Announced:** toasts, loading and results go through a live region.
- **Dialogs and menus:** focus moves in, stays in, Esc closes, focus returns; tabs and menus follow the ARIA patterns.
- **Motion:** every animation has a `prefers-reduced-motion` fallback. Reflows at 320 px and 200% zoom.
- **Cursor:** hand on everything clickable, `not-allowed` on disabled (one base rule in the app's CSS).
- **States:** hover, pressed, focus, disabled, loading on every control; empty, loading, error and offline on every screen;
  no double submit; nothing only on hover (phones have none).
- **Alignment:** one grid; spacing only from the scale; icon and text share a centre line; cards in a row share a height;
  numbers `tabular-nums`; nothing overflows or scrolls sideways from 320 to 1440.
- **The system:** only the app's tokens and parts; extend a part, never copy one; one pattern per job; one icon set at one size;
  dark mode for all of it. A block of words is a card (icon on the title's line, words full width under it); a list of
  like things is rows (icon in its own column, a title and a few words of state, the action at the row's end). The words
  choose the shape: long words never go in a row. An icon mark or an avatar is always the app's part, never drawn by hand.
- **Right control:** 5 or fewer choices stay visible (tabs, segmented, radio), never in a dropdown.
- **Copy:** the app's tone, sentence case, buttons say what they do.

## Who sees what (owner, 2026-11-21)
- Customers see only customer screens. Owner tools (component library, analytics such as "what confuses people")
  sit behind the owner's sign-in.
- Customer-facing text speaks about the product only; how it is hosted or signed in stays out of it.
- A control appears where it is used: a "this confused me" link sits next to the content it is about.

## How to apply
Read this before drawing or building a screen. The look itself (colours, type, parts) comes from the app's
design system and the `ui-mocks` skill.
