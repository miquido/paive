import { expect } from "@playwright/test";
import { test } from "./fixtures.mjs";

test("the chevrons of the pagination turn around in a right-to-left text", async ({ page }) => {
  await page.goto("/tasks");
  const chevrons = page.getByRole("navigation", { name: "Pagination" }).locator("svg");
  await expect(chevrons).toHaveCount(2);
  for (const chevron of await chevrons.all()) {
    await expect(chevron).toHaveCSS("scale", "none");
  }
  await page.evaluate(() => {
    document.documentElement.dir = "rtl";
  });
  for (const chevron of await chevrons.all()) {
    await expect(chevron).toHaveCSS("scale", "-1 1");
  }
});
