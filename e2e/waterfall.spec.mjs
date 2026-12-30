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
// the bar of a running span, as a part of the track: after the tick of its start
const runningWidth = (item) =>
  item
    .locator('rect[height="37.5%"]')
    .nth(1)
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
  const events = page.getByRole("list", { exact: true, name: "Events" });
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
test("the name and the description of a row stand on one line", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto("/lab");
  const trace = page.locator("#lab-trace");
  await expect(trace).toBeVisible();
  const offsets = await trace.evaluate((root) => {
    // the baseline of a text: the bottom of an empty inline box put beside it
    const baselineOf = (element) => {
      const probe = document.createElement("i");
      probe.style.display = "inline-block";
      element.append(probe);
      const { bottom } = probe.getBoundingClientRect();
      probe.remove();
      return bottom;
    };
    // the rows with an icon before the description
    return [...root.querySelectorAll("li span:has(> svg) + span[title]")].map((words) => {
      const name = words.parentElement.parentElement.querySelector("span[title]");
      return Math.abs(baselineOf(name) - baselineOf(words));
    });
  });
  expect(offsets.length).toBeGreaterThan(0);
  expect(Math.max(...offsets)).toBeLessThan(0.5);
});

test("a name starts 20px into its row, after the place of a chevron, and a pressed row is quiet", async ({
  page,
}) => {
  await page.setViewportSize(DESKTOP);
  await page.goto("/lab");
  const control = row(page, "a1");
  const [name, within] = await Promise.all([
    control.locator("span[title]").first().boundingBox(),
    control.boundingBox(),
  ]);
  const indent = await control
    .locator(":scope > span")
    .first()
    .evaluate((cell) => Number.parseFloat(getComputedStyle(cell).paddingInlineStart));
  // 8px of the row, 16px of the chevron and 4px
  expect(name.x - within.x - indent).toBeCloseTo(28, 0);
  await control.hover();
  await page.mouse.down();
  const alpha = await control.evaluate((element) => {
    const probe = document.createElement("canvas").getContext("2d");
    probe.fillStyle = getComputedStyle(element).backgroundColor;
    probe.fillRect(0, 0, 1, 1);
    return probe.getImageData(0, 0, 1, 1).data[3] / 255;
  });
  await page.mouse.up();
  expect(alpha).toBeCloseTo(0.06, 2);
  await streamEnded(page);
});

test("the marks of the scale stand at the gridlines of the track", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto("/lab");
  const trace = page.locator("#lab-trace");
  await expect(trace).toBeVisible();
  const marks = await trace.evaluate((root) => {
    const track = root.querySelector("li svg:has(> rect)").getBoundingClientRect();
    const scale = [...root.querySelectorAll("div[aria-hidden=true] > div > span")];
    // the first text starts at its gridline, the last ends at it, the others are centred on theirs
    const places = [0, 0.5, 0.5, 0.5, 1];
    return scale.map((mark, index) => {
      const range = document.createRange();
      range.selectNodeContents(mark);
      const text = range.getBoundingClientRect();
      const gridline = track.left + (track.width * index) / (scale.length - 1);
      return Math.abs(text.left + text.width * places[index] - gridline);
    });
  });
  expect(marks).toHaveLength(5);
  expect(Math.max(...marks)).toBeLessThan(1);
});

test("the marks of the scale never touch, however narrow the track is", async ({ page }) => {
  await page.goto("/lab");
  const trace = page.locator("#lab-trace");
  const tracks = [];
  for (const width of [320, 390, 640, 700, 768, 900, 1024, 1440]) {
    await page.setViewportSize({ height: 900, width });
    const { gaps, track } = await trace.evaluate((root) => {
      const shown = [...root.querySelectorAll("div[aria-hidden=true] > div > span")].filter(
        (mark, index, all) =>
          index === 0 || index === all.length - 1 || mark.getBoundingClientRect().width > 0,
      );
      const boxes = shown.map((mark) => {
        const range = document.createRange();
        range.selectNodeContents(mark);
        return range.getBoundingClientRect();
      });
      return {
        gaps: boxes.slice(1).map((box, index) => box.left - boxes[index].right),
        track: root.querySelector("li svg:has(> rect)").getBoundingClientRect().width,
      };
    });
    expect(Math.min(...gaps)).toBeGreaterThan(4);
    tracks.push([track, gaps.length]);
  }
  // the inner marks go with the width of the track, whatever the one of the screen
  expect(tracks.at(-1)[1]).toBe(4);
  expect(tracks.filter(([track]) => track < 256).every(([, gaps]) => gaps === 1)).toBe(true);
});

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
  // the stream starts once the test has seen the trace as the page has it: a slow machine looks at
  // the page only after the first messages
  const seen = Promise.withResolvers();
  await page.route(
    ({ pathname }) => pathname === EVENTS,
    async (route) => {
      await seen.promise;
      await route.continue();
    },
  );
  await page.setViewportSize(DESKTOP);
  await page.goto("/lab");
  const trace = page.locator(LIVE);
  const rows = trace.getByRole("listitem");
  await expect(rows).toHaveCount(ROWS_AT_START);
  const root = await trace.elementHandle();
  const connection = await connectionOf(trace);
  seen.resolve();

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

