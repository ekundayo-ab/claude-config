// Every main screen must work on every screen size, from a 320 px phone to a
// big monitor. expectResponsive checks the page that is open now:
//   1. a full-page screenshot at each check size, saved under
//      test-results/responsive/<name>/ (gitignored) for a person to look at;
//   2. axe (WCAG 2.2 A + AA) at each check size, since a layout that changes
//      can break labels, contrast or focus order at one size only;
//   3. no sideways scroll at the narrowest width of each layout;
//   4. at each check size, everything fits and reads cleanly (layout-probe.js):
//      nothing cut off or spilling, no wrapped title or button label, no
//      squeezed sentence, no word alone on a last line, one main button.
//
// The layout only changes at Tailwind's breakpoints (sm 640, md 768, lg 1024,
// xl 1280, 2xl 1536). Inside one layout the content only gets narrower as the
// window does, so the narrowest width of each layout is where it breaks first:
// those six widths cover every width from 320 up.
//
// Copy this file and layout-probe.js into an app's e2e folder and call it from the screen sweep,
// once per main screen, after the screen has drawn:
//   test("the feed fits every screen", async ({ page }) => {
//     await page.goto("/");
//     await expectResponsive(page, "feed");
//   });
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";
import { layoutProbe } from "./layout-probe.js";

// Phone, tablet, desktop: one size per layout.
const CHECK_SIZES = [
  { width: 390, height: 844 },
  { width: 768, height: 1024 },
  { width: 1280, height: 800 },
] as const;

// The smallest phone, then where each breakpoint starts.
const NARROWEST = [320, 640, 768, 1024, 1280, 1536];
const AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

type Options = {
  // Narrows axe, e.g. (axe) => axe.exclude(".map-tiles") for a part the app does not draw.
  axe?: (axe: AxeBuilder) => AxeBuilder;
  // Waits for the screen to be finished after a resize, when two frames are not enough.
  ready?: (page: Page) => Promise<void>;
};

// Lets the layout settle: two animation frames after a resize.
async function settle(page: Page, options: Options) {
  await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));
  if (options.ready) await options.ready(page);
}

// How many pixels the page is wider than the window; 0 means no sideways scroll.
function overflow(page: Page) {
  return page.evaluate(() => {
    const root = document.documentElement;
    return Math.max(root.scrollWidth, document.body.scrollWidth) - root.clientWidth;
  });
}

export async function expectResponsive(page: Page, name: string, options: Options = {}) {
  const folder = `${test.info().project.outputDir}/responsive/${name}`;
  const start = page.viewportSize();

  for (const size of CHECK_SIZES) {
    await page.setViewportSize(size);
    await settle(page, options);
    await page.screenshot({ path: `${folder}/${size.width}x${size.height}.png`, fullPage: true });
    const axe = options.axe ? options.axe(new AxeBuilder({ page })) : new AxeBuilder({ page });
    const { violations } = await axe.withTags(AXE_TAGS).analyze();
    expect(
      violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`),
      `${name} at ${size.width}x${size.height} passes axe`,
    ).toEqual([]);
    expect(await page.evaluate(layoutProbe), `${name} at ${size.width}x${size.height} fits and reads cleanly`).toEqual([]);
  }

  const tooWide: string[] = [];
  for (const width of NARROWEST) {
    await page.setViewportSize({ width, height: 800 });
    await settle(page, options);
    const extra = await overflow(page);
    if (extra > 0) tooWide.push(`${width}px: ${extra}px too wide`);
  }
  expect(tooWide, `${name} never scrolls sideways at ${NARROWEST.join(", ")} px`).toEqual([]);

  if (start) await page.setViewportSize(start);
}
