import { expect } from "@playwright/test";
import { test, uniqueTitle } from "./fixtures.mjs";

// The composer of the showcase is answered by an event stream (ui.chat_stream): the message sent,
// a step of the work, then the reply growing in place. A message with "slow" in it is answered
// slowly, long enough to press Stop; one with "fail" breaks after the reply has begun, one with
// "broken" before anything is answered, one with "late" waits before it answers.
const YOU = /^You/u;
const ENDED = "Press Stop to end it early";
const NEAR_END = 2;
// the end texts of an item, whole: the finished reply says "marked as stopped" in its words
const STOPPED = /^Stopped$/u;
const INTERRUPTED = /^Interrupted$/u;
const QUIET = 1000; // ms after Stop in which no more of the reply may arrive

const open = async (page) => {
  await page.goto("/chat");
  const log = page.getByRole("log", { name: "Conversation with support" });
  return {
    area: page.getByRole("textbox", { name: "Your message" }),
    log,
    // each test opens the page anew: the items of the one or two replies it asks for
    reply: log.locator('article[id^="chat-reply-"]'),
    send: page.getByRole("button", { name: "Send" }),
    step: log.locator('details[id^="chat-step-"]'),
    stop: page.getByRole("button", { name: "Stop" }),
  };
};

const sent = (log, text) =>
  log.getByRole("article").filter({ hasText: YOU }).filter({ hasText: text });

// the ids the page holds more than once
const repeatedIds = (page) =>
  page.evaluate(() => {
    const ids = [...document.querySelectorAll("[id]")].map((element) => element.id);
    return ids.filter((id, index) => ids.indexOf(id) !== index);
  });

test("a reply grows in place, its step goes from pending to done, no id is repeated", async ({
  page,
}) => {
  const { area, log, reply, step, stop } = await open(page);
  const text = uniqueTitle("slow hello");
  await area.fill(text);
  await area.press("Enter");

  await expect(step.getByText("In progress…")).toBeVisible();
  await expect(step).toHaveAttribute("aria-busy", "true");
  await expect(reply).toHaveCount(1);
  await expect(reply).toHaveAttribute("aria-busy", "true");
  // the element the reply began as is the one which grows: it is morphed, never added again
  // (a property of the element: a morph takes away an attribute the server does not write)
  await reply.evaluate((element) => {
    element.pvFirstSeen = true;
  });
  await expect(step.getByText("Done")).toBeVisible();
  await expect(step).not.toHaveAttribute("aria-busy");
  await expect(reply).toContainText("We read 3 help articles");
  await stop.click();

  await expect(reply).toHaveCount(1);
  expect(await reply.evaluate((element) => element.pvFirstSeen)).toBe(true);
  await expect(sent(log, text)).toHaveCount(1);
  expect(await repeatedIds(page)).toEqual([]);
});

test("a reply which is not stopped ends done, once, and the log follows its end", async ({
  page,
}) => {
  const { area, log, reply, send, stop } = await open(page);
  for (const prefix of ["Hello", "Again"]) {
    const text = uniqueTitle(prefix);
    await area.fill(text);
    await send.click();
    await expect(reply.last()).toContainText(ENDED);
    await expect(sent(log, text)).toHaveCount(1);
  }

  await expect(reply).toHaveCount(2);
  for (const each of await reply.all()) {
    await expect(each).not.toHaveAttribute("aria-busy");
    await expect(each.getByText(STOPPED)).toBeHidden();
    await expect(each.getByText(INTERRUPTED)).toBeHidden();
  }
  await expect(stop).toBeHidden();
  await expect(send).toBeVisible();
  expect(await repeatedIds(page)).toEqual([]);
  const gap = await log.evaluate((element) => [
    element.scrollHeight > element.clientHeight,
    element.scrollHeight - element.scrollTop - element.clientHeight,
  ]);
  expect(gap[0]).toBe(true);
  expect(gap[1]).toBeLessThanOrEqual(NEAR_END);
});

