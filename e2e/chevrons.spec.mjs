import { expect } from "@playwright/test";
import { test } from "./fixtures.mjs";

// where the chevron of each summary of the page points, closed and open: the corner of the two
// borders it is drawn by, turned by its transform - "left", "right" or "down"
const chevrons = (page) =>
  page.evaluate(() => {
    const pointsTo = (element, pseudo) => {
      const style = getComputedStyle(element, pseudo);
      const width = (side) => Number.parseFloat(style.getPropertyValue(`border-${side}-width`));
      if (style.content === "none" || width("bottom") === 0 || style.transform === "none") {
        return null;
      }
      const corner = new DOMPoint(width("right") > 0 ? 1 : -1, 1);
      const { x, y } = corner.matrixTransform(new DOMMatrix(style.transform));
      if (Math.abs(x) > Math.abs(y)) {
        return x > 0 ? "right" : "left";
      }
      return y > 0 ? "down" : "up";
    };
    const found = { closed: [], open: [] };
    for (const summary of document.querySelectorAll("details > summary")) {
      for (const state of Object.keys(found)) {
        summary.parentElement.open = state === "open";
        found[state].push(
          ...[summary, summary.firstElementChild]
            .filter(Boolean)
            .flatMap((element) => [pointsTo(element, "::before"), pointsTo(element, "::after")])
            .filter(Boolean),
        );
      }
    }
    return found;
  });

// the accordion, the disclosure, the waterfall and the charts; a JSON view, on a tab of a task; the steps of a chat
for (const path of ["/lab", "/tasks/1", "/chat"]) {
  test(`the chevrons of ${path} point to the end of the text, and down where open`, async ({
    page,
  }) => {
    await page.goto(path);
    if (path === "/tasks/1") {
      // the transform of what is not drawn cannot be read
      await page.getByRole("tab", { exact: true, name: "Data" }).click();
    }
    await expect(page.locator("details > summary:visible").first()).toBeVisible();
    const ltr = await chevrons(page);
    expect(ltr.closed.length).toBeGreaterThan(0);
    expect(new Set(ltr.closed)).toEqual(new Set(["right"]));
    expect(new Set(ltr.open)).toEqual(new Set(["down"]));

    await page.evaluate(() => {
      document.documentElement.dir = "rtl";
    });
    const rtl = await chevrons(page);
    expect(rtl.closed.length).toBeGreaterThan(0);
    expect(new Set(rtl.closed)).toEqual(new Set(["left"]));
    expect(new Set(rtl.open)).toEqual(new Set(["down"]));
  });
}
