import { expect } from "@playwright/test";
import { TASK_PAGE, TITLE, test, uniqueTitle } from "./fixtures.mjs";

const CLIPBOARD = ["clipboard-read", "clipboard-write"];
const CODE = "const answer = 42;";
const DESCRIPTION = `Some text.\n\n\`\`\`js\n${CODE}\n\`\`\`\n`;
const TASK_NUMBER = /^\d+$/u;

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
  const literal = page.locator("[data-copy-text]").locator("..");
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
