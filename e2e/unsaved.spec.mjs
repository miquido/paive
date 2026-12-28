import { expect } from "@playwright/test";
import { HTTP, scan, test } from "./fixtures.mjs";

// the deploy key of the lab: "Release bot", 30 days, staging, "repo:read" of the scopes, no note;
// the buttons pinned to the bottom of the area which scrolls, with the unsaved status
const MODES = [
  { colorScheme: "light", name: "light", query: "" },
  { colorScheme: "light", name: "dark by the address", query: "?theme=dark" },
  { colorScheme: "dark", name: "dark by the system", query: "" },
];
const MARK = "[data-unsaved-changed]";
// the sticky row stands at most the padding and the border of the area from its bottom
const STICKY_SLACK = 20;
// the dot of a changed choice, in pixels, and how far the area is scrolled in the second look
const DOT = 6;
const SCROLLED = 120;
// a choice by the start of its name, which the mark of a change may follow
const PRODUCTION = /^production/u;
const STAGING = /^staging/u;
const REPO_WRITE = /^repo:write/u;
const WORKFLOW = /^workflow/u;
// a description which says anything: the error of a refused field
const SAID = /\S/u;

const open = async (page, query = "") => {
  await page.goto(`/lab${query}`);
  const form = page.getByRole("form", { name: "Deploy key" });
  // the script shows the head box of the set: it is running
  await expect(form.getByRole("checkbox", { exact: true, name: "Select all" })).toBeVisible();
  return form;
};

const status = (form) => form.locator("[data-unsaved]");
const name = (form) => form.getByRole("textbox", { exact: true, name: "Name" });
const note = (form) => form.getByRole("textbox", { exact: true, name: "Note" });
const option = (form, label) => form.locator("label").filter({ hasText: label });
const marks = (form) => form.locator(MARK);
const choice = (form, role, start) => form.getByRole(role, { name: start });

const saved = (page) => page.waitForResponse((response) => response.url().endsWith("/lab/key"));

test("the status is hidden until something differs, and counts each change", async ({ page }) => {
  const form = await open(page);
  await expect(status(form)).toBeHidden();
  // the live region is in the page all along, empty and of no size, so its first count is read out
  await expect(form.getByRole("status")).toHaveText("");
  expect(await status(form).boundingBox()).toEqual(
    expect.objectContaining({ height: 0, width: 0 }),
  );

  await name(form).fill("Release robot");
  await expect(status(form)).toBeVisible();
  await expect(status(form)).toHaveText("Unsaved changes: 1");
  await expect(form.getByRole("status")).toHaveText("Unsaved changes: 1");

  await form.getByRole("combobox", { name: "Expires after" }).selectOption("never");
  await expect(status(form)).toHaveText("Unsaved changes: 2");

  // undone, a change is no change
  await name(form).fill("Release bot");
  await expect(status(form)).toHaveText("Unsaved changes: 1");
  await form.getByRole("combobox", { name: "Expires after" }).selectOption("30 days");
  await expect(status(form)).toBeHidden();
  await expect(form.getByRole("status")).toHaveText("");
});

test("a changed choice is marked after its label, in its name", async ({ page }) => {
  const form = await open(page);
  const production = choice(form, "radio", PRODUCTION);
  await production.check();
  // a group of radio buttons is one change, and the one chosen is marked, not the one it left
  await expect(status(form)).toHaveText("Unsaved changes: 1");
  await expect(option(form, "production").locator(MARK)).toHaveCount(1);
  await expect(option(form, "staging").locator(MARK)).toHaveCount(0);
  await expect(production).toHaveAccessibleName("production unsaved change");
  const box = await option(form, "production").locator(MARK).boundingBox();
  expect(box.width).toBeCloseTo(DOT, 0);
  expect(box.height).toBeCloseTo(DOT, 0);

  await choice(form, "radio", STAGING).check();
  await expect(marks(form)).toHaveCount(0);
  await expect(status(form)).toBeHidden();
  await expect(production).toHaveAccessibleName("production");
});

