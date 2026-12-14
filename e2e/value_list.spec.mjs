import { expect } from "@playwright/test";
import { HTTP, scan, test } from "./fixtures.mjs";

const LIST = /^Tags/u;
const SHOWN = ["design", "release"];
const DESCRIBED_BY_ERROR = /pv-tags-error/u;
const NICKNAMES = /^Other names/u;
const NAME = /^Name/u;

// the list of tags of the lab, once the script showed its buttons
const open = async (page) => {
  await page.goto("/lab");
  const list = page.getByRole("group", { name: LIST });
  await expect(list.getByRole("button", { exact: true, name: "Add" })).toBeVisible();
  return list;
};

const add = (list) => list.getByRole("button", { exact: true, name: "Add" });
const row = (list, number) => list.getByRole("textbox", { exact: true, name: `Tags ${number}` });
const remove = (list, number) =>
  list.getByRole("button", { exact: true, name: `Remove Tags ${number}` });
const valuesOf = (list) =>
  list.getByRole("textbox").evaluateAll((inputs) => inputs.map((input) => input.value));
/** What the form of the tags sends under the name of the list, in order. */
const sent = (page) =>
  page
    .getByRole("form", { name: "Tags" })
    .evaluate((form) => new FormData(form).getAll("tags").filter((value) => value !== ""));

const save = async (page) => {
  await Promise.all([
    page.waitForResponse((response) => response.url().endsWith("/lab/tags")),
    page.getByRole("button", { name: "Save tags" }).click(),
  ]);
};

test("a row is added in the page, takes the focus and is named by its place", async ({ page }) => {
  const list = await open(page);
  expect(await valuesOf(list)).toEqual(SHOWN);
  await expect(remove(list, 1)).toBeVisible();

  await add(list).click();
  await expect(row(list, 3)).toBeFocused();
  await expect(row(list, 3)).toHaveValue("");
  await expect(remove(list, 3)).toBeVisible();
  await page.keyboard.type("ops");
  expect(await valuesOf(list)).toEqual([...SHOWN, "ops"]);
  expect(await sent(page)).toEqual([...SHOWN, "ops"]);
});

test("a removed row gives the focus to the next one, else the one before, else the add button", async ({
  page,
}) => {
  const list = await open(page);
  await add(list).click();
  await page.keyboard.type("ops");

  // the middle row: the one after it takes its place, and its number
  await remove(list, 2).click();
  expect(await valuesOf(list)).toEqual(["design", "ops"]);
  await expect(row(list, 2)).toBeFocused();
  await expect(row(list, 2)).toHaveValue("ops");
  await expect(row(list, 3)).toHaveCount(0);
  await expect(remove(list, 3)).toHaveCount(0);

  // the last row: the one before it
  await remove(list, 2).click();
  await expect(row(list, 1)).toBeFocused();
  await expect(row(list, 1)).toHaveValue("design");

  // the only row: the add button
  await remove(list, 1).click();
  await expect(list.getByRole("textbox")).toHaveCount(0);
  await expect(add(list)).toBeFocused();
});

test("the form sends the rows in their order, a repeated one kept and a blank one dropped", async ({
  page,
}) => {
  const list = await open(page);
  await add(list).click();
  await page.keyboard.type("design");
  await add(list).click();
  await save(page);

  await expect(page.getByText("Tags: design, release, design")).toBeVisible();
  // the answer is the list again, as bound: its script is there at once
  const answered = page.getByRole("group", { name: LIST });
  expect(await valuesOf(answered)).toEqual(["design", "release", "design"]);
  await expect(add(answered)).toBeVisible();
  await expect(remove(answered, 3)).toBeVisible();
});

test("a list left empty is refused, and the answer says why", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  const list = await open(page);
  await remove(list, 2).click();
  await remove(list, 1).click();
  await save(page);

  const answered = page.getByRole("group", { name: LIST });
  await expect(page.locator("#pv-tags-error")).not.toBeEmpty();
  await expect(answered).toHaveAttribute("aria-describedby", DESCRIBED_BY_ERROR);
  await expect(row(answered, 1)).toHaveAttribute("aria-invalid", "true");
  expect(await valuesOf(answered)).toEqual([""]);
});

test("a reset of the form puts back the rows the page was written with", async ({ page }) => {
  const list = await open(page);
  await add(list).click();
  await page.keyboard.type("ops");
  await row(list, 1).fill("changed");
  await remove(list, 2).click();

  await page.getByRole("form", { name: "Tags" }).evaluate((form) => form.reset());
  await expect(row(list, 2)).toHaveValue("release");
  expect(await valuesOf(list)).toEqual(SHOWN);
  await expect(row(list, 3)).toHaveCount(0);
  await expect(remove(list, 2)).toBeVisible();
});

test("a list with rows added and an error passes axe", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  const list = await open(page);
  await add(list).click();
  await remove(list, 1).click();
  expect(await scan(page, { scope: "#lab-tags" })).toEqual([]);
  await remove(list, 1).click();
  await remove(list, 1).click();
  await save(page);
  await expect(page.locator("#pv-tags-error")).not.toBeEmpty();
  expect(await scan(page, { scope: "#lab-tags" })).toEqual([]);
});

test("a list whose every row is removed is saved empty, not as its default", async ({ page }) => {
  await page.goto("/lab");
  const form = page.getByRole("form", { name: "Profile" });
  const names = form.getByRole("group", { name: NICKNAMES });
  await expect(names.getByRole("button", { exact: true, name: "Add" })).toBeVisible();
  expect(await valuesOf(names)).toEqual(["Sunny"]);

  await names.getByRole("button", { exact: true, name: "Remove Other names 1" }).click();
  await expect(names.getByRole("textbox")).toHaveCount(0);
  await form.getByRole("textbox", { name: NAME }).fill("Ada");
  await Promise.all([
    page.waitForResponse((response) => response.url().endsWith("/lab/profile")),
    form.getByRole("button", { name: "Save profile" }).click(),
  ]);

  const saved = page.getByRole("form", { name: "Profile" });
  await expect(saved.getByText("Saved.")).toBeVisible();
  // the profile saved has no other names - one empty row - where without the key of the list
  // the form would have been read as not holding them, and saved with the default
  expect(await valuesOf(saved.getByRole("group", { name: NICKNAMES }))).toEqual([""]);
});
