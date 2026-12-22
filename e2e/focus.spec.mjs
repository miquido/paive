import { expect } from "@playwright/test";
import { createTask, createTasks, HTTP, LOAD_MORE, test, uniqueTitle } from "./fixtures.mjs";

const FIRST_PAGE = /^Page 1 of/u;
const SECOND_PAGE = /^Page 2 of/u;
const LAST_PAGE = /^Page 2 of 2/u;
// more than a page of the list (8 rows)
const TWO_PAGES = 9;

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

test("Escape in an open popover within the title form closes it and keeps the form", async ({
  page,
}) => {
  await page.goto(await createTask(page, uniqueTitle("Escaped layer")));
  await page.getByRole("button", { exact: true, name: "Edit" }).click();
  const title = page.getByRole("textbox", { name: "Title" });
  await expect(title).toBeFocused();
  // the showcase form has no layer of its own: a popover panel is put in it, as a component would
  await page.evaluate(() => {
    const panel = document.createElement("div");
    panel.id = "layer-in-form";
    panel.setAttribute("popover", "auto");
    panel.tabIndex = -1;
    panel.textContent = "A layer";
    document.querySelector("[data-edit-form]").append(panel);
    panel.showPopover();
    panel.focus();
  });
  const panel = page.locator("#layer-in-form");
  await expect(panel).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  await expect(title).toBeVisible();
  await expect(page.getByRole("button", { name: "Save" })).toBeVisible();
});

test("paging keeps the focus on the button which was used", async ({ page }) => {
  await page.goto("/tasks");
  const pagination = page.getByRole("navigation", { name: "Pagination" });
  await pagination.getByRole("button", { name: "Next" }).click();
  await expect(page.getByText(SECOND_PAGE)).toBeVisible();
  await expect(pagination.getByRole("button", { name: "Next" })).toBeFocused();

  await pagination.getByRole("button", { name: "Previous" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText(FIRST_PAGE)).toBeVisible();
  // the first page has no previous page: the button which was used is disabled now
  await expect(pagination.getByRole("button", { name: "Previous" })).toBeDisabled();
  await expect(pagination.getByRole("button", { name: "Next" })).toBeFocused();
});

test("paging to the last page moves the focus to Previous, as Next is disabled there", async ({
  page,
}) => {
  const { common } = await createTasks(page, "Paged", TWO_PAGES);
  await page.goto(`/tasks?q=${encodeURIComponent(common)}`);
  const pagination = page.getByRole("navigation", { name: "Pagination" });
  await pagination.getByRole("button", { name: "Next" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText(LAST_PAGE)).toBeVisible();
  await expect(pagination.getByRole("button", { name: "Next" })).toBeDisabled();
  await expect(pagination.getByRole("button", { name: "Previous" })).toBeFocused();
});

test("a chat composer asking for the focus has it once the page opens", async ({ page }) => {
  await page.goto("/chat");
  await expect(page.getByRole("textbox", { name: "Your message" })).toBeFocused();
});

test("a chat composer which does not ask keeps the focus on the body", async ({ page }) => {
  await page.goto("/lab");
  await expect(page.getByRole("textbox", { name: "Lab message" })).toBeAttached();
  await expect(page.locator("body")).toBeFocused();
});
