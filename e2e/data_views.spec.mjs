import { expect } from "@playwright/test";
import { DESKTOP, TASK_PAGE, TITLE, test, uniqueTitle } from "./fixtures.mjs";

// what a task page shows for reading: the JSON of the task and the last change of its description

const DESCRIPTION = "First line\n\nThe same line\n\nOne more line";
const RUN_ID = /^run_\d+$/u;
const DARK_PANEL = "rgb(38, 38, 38)";

const createTask = async (page) => {
  await page.setViewportSize(DESKTOP);
  await page.goto("/tasks/new");
  await page.getByRole("textbox", { name: TITLE }).fill(uniqueTitle("Read by a browser"));
  await page.getByRole("textbox", { name: "Description" }).fill(DESCRIPTION);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page).toHaveURL(TASK_PAGE);
};

const openJson = async (page) => {
  await createTask(page);
  await page.getByRole("tab", { name: "Data" }).click();
  return page.getByRole("region", { name: "Inputs of the last run" });
};

test("a key of JSON shows no quotes, and what is selected is still JSON", async ({ page }) => {
  const view = await openJson(page);
  const key = view.getByText('"limits"', { exact: true });
  await expect(key).toBeVisible();
  const { selected, shown, start } = await key.evaluate((element) => {
    const range = document.createRange();
    range.selectNodeContents(element);
    const text = range.getBoundingClientRect();
    const selection = globalThis.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    return {
      selected: selection.toString(),
      // the point of the opening quote belongs to what is under the key, not to the key
      shown: document.elementFromPoint(text.left + 3, text.top + text.height / 2) === element,
      start: element.parentElement.getBoundingClientRect().left - text.left,
    };
  });
  expect(selected).toBe('"limits"');
  expect(shown).toBe(false);
  // the room of the quote is taken back, so the name starts where the row does
  expect(start).toBeGreaterThan(5);
});

test("a row of JSON is as wide as its view at any depth", async ({ page }) => {
  const view = await openJson(page);
  const widths = await view.evaluate((element) => {
    const { paddingLeft, paddingRight } = getComputedStyle(element);
    const inside = element.clientWidth - Number.parseFloat(paddingLeft) * 2;
    const rows = [...element.querySelectorAll("summary, details > div > div")].filter(
      (row) => row.getClientRects().length > 0 && row.querySelector(":scope > details") === null,
    );
    return {
      inside,
      padding: [paddingLeft, paddingRight],
      rows: rows.map((row) => row.getBoundingClientRect().width),
    };
  });
  expect(widths.rows.length).toBeGreaterThan(2);
  for (const width of widths.rows) {
    expect(Math.abs(width - widths.inside)).toBeLessThan(1);
  }
});

test.describe("dark", () => {
  test.use({ colorScheme: "dark" });

  test("code, JSON and a value to copy are lighter than the card around them", async ({ page }) => {
    const view = await openJson(page);
    await expect(view).toHaveCSS("background-color", DARK_PANEL);
    await expect(page.getByRole("region", { name: "As JSON" })).toHaveCSS(
      "background-color",
      DARK_PANEL,
    );
    await expect(page.getByText(RUN_ID)).toHaveCSS("background-color", DARK_PANEL);
  });
});

test("each side of a comparison has its numbers and its marks before its text", async ({
  page,
}) => {
  await createTask(page);
  await page.getByRole("tab", { name: "Changes" }).click();
  const diff = page.getByRole("region", { name: "The last change" }).locator("table");
  await expect(diff).toBeVisible();
  const sides = await diff.evaluate((table) => {
    const heads = [...table.querySelectorAll("th[scope=colgroup]")];
    return heads.map((head) => head.getBoundingClientRect().width);
  });
  expect(sides).toHaveLength(2);
  expect(Math.abs(sides[0] - sides[1])).toBeLessThan(1);
  // an added line: nothing at the old side, then its number, its mark and its text
  const added = diff.locator("tbody tr").filter({ hasText: "added" }).first();
  const cells = added.locator("td");
  await expect(cells).toHaveCount(4);
  await expect(cells.nth(0)).toHaveText("");
  await expect(cells.nth(0)).toHaveAttribute("colspan", "3");
  await expect(cells.nth(1)).toHaveText(/^\d+$/u);
  await expect(cells.nth(2)).toContainText("+");
  const [number, mark, text] = await Promise.all(
    [1, 2, 3].map((index) => cells.nth(index).boundingBox()),
  );
  expect(number.x).toBeLessThan(mark.x);
  expect(mark.x).toBeLessThan(text.x);
});
