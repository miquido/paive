import { expect } from "@playwright/test";
import { scan, test } from "./fixtures.mjs";

// the checkbox set of the lab: the scopes of an access key, "repo:read" checked, "admin:org" disabled
const ENABLED = ["repo:read", "repo:write", "workflow"];
const DISABLED = "admin:org";
const COUNT = /^\d+ of \d+$/u;
const MODES = [
  { colorScheme: "light", name: "light", query: "" },
  { colorScheme: "light", name: "dark by the address", query: "?theme=dark" },
  { colorScheme: "dark", name: "dark by the system", query: "" },
];

// the set, once the script showed its head box
const open = async (page, query = "") => {
  await page.goto(`/lab${query}`);
  const set = page.getByRole("group", { exact: true, name: "Scopes" });
  await expect(head(set)).toBeVisible();
  return set;
};

const head = (set) => set.getByRole("checkbox", { exact: true, name: "Select all" });
const option = (set, name) => set.getByRole("checkbox", { exact: true, name });
const count = (set) => set.getByText(COUNT);
const form = (page) => page.getByRole("form", { name: "Access key" });
/** What the form sends under the name of the set, and whether it sends the key of the list. */
const sent = (page) =>
  form(page).evaluate((element) => {
    const data = new FormData(element);
    return { listed: data.getAll("pv-lists").includes("scopes"), scopes: data.getAll("scopes") };
  });
const indeterminate = (box) => box.evaluate((input) => input.indeterminate);

test("the head box checks and clears every enabled option and never a disabled one", async ({
  page,
}) => {
  const set = await open(page);
  await expect(count(set)).toHaveText("1 of 3");
  await expect(head(set)).not.toBeChecked();
  expect(await indeterminate(head(set))).toBe(true);

  // a mixed box is checked by a click, which checks every enabled option
  await head(set).click();
  await expect(head(set)).toBeChecked();
  expect(await indeterminate(head(set))).toBe(false);
  for (const name of ENABLED) {
    await expect(option(set, name)).toBeChecked();
  }
  await expect(option(set, DISABLED)).not.toBeChecked();
  await expect(count(set)).toHaveText("3 of 3");
  expect(await sent(page)).toEqual({ listed: true, scopes: ENABLED });

  await head(set).click();
  await expect(head(set)).not.toBeChecked();
  for (const name of [...ENABLED, DISABLED]) {
    await expect(option(set, name)).not.toBeChecked();
  }
  await expect(count(set)).toHaveText("0 of 3");
  expect(await sent(page)).toEqual({ listed: true, scopes: [] });
});

test("the head box tells each option it changes, as a click on it would", async ({ page }) => {
  const set = await open(page);
  // the events of the options, as they reach the document, so a listener of any module hears them
  await page.evaluate(() => {
    globalThis.told = [];
    for (const type of ["input", "change"]) {
      document.addEventListener(type, ({ target }) => {
        if (target.name === "scopes") {
          globalThis.told.push(`${type} ${target.value} ${target.checked}`);
        }
      });
    }
  });
  const told = () => page.evaluate(() => globalThis.told.splice(0));

  // "repo:read" is checked already: only the other two change
  await head(set).click();
  expect(await told()).toEqual([
    "input repo:write true",
    "change repo:write true",
    "input workflow true",
    "change workflow true",
  ]);
  await head(set).click();
  expect(await told()).toEqual(
    ENABLED.flatMap((value) => [`input ${value} false`, `change ${value} false`]),
  );
  await expect(count(set)).toHaveText("0 of 3");
});

test("some options checked show the mixed state, all of them the checked one", async ({ page }) => {
  const set = await open(page);
  await option(set, "repo:read").uncheck();
  await expect(head(set)).not.toBeChecked();
  expect(await indeterminate(head(set))).toBe(false);
  await expect(count(set)).toHaveText("0 of 3");

  await option(set, "workflow").check();
  expect(await indeterminate(head(set))).toBe(true);
  await expect(head(set)).toBeChecked({ indeterminate: true });
  await expect(set).toMatchAriaSnapshot('- checkbox "Select all" [checked=mixed]');
  await expect(count(set)).toHaveText("1 of 3");

  await option(set, "repo:read").check();
  await option(set, "repo:write").check();
  await expect(head(set)).toBeChecked();
  expect(await indeterminate(head(set))).toBe(false);
  await expect(count(set)).toHaveText("3 of 3");
});

test("the set is used with the keyboard alone", async ({ browserName, page }) => {
  // WebKit moves the focus to a checkbox by Tab only with Alt, as Safari does by default
  const tab = browserName === "webkit" ? "Alt+Tab" : "Tab";
  const set = await open(page);
  // the control before the set is the last checkbox of the group above it
  await page.getByRole("checkbox", { exact: true, name: "SMS" }).focus();
  await page.keyboard.press(tab);
  await expect(head(set)).toBeFocused();
  await page.keyboard.press("Space");
  await expect(head(set)).toBeChecked();
  await expect(count(set)).toHaveText("3 of 3");

  await page.keyboard.press(tab);
  await expect(option(set, "repo:read")).toBeFocused();
  await page.keyboard.press("Space");
  await expect(option(set, "repo:read")).not.toBeChecked();
  expect(await indeterminate(head(set))).toBe(true);
  await expect(count(set)).toHaveText("2 of 3");
});

test("a reset of the form brings the head box and the count back with the options", async ({
  page,
}) => {
  const set = await open(page);
  await head(set).click();
  await expect(count(set)).toHaveText("3 of 3");

  await form(page).getByRole("button", { exact: true, name: "Reset" }).click();
  await expect(option(set, "repo:read")).toBeChecked();
  await expect(option(set, "workflow")).not.toBeChecked();
  await expect(count(set)).toHaveText("1 of 3");
  await expect(head(set)).not.toBeChecked();
  expect(await indeterminate(head(set))).toBe(true);
});

test("a set with none checked is saved as an empty list, and the answer is kept in step", async ({
  page,
}) => {
  const set = await open(page);
  await option(set, "repo:read").uncheck();
  await Promise.all([
    page.waitForResponse((response) => response.url().endsWith("/lab/scopes")),
    page.getByRole("button", { name: "Save scopes" }).click(),
  ]);
  await expect(page.getByText("Scopes: none")).toBeVisible();
  const answered = page.getByRole("group", { exact: true, name: "Scopes" });
  await expect(head(answered)).toBeVisible();
  await expect(count(answered)).toHaveText("0 of 3");
  expect(await indeterminate(head(answered))).toBe(false);
});

for (const { colorScheme, name, query } of MODES) {
  test.describe(`axe, ${name}`, () => {
    test.use({ colorScheme });

    test("a mixed set with descriptions has no violations", async ({ page }) => {
      const set = await open(page, query);
      await option(set, "workflow").check();
      await set.hover();
      expect(await scan(page, { scope: "[data-checkbox-set]" })).toEqual([]);
    });
  });
}
