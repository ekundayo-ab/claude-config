// A reload must show the final screen at once. Two ways it goes wrong:
//   1. What the page paints before its script runs is not what the app then
//      draws: another screen flashes, or a heading sits on one line, then two.
//   2. Something moves after the app draws: a font swaps in and the text
//      reflows, or late content pushes the rest down.
// expectSteadyReload checks both at each width. Fonts are held back until the
// screen has drawn, as on a slow phone line, so a font that swaps in late is
// caught every run.
// Motion by design that never stops (a card that sways, letters that breathe):
// put data-motion on the box that holds it. What moves inside is not compared;
// the box itself is, so it must keep its place and size while its insides move.
//
// Copy this file into an app's e2e folder and call it for its main pages:
//   test("a reload never shows another layout", async ({ browser }) => {
//     for (const path of ["/", "/login"]) await expectSteadyReload(browser, path);
//   });
// Signed-in screens: sign in once, then pass the saved state:
//   const storageState = await page.context().storageState();
//   await expectSteadyReload(browser, "/home", { context: { storageState } });
import { type Browser, type BrowserContextOptions, expect, type Page } from "@playwright/test";

type Options = {
  widths?: number[];
  // Waits for the screen to be drawn with its data. Default: the app's #root
  // shows something. Network quiet cannot be the sign: held fonts keep it busy.
  ready?: (page: Page) => Promise<void>;
  context?: BrowserContextOptions;
  // Script text run before the page's own: puts back state a saved sign-in
  // (context.storageState) does not carry, such as sessionStorage.
  init?: string;
};

// Every visible element with text of its own, by that text, and every
// [data-motion] box, by its place in the page: "x y w h".
function boxes(page: Page) {
  return page.evaluate(() => {
    const out: Record<string, string> = {};
    const at = (e: Element) => {
      const r = e.getBoundingClientRect();
      return [r.x, r.y, r.width, r.height].map(Math.round).join(" ");
    };
    document.querySelectorAll("[data-motion]").forEach((e, i) => {
      out[`[data-motion] #${i + 1}`] = at(e);
    });
    for (const e of document.querySelectorAll("body *")) {
      if (e.parentElement?.closest("[data-motion]") || e.matches("[data-motion]")) continue;
      const own = [...e.childNodes]
        .filter((n) => n.nodeType === Node.TEXT_NODE)
        .map((n) => n.textContent ?? "")
        .join("")
        .trim()
        .replace(/\s+/g, " ");
      // <noscript> text shows only with scripts off, never to a real visitor.
      if (!own || !e.checkVisibility() || e.closest("noscript")) continue;
      let key = own;
      for (let i = 2; key in out; i++) key = `${own} (${i})`;
      out[key] = at(e);
    }
    return out;
  });
}

// Records every layout shift from the first byte; set before any app code.
const watchShifts = () => {
  const w = window as unknown as { shifts: string[] };
  w.shifts = [];
  new PerformanceObserver((list) => {
    type Source = { node?: Node; previousRect: DOMRectReadOnly; currentRect: DOMRectReadOnly };
    const at = (r: DOMRectReadOnly) => [r.x, r.y, r.width, r.height].map(Math.round).join(" ");
    for (const s of list.getEntries() as unknown as { value: number; hadRecentInput: boolean; sources?: Source[] }[]) {
      if (s.hadRecentInput) continue;
      const moved = (s.sources ?? []).filter((x) => {
        const el = x.node instanceof Element ? x.node : x.node?.parentElement;
        return !el?.closest("[data-motion]");
      });
      if (s.sources?.length && !moved.length) continue;
      const what = moved
        .map((x) => `${(x.node as Element | undefined)?.outerHTML?.slice(0, 80) ?? "?"} from ${at(x.previousRect)} to ${at(x.currentRect)}`)
        .join(" | ");
      w.shifts.push(`${s.value.toFixed(4)} ${what}`);
    }
  }).observe({ type: "layout-shift", buffered: true });
};

// Holds every font file until release(), as a slow phone line does: the page
// paints in the phone's own font first. Waits on the page, never on a clock.
async function holdFonts(page: Page) {
  let release = () => {};
  const gate = new Promise<void>((done) => {
    release = done;
  });
  await page.route(/\.(woff2?|ttf|otf)(\?.*)?$/, async (route) => {
    await gate;
    await route.continue();
  });
  return release;
}

const drawnRoot = (page: Page) => expect(page.locator("#root > *").first()).toBeVisible();

// Two drawn frames: whatever a late font or late content moves is laid out by then.
const twoFrames = () => new Promise<void>((done) => requestAnimationFrame(() => requestAnimationFrame(() => done())));

export async function expectSteadyReload(browser: Browser, path: string, options: Options = {}) {
  const { widths = [375, 768, 1280], ready = drawnRoot, context = {}, init } = options;
  for (const width of widths) {
    const viewport = { width, height: 800 };
    const where = `${path} at ${width} px`;

    // What the page paints on its own, before any script.
    const bare = await browser.newContext({ ...context, viewport, javaScriptEnabled: false });
    const first = await bare.newPage();
    const releaseBare = await holdFonts(first);
    // Not "load": a held font that the page preloads would hold that event too.
    await first.goto(path, { waitUntil: "domcontentloaded" });
    // Asked from the test, never with waitForFunction or animation frames: a page
    // without scripts never runs their callbacks. Reading the boxes lays the page out.
    await expect
      .poll(() => first.evaluate(() => [...document.querySelectorAll<HTMLLinkElement>('link[rel="stylesheet"]')].every((l) => l.sheet)))
      .toBe(true);
    const painted = await boxes(first);
    releaseBare();
    await bare.close();

    const live = await browser.newContext({ ...context, viewport });
    if (init) await live.addInitScript({ content: init });
    const app = await live.newPage();
    const releaseFonts = await holdFonts(app);
    await app.addInitScript(watchShifts);
    await app.goto(path, { waitUntil: "domcontentloaded" });
    // The app has drawn its data in the phone's font; then the fonts arrive, late.
    await ready(app);
    releaseFonts();
    await app.evaluate(() => document.fonts.ready);
    await app.evaluate(twoFrames);
    const drawn = await boxes(app);
    const shifts = await app.evaluate(() => (window as unknown as { shifts: string[] }).shifts);
    await live.close();

    // Every word painted first is still there, in the same place and size.
    const moved = Object.entries(painted)
      .filter(([text, box]) => drawn[text] !== box)
      .map(([text, box]) => `"${text}": painted ${box}, then ${drawn[text] ?? "gone (another screen flashed)"}`);
    expect.soft(moved, `${where}: the first paint is not the final layout`).toEqual([]);
    expect.soft(shifts, `${where}: something moved after the app drew`).toEqual([]);
  }
}

// Whether text in this font family is really drawn in it. A font that never
// swaps in (font-display: optional) and came late stays out for the page's
// life, and a screenshot then differs. Text in the family measures the same
// whatever fallback follows it; once the browser has given it up, each
// fallback shows. Call it after goto, reload once if false (the file is
// cached by then):
//   if (!(await fontInUse(page, "Inter Variable"))) await page.reload();
export function fontInUse(page: Page, family: string) {
  return page.evaluate(async (family) => {
    await document.fonts.ready;
    const width = (fallback: string) => {
      const s = document.createElement("span");
      s.textContent = "Hamburgefonstiv 0123456789";
      s.style.font = `16px "${family}", ${fallback}`;
      s.style.position = "absolute";
      document.body.append(s);
      const w = s.getBoundingClientRect().width;
      s.remove();
      return w;
    };
    return width("monospace") === width("serif");
  }, family);
}
