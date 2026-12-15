import { expect } from "@playwright/test";
import { PHONE, test } from "./fixtures.mjs";

// A sticky row of buttons lies flush with the bottom and the sides of what shows it: nothing which
// scrolls under it shows below or beside it, at the top, in the middle or at the end of the
// scrolling. Sizes in CSS pixels; a box may be off by a fraction of a pixel
const SUBPIXEL = 0.5;
const SCROLLED = 120;
const SHORT = { height: 600, width: 1280 };
// where along the row what is drawn is looked at: near its start, in the middle, near its end
const NEAR_START = 0.02;
const MIDDLE = 0.5;
const NEAR_END = 0.98;
const ALONG = [NEAR_START, MIDDLE, NEAR_END];

// Where the row is, what shows it (the part of the container within what scrolls) and what is
// drawn just above the bottom edge of that part, near its start, in the middle and near its end.
// Run in the page: the helpers are inside it
const measure = (row, [container, scroller, along]) => {
  // the rectangle within the borders of an element, or the window for the root
  const visible = (element) => {
    if (element === document.documentElement) {
      return { bottom: innerHeight, left: 0, right: innerWidth };
    }
    const box = element.getBoundingClientRect();
    const left = box.left + element.clientLeft;
    const bottom = box.top + element.clientTop + element.clientHeight;
    return { bottom, left, right: left + element.clientWidth };
  };
  const own = row.getBoundingClientRect();
  const edges = visible(container);
  const shown = { ...edges, bottom: Math.min(edges.bottom, visible(scroller).bottom) };
  // the row, or the edge of the container where the row has rounded corners (the container or
  // what is around it) - never what scrolls in it, named by its tag for the report
  const drawn = along.map((share) => {
    const found = document.elementFromPoint(
      shown.left + (shown.right - shown.left) * share,
      shown.bottom - 1,
    );
    if (row.contains(found)) {
      return "row";
    }
    return found === container || !container.contains(found) ? "edge" : found.localName;
  });
  return { drawn, row: { bottom: own.bottom, left: own.left, right: own.right }, shown };
};

// the offset which scrolls to the end: WebKit does not clamp a larger one, which overflows
const END = "end";

const expectFlush = async (row, container, scroller, top) => {
  await scroller.evaluate(
    (element, [offset, end]) => {
      element.scrollTop = offset === end ? element.scrollHeight : offset;
    },
    [top, END],
  );
  const given = [await container.elementHandle(), await scroller.elementHandle(), ALONG];
  const { drawn, row: box, shown } = await row.evaluate(measure, given);
  for (const found of drawn) {
    expect(["row", "edge"]).toContain(found);
  }
  expect(Math.abs(box.bottom - shown.bottom)).toBeLessThan(SUBPIXEL);
  expect(Math.abs(box.left - shown.left)).toBeLessThan(SUBPIXEL);
  expect(Math.abs(box.right - shown.right)).toBeLessThan(SUBPIXEL);
};

for (const viewport of [SHORT, PHONE]) {
  test.describe(`${viewport.width}px wide`, () => {
    test.use({ viewport });

    test("the row of the deploy key lies flush with its scroll area", async ({ page }) => {
      await page.goto("/lab?theme=dark");
      // the script shows the head box of the permissions: the form has its height
      await expect(page.getByRole("checkbox", { name: "Select all" }).first()).toBeVisible();
      const area = page.getByRole("region", { name: "Deploy key settings" });
      const row = area.getByRole("button", { name: "Save key" }).locator("..");
      await area.scrollIntoViewIfNeeded();
      for (const top of [0, SCROLLED, END]) {
        await expectFlush(row, area, area, top);
      }
    });

    test("the row of the role editor lies flush with its card", async ({ page }) => {
      await page.goto("/authorization");
      const form = page.getByRole("form", { exact: true, name: "Role" });
      const row = form.locator(":scope > :last-child");
      const card = form.locator("xpath=..");
      const root = page.locator(":root");
      // the script shows the head boxes of the permissions: the card has its height
      await expect(form.getByRole("checkbox", { name: "Select all" }).first()).toBeVisible();
      await expect(row).toHaveCSS("position", "sticky");
      // the form goes on below the window, then the card ends above its bottom
      await form.evaluate((element) => element.scrollIntoView({ block: "start" }));
      const top = await root.evaluate((element) => element.scrollTop);
      for (const offset of [top, END]) {
        await expectFlush(row, card, root, offset);
      }
    });
  });
}
