import { expect } from "@playwright/test";
import { guard, scan, test } from "./fixtures.mjs";

// The filter buttons of the list of tasks. The answer of the showcase holds the filters too, so a
// test of what the page does by itself answers with nothing (`quiet`).
const LIST = "**/tasks/list?*";
const NO_CONTENT = 204;
const HEIGHT = 32;
const HIT_AREA = 24;
const MARGIN = 16;
const ADA = "Ada Lovelace";
const ONE_VALUE = "/tasks?assignee=Ada+Lovelace";
const TWO_VALUES = `${ONE_VALUE}&priority=high&q=a`;
const BOTH = /assignee=Ada\+Lovelace&priority=high/u;
const NARROW = [390, 320];
const SETTLED = 300;

const form = (page) => page.getByRole("search", { name: "Filter tasks" });
const assignee = (page) => form(page).getByRole("combobox", { name: "Assignee" });
const priority = (page) => form(page).getByRole("combobox", { name: "Priority" });
const button = (select) => select.locator("..");
// the value drawn in the button: the select over it is not seen
const shown = (select) => button(select).locator("[data-filter-button-value]");
const expectShown = async (select, text) => {
  await expect(shown(select)).toBeVisible();
  await expect(shown(select)).toHaveText(text);
};
const clearAssignee = (page) => page.getByRole("button", { name: "Clear Assignee filter" });
const clearAll = (page) => page.getByRole("button", { exact: true, name: "Clear all" });

/** Answers the filters with nothing and returns the queries they were asked with. */
const quiet = async (page) => {
  const asked = [];
  await page.route(LIST, async (route) => {
    const { searchParams } = new URL(route.request().url());
    asked.push(Object.fromEntries(searchParams));
    await route.fulfill({ status: NO_CONTENT });
  });
  return asked;
};

/** The queries once any request which was still to come would have come. */
const settled = async (page, asked) => {
  await page.waitForTimeout(SETTLED);
  return asked;
};

test("a choice shows in its button at once and sends one request", async ({ page }) => {
  const asked = await quiet(page);
  await page.goto("/tasks");
  await expect(shown(assignee(page))).toBeHidden();
  await expect(clearAssignee(page)).toBeHidden();
  await expect(clearAll(page)).toBeHidden();

  await assignee(page).selectOption(ADA);
  await expectShown(assignee(page), ADA);
  await expect(clearAssignee(page)).toBeVisible();
  await expect(clearAll(page)).toBeVisible();
  expect(await settled(page, asked)).toEqual([
    { assignee: ADA, priority: "", q: "", status: "all" },
  ]);
  // the select keeps its name and tells the value
  await expect(assignee(page)).toHaveAccessibleName("Assignee");
  await expect(assignee(page)).toHaveValue(ADA);

  // the empty choice of the list clears it as well
  await assignee(page).selectOption("");
  await expect(clearAssignee(page)).toBeHidden();
  expect(await settled(page, asked)).toHaveLength(2);
});

test("the pointer reaches the select everywhere but on the button which clears it", async ({
  browserName,
  page,
}) => {
  await quiet(page);
  await page.goto(ONE_VALUE);
  const under = (locator) =>
    locator.evaluate((element) => {
      const { height, left, top, width } = element.getBoundingClientRect();
      const [first, last] = [2, width - 2].map(
        (x) => document.elementFromPoint(left + x, top + height / 2).closest("select, button").id,
      );
      return [first, last];
    });
  expect(await under(button(assignee(page)).locator("label"))).toEqual([
    "pv-assignee",
    "pv-assignee",
  ]);
  expect(await under(button(priority(page)))).toEqual(["pv-priority", "pv-priority"]);
  expect(await under(clearAssignee(page))).toEqual(["", ""]);
  if (browserName === "chromium") {
    // the name opens the list of the browser
    await button(priority(page)).click();
    expect(await priority(page).evaluate((select) => select.matches(":open"))).toBe(true);
    await page.keyboard.press("Escape");
  }
});

