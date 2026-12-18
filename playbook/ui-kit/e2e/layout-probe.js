// Lists everything on a page that does not fit or read cleanly: a value too long for
// its field, content spilling out of a box, words cut off, a box that scrolls sideways,
// anything past its screen frame (data-screen) or the page, a label or title that
// wraps, squeezed text, a word alone on a last line, and two main buttons on one screen.
// Only a carousel (scroll-snap on x) may scroll sideways. Runs in the page:
//   page.evaluate(layoutProbe) -> ["<what> <fault>", ...], [] when all is well.
// Used by ~/.claude/skills/ui-mocks/board-overflow.mjs (canvas boards) and copied
// beside responsive.ts into each app's e2e folder (built screens).
export function layoutProbe() {
  const out = [];
  const name = (el) => {
    const text = (el.value || el.innerText || el.getAttribute("aria-label") || "").trim().replace(/\s+/g, " ");
    const cls = typeof el.className === "string" && el.className.trim() ? ` class="${el.className.trim().split(/\s+/).slice(0, 2).join(" ")}"` : "";
    return `<${el.tagName.toLowerCase()}${text ? "" : cls}>${text ? ` "${text.slice(0, 40)}"` : ""}`;
  };
  // Only a carousel (a row that snaps sideways, like plan cards on a phone) may scroll sideways.
  const carousel = (el) => /x|both|inline/.test(getComputedStyle(el).scrollSnapType);
  const inCarousel = (el) => {
    for (let a = el.parentElement; a; a = a.parentElement) if (carousel(a)) return true;
    return false;
  };
  // A box is what a person sees as one: a field, a button, or anything with a border or a fill.
  const boxy = (el, s) =>
    /^(INPUT|TEXTAREA|BUTTON)$/.test(el.tagName) ||
    parseFloat(s.borderRightWidth) > 0 ||
    !/^(transparent|rgba\(\d+, \d+, \d+, 0\))$/.test(s.backgroundColor);
  // Words cut off at a box's edge, where the box hides what does not fit.
  const cutWords = (el) => {
    const box = el.getBoundingClientRect();
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let t = walk.nextNode(); t; t = walk.nextNode()) {
      if (!t.textContent.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(t);
      for (const r of range.getClientRects()) if (r.width && r.right > box.right + 1) return t.textContent.trim();
    }
    return "";
  };
  // Content that pokes past a box's right edge. Absolute parts (a pulse ring, a badge) sit
  // on the edge on purpose, so only content in the normal flow counts.
  const floating = (node, box) => {
    for (let a = node.nodeType === 1 ? node : node.parentElement; a && a !== box; a = a.parentElement)
      if (/absolute|fixed/.test(getComputedStyle(a).position)) return true;
    return false;
  };
  const spills = (el) => {
    const right = el.getBoundingClientRect().right + 1;
    for (const c of el.querySelectorAll("*"))
      if (c.getBoundingClientRect().width && c.getBoundingClientRect().right > right && !floating(c, el)) return true;
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let t = walk.nextNode(); t; t = walk.nextNode()) {
      if (!t.textContent.trim() || floating(t, el)) continue;
      const range = document.createRange();
      range.selectNodeContents(t);
      for (const r of range.getClientRects()) if (r.width && r.right > right) return true;
    }
    return false;
  };
  // Text only a screen reader hears (Tailwind's sr-only: a 1 px box that hides its words) is never seen cut.
  const unseen = (el) => {
    const r = el.getBoundingClientRect();
    return r.width <= 1 && r.height <= 1;
  };
  for (const el of document.querySelectorAll("body *")) {
    const s = getComputedStyle(el);
    if (unseen(el)) continue;
    if (!el.clientWidth || el.scrollWidth <= el.clientWidth + 1 || carousel(el) || inCarousel(el)) continue;
    if (s.overflowX === "auto" || s.overflowX === "scroll")
      out.push(`${name(el)} scrolls sideways (${el.scrollWidth} px in ${el.clientWidth}); make it fit`);
    else if (s.overflowX === "hidden" || s.overflowX === "clip") {
      const cut = cutWords(el);
      // A name a person typed may be cut when hovering it shows the whole name (its title).
      const named = el.closest("[title]")?.getAttribute("title")?.trim() === el.textContent.trim();
      if (cut && !named) out.push(`${name(el)} cuts off "${cut.slice(0, 30)}" at its edge`);
    } else if (boxy(el, s) && spills(el)) out.push(`${name(el)} does not fit its box (${el.scrollWidth} px in ${el.clientWidth})`);
  }
  // A short label on a button, tab, chip or pill reads on one line, never stacked.
  const tappable = "button, a, label, [role=button], [role=tab], [role=radio], [role=option]";
  // How many lines an element's words take. Only the words count: an icon above a label is a layout.
  // Words share a line when the middle of one falls inside the other's height, so a small
  // word beside a big one on the same baseline ("brand desk") is one line.
  // The part of the page a text node can show: its boxes that hide overflow, cut together.
  // Words outside it are never seen (a rolling digit waiting above its slot), so they make no line.
  const window_ = (node) => {
    let top = -Infinity;
    let bottom = Infinity;
    for (let a = node.parentElement; a; a = a.parentElement) {
      const s = getComputedStyle(a);
      if (s.overflowY === "visible" && s.overflowX === "visible") continue;
      const r = a.getBoundingClientRect();
      top = Math.max(top, r.top);
      bottom = Math.min(bottom, r.bottom);
    }
    return { top, bottom };
  };
  const lines = (el) => {
    const rows = [];
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let t = walk.nextNode(); t; t = walk.nextNode()) {
      if (!t.textContent.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(t);
      const seen = window_(t);
      for (const r of range.getClientRects()) {
        const mid = r.top + r.height / 2;
        if (mid <= seen.top || mid >= seen.bottom) continue;
        if (r.width && !rows.some((row) => mid > row.top && mid < row.bottom)) rows.push(r);
      }
    }
    return rows.length;
  };
  const inlineOnly = (el) => [...el.children].every((c) => getComputedStyle(c).display.startsWith("inline"));
  for (const el of document.querySelectorAll("body *")) {
    const text = (el.innerText || "").trim();
    if (!text || text.length > 24 || text.includes("\n")) continue;
    if (!el.matches(tappable) && !(boxy(el, getComputedStyle(el)) && inlineOnly(el))) continue;
    const n = lines(el);
    if (n > 1) out.push(`${name(el)} wraps its label onto ${n} lines`);
  }
  // A widow: the last word of a wrapped sentence alone on its own line ("Next time it's one / tap.").
  const widow = (el) => {
    const rects = [];
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let t = walk.nextNode(); t; t = walk.nextNode())
      for (const m of t.textContent.matchAll(/\S+/g)) {
        const range = document.createRange();
        range.setStart(t, m.index);
        range.setEnd(t, m.index + m[0].length);
        const r = range.getBoundingClientRect();
        if (r.width) rects.push(Math.round(r.top + r.height / 2));
      }
    return rects.length >= 2 && Math.abs(rects.at(-1) - rects.at(-2)) > 2;
  };
  // A page heading (h1–h3, or a short line at 20 px and up) that already spans its column:
  // nothing beside it takes the room, and big type fits fewer letters a line, so it may take
  // 2 lines. Big text of more than 16 words is reading text (a lead paragraph, a letter), not a heading.
  // The column is the first ancestor wider than the heading's own wrappers, or a padded box
  // the heading fills (a phone screen with its gutter).
  const fullHeading = (el) => {
    const big = parseFloat(getComputedStyle(el).fontSize) >= 20 && el.innerText.trim().split(/\s+/).length <= 16;
    if (!el.matches("h1, h2, h3") && !big) return false;
    const w = el.getBoundingClientRect().width;
    for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) {
      const s = getComputedStyle(a);
      const pad = parseFloat(s.paddingLeft) + parseFloat(s.paddingRight);
      const room = a.clientWidth - pad;
      if (room > w + 1) return w >= 0.9 * room;
      if (pad > 0) return true;
    }
    return true;
  };
  // Squeezed text: a short bold title that wraps, or a sentence in a column too thin to read.
  // Both mean something beside it takes the room; stack them, the words at full width.
  for (const el of document.querySelectorAll("body *")) {
    const text = (el.innerText || "").trim().replace(/\s+/g, " ");
    if (!text || el.closest(tappable) || !inlineOnly(el) || inCarousel(el)) continue;
    const n = lines(el);
    const heading = fullHeading(el);
    if (heading && n >= 3)
      out.push(`${name(el)} heading takes ${n} lines; keep it to 2 with shorter words or a lead line under it`);
    else if (heading && n === 2 && text.split(" ").length >= 4 && widow(el))
      out.push(`${name(el)} leaves one word alone on its last line; set text-wrap: balance`);
    else if (heading) continue;
    else if (text.length <= 30 && parseInt(getComputedStyle(el).fontWeight) >= 600 && n > 1)
      out.push(`${name(el)} title wraps onto ${n} lines; give it the full width`);
    else if (text.split(" ").length >= 6 && n >= 3 && text.length / n < 20)
      out.push(`${name(el)} is squeezed into a thin column (${Math.round(text.length / n)} letters a line); put it under its title at full width`);
    else if (n > 1 && text.split(" ").length >= 4 && widow(el))
      out.push(`${name(el)} leaves one word alone on its last line; set text-wrap: pretty`);
  }
  // One main action per screen: one filled (gradient) button. A picked chip, tab or menu
  // entry (aria-current) is not one, nor a tile or card taller than a button.
  const screens = [...document.querySelectorAll("[data-screen]")];
  for (const frame of screens.length ? screens : [document.body]) {
    // An open sheet or dialog is the screen: the page under its scrim can't be used.
    const open = [...frame.querySelectorAll("[role=dialog][data-state=open], [role=alertdialog][data-state=open], dialog[open]")];
    const scope = open.at(-1) || frame;
    const main = [...scope.querySelectorAll("button, a, [role=button]")].filter((b) => {
      const r = b.getBoundingClientRect();
      return r.width && r.height >= 40 && r.height <= 72 && /gradient/.test(getComputedStyle(b).backgroundImage) &&
        !b.matches("[aria-pressed=true], [aria-selected=true], [aria-current]:not([aria-current=false]), [role=tab], [role=radio], [role=option]");
    });
    if (main.length > 1)
      out.push(`${frame.dataset.screen || "the screen"} has ${main.length} main buttons (${main.map((b) => `"${b.innerText.trim().slice(0, 24)}"`).join(", ")}); keep one, make the rest plain`);
  }
  // The top bar on a wide screen: with the shop on one side and icons on the other, its menu
  // sits in the middle of the bar, not pushed toward one side.
  const alpha = (c) => {
    const m = c.match(/rgba?\(([^)]+)\)/);
    return m ? (m[1].split(",")[3] === undefined ? 1 : parseFloat(m[1].split(",")[3])) : 0;
  };
  const light = (c) => {
    const [r, g, b] = c.match(/[\d.]+/g).map(Number);
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
  };
  for (const frame of screens.length ? screens : [document.body]) {
    const fr = frame.getBoundingClientRect();
    for (const bar of fr.width < 1024 ? [] : frame.querySelectorAll("header, [role=banner]")) {
      const b = bar.getBoundingClientRect();
      const nav = bar.querySelector("nav, [role=tablist]");
      if (!nav || b.width < 1024) continue;
      const n = nav.getBoundingClientRect();
      const words = [...bar.querySelectorAll("*")].filter((el) => !nav.contains(el) && !el.contains(nav) && el.getBoundingClientRect().width);
      const before = words.some((el) => el.getBoundingClientRect().right <= n.left);
      const after = words.some((el) => el.getBoundingClientRect().left >= n.right);
      const off = Math.round(n.left + n.width / 2 - (b.left + b.width / 2));
      if (before && after && Math.abs(off) > 24)
        out.push(`${name(nav)} sits ${Math.abs(off)} px ${off < 0 ? "left" : "right"} of the top bar's middle; centre the menu between the shop and the icons`);
    }
    // An open sheet or dialog hides the page under it: solid enough that nothing behind reads,
    // over a dim that darkens the page, never one that lightens or washes it out.
    for (const d of frame.querySelectorAll("[role=dialog][data-state=open], [role=alertdialog][data-state=open], dialog[open]")) {
      const bg = getComputedStyle(d).backgroundColor;
      if (alpha(bg) < 0.9)
        out.push(`${name(d)} is see-through (its fill at ${Math.round(alpha(bg) * 100)}%), so the page shows through it; make the sheet solid`);
      const dr = d.getBoundingClientRect();
      for (const el of frame.querySelectorAll("*")) {
        if (el === d || el.contains(d) || d.contains(el)) continue;
        const r = el.getBoundingClientRect();
        const s = getComputedStyle(el);
        if (!/fixed|absolute/.test(s.position) || r.width < fr.width * 0.9 || r.height < dr.height) continue;
        if (alpha(s.backgroundColor) >= 0.2 && light(s.backgroundColor) > 0.35)
          out.push(`the dim behind ${name(d)} is a light colour, so it washes the page out; dim with black (about 50%)`);
      }
    }
  }
  const frames = [...document.querySelectorAll("[data-screen]")];
  for (const frame of frames.length ? frames : [document.body]) {
    const right = frame.getBoundingClientRect().right;
    for (const el of frame.querySelectorAll("*")) {
      const r = el.getBoundingClientRect();
      if (!r.width || r.right <= right + 1) continue;
      const s = getComputedStyle(el);
      if (s.position === "fixed" || s.visibility === "hidden" || el.closest("[aria-hidden=true]") || inCarousel(el)) continue;
      if ([...el.children].some((c) => c.getBoundingClientRect().right > right + 1)) continue;
      out.push(`${name(el)} runs ${Math.round(r.right - right)} px past the ${frame.dataset.screen || "board"} edge`);
    }
  }
  return [...new Set(out)];
}
