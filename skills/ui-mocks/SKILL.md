---
name: ui-mocks
description: The house design process, from the one design kit (~/code/design-kit, docs/process.md). New app or an owner-asked redesign → a round of 3 directions in design/explore → pick → tokens → parts → every screen on /dev/design/canvas → one yes → build. App that already has a look → every look change (a screen, a flow, a logo, an icon, a colour, one control) is ONE board on its /dev/design/canvas from its real tokens and parts → one yes → build. Never a round of directions for a change.
---

# The design process

The drawing leads, the code follows. Every drawing lives in the app's own repo, on its own `/dev/design`
pages, mounted from `@you/design-kit`. Nothing is published or synced anywhere. Read
`~/code/design-kit/docs/process.md` first: it holds the order of work, the board rules and the round files.
Never build design pages by hand: install the kit as its README says. A change to the kit itself is tried in the app with no release: `bun link` in `~/code/design-kit`, then `bun link @you/design-kit` in the app. Release (`make release`) only to deploy.

## Which path

| The work | What to draw |
|---|---|
| New app, or a redesign the owner asked for | A round of 3 directions, then the full path below |
| Any look change in an app that has a look: a screen, a flow, a logo or icon, a colour, one control | **One board on `/dev/design/canvas`.** Never a round, never 3 options |
| Nothing visible changes (backend, data, a rename), or a layout bug (cut-off word, sideways scroll, a box past the edge) | No drawing: fix it in code |

## Full path (new app or redesign)

1. **Site first:** the app on the default stack with its dev site `https://<app>-dev.home.arpa`, real server, generated data.
2. **Round:** `~/code/design-kit/explore/new-round.sh <app-root> <date-name> <a> <b> <c>`. Fill each direction: `style.css`,
   `board.json` (thesis, Try it, every screen and state), `screens/*.html` with sample data. Each is its own
   bold idea for this product. A fresh subagent judges each: made for this product, or a template? Redo templates.
3. **Stop:** send `/dev/design/explore#<round>` with the three theses; wait for "go with <name>".
4. **Freeze:** fill `Picked:` (and `Became:` once built). Never edit or delete a round.
5. **Tokens:** the one token sheet, every token with its note on its own line. `docs/DESIGN.md` gets the
   canvas link and the direction's idea as numbered rules.
6. **Parts:** each part once in `components/ui/`, shown on `/dev/design/components` in every state, light and dark.
7. **Canvas:** every screen as a board (below).
8. **One yes**, then build one screen per commit from parts and tokens only; retag boards Built.

## A board (both paths)

1. Start from `docs/DESIGN.md`, the tokens, the components, the canvas and the live screen. Use only those.
2. **One board per screen.** A change to a screen edits that screen's board in place (status back to Idea,
   beats say what changed); git keeps the old drawing. Never a second board beside it, never a "v2". A new
   screen gets its own file `<routes>/canvas/<id>.tsx`, registered under its page in `canvas/index.ts`; pages
   follow the parts of the app in the order a user meets them. The canvas packs the layout; a board never
   places itself.
3. **Replace, never pile up.** The canvas, components page and tokens show only what ships or is about to.
   A design the owner drops, or a part, token or board the app no longer uses, is deleted in the same change.
   A redraw keeps every action the old screen had, or the owner said to drop it.
4. The board imports the real parts: phone (375) and computer (1440) frames plus one frame per state, with
   `BoardMeta` (`id`, `page`, `title`, `status` Idea|Built, `date`, `author`, `route`, `beats`).
5. A new or changed token or part goes into the design system first, then the board uses it.
6. Draw only with the app's parts and tokens; the checklist in `~/.claude/lessons/ui-design-baseline.md` is
   what they already guarantee. Keep it in mind while drawing, never as a separate pass. Look once in light
   and dark for cut-offs. Then check it against the design system:
   `python3 ~/.claude/hooks/plan-gate.py --design-check <repo> <board file> [<changed part>...]`. Fix every
   break it lists; a new token or part it names goes into the design system first (step 5). The ask starts with
   its first line (`Design system: consistent · new token: none · new part: none`, or what is new), then the
   full-size link `https://<app>-dev.home.arpa/dev/design/canvas/full#<id>`; wait for the yes.
7. Build, retag Built.

Apps off the React stack (for example Go + plain JS, or Electron) keep the same pages and links in their own stack.

## Checks

`make check` runs the design checks from `~/.claude/lint-checks-library/` (token source, raw colours, inline
styles, raw controls, `design_lock.py`), plus the kit's `design-check rules` (two boards for one screen, and a part no screen uses, fail). They skip `design/explore/`. Design pages get no
screen tests ([[design-pages-no-tests]]).
