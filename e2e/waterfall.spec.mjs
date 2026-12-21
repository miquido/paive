import { expect } from "@playwright/test";
import { DESKTOP, PHONE, scan, test } from "./fixtures.mjs";

const TRACE = "A trace";
const CURRENT = "aria-current";

// the control of a row of the trace of the lab: the id is the id of its view and the key of the span
const row = (page, key) => page.locator(`#lab-trace-${key}`);
const panel = (page, name) => page.getByRole("heading", { exact: true, name });

// -- the live trace of the lab: spans appear, run and end, each message the whole waterfall

const LIVE = "#lab-live-trace";
const EVENTS = "/lab/trace/events";
const STREAM = 20_000;
const AFTER_END = 2500;
const ROWS_AT_START = 1;
const ROWS_AT_END = 6;
// the duration of a span which is still running ends with the word of the running state
const RUNNING = /· running$/u;
const ENDED = /^2\.40 s$/u;
// the attributes of the root which make and close the connection
const CONNECTION = ["hx-sse:connect", "hx-sse:close", "hx-swap", "hx-trigger"];

const liveRow = (page, key) => page.locator(`${LIVE}_row-${key}`);
const liveControl = (page, key) => page.locator(`${LIVE}-${key}`);
// the duration a row shows, apart from what it says to assistive technology
const shown = (item) => item.locator("span[aria-hidden=true]:not([role=tooltip])").last();
// only a running span has an open end: the parts of its bar, each cut to its share by a clip
const openEnds = (root) =>
  root
    .locator("rect")
    .evaluateAll((rects) => rects.filter((rect) => getComputedStyle(rect).clipPath !== "none"))
    .then((cut) => cut.length);
// the bar of a running span, as a part of the track
const runningWidth = (item) =>
  item
    .locator('rect[height="37.5%"]')
    .first()
    .getAttribute("width")
    .then((width) => Number.parseFloat(width));
const connectionOf = (root) =>
  root.evaluate(
    (element, names) => names.map((name) => [name, element.getAttribute(name)]),
    CONNECTION,
  );

// a page left before the stream of the live trace ended has WebKit report the cut connection as an
// error: a test which leaves the lab waits for the end
const streamEnded = (page) =>
  expect(shown(liveRow(page, "answer"))).toHaveText(ENDED, { timeout: STREAM });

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
    await streamEnded(page);
  }
});

const SPARKLINE_REMS = 1.75;
// a track is as high as its row
const TRACK_REMS = 2;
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
  await streamEnded(page);

  await page.goto("/");
  const spark = page.getByRole("img", { name: SPARKLINE });
  await expect(spark).toBeVisible();
  expect((await spark.boundingBox()).height).toBeCloseTo((await rem(page)) * SPARKLINE_REMS, 1);
});

test("the live trace grows, its spans end, and the stream closes at the end", async ({ page }) => {
  const requests = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === EVENTS) {
      requests.push(request.url());
    }
  });
  await page.setViewportSize(DESKTOP);
  await page.goto("/lab");
  const trace = page.locator(LIVE);
  const rows = trace.getByRole("listitem");
  await expect(rows).toHaveCount(ROWS_AT_START);
  const root = await trace.elementHandle();
  const connection = await connectionOf(trace);

  // rows appear as their spans start
  await expect.poll(() => rows.count(), { timeout: STREAM }).toBeGreaterThan(ROWS_AT_START);
  // a running bar grows from one message to the next
  const generate = liveRow(page, "generate");
  await expect(shown(generate)).toHaveText(RUNNING, { timeout: STREAM });
  const first = await runningWidth(generate);
  await expect.poll(() => runningWidth(generate), { timeout: STREAM }).toBeGreaterThan(first);
  // then every span ends
  await expect(shown(liveRow(page, "answer"))).toHaveText(ENDED, { timeout: STREAM });
  await expect(rows).toHaveCount(ROWS_AT_END);
  expect(await openEnds(trace)).toBe(0);
  await expect(trace.getByText(RUNNING)).toHaveCount(0);

  // the stream has ended: nothing changes, and it was never opened again
  await page.waitForTimeout(AFTER_END);
  await expect(rows).toHaveCount(ROWS_AT_END);
  expect(await root.evaluate((element) => element.isConnected)).toBe(true);
  expect(await connectionOf(trace)).toEqual(connection);
  expect(connection.every(([, value]) => value !== null)).toBe(true);
  expect(requests).toHaveLength(1);
});

test("a row the reader opened stays open, and the focus stays, through the messages", async ({
  page,
}) => {
  await page.setViewportSize(DESKTOP);
  await page.goto("/lab");
  const answer = liveRow(page, "answer");
  await liveControl(page, "answer").click();
  await expect(answer.locator("details")).toHaveAttribute("open", "");
  const retrieve = liveControl(page, "retrieve");
  await retrieve.focus();
  await expect(retrieve).toBeFocused();
  // still running after both: a message which ends it comes after them
  await expect(shown(answer)).toHaveText(RUNNING);

  await expect(shown(answer)).toHaveText(ENDED, { timeout: STREAM });
  await expect(answer.locator("details")).toHaveAttribute("open", "");
  await expect(page.getByText("Answers a question from the documents it finds.")).toBeVisible();
  await expect(retrieve).toBeFocused();
  // a row which was not opened is closed as the messages have it
  await expect(liveRow(page, "retrieve").locator("details")).not.toHaveAttribute("open", "");
});