test("a swap elsewhere keeps the mark, and a mark whose status left is taken out", async ({
  page,
}) => {
  const form = await open(page);
  await choice(form, "radio", PRODUCTION).check();
  await expect(marks(form)).toHaveCount(1);
  const mark = await marks(form).elementHandle();
  const swapped = () =>
    page.evaluate(() => {
      document.dispatchEvent(new CustomEvent("htmx:after:swap", { detail: { ctx: {} } }));
    });

  await swapped();
  // the same element, not another one in its place
  expect(await mark.evaluate((element) => element.isConnected)).toBe(true);
  await expect(marks(form)).toHaveCount(1);

  await status(form).evaluate((element) => element.remove());
  await swapped();
  await expect(marks(form)).toHaveCount(0);
});

test("the head box of the set changes several options, and each counts", async ({ page }) => {
  const form = await open(page);
  await form.getByRole("checkbox", { exact: true, name: "Select all" }).click();
  // "repo:read" was checked: "repo:write" and "workflow" changed
  await expect(status(form)).toHaveText("Unsaved changes: 2");
  await expect(marks(form)).toHaveCount(2);
  await expect(choice(form, "checkbox", REPO_WRITE)).toHaveAccessibleName(
    "repo:write unsaved change",
  );
  await expect(choice(form, "checkbox", WORKFLOW)).toHaveAccessibleName("workflow unsaved change");

  await form.getByRole("checkbox", { exact: true, name: "Select all" }).click();
  // now every option is cleared: "repo:read" differs alone
  await expect(status(form)).toHaveText("Unsaved changes: 1");
  await expect(marks(form)).toHaveCount(1);
  await expect(option(form, "repo:read").locator(MARK)).toHaveCount(1);
});

test("a reset hides the status and takes the marks out", async ({ page }) => {
  const form = await open(page);
  await name(form).fill("Another");
  await form.getByRole("checkbox", { exact: true, name: "Select all" }).click();
  await expect(status(form)).toHaveText("Unsaved changes: 3");

  await form.getByRole("button", { exact: true, name: "Discard" }).click();
  await expect(status(form)).toBeHidden();
  await expect(marks(form)).toHaveCount(0);
  await expect(name(form)).toHaveValue("Release bot");
});

test("a saved form counts from what it sent", async ({ page }) => {
  const form = await open(page);
  await name(form).fill("Release robot");
  await choice(form, "radio", PRODUCTION).check();
  await expect(status(form)).toHaveText("Unsaved changes: 2");

  await Promise.all([saved(page), form.getByRole("button", { name: "Save key" }).click()]);
  await expect(page.getByText("Key saved.")).toBeVisible();
  // the form stayed: what it sent is what it was given now
  await expect(name(form)).toHaveValue("Release robot");
  await expect(status(form)).toBeHidden();
  await expect(marks(form)).toHaveCount(0);

  await note(form).fill("Rotate yearly");
  await expect(status(form)).toHaveText("Unsaved changes: 1");
  // a reset brings back what was saved, not what the page first wrote
  await form.getByRole("button", { exact: true, name: "Discard" }).click();
  await expect(status(form)).toBeHidden();
  await expect(name(form)).toHaveValue("Release robot");
  await expect(choice(form, "radio", PRODUCTION)).toBeChecked();
});

test("a form cleared on success, edited while it is sent, counts from what it sent", async ({
  page,
}) => {
  const form = await open(page);
  // the form of the lab marked as one which is cleared on success (form(reset=True))
  await form.evaluate((element) => element.setAttribute("data-reset-on-success", ""));
  const held = Promise.withResolvers();
  const sent = Promise.withResolvers();
  await page.route("**/lab/key", async (route) => {
    sent.resolve();
    await held.promise;
    await route.continue();
  });
  await name(form).fill("Release robot");
  await expect(status(form)).toHaveText("Unsaved changes: 1");

  const answered = saved(page);
  await form.getByRole("button", { name: "Save key" }).click();
  await sent.promise;
  await note(form).fill("Rotate yearly");
  held.resolve();
  await answered;
  await expect(page.getByText("Key saved.")).toBeVisible();
  // not cleared, as something was typed meanwhile: the name was saved, the note was not
  await expect(name(form)).toHaveValue("Release robot");
  await expect(status(form)).toHaveText("Unsaved changes: 1");
  await form.getByRole("button", { exact: true, name: "Discard" }).click();
  await expect(name(form)).toHaveValue("Release robot");
  await expect(note(form)).toHaveValue("");
  await expect(status(form)).toBeHidden();
});

