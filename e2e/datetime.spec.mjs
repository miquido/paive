import { expect } from "@playwright/test";
import { HTTP, scan, test } from "./fixtures.mjs";

// the maintenance of the lab: "Starts", required, within 2026, checked live and with the calendar of
// paive, and "Ends", optional, with the picker of the browser
const LAB = "/lab";
const FORM = "/lab/maintenance";
const CHECK = "/lab/maintenance/start";
const DAY = "2026-03-10";
const CLOCK = "14:30";
const CALENDAR_DAY = "2026-03-11";
const TIME_TOO = "Enter the time too";
const DATE_TOO = "Enter the date too";
const TIME_WIDTH = 110;
const GAP = 8;
const HEIGHT = 32;
const PAUSE = 300;
const DESCRIBED = /\S/u;

const formOf = (page) => page.getByRole("form", { name: "Maintenance" });
const group = (page, label) => formOf(page).getByRole("group", { name: label });
const date = (page, label) => formOf(page).getByLabel(`${label}: date`, { exact: true });
const time = (page, label) => formOf(page).getByLabel(`${label}: time`, { exact: true });
const submit = (page) => formOf(page).getByRole("button", { name: "Plan it" });

const open = async (page, query = "") => {
  await page.goto(`${LAB}${query}`);
  // the script shows the button of the calendar: it is running
  await expect(formOf(page).getByRole("button", { name: "Choose Starts" })).toBeVisible();
};

/** The forms which are sent to an address, from now on. */
const sentTo = (page, path) => {
  const sent = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === path) {
      sent.push(Object.fromEntries(new URLSearchParams(request.postData())));
    }
  });
  return sent;
};

const checked = (page) =>
  page.waitForResponse((response) => new URL(response.url()).pathname === CHECK);

const box = (locator) => locator.evaluate((element) => element.getBoundingClientRect().toJSON());

test("a date and a time are sent and read as one moment", async ({ page }) => {
  await open(page);
  const sent = sentTo(page, FORM);
  await date(page, "Starts").fill(DAY);
  await time(page, "Starts").fill(CLOCK);
  await submit(page).click();
  await expect(formOf(page).locator("..")).toContainText(`Planned from ${DAY} ${CLOCK}`);
  expect(sent).toEqual([
    { "ends-date": "", "ends-time": "", "starts-date": DAY, "starts-time": CLOCK },
  ]);
  await expect(date(page, "Starts")).toHaveValue(DAY);
  await expect(time(page, "Starts")).toHaveValue(CLOCK);
});

test("one half is refused, shown again, and the focus is brought to the other", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable);
  await open(page);
  await time(page, "Starts").fill(CLOCK);
  await date(page, "Ends").fill(DAY);
  await submit(page).click();

  const summary = formOf(page).getByRole("group", { name: "There is a problem" });
  await expect(summary.getByRole("link")).toHaveText([DATE_TOO, TIME_TOO]);
  await expect(date(page, "Starts")).toHaveValue("");
  await expect(time(page, "Starts")).toHaveValue(CLOCK);
  await expect(date(page, "Ends")).toHaveValue(DAY);
  await expect(time(page, "Ends")).toHaveValue("");
  await expect(group(page, "Starts")).toHaveAccessibleDescription(DATE_TOO);
  await expect(group(page, "Ends")).toHaveAccessibleDescription(TIME_TOO);
  // the half which is missing is the invalid one
  await expect(date(page, "Starts")).toHaveAttribute("aria-invalid", "true");
  await expect(time(page, "Starts")).not.toHaveAttribute("aria-invalid");
  await expect(date(page, "Ends")).not.toHaveAttribute("aria-invalid");

  await summary.getByRole("link", { name: TIME_TOO }).click();
  await expect(time(page, "Ends")).toBeFocused();
  await summary.getByRole("link", { name: DATE_TOO }).click();
  await expect(date(page, "Starts")).toBeFocused();
});

test("the label names the two, focuses the date, and each has a name of its own", async ({
  page,
}) => {
  await open(page);
  await expect(group(page, "Starts")).toHaveAccessibleDescription(DESCRIBED);
  await expect(date(page, "Starts")).toHaveAccessibleName("Starts: date");
  await expect(time(page, "Starts")).toHaveAccessibleName("Starts: time");
  await formOf(page).getByText("Ends", { exact: true }).click();
  await expect(date(page, "Ends")).toBeFocused();
});