// the bar of a running span: the rect after the tick of its start
const barOf = (page) => rowOfLabel(page, "Render").locator('rect[height="37.5%"]').nth(1);
const FADE = 24;
const STEP = 3;
const STEPS = 8;
const RGBA = 4;

test("the bar of a running span fades out at its open end", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto("/lab");
  const bar = barOf(page);
  await expect(bar).toBeVisible();
  await bar.scrollIntoViewIfNeeded();
  // along the middle of the bar, the parts of it drawn at each place - the others are cut away by
  // their clips, which the pointer does not find either - and how opaque they are together: solid
  // along the body, ever fainter over the last 24px, a ninth less with each step
  const shades = await bar.evaluate(
    (first, [length, width, count]) => {
      const box = first.getBoundingClientRect();
      const middle = box.top + box.height / 2;
      const at = (offset) =>
        document
          .elementsFromPoint(box.left + offset, middle)
          .filter((element) => element.parentNode === first.parentNode && element.matches("rect"))
          .reduce((left, part) => left * (1 - Number(getComputedStyle(part).opacity)), 1);
      return [
        1 - at(box.width - length - width),
        ...Array.from(
          { length: count },
          (_, index) => 1 - at(box.width - length + index * width + width / 2),
        ),
      ];
    },
    [FADE, STEP, STEPS],
  );
  const [body, ...fade] = shades;
  expect(body).toBe(1);
  for (const [index, shade] of fade.entries()) {
    expect(shade).toBeCloseTo(1 - (index + 1) / (STEPS + 1), 1);
  }
  await streamEnded(page);
});

// the colour of the pixels along the middle of the bar, from the screenshot of it
const lightness = (page, box) =>
  page
    .screenshot({
      clip: { height: 1, width: box.width, x: box.x, y: Math.floor(box.y + box.height / 2) },
    })
    .then((png) =>
      page.evaluate(
        async ([base64, stride]) => {
          const bytes = Uint8Array.from(atob(base64), (char) => char.charCodeAt(0));
          const image = await createImageBitmap(new Blob([bytes], { type: "image/png" }));
          const canvas = new OffscreenCanvas(image.width, image.height);
          const context = canvas.getContext("2d");
          context.drawImage(image, 0, 0);
          const { data } = context.getImageData(0, 0, image.width, 1);
          return Array.from(
            { length: image.width },
            (_, x) => data[x * stride] + data[x * stride + 1] + data[x * stride + 2],
          );
        },
        [png.toString("base64"), RGBA],
      ),
    );

// a screenshot in WebKit toggles a style sheet to take the animations in sync, which the policy of
// the page refuses: the page of this test is one of a context which does not apply the policy
test("the fade of a running bar has no seam: it only gets lighter to its end", async ({
  baseURL: base,
  browser,
}) => {
  const context = await browser.newContext({
    ["baseURL"]: base,
    ["bypassCSP"]: true,
    viewport: DESKTOP,
  });
  try {
    const page = await context.newPage();
    await page.goto("/lab");
    const bar = barOf(page);
    await expect(bar).toBeVisible();
    await bar.scrollIntoViewIfNeeded();
    const pixels = await lightness(page, await bar.boundingBox());
    // from where the bar is whole (its first pixel is the antialiased edge of its start) to its
    // end: a seam is a place lighter than the pixel after it - the edges of two steps which met at
    // a fractional pixel, each covering part of it, show the surface between them
    const whole = pixels.indexOf(Math.min(...pixels));
    for (let index = whole + 1; index < pixels.length; index += 1) {
      expect(pixels[index], `pixel ${index} of ${pixels.join(" ")}`).toBeGreaterThanOrEqual(
        pixels[index - 1],
      );
    }
    expect(pixels.at(-1)).toBeGreaterThan(pixels[whole]);
  } finally {
    await context.close();
  }
});