test("a form swapped in counts from what it was written with", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  const form = await open(page);
  await name(form).fill("");
  await choice(form, "checkbox", WORKFLOW).check();
  await expect(status(form)).toHaveText("Unsaved changes: 2");

  // a blank name is refused: the form comes again with what was sent and the error
  await Promise.all([saved(page), form.getByRole("button", { name: "Save key" }).click()]);
  await expect(name(form)).toHaveAccessibleDescription(SAID);
  await expect(choice(form, "checkbox", WORKFLOW)).toBeChecked();
  await expect(status(form)).toBeHidden();
  await expect(marks(form)).toHaveCount(0);

  await name(form).fill("Back again");
  await expect(status(form)).toHaveText("Unsaved changes: 1");
});

test("the changes are counted with the keyboard alone", async ({ browserName, page }) => {
  // WebKit moves the focus to a checkbox and a button by Tab only with Alt, as Safari does
  const tab = browserName === "webkit" ? "Alt+Tab" : "Tab";
  const form = await open(page);
  await name(form).focus();
  await page.keyboard.press("End");
  await page.keyboard.type("s");
  await expect(status(form)).toHaveText("Unsaved changes: 1");

  // past the select to the radio group, whose arrows choose
  await page.keyboard.press(tab);
  await page.keyboard.press(tab);
  await expect(choice(form, "radio", STAGING)).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(choice(form, "radio", PRODUCTION)).toBeChecked();
  await expect(status(form)).toHaveText("Unsaved changes: 2");

  await page.keyboard.press(tab);
  await expect(form.getByRole("checkbox", { exact: true, name: "Select all" })).toBeFocused();
  await page.keyboard.press("Space");
  await expect(status(form)).toHaveText("Unsaved changes: 4");

  await form.getByRole("button", { exact: true, name: "Save key" }).focus();
  await page.keyboard.press(`Shift+${tab}`);
  await expect(form.getByRole("button", { exact: true, name: "Discard" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(status(form)).toBeHidden();
  await expect(marks(form)).toHaveCount(0);
});

test("the row of the buttons stays at the bottom of the area which scrolls", async ({ page }) => {
  const form = await open(page);
  const area = page.getByRole("region", { name: "Deploy key settings" });
  const row = form.getByRole("button", { name: "Save key" }).locator("..");
  await expect(row).toHaveCSS("position", "sticky");

  for (const top of [0, SCROLLED]) {
    await area.evaluate((element, offset) => {
      element.scrollTop = offset;
    }, top);
    const outer = await area.boundingBox();
    const pinned = await row.boundingBox();
    const whole = await form.boundingBox();
    // the form goes on below the area, while the row stays at its bottom edge
    expect(whole.y + whole.height).toBeGreaterThan(outer.y + outer.height);
    expect(pinned.y + pinned.height).toBeLessThanOrEqual(outer.y + outer.height);
    expect(pinned.y + pinned.height).toBeGreaterThan(outer.y + outer.height - STICKY_SLACK);
  }
});

for (const { colorScheme, name: mode, query } of MODES) {
  test.describe(`axe, ${mode}`, () => {
    test.use({ colorScheme });

    test("a form with unsaved changes and marked choices has no violations", async ({ page }) => {
      const form = await open(page, query);
      await name(form).fill("Release robot");
      await form.getByRole("checkbox", { exact: true, name: "Select all" }).click();
      await expect(status(form)).toBeVisible();
      expect(await scan(page, { scope: "#lab-key" })).toEqual([]);
    });
  });
}
