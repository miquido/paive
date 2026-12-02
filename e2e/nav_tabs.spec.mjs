import { expect } from "@playwright/test";
import { test } from "./fixtures.mjs";

const DONE = /\/tasks\?status=done$/u;
const OPEN = /\/tasks\?status=open$/u;

const status = (page) => page.getByRole("navigation", { name: "Status" });
const tab = (page, name) => status(page).getByRole("button", { exact: true, name });
const current = (page, name) => expect(tab(page, name)).toHaveAttribute("aria-current", "true");

test("a status tab is in the address and survives a reload and Back", async ({ page }) => {
  await page.goto("/tasks");
  await current(page, "All");

  await tab(page, "Done").click();
  await expect(page).toHaveURL(DONE);
  await current(page, "Done");

  await page.reload();
  await expect(page).toHaveURL(DONE);
  await current(page, "Done");
  await expect(tab(page, "All")).not.toHaveAttribute("aria-current", "true");

  await tab(page, "Open").click();
  await expect(page).toHaveURL(OPEN);
  await current(page, "Open");

  await page.goBack();
  await expect(page).toHaveURL(DONE);
  await current(page, "Done");

  await page.goForward();
  await expect(page).toHaveURL(OPEN);
  await current(page, "Open");
});
