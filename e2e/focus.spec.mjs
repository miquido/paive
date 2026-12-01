import { expect } from "@playwright/test";
import { createTask, HTTP, test, uniqueTitle } from "./fixtures.mjs";

const LOAD_MORE = /load more/iu;
const SECOND_PAGE = /^Page 2 of/u;

test("load more moves the focus to the first new item", async ({ page }) => {
  // a short window keeps the button below the fold, so only the focus decides what is loaded
  await page.setViewportSize({ height: 300, width: 1280 });
  await page.goto("/activity");
  const button = page.getByRole("button", { name: LOAD_MORE });
  await button.focus();
  await expect(page.getByRole("listitem").filter({ hasText: "changed task #16" })).toBeFocused();
  await expect(page.getByRole("listitem").filter({ hasText: "changed task #17" })).toBeVisible();
});

test("saving a title in place returns the focus to its Edit button", async ({ page }) => {
  const created = uniqueTitle("Renamed in place");
  const renamed = `${created} (renamed)`;
  await page.goto(await createTask(page, created));
  await page.getByRole("button", { exact: true, name: "Edit" }).click();
  const title = page.getByRole("textbox", { name: "Title" });
  await expect(title).toBeFocused();

  await title.fill(renamed);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText(renamed, { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("button", { exact: true, name: "Edit" })).toBeFocused();
});

test("an invalid title in place stays a form, with the error", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  await page.goto(await createTask(page, uniqueTitle("Refused in place")));
  await page.getByRole("button", { exact: true, name: "Edit" }).click();
  const title = page.getByRole("textbox", { name: "Title" });
  await title.fill("   ");
  await page.getByRole("button", { name: "Save" }).click();

  await expect(page.getByText("Enter a title")).toBeVisible();
  await expect(title).toHaveValue("   ");
  await expect(page.getByRole("button", { name: "Save" })).toBeVisible();
  await expect(page.locator("body")).not.toBeFocused();
});

test("cancelling a title in place returns the focus to its Edit button", async ({ page }) => {
  const created = uniqueTitle("Cancelled in place");
  await page.goto(await createTask(page, created));
  await page.getByRole("button", { exact: true, name: "Edit" }).click();
  await page.getByRole("textbox", { name: "Title" }).fill("Something else");
  await page.getByRole("button", { name: "Cancel" }).click();

  await expect(page.getByText(created, { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("button", { exact: true, name: "Edit" })).toBeFocused();
});

test("Escape in the title form cancels it and returns the focus to Edit", async ({ page }) => {
  await page.goto(await createTask(page, uniqueTitle("Escaped in place")));
  await page.getByRole("button", { exact: true, name: "Edit" }).click();
  await page.getByRole("textbox", { name: "Title" }).press("Escape");
  await expect(page.getByRole("button", { exact: true, name: "Edit" })).toBeFocused();
});

test("paging keeps the focus within the controls of the list", async ({ page }) => {
  await page.goto("/tasks");
  const list = page.locator("#tasks");
  await page
    .getByRole("navigation", { name: "Pagination" })
    .getByRole("button", {
      name: "Next",
    })
    .click();
  await expect(page.getByText(SECOND_PAGE)).toBeVisible();
  await expect(list.locator(":focus")).toHaveCount(1);
  await expect(page.locator("body")).not.toBeFocused();
});
