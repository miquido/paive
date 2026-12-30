import { expect } from "@playwright/test";
import { HTTP, TASK_PAGE, TITLE, test, uniqueTitle } from "./fixtures.mjs";

const NEEDS_TITLE = /Enter a title/u;
const TOO_SHORT = /Characters: at least 3/u;
const TOO_LONG = /Characters: at most 40/u;
const URLENCODED = /^application\/x-www-form-urlencoded/u;
const SETTLED = 300;
const VALIDATE_TEAM = /\/tasks\/validate-team$/u;
const VALIDATE = /\/tasks\/validate-title$/u;

test("an invalid submit focuses the error summary and shows the field error", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  await page.goto("/tasks/new");
  await page.getByRole("button", { name: "Save" }).click();

  const summary = page.getByRole("group", { name: "There is a problem" });
  await expect(summary).toBeFocused();
  await expect(summary.getByRole("link", { name: "Enter a title" })).toBeVisible();
  const title = page.getByRole("textbox", { name: TITLE });
  await expect(title).toHaveAccessibleDescription(NEEDS_TITLE);
  await expect(page).toHaveURL("/tasks/new");

  // a click on the link of the summary moves the focus to the control
  await summary.getByRole("link", { name: "Enter a title" }).click();
  await expect(title).toBeFocused();
});

test("the live check of the title keeps the typed value, sent urlencoded", async ({ page }) => {
  await page.goto("/tasks/new");
  const title = page.getByRole("textbox", { name: TITLE });
  await title.fill("   ");

  const [request] = await Promise.all([
    page.waitForRequest((sent) => VALIDATE.test(sent.url())),
    title.press("Tab"),
  ]);
  expect(request.method()).toBe("POST");
  expect(request.headers()["content-type"]).toMatch(URLENCODED);

  await expect(page.getByRole("alert").filter({ hasText: "Enter a title" })).toBeVisible();
  await expect(title).toHaveValue("   ");
});

test("the live check of a good title clears the error and keeps the value", async ({ page }) => {
  await page.goto("/tasks/new");
  const title = page.getByRole("textbox", { name: TITLE });
  const typed = uniqueTitle("Checked live");
  await title.fill("   ");
  await title.press("Tab");
  await expect(page.getByRole("alert").filter({ hasText: "Enter a title" })).toBeVisible();

  await title.fill(typed);
  await title.press("Tab");
  await expect(page.getByRole("alert").filter({ hasText: "Enter a title" })).toHaveCount(0);
  await expect(title).toHaveValue(typed);
});

test("a valid submit with a file lands on the task page with the attachment", async ({ page }) => {
  const typed = uniqueTitle("Created by a browser");
  await page.goto("/tasks/new");
  await page.getByRole("textbox", { name: TITLE }).fill(typed);
  await page.getByLabel("Attachments").setInputFiles("e2e/upload-fixture.txt");
  await page.getByRole("button", { name: "Save" }).click();

  await expect(page).toHaveURL(TASK_PAGE);
  await expect(page.getByRole("heading", { level: 1, name: typed })).toBeVisible();
  await page.getByRole("button", { name: "Attachments" }).click();
  await expect(
    page.getByRole("dialog", { name: "Attachments" }).getByText("upload-fixture.txt"),
  ).toBeVisible();
});