test("the keyboard goes from the date to the time, and the check waits until both are left", async ({
  page,
}) => {
  await open(page);
  const sent = sentTo(page, CHECK);
  await date(page, "Starts").focus();
  await date(page, "Starts").fill(DAY);
  // through the parts of the date and its button, as many as the browser has
  await expect(async () => {
    await page.keyboard.press("Tab");
    await expect(time(page, "Starts")).toBeFocused({ timeout: 1 });
  }).toPass();
  await page.waitForTimeout(PAUSE);
  expect(sent).toEqual([]);

  const answer = checked(page);
  await date(page, "Ends").focus();
  await answer;
  await expect(group(page, "Starts")).toHaveAccessibleDescription(TIME_TOO);
  await expect(date(page, "Starts")).toHaveValue(DAY);
  await expect(date(page, "Ends")).toBeFocused();

  // nothing changed since: passing through asks nothing
  await time(page, "Starts").focus();
  await date(page, "Ends").focus();
  await page.waitForTimeout(PAUSE);
  expect(sent).toHaveLength(1);

  await time(page, "Starts").fill(CLOCK);
  const cleared = checked(page);
  await date(page, "Ends").focus();
  await cleared;
  await expect(group(page, "Starts")).toHaveAccessibleDescription("Any time in 2026");
  await expect(time(page, "Starts")).toHaveValue(CLOCK);
  expect(sent.at(-1)).toMatchObject({ "starts-date": DAY, "starts-time": CLOCK });
});

test("a day picked in the calendar is not checked before the time was visited", async ({
  page,
}) => {
  await open(page);
  const sent = sentTo(page, CHECK);
  await date(page, "Starts").fill(DAY);
  await formOf(page).getByRole("button", { name: "Choose Starts" }).click();
  await page.locator(`#pv-starts-date-calendar [data-calendar-day="${CALENDAR_DAY}"]`).click();
  await expect(date(page, "Starts")).toHaveValue(CALENDAR_DAY);
  await expect(formOf(page).getByRole("button", { name: "Choose Starts" })).toBeFocused();
  await page.waitForTimeout(PAUSE);
  expect(sent).toEqual([]);
  await time(page, "Starts").fill(CLOCK);
  const answer = checked(page);
  await date(page, "Ends").focus();
  await answer;
  expect(sent).toHaveLength(1);
  expect(sent[0]).toMatchObject({ "starts-date": CALENDAR_DAY, "starts-time": CLOCK });
});

test("a press on nothing in the field is no way out of it, one beside it is", async ({ page }) => {
  await open(page);
  const sent = sentTo(page, CHECK);
  await date(page, "Starts").fill(DAY);
  // the gap between the two, where nothing takes the focus
  const day = await box(date(page, "Starts"));
  await page.mouse.click(day.right + GAP / 2, day.y + HEIGHT / 2);
  await page.waitForTimeout(PAUSE);
  expect(sent).toEqual([]);
  const answer = checked(page);
  await page.getByRole("heading", { name: "Maintenance" }).click();
  await answer;
  expect(sent).toHaveLength(1);
});

test("a form is sent by a press which leaves the field, however fast the check is answered", async ({
  page,
}) => {
  await open(page);
  const checks = sentTo(page, CHECK);
  const forms = sentTo(page, FORM);
  await date(page, "Starts").fill(DAY);
  await time(page, "Starts").fill(CLOCK);
  await submit(page).hover();
  await page.mouse.down();
  // an answer of the check now may move the button from under the pointer
  await page.waitForTimeout(PAUSE);
  expect(checks).toEqual([]);
  await page.mouse.up();
  await expect(formOf(page).locator("..")).toContainText(`Planned from ${DAY} ${CLOCK}`);
  expect(forms).toHaveLength(1);
});

test("a press which became a drag does not hold back the next check", async ({ page }) => {
  await open(page);
  const sent = sentTo(page, CHECK);
  await date(page, "Starts").fill(DAY);
  await time(page, "Starts").focus();
  const link = page.getByRole("link").first();
  await link.dispatchEvent("mousedown");
  await link.dispatchEvent("dragend");
  await expect(time(page, "Starts")).toBeFocused();
  await date(page, "Ends").focus();
  await expect.poll(() => sent).toHaveLength(1);
});

test("a time off the steps can be changed to one of them", async ({ page }) => {
  await open(page);
  const steps = await page.getByLabel("Release: time").evaluate((input) =>
    ["08:07", "08:15"].map((value) => {
      input.value = value;
      return input.validity.valid;
    }),
  );
  expect(steps).toEqual([false, true]);
});

