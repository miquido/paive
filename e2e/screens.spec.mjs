import { expect } from "@playwright/test";
import { DESKTOP, scan, test } from "./fixtures.mjs";

const HANDBOOK = "/lab/handbook";
const CHAPTER = `${HANDBOOK}/colour`;
const WORDS = `${CHAPTER}/words`;
const MIN_TARGET = 24;

const marked = (page) =>
  page.getByRole("navigation", { name: "Handbook" }).locator('[aria-current="page"]');
const back = (page, name = "Back") =>
  page
    .getByRole("main")
    .getByRole("link", { exact: true, name })
    .and(page.locator("[data-mirrored]"));

test("the item of the screen is marked, else the one of its parent", async ({ page }) => {
  for (const [path, item] of [
    [HANDBOOK, "All chapters"],
    [CHAPTER, "Colour"],
    [WORDS, "Colour"],
  ]) {
    await page.goto(path);
    await expect(marked(page)).toHaveText([item]);
  }
});

test("the link back is reached by the keyboard and leads to the parent", async ({ page }) => {
  await page.goto(WORDS);
  await back(page, "Colour").focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(CHAPTER);
  await back(page).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(HANDBOOK);
  await expect(back(page)).toHaveCount(0);
});

test("the link back is a target for the pointer and keeps the language", async ({ page }) => {
  await page.goto(`${CHAPTER}?lang=pl`);
  const { height, width } = await back(page, "Wstecz").boundingBox();
  expect(Math.min(height, width)).toBeGreaterThanOrEqual(MIN_TARGET);
  await back(page, "Wstecz").click();
  await expect(page).toHaveURL(`${HANDBOOK}?lang=pl`);
});

test("the chevron of the link back points to the start of the text", async ({ page }) => {
  await page.goto(CHAPTER);
  const chevron = back(page).locator("svg");
  // the drawing points to the left, and is turned around where the text runs from the right
  await expect(chevron).toHaveCSS("scale", "none");
  const placed = async () => {
    const [icon, link] = [await chevron.boundingBox(), await back(page).boundingBox()];
    return icon.x + icon.width / 2 < link.x + link.width / 2 ? "left" : "right";
  };
  expect(await placed()).toBe("left");
  await page.evaluate(() => {
    document.documentElement.dir = "rtl";
  });
  await expect(chevron).toHaveCSS("scale", "-1 1");
  expect(await placed()).toBe("right");
});

for (const colorScheme of ["light", "dark"]) {
  test(`a page with a link back has no accessibility violations, ${colorScheme}`, async ({
    page,
  }) => {
    await page.emulateMedia({ colorScheme });
    await page.setViewportSize(DESKTOP);
    await page.goto(CHAPTER);
    await expect(back(page)).toBeVisible();
    expect(await scan(page)).toEqual([]);
    await back(page).hover();
    expect(await scan(page)).toEqual([]);
  });
}
