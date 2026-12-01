import { expect } from "@playwright/test";
import { HTTP, test, uniqueTitle } from "./fixtures.mjs";

const TITLE = /^Title/u;
const NEEDS_TITLE = /Enter a title/u;
const URLENCODED = /^application\/x-www-form-urlencoded/u;
const TASK_PAGE = /\/tasks\/\d+$/u;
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
  await page.getByLabel("Attachments").setInputFiles("e2e/report.txt");
  await page.getByRole("button", { name: "Save" }).click();

  await expect(page).toHaveURL(TASK_PAGE);
  await expect(page.getByRole("heading", { level: 1, name: typed })).toBeVisible();
  await page.getByRole("button", { name: "Attachments" }).click();
  await expect(
    page.getByRole("dialog", { name: "Attachments" }).getByText("report.txt"),
  ).toBeVisible();
});
