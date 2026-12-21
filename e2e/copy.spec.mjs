import { expect } from "@playwright/test";
import { TASK_PAGE, TITLE, test, uniqueTitle } from "./fixtures.mjs";

const CLIPBOARD = ["clipboard-read", "clipboard-write"];
const CODE = "const answer = 42;";
const DESCRIPTION = `Some text.\n\n\`\`\`js\n${CODE}\n\`\`\`\n`;
const TASK_NUMBER = /^\d+$/u;
const ANNOUNCE_WAIT = 300;

// the clipboard can be read by the page only in Chromium, which is granted the permission; WebKit
// answers the click by the announcement alone
const clipboardOf = async (page, browserName) => {
  if (browserName !== "chromium") {
    return null;
  }
  return page.evaluate(() => navigator.clipboard.readText());
};

const createTask = async (page) => {
  await page.goto("/tasks/new");
  await page.getByRole("textbox", { name: TITLE }).fill(uniqueTitle("Copied by a browser"));
  await page.getByRole("textbox", { name: "Description" }).fill(DESCRIPTION);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page).toHaveURL(TASK_PAGE);
};

test.beforeEach(async ({ context, browserName }) => {
  if (browserName === "chromium") {
    await context.grantPermissions(CLIPBOARD);
  }
});

test("a copy button copies a text and the text of an element, and announces it", async ({
  browserName,
  page,
}) => {
  await createTask(page);
  await page.getByRole("tab", { name: "Data" }).click();

  const address = page.locator("#task-address");
  const addressText = await address.textContent();
  const literal = page.locator('button[data-copy-text]:has-text("Copy")').locator("..");
  const named = page.locator("[data-copy-from=task-address]").locator("..");

  await named.getByRole("button", { name: "Copy the address" }).click();
  await expect(named.getByRole("status")).toHaveText("Copied");
  const copiedAddress = await clipboardOf(page, browserName);
  if (copiedAddress !== null) {
    expect(copiedAddress).toBe(addressText);
  }

  await literal.getByRole("button", { name: "Copy" }).click();
  await expect(literal.getByRole("status")).toHaveText("Copied");
  const copiedNumber = await clipboardOf(page, browserName);
  if (copiedNumber !== null) {
    expect(copiedNumber).toMatch(TASK_NUMBER);
  }
});

test("a copy button of a code block and of a fenced block of Markdown copy their code", async ({
  browserName,
  page,
}) => {
  await createTask(page);

  await page.getByRole("tab", { name: "Description" }).click();
  const fenced = page.locator("[data-copy-code]").locator("..");
  await fenced.getByRole("button", { name: "Copy" }).click();
  await expect(fenced.getByRole("status")).toHaveText("Copied");
  const copiedCode = await clipboardOf(page, browserName);
  if (copiedCode !== null) {
    expect(copiedCode).toBe(CODE);
  }

  await page.getByRole("tab", { name: "Data" }).click();
  const curl = page.locator("[data-copy-code]").locator("..");
  await curl.getByRole("button", { name: "Copy" }).click();
  await expect(curl.getByRole("status")).toHaveText("Copied");
  const copiedCurl = await clipboardOf(page, browserName);
  if (copiedCurl !== null) {
    expect(copiedCurl).toMatch(/^curl -X GET \/tasks\/\d+$/u);
  }
});

test("a Target which is a form control copies its value", async ({ browserName, page }) => {
  await createTask(page);
  await page.getByRole("tab", { name: "Data" }).click();

  const row = page.locator("[data-copy-from=task-link]").locator("..");
  await row.getByRole("button", { name: "Copy the link" }).click();
  await expect(row.getByRole("status")).toHaveText("Copied");
  const copied = await clipboardOf(page, browserName);
  if (copied !== null) {
    expect(copied).toMatch(/^\/tasks\/\d+$/u);
  }
});

test("an empty Target copies and announces nothing", async ({ browserName, page }) => {
  await createTask(page);
  await page.getByRole("tab", { name: "Data" }).click();

  const before = await clipboardOf(page, browserName);
  const row = page.locator("[data-copy-from=task-blank]").locator("..");
  await row.getByRole("button", { name: "Copy the blank" }).click();
  // the announcement comes a moment after the click: wait past it
  await page.waitForTimeout(ANNOUNCE_WAIT);
  await expect(row.getByRole("status")).toHaveText("");
  expect(await clipboardOf(page, browserName)).toBe(before);
});

test("a second click announces again", async ({ page }) => {
  await createTask(page);
  await page.getByRole("tab", { name: "Data" }).click();

  const row = page.locator('button[data-copy-text]:has-text("Copy")').locator("..");
  const button = row.getByRole("button", { name: "Copy" });
  const status = row.getByRole("status");
  await button.click();
  await expect(status).toHaveText("Copied");
  await status.evaluate((element) => {
    element.dataset.seen = "";
    new MutationObserver(() => {
      element.dataset.seen += element.textContent === "" ? "e" : "t";
    }).observe(element, { characterData: true, childList: true });
  });
  await button.click();
  await expect(status).toHaveText("Copied");
  // emptied first, then written again: the change is what is announced
  await expect(status).toHaveAttribute("data-seen", /e.*t/u);
});

test("a copied value copies its text, announces it and clears the status after 2 seconds", async ({
  browserName,
  page,
}) => {
  await createTask(page);
  await page.getByRole("tab", { name: "Data" }).click();

  const value = page.locator("[data-copy-text^=run_]").locator("..").locator("..");
  const shown = await value.locator("> span").first().textContent();
  await value.getByRole("button", { name: `Copy ${shown}` }).click();
  await expect(value.getByRole("status")).toHaveText("Copied");
  const copied = await clipboardOf(page, browserName);
  if (copied !== null) {
    expect(copied).toBe(shown);
  }
  await expect(value.getByRole("status")).toHaveText("", { timeout: 4000 });
});

test("the members of a JSON view beyond max_items open in place from a link", async ({ page }) => {
  await createTask(page);
  await page.getByRole("tab", { name: "Data" }).click();

  const view = page.getByRole("region", { name: "Inputs of the last run" });
  const more = view.locator("summary", { hasText: /^\d+ more$/u });
  // the chevron after the link tells whether the members are open: it turns
  const chevron = () => more.evaluate((summary) => getComputedStyle(summary, "::after").transform);
  const closed = await chevron();
  await expect(view.getByText("input_8")).toBeHidden();
  await more.click();
  await expect(view.getByText("input_8")).toBeVisible();
  expect(closed).toMatch(/^matrix/u);
  expect(await chevron()).toMatch(/^matrix/u);
  expect(await chevron()).not.toBe(closed);
});