test("Stop is shown only while the reply streams and ends it as stopped", async ({ page }) => {
  const { area, reply, send, stop } = await open(page);
  await expect(stop).toBeHidden();
  await expect(send).toBeVisible();
  await area.fill(uniqueTitle("slow stop"));
  await send.click();

  await expect(stop).toBeVisible();
  await expect(send).toBeHidden();
  await expect(reply).toHaveAttribute("aria-busy", "true");
  await stop.click();

  await expect(reply.getByText(STOPPED)).toBeVisible();
  await expect(reply.getByText(INTERRUPTED)).toBeHidden();
  await expect(reply).not.toHaveAttribute("aria-busy");
  await expect(reply).not.toHaveAttribute("data-chat-pending");
  await expect(reply.getByText("Typing…")).toHaveCount(0);
  await expect(stop).toBeHidden();
  await expect(send).toBeVisible();
  // the focus was on Stop, which is hidden: it is back in the area
  await expect(area).toBeFocused();
  const text = await reply.textContent();
  await page.waitForTimeout(QUIET);
  // nothing more arrives
  await expect(reply).toHaveText(text);
});

test("text typed while a reply streams is kept and Enter does not send it", async ({ page }) => {
  const { area, log, stop } = await open(page);
  await area.fill(uniqueTitle("slow typing"));
  await area.press("Enter");
  await expect(stop).toBeVisible();
  await expect(area).toBeFocused();

  const next = uniqueTitle("Next");
  await area.pressSequentially(next);
  await area.press("Enter");
  await expect(area).toHaveValue(next);
  await stop.click();

  // the item still pending - the step or the reply, by how long the typing took - is stopped
  await expect(log.getByText(STOPPED)).toBeVisible();
  await expect(area).toHaveValue(next);
  await expect(sent(log, next)).toHaveCount(0);
  // once the stream is over, Enter sends again
  await area.press("Enter");
  await expect(sent(log, next)).toHaveCount(1);
  await expect(area).toHaveValue("");
});

test("a reply which breaks shows it was interrupted, with no error in the page", async ({
  page,
}) => {
  const { area, log, reply, send, stop } = await open(page);
  const text = uniqueTitle("fail");
  await area.fill(text);
  await send.click();

  await expect(reply.getByText(INTERRUPTED)).toBeVisible();
  await expect(reply.getByText(STOPPED)).toBeHidden();
  await expect(reply).not.toHaveAttribute("aria-busy");
  await expect(sent(log, text)).toHaveCount(1);
  await expect(stop).toBeHidden();
  await expect(send).toBeVisible();
  await expect(area).not.toHaveAttribute("aria-invalid", "true");
});

test("an answer which breaks before its first item says so and gives the text back", async ({
  page,
}) => {
  const { area, log, send, stop } = await open(page);
  const text = uniqueTitle("broken");
  await area.fill(text);
  await send.click();

  await expect(log.getByText(INTERRUPTED)).toBeVisible();
  await expect(sent(log, text)).toHaveCount(0);
  await expect(area).toHaveValue(text);
  await expect(area).toBeFocused();
  await expect(stop).toBeHidden();
  await expect(send).toBeVisible();
});

test("Stop before the first item gives the text back", async ({ page }) => {
  const { area, log, send, stop } = await open(page);
  const text = uniqueTitle("late");
  await area.fill(text);
  await send.click();

  await expect(stop).toBeVisible();
  await stop.click();

  await expect(area).toHaveValue(text);
  await expect(stop).toBeHidden();
  await expect(send).toBeVisible();
  await expect(sent(log, text)).toHaveCount(0);
});

test("a step the reader opened stays open while it is morphed", async ({ page }) => {
  const { area, step, stop } = await open(page);
  await area.fill(uniqueTitle("slow details"));
  await area.press("Enter");

  await expect(step.getByText("In progress…")).toBeVisible();
  await step.locator("summary").click();
  await expect(step).toHaveAttribute("open", "");
  await expect(step.getByText("Articles read")).toBeVisible();
  // morphed while pending, then done: the server never writes it open
  await expect(step.getByText("Done")).toBeVisible();
  await expect(step).toHaveAttribute("open", "");
  await expect(step.getByText("Articles read")).toBeVisible();
  await stop.click();
  await expect(stop).toBeHidden();
  await expect(step).toHaveAttribute("open", "");
});
