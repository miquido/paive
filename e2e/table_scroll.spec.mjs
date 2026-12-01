import { expect } from "@playwright/test";
import { test } from "./fixtures.mjs";

const PHONE = { height: 812, width: 375 };
const DESKTOP = { height: 800, width: 1280 };
const NONE = 0;

const region = (page) => page.getByRole("region", { name: "Tasks" });

const fades = (locator) =>
  locator.evaluate((element) => {
    const style = getComputedStyle(element);
    return {
      end: Number.parseFloat(style.getPropertyValue("--scroll-fade-end")),
      mask: style.maskImage,
      start: Number.parseFloat(style.getPropertyValue("--scroll-fade-start")),
    };
  });

test.describe("the scroll cue of a table", () => {
  test.use({ viewport: PHONE });

  test("fades the edge with more columns beyond it", async ({ page }) => {
    await page.goto("/tasks");
    const table = region(page);
    const wide = await table.evaluate((element) => element.scrollWidth > element.clientWidth);
    expect(wide).toBe(true);

    const first = await fades(table);
    expect(first.mask).not.toBe("none");
    expect(first.start).toBe(NONE);
    expect(first.end).toBeGreaterThan(NONE);

    await table.evaluate((element) => {
      element.scrollLeft = element.scrollWidth;
    });
    await expect.poll(async () => (await fades(table)).end).toBe(NONE);
    expect((await fades(table)).start).toBeGreaterThan(NONE);
  });
});

test.describe("the scroll cue where the table fits", () => {
  test.use({ viewport: DESKTOP });

  test("masks nothing", async ({ page }) => {
    await page.goto("/tasks");
    const table = region(page);
    const fits = await table.evaluate((element) => element.scrollWidth <= element.clientWidth);
    expect(fits).toBe(true);
    const shown = await fades(table);
    expect(shown.start).toBe(NONE);
    expect(shown.end).toBe(NONE);
  });
});
