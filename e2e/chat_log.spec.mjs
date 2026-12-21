import { expect } from "@playwright/test";
import { HTTP, test, uniqueTitle } from "./fixtures.mjs";

// The chat log of the showcase starts with the source of its earlier messages (three pages of two
// messages each, then the start of the conversation); the lab shows a log with nothing in it yet
// (its empty state) and a closed conversation. The handlers keep nothing: each page starts anew.
const FIRST = "Hello! How can we help?";
const EARLIER = "An earlier message, 1.1.";
const NEW = /^New messages: \d+$/u;
const GLINT = "pv-glint-star";
const EDGE = 1; // px: what a position kept may be off by, as a scroll position is rounded
const NEW_ABOVE = 16; // px: the button of new messages over the bottom of the log

const open = async (page) => {
  await page.goto("/chat");
  const log = page.getByRole("log", { name: "Conversation with support" });
  return {
    area: page.getByRole("textbox", { name: "Your message" }),
    log,
    newer: log.getByRole("button", { name: NEW }),
  };
};

const scrollTo = (log, top) =>
  log.evaluate((element, at) => {
    element.scrollTop = at;
  }, top);

const atEnd = (log) =>
  log.evaluate((element) => element.scrollHeight - element.scrollTop - element.clientHeight <= 2);

// the animation of the star of an empty state: its name and duration
const glintOf = (page) =>
  page.evaluate((name) => {
    for (const element of document.querySelectorAll("#lab-chat svg")) {
      const style = getComputedStyle(element);
      if (style.animationName === name) {
        return style.animationDuration;
      }
    }
    return null;
  }, GLINT);

test("earlier messages load once the top is reached, above what the reader sees", async ({
  page,
}) => {
  let requests = 0;
  let release = () => undefined;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  await page.route("**/chat/earlier**", async (route) => {
    requests += 1;
    await gate;
    await route.continue();
  });
  const { log } = await open(page);
  const first = log.getByRole("article").filter({ hasText: FIRST });
  await expect(first).toBeVisible();
  // the log opens at its end: nothing earlier is asked for
  await page.waitForTimeout(300);
  expect(requests).toBe(0);

  await scrollTo(log, 0);
  await expect.poll(() => requests).toBe(1);
  await expect(log).toHaveAttribute("aria-busy", "true");
  await expect(log.getByText("Loading earlier messages")).toBeVisible();
  const before = await first.evaluate((element) => element.getBoundingClientRect().top);
  release();

  await expect(log.getByText(EARLIER)).toHaveCount(1);
  await expect(log).not.toHaveAttribute("aria-busy", "true");
  const after = await first.evaluate((element) => element.getBoundingClientRect().top);
  expect(Math.abs(after - before)).toBeLessThanOrEqual(EDGE);
  // the next page is asked for only when the top is reached again
  expect(requests).toBe(1);
  await scrollTo(log, 0);
  await expect(log.getByText("An earlier message, 2.1.")).toHaveCount(1);
});

// a load of the earlier messages which failed is tried again when the top is reached again: once
// with no answer, once with an error the server shows by itself (a toast, nothing swapped)
for (const [how, fail] of [
  ["gets no answer", (route) => route.abort("failed")],
  [
    "is refused",
    (route) =>
      route.fulfill({ body: "", headers: { "HX-Reswap": "none" }, status: HTTP.serverError }),
  ],
]) {
  test(`a load of earlier messages which ${how} is tried again at the top`, async ({ page }) => {
    page.tolerateNetworkFailure();
    page.tolerate(HTTP.serverError);
    let requests = 0;
    await page.route("**/chat/earlier**", (route) => {
      requests += 1;
      return requests === 1 ? fail(route) : route.continue();
    });
    const { log } = await open(page);
    await expect(log.getByRole("article").filter({ hasText: FIRST })).toBeVisible();

    await scrollTo(log, 0);
    await expect.poll(() => requests).toBe(1);
    await expect(log).not.toHaveAttribute("aria-busy", "true");
    await expect(log.getByText(EARLIER)).toHaveCount(0);

    await log.evaluate((element) => {
      element.scrollTop = element.scrollHeight;
    });
    await page.waitForTimeout(100);
    await scrollTo(log, 0);
    await expect(log.getByText(EARLIER)).toHaveCount(1);
    expect(requests).toBe(2);
  });
}

test("messages which arrive while the reader is scrolled up are told by a button to the end", async ({
  page,
}) => {
  // the earlier messages never come: the top of the log stays where it is
  await page.route("**/chat/earlier**", () => undefined);
  const { area, log, newer } = await open(page);
  await expect(log.getByRole("article").filter({ hasText: FIRST })).toBeVisible();
  await expect(newer).toBeHidden();

  await scrollTo(log, 0);
  const text = uniqueTitle("Hello");
  await area.fill(text);
  await area.press("Enter");

  await expect(newer).toBeVisible();
  await expect(newer).toHaveText(NEW);
  expect(await atEnd(log)).toBe(false);
  // it floats 16px above the bottom of the log, inside its edge
  const above = await log.evaluate((element) => {
    const bottom = element.getBoundingClientRect().bottom - element.clientTop;
    return bottom - element.querySelector("[data-chat-new]").getBoundingClientRect().bottom;
  });
  expect(Math.abs(above - NEW_ABOVE)).toBeLessThanOrEqual(EDGE);

  await newer.click();
  await expect(log).toBeFocused();
  await expect.poll(() => atEnd(log)).toBe(true);
  await expect(newer).toBeHidden();
  await expect(log.getByRole("article").filter({ hasText: text }).first()).toBeInViewport();
});

test("a log scrolled to its end by the reader lets the button go", async ({ page }) => {
  await page.route("**/chat/earlier**", () => undefined);
  const { area, log, newer } = await open(page);
  await expect(log.getByRole("article").filter({ hasText: FIRST })).toBeVisible();
  await scrollTo(log, 0);
  await area.fill(uniqueTitle("Hello"));
  await area.press("Enter");
  await expect(newer).toBeVisible();

  await log.evaluate((element) => {
    element.scrollTop = element.scrollHeight;
  });
  await expect(newer).toBeHidden();
});

test("Retry gives the focus to the message it sent again", async ({ page }) => {
  const { log } = await open(page);
  const message = log.locator("#chat-unsent");
  await message.getByRole("button", { name: /^Retry /u }).click();

  await expect(message.getByText("Sent", { exact: true })).toBeVisible();
  await expect(message).toBeFocused();
});

test("an empty log shows its empty state, which goes as soon as an item is in it", async ({
  page,
}) => {
  await page.goto("/lab");
  const log = page.getByRole("log", { name: "A new conversation" });
  const title = log.getByText("Ask support");
  await expect(title).toBeVisible();
  await expect(log.getByText("Orders, refunds and deliveries.")).toBeVisible();
  await expect(page.getByText("This conversation is closed.")).toBeVisible();

  await log.evaluate((element) => {
    const item = document.createElement("article");
    item.textContent = "A message.";
    element.append(item);
  });
  await expect(title).toBeHidden();
});

test("the glint of an empty state stays still when motion is reduced", async ({ page }) => {
  await page.goto("/lab");
  await expect(page.getByText("Ask support", { exact: true })).toBeVisible();
  expect(await glintOf(page)).toBe("0s");
});

test.describe("with motion", () => {
  test.use({ contextOptions: { reducedMotion: "no-preference" } });

  test("the glint of an empty state plays", async ({ page }) => {
    await page.goto("/lab");
    await expect(page.getByText("Ask support", { exact: true })).toBeVisible();
    expect(await glintOf(page)).toBe("1.4s");
  });
});