test("a model form refused with 422 comes back with its errors, and a saved one answers with a fresh form", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable);
  await page.goto("/lab");
  const form = page.locator("#lab-note-form");
  const title = form.locator("#lab-note-form-title");
  const rating = form.locator("#lab-note-form-rating");
  const notes = page.locator("#lab-notes");
  const add = form.getByRole("button", { name: "Add note" });
  const summary = form.getByRole("group", { name: "There is a problem" });

  // the controls carry the limits of the State, but for the most a text may have: the browser
  // would cut a longer one, which the server refuses with its message instead
  await expect(title).toHaveAttribute("minlength", "3");
  await expect(title).not.toHaveAttribute("maxlength");
  await expect(rating).toHaveAttribute("min", "1");
  await expect(rating).toHaveAttribute("max", "5");

  // a refused one is the form placed again by its id, with the errors and what was typed
  await title.fill("ab");
  await rating.fill("9");
  await add.click();
  await expect(summary.getByRole("link", { name: "Characters: at least 3" })).toBeVisible();
  await expect(summary.getByRole("link", { name: "Enter a value of at most 5" })).toBeVisible();
  await expect(title).toHaveAccessibleDescription(TOO_SHORT);
  await expect(title).toHaveValue("ab");
  await expect(rating).toHaveValue("9");
  await expect(notes.getByText("ab", { exact: true })).toHaveCount(0);

  // a title past the most is typed whole, and refused with the message of the limit
  const long = "x".repeat(41);
  await title.fill(long);
  await rating.fill("4");
  await add.click();
  await expect(summary.getByRole("link", { name: "Characters: at most 40" })).toBeVisible();
  await expect(title).toHaveAccessibleDescription(TOO_LONG);
  await expect(title).toHaveValue(long);
  await expect(notes.getByText(long, { exact: true })).toHaveCount(0);

  // corrected and saved: the answer is the list and a fresh form, empty and without errors
  const typed = uniqueTitle("Note");
  await title.fill(typed);
  await rating.fill("4");
  await add.click();
  const saved = notes.getByRole("listitem").filter({ hasText: typed });
  await expect(saved).toHaveCount(1);
  await expect(saved).toContainText("4 of 5");
  await expect(title).toHaveValue("");
  await expect(rating).toHaveValue("3");
  await expect(summary).toHaveCount(0);
  await expect(title).not.toHaveAttribute("aria-invalid", "true");
});

test("the buttons of a form stand 24px under its last field, and one in flight keeps its width", async ({
  page,
}) => {
  await page.goto("/tasks/new");
  const save = page.getByRole("button", { exact: true, name: "Save" });
  const gap = await save.evaluate((button) => {
    const row = button.parentElement;
    let above = row.previousElementSibling;
    while (above.getBoundingClientRect().height === 0) {
      above = above.previousElementSibling;
    }
    return row.getBoundingClientRect().top - above.getBoundingClientRect().bottom;
  });
  expect(gap).toBeCloseTo(24, 0);

  const measured = await save.evaluate((button) => {
    const rest = button.getBoundingClientRect().width;
    button.classList.add("htmx-request");
    const ring = getComputedStyle(button, "::before");
    return {
      grown: button.getBoundingClientRect().width - rest,
      height: ring.height,
      width: ring.width,
    };
  });
  expect(measured).toEqual({ grown: 0, height: "14px", width: "14px" });
});

test("an answer to what was typed before a reset does not bring it back", async ({ page }) => {
  await page.goto("/tasks/new");
  const title = page.getByRole("textbox", { name: TITLE });
  let release;
  const held = new Promise((resolve) => {
    release = resolve;
  });
  await page.route(VALIDATE, async (route) => {
    await held;
    await route.continue();
  });
  const answer = page.waitForResponse((response) => VALIDATE.test(response.url()));
  const asked = page.waitForRequest((request) => VALIDATE.test(request.url()));
  await title.fill("Typed before the reset");
  await title.press("Tab");
  await asked;
  await title.evaluate(({ form }) => form.reset());
  release();
  await (await answer).finished();
  await page.waitForTimeout(SETTLED);
  await expect(title).toHaveValue("");
});

test("a field and a choice which were checked live keep what the form was given", async ({
  page,
}) => {
  await page.goto("/tasks/new");
  const title = page.getByRole("textbox", { name: TITLE });
  const typed = uniqueTitle("Checked and reset");
  const answered = (path) => page.waitForResponse((response) => path.test(response.url()));
  let answer = answered(VALIDATE);
  await title.fill(typed);
  await title.press("Tab");
  await answer;
  await expect(title).toHaveAttribute("value", "");
  await expect(title).toHaveValue(typed);

  const team = page.locator("#pv-team-native");
  answer = answered(VALIDATE_TEAM);
  await page.getByRole("combobox", { name: "Team" }).click();
  await page.getByRole("option").nth(1).click();
  await answer;
  await expect.poll(() => team.evaluate(({ value }) => value)).not.toBe("");
  await expect
    .poll(() => team.evaluate(({ selectedOptions }) => selectedOptions[0].defaultSelected))
    .toBe(false);

  await title.evaluate(({ form }) => form.reset());
  await expect(title).toHaveValue("");
  expect(await team.evaluate(({ value }) => value)).toBe("");
});
