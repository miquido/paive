import { expect } from "@playwright/test";
import { HTTP, test } from "./fixtures.mjs";

test("an unknown address shows the error page, whose link leads home", async ({ page }) => {
  // the browser logs the failed navigation of a 404 as a console error
  page.tolerate(HTTP.notFound);
  const response = await page.goto("/there-is-nothing-here");
  expect(response.status()).toBe(HTTP.notFound);

  await expect(page.getByRole("heading", { level: 1, name: "Page not found" })).toBeVisible();
  await expect(page.getByText("There is nothing at this address.")).toBeVisible();

  await page.getByRole("link", { name: "Back to the start" }).click();
  await expect(page).toHaveURL("/");
  await expect(
    page.getByRole("heading", { exact: true, level: 1, name: "Dashboard" }),
  ).toBeVisible();
});

test("a refused action shows an error toast and leaves its target as it was", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  await page.goto("/lab");
  const target = page.locator("#lab-refused");
  await expect(target).toHaveText("Nothing was refused.");

  await page.getByRole("button", { name: "Refuse" }).click();

  const toast = page.getByRole("alert").filter({ hasText: "This action is refused." });
  await expect(toast).toBeVisible();
  await expect(target).toHaveText("Nothing was refused.");
});