test("the button of a filter clears it with one request and gives the focus to it", async ({
  browserName,
  page,
}) => {
  // Safari tabs to buttons with Option held, its default
  const tab = browserName === "webkit" ? "Alt+Tab" : "Tab";
  const asked = await quiet(page);
  await page.goto(TWO_VALUES);
  await clearAssignee(page).click();
  await expect(assignee(page)).toBeFocused();
  await expect(assignee(page)).toHaveValue("");
  await expect(shown(assignee(page))).toBeHidden();
  expect(await settled(page, asked)).toEqual([
    { assignee: "", priority: "high", q: "a", status: "all" },
  ]);
  // the other one is applied still
  await expect(clearAll(page)).toBeVisible();

  // and by the keyboard: the button follows its filter
  await priority(page).focus();
  await page.keyboard.press(tab);
  await expect(page.getByRole("button", { name: "Clear Priority filter" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(priority(page)).toBeFocused();
  await expect(clearAll(page)).toBeHidden();
  expect(await settled(page, asked)).toHaveLength(2);
});

test("clear all clears every filter button with one request, and no other field", async ({
  page,
}) => {
  const asked = await quiet(page);
  await page.goto(TWO_VALUES);
  await clearAll(page).click();
  await expect(assignee(page)).toBeFocused();
  await expect(clearAll(page)).toBeHidden();
  await expect(clearAssignee(page)).toBeHidden();
  await expect(priority(page)).toHaveValue("");
  expect(await settled(page, asked)).toEqual([
    { assignee: "", priority: "", q: "a", status: "all" },
  ]);
});

test("a disabled filter stays as it is", async ({ page }) => {
  const asked = await quiet(page);
  await page.goto(TWO_VALUES);
  await assignee(page).evaluate((select) => {
    select.disabled = true;
  });
  await clearAll(page).click();
  await expect(assignee(page)).toHaveValue(ADA);
  await expect(priority(page)).toBeFocused();
  // what is left cannot be cleared
  await expect(clearAll(page)).toBeHidden();
  expect(await settled(page, asked)).toHaveLength(1);
});

test("the answer which brings the filters again keeps the focus and shows what is applied", async ({
  page,
}) => {
  await page.goto(ONE_VALUE);
  await expectShown(assignee(page), ADA);
  await Promise.all([
    page.waitForResponse((response) => response.url().includes("/tasks/list")),
    clearAssignee(page).click(),
  ]);
  await expect(assignee(page)).toBeFocused();
  await expect(clearAssignee(page)).toBeHidden();
  await Promise.all([
    page.waitForResponse((response) => response.url().includes("priority=high")),
    priority(page).selectOption("high"),
  ]);
  await expectShown(priority(page), "High");
});

test("a reset and the way back show what the filters hold", async ({ page }) => {
  await quiet(page);
  await page.goto(ONE_VALUE);
  await clearAssignee(page).click();
  await expect(clearAssignee(page)).toBeHidden();
  await form(page).evaluate((element) => element.reset());
  await expectShown(assignee(page), ADA);

  // the page is loaded again: the list is the one of its address, and so are the filters
  await priority(page).selectOption("high");
  await page.goto("/tasks/1");
  await page.goBack();
  await expect(assignee(page)).toHaveValue(ADA);
  await expectShown(assignee(page), ADA);
  await expect(priority(page)).toHaveValue("");
  await expect(shown(priority(page))).toBeHidden();
  await page.goForward();
  await page.goBack();
  await expectShown(assignee(page), ADA);
});

test("without the script a filter is a select which the form sends", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  const verify = await guard(page);
  await page.goto(ONE_VALUE);
  await expect(assignee(page)).toHaveCSS("opacity", "1");
  await expect(assignee(page)).toHaveCSS("position", "static");
  await expect(clearAssignee(page)).toBeHidden();
  await expect(clearAll(page)).toBeHidden();
  await priority(page).selectOption("high");
  await page.getByRole("searchbox", { name: "Title" }).press("Enter");
  await expect(page).toHaveURL(BOTH);
  await expect(priority(page)).toHaveValue("high");
  await context.close();
  verify();
});

for (const width of NARROW) {
  test(`the filters fit a screen of ${width}px`, async ({ page }) => {
    await quiet(page);
    await page.setViewportSize({ height: 800, width });
    await page.goto(TWO_VALUES);
    for (const select of [assignee(page), priority(page)]) {
      const box = await button(select).boundingBox();
      expect(box.height).toBe(HEIGHT);
      expect(box.x).toBeGreaterThanOrEqual(MARGIN);
      expect(box.x + box.width).toBeLessThanOrEqual(width);
    }
    const hit = await clearAssignee(page).boundingBox();
    expect(hit.width).toBeGreaterThanOrEqual(HIT_AREA);
    expect(hit.height).toBeGreaterThanOrEqual(HIT_AREA);
    // a value longer than the row is cut
    await assignee(page).evaluate((select) => {
      select.add(new Option("A value which is far too long for any narrow screen", "long"));
      select.value = "long";
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
    const long = await button(assignee(page)).boundingBox();
    expect(long.height).toBe(HEIGHT);
    expect(long.x + long.width).toBeLessThanOrEqual(width);
  });
}

for (const colorScheme of ["light", "dark"]) {
  test(`axe finds nothing in the filters, applied or not (${colorScheme})`, async ({ page }) => {
    await page.emulateMedia({ colorScheme });
    await page.goto(ONE_VALUE);
    await expect(clearAssignee(page)).toBeVisible();
    expect(await scan(page)).toEqual([]);
  });
}

test("a filter shows its focus and its box in forced colours", async ({ browserName, page }) => {
  test.skip(browserName !== "chromium", "WebKit has no forced colours");
  await page.emulateMedia({ forcedColors: "active" });
  await page.goto(ONE_VALUE);
  await page.getByRole("searchbox", { name: "Title" }).focus();
  await page.keyboard.press("Tab");
  await expect(assignee(page)).toBeFocused();
  await expect(button(assignee(page))).toHaveCSS("outline-style", "solid");
  await expect(button(assignee(page))).toHaveCSS("outline-width", "2px");
  await expect(button(assignee(page))).toHaveCSS("border-top-width", "1px");
  await expect(clearAssignee(page)).toBeVisible();
});
