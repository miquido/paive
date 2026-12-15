import { expect } from "@playwright/test";
import { BEST_PRACTICE_TAGS, DESKTOP, PAGES, PHONE, scan, test } from "./fixtures.mjs";

const HEADING_LIMIT = 150;
const ACTIVITY = /\/activity$/u;

const menuButton = (page) => page.locator("[data-page-menu]");
const side = (page) => page.locator("[data-page-side]");

test.describe("the side column on a phone", () => {
  test.use({ viewport: PHONE });

  test("is behind a Menu button and the content comes first", async ({ page }) => {
    await page.goto("/");
    await expect(menuButton(page)).toBeVisible();
    await expect(menuButton(page)).toHaveText("Menu");
    await expect(side(page)).toBeHidden();
    const heading = page.getByRole("heading", { level: 1 });
    await expect(heading).toBeVisible();
    const box = await heading.boundingBox();
    expect(box.y).toBeLessThan(HEADING_LIMIT);
  });

  test("opens by the button and Escape closes it and returns the focus", async ({ page }) => {
    await page.goto("/");
    await menuButton(page).click();
    await expect(side(page)).toBeVisible();
    await expect(side(page).getByRole("link", { name: "Activity" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(side(page)).toBeHidden();
    await expect(menuButton(page)).toBeFocused();
  });

  test("leads to a page by a link of the column", async ({ page }) => {
    await page.goto("/");
    await menuButton(page).click();
    await side(page).getByRole("link", { name: "Activity" }).click();
    await expect(page).toHaveURL(ACTIVITY);
    await expect(page.getByRole("heading", { level: 1, name: "Activity" })).toBeVisible();
  });

  test("has no accessibility violations, closed and open", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    expect(await scan(page)).toEqual([]);
    await menuButton(page).click();
    await expect(side(page)).toBeVisible();
    expect(await scan(page)).toEqual([]);
  });
});

test.describe("the Menu button and the landmarks of the side on a phone", () => {
  test.use({ viewport: PHONE });

  test("exposes the expanded state and moves the focus into the drawer", async ({ page }) => {
    await page.goto("/");
    await expect(menuButton(page)).toHaveAttribute("aria-controls", "side");
    await expect(menuButton(page)).toHaveAttribute("aria-expanded", "false");
    await menuButton(page).click();
    await expect(menuButton(page)).toHaveAttribute("aria-expanded", "true");
    await expect(side(page).getByRole("link").first()).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(menuButton(page)).toHaveAttribute("aria-expanded", "false");
    await expect(menuButton(page)).toBeFocused();
  });

  test("keeps all of its content in landmarks, the drawer open", async ({ page }) => {
    for (const path of ["/", "/tasks"]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await menuButton(page).click();
      await expect(side(page)).toBeVisible();
      expect(await scan(page, { tags: BEST_PRACTICE_TAGS })).toEqual([]);
    }
  });

  test("has a Menu button of at least 44px", async ({ page }) => {
    await page.goto("/");
    const box = await menuButton(page).boundingBox();
    expect(box.height).toBeGreaterThanOrEqual(44);
  });
});

test.describe("the side column on a desktop", () => {
  test.use({ viewport: DESKTOP });

  test("is a column left of the main and has no Menu button", async ({ page }) => {
    await page.goto("/");
    await expect(menuButton(page)).toBeHidden();
    await expect(side(page)).toBeVisible();
    const sideBox = await side(page).boundingBox();
    const mainBox = await page.locator("main").boundingBox();
    expect(sideBox.x + sideBox.width).toBeLessThanOrEqual(mainBox.x);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);
  });

  test("has the main fill the column beside the side", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const sideBox = await side(page).boundingBox();
    const mainBox = await page.locator("main").boundingBox();
    const clientWidth = await page.evaluate(() => document.documentElement.clientWidth);
    // the showcase pages are of the width "full": the column is all that is left of the window
    expect(mainBox.width).toBeCloseTo(clientWidth - sideBox.width, 0);
  });

  test("has no accessibility violations", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    expect(await scan(page)).toEqual([]);
  });

  test("keeps all of its content in landmarks", async ({ page }) => {
    for (const path of ["/", "/tasks"]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      expect(await scan(page, { tags: BEST_PRACTICE_TAGS })).toEqual([]);
    }
  });
});

test.describe("a drawer opened on a phone, then the window widened", () => {
  test.use({ viewport: DESKTOP });

  test("keeps a drawer opened on a phone as the column when the window is widened", async ({
    page,
  }) => {
    await page.setViewportSize(PHONE);
    await page.goto("/");
    await menuButton(page).click();
    await expect(side(page)).toBeVisible();
    await page.setViewportSize(DESKTOP);
    await expect(menuButton(page)).toBeHidden();
    const track = await page.evaluate(() => {
      const probe = document.createElement("div");
      probe.style.width = getComputedStyle(document.body).getPropertyValue("--pvi-side-width");
      document.body.append(probe);
      const { width } = probe.getBoundingClientRect();
      probe.remove();
      return width;
    });
    await expect.poll(async () => (await side(page).boundingBox()).width).toBeCloseTo(track, 0);
    const sideBox = await side(page).boundingBox();
    const mainBox = await page.locator("main").boundingBox();
    expect(sideBox.x).toBeCloseTo(0, 0);
    expect(sideBox.height).toBeCloseTo(DESKTOP.height, 0);
    expect(mainBox.x).toBeGreaterThanOrEqual(sideBox.x + sideBox.width);
    // no backdrop dims the page: the centre of the main is the main's own content
    const inside = await page.evaluate(() => {
      const main = document.querySelector("main");
      const { height, width, x, y } = main.getBoundingClientRect();
      return main.contains(
        document.elementFromPoint(x + width / 2, y + Math.min(height, window.innerHeight) / 2),
      );
    });
    expect(inside).toBe(true);
  });
});

for (const { path } of PAGES) {
  test(`${path} has its navigation in the side column, outside the main`, async ({ page }) => {
    await page.goto(path);
    // breadcrumbs and pagination are navigations of the content, which stay in the main
    const main = page.getByRole("navigation", { name: "Main" });
    await expect(page.locator("main").getByRole("navigation", { name: "Main" })).toHaveCount(0);
    expect(await side(page).locator("nav").count()).toBeGreaterThanOrEqual(1);
    await expect(main).toHaveCount(1);
  });
}

test("the badge of a link of the side is one box, not a box in a box", async ({ page }) => {
  await page.goto("/");
  const link = side(page).getByRole("link", { name: "Components" });
  const label = link.getByText("new", { exact: true });
  // the elements from the text of the badge up to the link which paint a background
  const painted = await label.evaluate((element) => {
    const found = [];
    for (let at = element; at && at.localName !== "a"; at = at.parentElement) {
      if (getComputedStyle(at).backgroundColor !== "rgba(0, 0, 0, 0)") {
        found.push(at.outerHTML);
      }
    }
    return found;
  });
  expect(painted).toHaveLength(1);
});
