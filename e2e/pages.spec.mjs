import { expect } from "@playwright/test";
import { HTTP, PAGES, test } from "./fixtures.mjs";

const ANYTHING = /.*/u;

for (const { h1, path } of PAGES) {
  test(`${path} loads visible with its heading`, async ({ page }) => {
    const response = await page.goto(path);
    expect(response.status()).toBe(HTTP.ok);
    await expect(page.getByRole("heading", { exact: true, level: 1, name: h1 })).toBeVisible();
    await expect(page.locator("body")).toBeVisible();
    await expect(page.locator("body[hidden]")).toHaveCount(0);
    await expect(page.getByText("JavaScript is required")).toHaveCount(0);
  });
}

test("/guarded is shown by its own script", async ({ page }) => {
  await page.goto("/guarded");
  await expect(page.locator("body")).not.toHaveAttribute("hidden", ANYTHING);
  await expect(
    page.getByText("This page was rendered hidden and shown by its script."),
  ).toBeVisible();
});

test.describe("without JavaScript", () => {
  test.use({ javaScriptEnabled: false });

  test("/guarded shows the notice and nothing else", async ({ page }) => {
    await page.goto("/guarded");
    await expect(page.getByRole("alert")).toHaveText("JavaScript is required to use this page.");
    await expect(page.getByRole("heading", { level: 1 })).toBeHidden();
  });
});