test("under the narrow breakpoint the description moves into the details", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await page.goto("/lab");
  // a row without details keeps its description for assistive technology only
  const plain = rowOfLabel(page, "Authorize").getByText("auth", { exact: true }).locator("..");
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

// -- the narrow screens: 320px is the width the reflow rule of WCAG names

const SMALL = { height: 800, width: 320 };
const SMALL_PHONE = { height: 800, width: 360 };
const ROW = 32;
const ROWS = 8;
const controlOf = (item) =>
  item.locator(":scope > details > summary, :scope > button, :scope > div").first();

test("on a phone every row keeps its 32px, the running word under the time within them", async ({
  page,
}) => {
  for (const size of [SMALL, SMALL_PHONE]) {
    await page.setViewportSize(size);
    await page.goto("/lab");
    const rows = request(page).getByRole("listitem");
    await expect(rows).toHaveCount(ROWS);
    for (const item of await rows.all()) {
      expect((await controlOf(item).boundingBox()).height).toBe(ROW);
    }

    // the word of a running span stands under its time, both in the height of the row
    const duration = controlOf(rowOfLabel(page, "Render")).locator(":scope > span").nth(1);
    expect(await duration.evaluate((cell) => cell.scrollHeight <= cell.clientHeight)).toBe(true);
    await streamEnded(page);
  }
});

test("a description without an icon takes no room of the row on a phone", async ({ page }) => {
  await page.setViewportSize(SMALL);
  await page.goto("/lab");
  // with no details its box is taken out of the line, where it is still read; with details, off
  const plain = rowOfLabel(page, "Authorize").getByText("auth", { exact: true }).locator("..");
  expect(await plain.evaluate((box) => getComputedStyle(box).position)).toBe("absolute");
  const opened = rowOfLabel(page, "Load the orders")
    .locator("summary")
    .getByText("orders", { exact: true });
  expect(await opened.locator("..").evaluate((box) => getComputedStyle(box).display)).toBe("none");
  await streamEnded(page);
});

test("a deep name keeps its width on a phone", async ({ page }) => {
  await page.setViewportSize(SMALL);
  await page.goto("/lab");
  // the third level of the nesting: its name is not cut though the column is a few rems wide
  const name = request(page).locator('span[title="Query"]');
  await expect(name).toBeVisible();
  expect(await name.evaluate((label) => label.scrollWidth <= label.clientWidth)).toBe(true);
  await streamEnded(page);
});

test("the events of a span fit a phone without scrolling sideways", async ({ page }) => {
  for (const size of [SMALL, SMALL_PHONE]) {
    await page.setViewportSize(size);
    await page.goto("/lab");
    await row(page, "d1").click();
    const events = page.getByRole("list", { exact: true, name: "Events" });
    await expect(events.getByText("first.token")).toBeVisible();
    const scrolling = await page.locator("#lab-span").evaluate(
      (card) =>
        [card, ...card.querySelectorAll("*")].filter((element) => {
          const { overflowX } = getComputedStyle(element);
          return (
            (overflowX === "auto" || overflowX === "scroll") &&
            element.scrollWidth > element.clientWidth
          );
        }).length,
    );
    expect(scrolling).toBe(0);
    await streamEnded(page);
  }
});

test("the dashboard stacks its two sections on a phone", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await page.goto("/");
  const progress = await page.getByRole("heading", { exact: true, name: "Progress" }).boundingBox();
  const newest = await page.getByRole("heading", { exact: true, name: "Newest" }).boundingBox();
  expect(newest.x).toBe(progress.x);
  expect(newest.y).toBeGreaterThan(progress.y);
});

test("the open details of a row are indented from the start of it in either direction", async ({
  page,
}) => {
  await page.setViewportSize(DESKTOP);
  await page.goto("/lab");
  const details = page.locator("details").filter({ hasText: "SELECT * FROM orders" }).first();
  await details.locator("summary").first().click();
  const insets = (dir) =>
    details.evaluate((element, direction) => {
      document.documentElement.dir = direction;
      const content = element.lastElementChild.getBoundingClientRect();
      const { left, right } = element.getBoundingClientRect();
      return [content.left - left, right - content.right].map(Math.round);
    }, dir);
  expect(await insets("ltr")).toEqual([60, 8]);
  expect(await insets("rtl")).toEqual([8, 60]);
});
