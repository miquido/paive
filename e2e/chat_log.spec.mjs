import { expect } from "@playwright/test";
import { HTTP, test, uniqueTitle } from "./fixtures.mjs";

// The chat log of the showcase starts with the source of its earlier messages (three pages of two
// messages each, then the start of the conversation); the lab shows a log with nothing in it yet
// (its empty state) and a closed conversation. The handlers keep nothing: each page starts anew.
const FIRST = "Hello! How can we help?";
const EARLIER = "An earlier message, 1.1.";
const LOADING = "Loading earlier messages";
const LOAD_FAILED = "Couldn't load earlier messages. Scroll up to retry.";
const NEW = /^New messages: \d+$/u;
const GLINT = "pv-glint-star";
const EDGE = 1; // px: what a position kept may be off by, as a scroll position is rounded
const NEW_ABOVE = 16; // px: the button of new messages over the bottom of the log
const LOG_ID = "chat-log";
const PUSHED_LAST = "Replies usually take a minute.";
const ANY = /./u; // an attribute which is there, whatever its value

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

// a message sent which is answered slowly, the reader scrolling up as soon as it is in the log: the
// answer (the reply of the support, seconds later) arrives while the reader is scrolled up
const answeredScrolledUp = async (area, log) => {
  const text = uniqueTitle("slow");
  await area.fill(text);
  await area.press("Enter");
  await expect(log.getByRole("article").filter({ hasText: text }).first()).toBeVisible();
  await scrollTo(log, 0);
  return text;
};

// the answers "one" and "two", each taking its item ("test-gone-<name>") out of the log with a fade
// and adding a message at its end
const FADING = ["one", "two"];
const fadingAnswers = async (page) => {
  for (const name of FADING) {
    await page.route(`**/test-fade-${name}`, (route) =>
      route.fulfill({
        body:
          `<template hx type="partial" hx-target="#test-gone-${name}" ` +
          `hx-swap="delete pvFade:600ms"></template>` +
          `<template hx type="partial" hx-target="#${LOG_ID}" hx-swap="beforeend">` +
          `<article>Faded in ${name}.</article></template>`,
        contentType: "text/html",
      }),
    );
  }
};

// the opacity of the first dot of the loader of earlier messages at the start of its wave
const dotLow = (page) =>
  page
    .locator("[data-chat-earlier] [aria-hidden] > span")
    .first()
    .evaluate((dot) => {
      const [wave] = dot.getAnimations();
      wave.pause();
      wave.currentTime = 0;
      return getComputedStyle(dot).opacity;
    });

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

  // whether the log was a live region as the earlier messages went in
  await log.evaluate((element) => {
    element.addEventListener("htmx:after:swap", () => {
      element.dataset.testLive = element.getAttribute("aria-live") ?? "polite";
    });
  });
  await scrollTo(log, 0);
  await expect.poll(() => requests).toBe(1);
  await expect(log).toHaveAttribute("aria-busy", "true");
  await expect(log.getByText("Loading earlier messages")).toBeVisible();
  const before = await first.evaluate((element) => element.getBoundingClientRect().top);
  release();

  await expect(log.getByText(EARLIER)).toHaveCount(1);
  await expect(log).not.toHaveAttribute("aria-busy", "true");
  // they were not read out as they went in, and the log is live again after
  await expect(log).toHaveAttribute("data-test-live", "off");
  await expect(log).not.toHaveAttribute("aria-live", ANY);
  const after = await first.evaluate((element) => element.getBoundingClientRect().top);
  expect(Math.abs(after - before)).toBeLessThanOrEqual(EDGE);
  // the next page is asked for only when the top is reached again
  expect(requests).toBe(1);
  await scrollTo(log, 0);
  await expect(log.getByText("An earlier message, 2.1.")).toHaveCount(1);
  await expect(log).not.toHaveAttribute("aria-live", ANY);
  // the last page, which brings no loader of its own, leaves the log live too
  await scrollTo(log, 0);
  await expect(log.getByText("This is the start of the conversation.")).toHaveCount(1);
  await expect(log).toHaveAttribute("data-test-live", "off");
  await expect(log).not.toHaveAttribute("aria-live", ANY);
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
    let release = () => undefined;
    const gate = new Promise((resolve) => {
      release = resolve;
    });
    await page.route("**/chat/earlier**", async (route) => {
      requests += 1;
      if (requests === 1) {
        await fail(route);
        return;
      }
      await gate;
      await route.continue();
    });
    const { log } = await open(page);
    await expect(log.getByRole("article").filter({ hasText: FIRST })).toBeVisible();

    await scrollTo(log, 0);
    await expect.poll(() => requests).toBe(1);
    await expect(log).not.toHaveAttribute("aria-busy", "true");
    await expect(log.getByText(EARLIER)).toHaveCount(0);
    // the item says that the load failed, in place of the words of a load
    await expect(log.getByText(LOAD_FAILED)).toBeVisible();
    await expect(log.getByText(LOADING)).toBeHidden();

    await log.evaluate((element) => {
      element.scrollTop = element.scrollHeight;
    });
    await page.waitForTimeout(100);
    await scrollTo(log, 0);
    await expect.poll(() => requests).toBe(2);
    // the next load takes the words of the failure away
    await expect(log.getByText(LOADING)).toBeVisible();
    await expect(log.getByText(LOAD_FAILED)).toBeHidden();
    release();
    await expect(log.getByText(EARLIER)).toHaveCount(1);
    // the loader of the next page starts with no failure
    await expect(log.getByText(LOAD_FAILED)).toBeHidden();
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
  // it is no live part of the log: its showing and its count are not read out
  await expect(log.locator("[data-chat-new]")).toHaveAttribute("aria-live", "off");

  const text = await answeredScrolledUp(area, log);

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
  await expect(log.getByRole("article").filter({ hasText: text }).last()).toBeInViewport();
});