// -- the static waterfall of the lab: events, tones, the running word, the narrow screen

const REQUEST = "A request";
const request = (page) => page.getByRole("list", { exact: true, name: REQUEST });
const rowOfLabel = (page, label) =>
  request(page).getByRole("listitem").filter({ hasText: label }).last();
// the width of what is drawn, where a visually hidden text is a pixel
const widthOf = async (locator) => (await locator.boundingBox())?.width ?? 0;

test("the events of a span are a tip on its row and a list in its details", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto("/lab");
  const root = request(page).getByRole("listitem").first();
  await root.locator("summary").first().hover();
  const tip = root.locator("summary").first().locator("[role=tooltip]");
  await expect(tip).toBeVisible();
  await expect(tip).toContainText("request received · 20 ms");
  await expect(tip).toContainText("response sent · 1.22 s");
  // a tip is the description of the row, not another list for assistive technology
  await page.keyboard.press("Escape");
  await expect(tip).toBeHidden();

  // the row opens to the same events
  await root.locator("summary").first().click();
  const list = root.locator("details > div > div").first();
  await expect(list.getByText("Events", { exact: true })).toBeVisible();
  await expect(list.getByRole("listitem").first()).toHaveText("request received · 20 ms");
  await streamEnded(page);
});

test("a row shows a running span with its word, a warning with its icon", async ({ page }) => {
  for (const size of [DESKTOP, PHONE]) {
    await page.setViewportSize(size);
    await page.goto("/lab");
    const running = rowOfLabel(page, "Render");
    const runningWord = running.locator("span[aria-hidden=true] > span").first();
    await expect(runningWord).toBeVisible();
    const box = await running.boundingBox();
    const word = await runningWord.boundingBox();
    expect(word.x + word.width).toBeLessThanOrEqual(box.x + box.width + 1);
    expect(word.y + word.height).toBeLessThanOrEqual(box.y + box.height + 1);

    // the icon of a warning stands before its description, on a narrow screen too: a warning is
    // not told by the colour of its bar alone
    const warning = rowOfLabel(page, "Query the stock");
    const sign = warning.locator("svg").first();
    await expect(sign).toBeVisible();
    expect(await widthOf(warning.locator("svg").nth(1))).toBeGreaterThan(await widthOf(sign));
    // drawn where it is: nothing around it cuts it away
    await warning.scrollIntoViewIfNeeded();
    const drawn = await sign.evaluate((icon) => {
      const box = icon.getBoundingClientRect();
      const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
      return box.width >= 12 && icon.contains(hit);
    });
    expect(drawn).toBe(true);
    await streamEnded(page);
  }
});

test("the bar of a running span fades out at its open end", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto("/lab");
  const bar = rowOfLabel(page, "Render").locator('rect[height="37.5%"]').first();
  await expect(bar).toBeVisible();
  await bar.scrollIntoViewIfNeeded();
  // along the middle of the bar, the one part of it drawn at each place - the others are cut away
  // by their clips, which the pointer does not find either - and how opaque it is: solid along the
  // body, ever fainter over the last 24px
  const shades = await bar.evaluate((first) => {
    const box = first.getBoundingClientRect();
    const middle = box.top + box.height / 2;
    return [2, box.width - 30, box.width - 16, box.width - 7, box.width - 1].map((offset) => {
      const parts = document
        .elementsFromPoint(box.left + offset, middle)
        .filter((element) => element.parentNode === first.parentNode && element.matches("rect"));
      return parts.map((part) => Number(getComputedStyle(part).opacity));
    });
  });
  const [start, body, ...fade] = shades;
  expect(start).toEqual([1]);
  expect(body).toEqual([1]);
  for (const [index, [shade]] of fade.entries()) {
    expect(fade[index]).toHaveLength(1);
    expect(shade).toBeLessThan(index === 0 ? 1 : fade[index - 1][0]);
  }
  await streamEnded(page);
});

test("under the narrow breakpoint the description moves into the details", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await page.goto("/lab");
  // a row without details keeps its description for assistive technology only
  const plain = rowOfLabel(page, "Authorize").getByText("auth", { exact: true });
  expect(await widthOf(plain)).toBeLessThanOrEqual(1);
  // a row with details hides it, and writes it again as the first line of the details
  const opened = rowOfLabel(page, "Load the orders");
  const inRow = opened.locator("summary").getByText("orders", { exact: true });
  const inDetails = opened.locator("details > div > span").first();
  await expect(inRow).toBeHidden();
  await opened.locator("summary").first().click();
  await expect(inDetails).toBeVisible();

  await page.setViewportSize(DESKTOP);
  await expect(inRow).toBeVisible();
  await expect(inDetails).toBeHidden();
  await streamEnded(page);
});
