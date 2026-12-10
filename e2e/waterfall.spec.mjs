import { expect } from "@playwright/test";
import { DESKTOP, PHONE, scan, test } from "./fixtures.mjs";

const TRACE = "A trace";
const CURRENT = "aria-current";

// the control of a row of the trace of the lab: the id is the id of its view and the key of the span
const row = (page, key) => page.locator(`#lab-trace-${key}`);
const panel = (page, name) => page.getByRole("heading", { exact: true, name });

test("a row is examined by the keyboard and the focus stays on it", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto("/lab");
  await expect(page.getByRole("list", { exact: true, name: TRACE })).toBeVisible();
  await expect(page.getByText("Choose a span to see its details.")).toBeVisible();

  const first = row(page, "a1");
  await first.focus();
  await page.keyboard.press("Enter");
  await expect(panel(page, "POST /chat")).toBeVisible();
  // the list was replaced whole, and the focus is on the same row
  await expect(first).toBeFocused();
  await expect(first).toHaveAttribute(CURRENT, "true");

  // Safari tabs to every control with the option key held
  await page.keyboard.press(test.info().project.name === "webkit" ? "Alt+Tab" : "Tab");
  const second = row(page, "b1");
  await expect(second).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(panel(page, "auth.verify")).toBeVisible();
  await expect(second).toBeFocused();
  await expect(second).toHaveAttribute(CURRENT, "true");
  await expect(first).not.toHaveAttribute(CURRENT, "true");
  await expect(page.locator(`#lab-trace [${CURRENT}]`)).toHaveCount(1);
});

test("a click shows the attributes and the events of the span, the error span says so", async ({
  page,
}) => {
  await page.setViewportSize(DESKTOP);
  await page.goto("/lab");
  await row(page, "d1").click();
  await expect(panel(page, "llm.chat")).toBeVisible();
  await expect(page.getByText("gen_ai.request.model")).toBeVisible();
  const events = page.getByRole("region", { exact: true, name: "Events" });
  await expect(events.getByText("first.token")).toBeVisible();
  await expect(row(page, "d1")).toBeFocused();

  const failed = row(page, "e1");
  await expect(failed).toContainText("search - error");
  await failed.click();
  await expect(panel(page, "tool.search")).toBeVisible();
  await expect(failed).toHaveAttribute(CURRENT, "true");
});

test("the examined trace passes the accessibility scan, wide and narrow", async ({ page }) => {
  for (const size of [DESKTOP, PHONE]) {
    await page.setViewportSize(size);
    await page.goto("/lab");
    await row(page, "d1").click();
    await expect(panel(page, "llm.chat")).toBeVisible();
    expect(await scan(page)).toEqual([]);
  }
});

const SPARKLINE_REMS = 1.5;
const TRACK_REMS = 1;
const SPARKLINE = /^Finished: 5 values/u;

const rem = (page) =>
  page.evaluate(() => Number.parseFloat(getComputedStyle(document.documentElement).fontSize));

// the base rule of a picture which shrinks sits below every component style: a class sets the size
test("the track of a span and a sparkline keep the height their classes give", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto("/lab");
  const track = page.locator("#lab-trace svg:has(> rect)").first();
  await expect(track).toBeVisible();
  expect((await track.boundingBox()).height).toBeCloseTo((await rem(page)) * TRACK_REMS, 1);

  await page.goto("/");
  const spark = page.getByRole("img", { name: SPARKLINE });
  await expect(spark).toBeVisible();
  expect((await spark.boundingBox()).height).toBeCloseTo((await rem(page)) * SPARKLINE_REMS, 1);
});