test("a message the reader sends while scrolled up takes the log to its end, uncounted", async ({
  page,
}) => {
  await page.route("**/chat/earlier**", () => undefined);
  const { area, log, newer } = await open(page);
  await expect(log.getByRole("article").filter({ hasText: FIRST })).toBeVisible();
  await scrollTo(log, 0);

  const text = uniqueTitle("Hello");
  await area.fill(text);
  await area.press("Enter");

  await expect(log.getByRole("article").filter({ hasText: text }).first()).toBeInViewport();
  await expect.poll(() => atEnd(log)).toBe(true);
  await expect(newer).toBeHidden();
});

test("a log scrolled to its end by the reader lets the button go", async ({ page }) => {
  await page.route("**/chat/earlier**", () => undefined);
  const { area, log, newer } = await open(page);
  await expect(log.getByRole("article").filter({ hasText: FIRST })).toBeVisible();
  await answeredScrolledUp(area, log);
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

test("the typing dots fade from 60% when motion is reduced", async ({ page }) => {
  await open(page);
  expect(await dotLow(page)).toBe("0.6");
});

test("the glint of an empty state stays still when motion is reduced", async ({ page }) => {
  await page.goto("/lab");
  await expect(page.getByText("Ask support", { exact: true })).toBeVisible();
  expect(await glintOf(page)).toBe("0s");
});

test.describe("with motion", () => {
  test.use({ contextOptions: { reducedMotion: "no-preference" } });

  test("the typing dots fade from 30%", async ({ page }) => {
    await open(page);
    expect(await dotLow(page)).toBe("0.3");
  });

  // two answers, each taking an item out of the log with a fade (which holds its swap) and adding
  // one at its end, the second while the first still fades: each counts its own item once
  test("answers swapped at once count each their own new messages", async ({ page }) => {
    await page.route("**/chat/earlier**", () => undefined);
    await fadingAnswers(page);
    const { log, newer } = await open(page);
    // the last of what the showcase pushes into the log by itself is in
    await expect(log.getByText(PUSHED_LAST)).toBeVisible();
    // and the smooth scroll which followed it is over: until then the log counts as at its end
    await expect
      .poll(() =>
        log.evaluate((element) => performance.now() >= Number(element.dataset.chatArriving ?? 0)),
      )
      .toBe(true);
    await log.evaluate((element, names) => {
      for (const name of names) {
        const item = document.createElement("p");
        item.id = `test-gone-${name}`;
        item.textContent = `Going ${name}.`;
        element.prepend(item);
      }
    }, FADING);
    await scrollTo(log, 0);

    await page.evaluate(async () => {
      const send = (name) =>
        globalThis.htmx.ajax("GET", `/test-fade-${name}`, { swap: "none", target: "body" });
      const first = send("one");
      await new Promise((resolve) => setTimeout(resolve, 150));
      await Promise.all([first, send("two")]);
    });

    await expect(log.getByText("Going", { exact: false })).toHaveCount(0);
    await expect(log.getByText("Faded in", { exact: false })).toHaveCount(2);
    await expect(newer).toHaveText("New messages: 2");
  });

  test("the glint of an empty state plays", async ({ page }) => {
    await page.goto("/lab");
    await expect(page.getByText("Ask support", { exact: true })).toBeVisible();
    expect(await glintOf(page)).toBe("1.4s");
  });
});