test("what was checked live is unsaved still, and a reset takes it back", async ({ page }) => {
  await open(page);
  const status = formOf(page).locator("[data-unsaved]");
  await date(page, "Starts").fill(DAY);
  await time(page, "Starts").fill(CLOCK);
  const answer = checked(page);
  await date(page, "Ends").focus();
  await answer;
  await expect(date(page, "Starts")).toHaveAttribute("value", "");
  await expect(date(page, "Starts")).toHaveValue(DAY);
  await expect(status).toHaveText("Unsaved changes: 1");
  await formOf(page).getByRole("button", { name: "Reset" }).click();
  await expect(date(page, "Starts")).toHaveValue("");
  await expect(status).toHaveText("");
});

test("a moment is one unsaved change, and a reset takes both halves back", async ({ page }) => {
  await open(page);
  const status = formOf(page).locator("[data-unsaved]");
  await date(page, "Ends").fill(DAY);
  await expect(status).toHaveText("Unsaved changes: 1");
  await time(page, "Ends").fill(CLOCK);
  await expect(status).toHaveText("Unsaved changes: 1");
  await time(page, "Starts").fill(CLOCK);
  await expect(status).toHaveText("Unsaved changes: 2");
  await formOf(page).getByRole("button", { name: "Reset" }).click();
  await expect(status).toHaveText("");
  await expect(date(page, "Ends")).toHaveValue("");
  await expect(time(page, "Ends")).toHaveValue("");
});

for (const width of [1280, 390, 320]) {
  test(`the two stand beside each other in a page ${width} wide`, async ({ page }) => {
    await page.setViewportSize({ height: 800, width });
    await open(page);
    const [day, clock] = [await box(date(page, "Starts")), await box(time(page, "Starts"))];
    expect(clock.y).toBe(day.y);
    expect(clock.x - day.right).toBeCloseTo(GAP);
    expect(clock.width).toBeCloseTo(TIME_WIDTH);
    expect([day.height, clock.height]).toEqual([HEIGHT, HEIGHT]);
    const area = await box(formOf(page));
    expect(clock.right).toBeCloseTo(area.right);
    expect(day.x).toBeCloseTo(area.x);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
  });
}

for (const [name, query] of [
  ["light", ""],
  ["dark", "?theme=dark"],
]) {
  test(`axe finds nothing in a refused moment, ${name}`, async ({ page }) => {
    page.tolerate(HTTP.unprocessable);
    await open(page, query);
    await date(page, "Starts").fill(DAY);
    await submit(page).click();
    await expect(group(page, "Starts")).toHaveAccessibleDescription(TIME_TOO);
    expect(await scan(page, { scope: "#lab-maintenance" })).toEqual([]);
  });
}

test("the half which has the focus is outlined in forced colours", async ({
  browserName,
  page,
}) => {
  test.skip(browserName !== "chromium", "WebKit has no forced colours");
  await page.emulateMedia({ forcedColors: "active" });
  await open(page);
  const outlined = (control) =>
    control.evaluate((element) => {
      const { borderTopStyle, outlineStyle, outlineWidth } = getComputedStyle(element);
      return { borderTopStyle, outlineStyle, outlineWidth };
    });
  await time(page, "Starts").focus();
  for (const [control, style] of [
    [time(page, "Starts"), { outlineStyle: "solid", outlineWidth: "2px" }],
    [date(page, "Starts"), { outlineStyle: "none" }],
  ]) {
    expect(await outlined(control)).toMatchObject({ borderTopStyle: "solid", ...style });
  }
});

test.describe("without the script", () => {
  test.use({ javaScriptEnabled: false });

  test("the two are sent by the browser itself", async ({ page }) => {
    await page.goto(LAB);
    await expect(date(page, "Starts")).toBeVisible();
    await expect(formOf(page).getByRole("button", { name: "Choose Starts" })).toHaveCount(0);
    await date(page, "Starts").fill(DAY);
    await time(page, "Starts").fill(CLOCK);
    // htmx sends the form elsewhere; the browser asks the page with what the form holds
    const [request] = await Promise.all([
      page.waitForRequest((sent) => new URL(sent.url()).searchParams.has("starts-date")),
      submit(page).click(),
    ]);
    const sent = new URL(request.url()).searchParams;
    expect([sent.get("starts-date"), sent.get("starts-time")]).toEqual([DAY, CLOCK]);
  });
});
