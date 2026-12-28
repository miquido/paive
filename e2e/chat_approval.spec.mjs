import { expect } from "@playwright/test";
import { test, uniqueTitle } from "./fixtures.mjs";

// The chat page of the showcase holds a message which failed, with Retry, and a step waiting for
// the reader to approve a refund; a message with "refund" in it is answered by a step which a
// stream morphs into such a question. Each page shown has its own refund step, whose first choice
// holds.
const UNSENT = "Is a refund possible for order 1042?";
const CARET = "2px";
// a message whose quote in a slow reply adds lines at each change: words too long to share a line
const LONG_WORDS = 24;
const LONG = `slow refund ${"incomprehensibilities".repeat(2)} `.concat(
  `${"incomprehensibilities".repeat(2)} `.repeat(LONG_WORDS),
);
const HOLD = 250; // ms a button is held

const open = async (page) => {
  await page.goto("/chat");
  const log = page.getByRole("log", { name: "Conversation with support" });
  return {
    area: page.getByRole("textbox", { name: "Your message" }),
    log,
    refund: log.locator('details[id^="chat-refund-page-"]'),
    reply: log.locator('article[id^="chat-reply-"]'),
  };
};

// the caret after the last block of a bubble: the width of its border, or none
const caretOf = (bubble) =>
  bubble.evaluate((element) => {
    const blocks = element.querySelectorAll("p, li");
    const last = blocks.item(blocks.length - 1) ?? element;
    const after = getComputedStyle(last, "::after");
    return after.content === "none" ? null : after.borderInlineStartWidth;
  });

test("Retry is read with its message and sends it again", async ({ page }) => {
  const { log } = await open(page);
  const message = log.locator("#chat-unsent");
  const retry = message.getByRole("button", { name: `Retry ${UNSENT}` });
  await expect(retry).toHaveAccessibleName(`Retry ${UNSENT}`);
  await expect(message.getByText("Failed · not sent")).toBeVisible();

  await retry.click();

  await expect(message.getByText("Sent", { exact: true })).toBeVisible();
  await expect(message.getByRole("button")).toHaveCount(0);
});

for (const [choice, said] of [
  ["Approve", "Approved"],
  ["Reject", "Rejected"],
]) {
  test(`a step waiting for approval is open, and ${choice} gives the focus to its summary`, async ({
    page,
  }) => {
    const { refund } = await open(page);
    await expect(refund).toHaveAttribute("open", "");
    await expect(refund.getByText("Waiting for you")).toBeVisible();
    await expect(refund.getByText("Support wants to refund 8.50")).toBeVisible();

    const button = refund.getByRole("button", { exact: true, name: choice });
    await button.focus();
    await button.press("Enter");

    await expect(refund.getByText(said, { exact: true })).toBeVisible();
    await expect(refund.getByRole("button")).toHaveCount(0);
    await expect(refund).not.toHaveAttribute("data-chat-approval");
    await expect(refund.locator(":scope > summary")).toBeFocused();
  });
}

test("a step a stream morphs into an approval opens, and its choice is answered", async ({
  page,
}) => {
  const { area, log } = await open(page);
  await area.fill(uniqueTitle("a refund"));
  await area.press("Enter");

  // written closed while pending, morphed into the question: open, though the reader left it shut
  const step = log.locator('details[id^="chat-refund-"]:not([id^="chat-refund-page-"])');
  await expect(step).toHaveAttribute("data-chat-approval", "");
  await expect(step).toHaveAttribute("open", "");
  const approve = step.getByRole("button", { exact: true, name: "Approve" });
  await expect(approve).toBeVisible();

  await approve.click();

  await expect(step.getByText("Approved", { exact: true })).toBeVisible();
  await expect(step.locator(":scope > summary")).toBeFocused();
});

test("a choice held while the reply streams is answered, and the log catches up after", async ({
  page,
}) => {
  const { area, log, reply } = await open(page);
  await area.fill(uniqueTitle(LONG));
  await area.press("Enter");
  const step = log.locator('details[id^="chat-refund-"]:not([id^="chat-refund-page-"])');
  const approve = step.getByRole("button", { exact: true, name: "Approve" });
  await expect(reply).toHaveAttribute("aria-busy", "true");
  const place = () =>
    log.evaluate((element) => ({
      below: element.scrollHeight - element.scrollTop - element.clientHeight,
      height: element.scrollHeight,
      top: element.scrollTop,
    }));

  await approve.hover();
  const { height: buttonHeight } = await approve.boundingBox();
  await page.mouse.down();
  const pressed = await place();
  expect(pressed.below).toBeLessThanOrEqual(2);
  await page.waitForTimeout(HOLD);
  // the reply grew under the pressed button, by more than would move it from under the pointer
  await expect
    .poll(async () => (await place()).height - pressed.height)
    .toBeGreaterThan(buttonHeight);
  const held = await place();
  await page.mouse.up();

  await expect(step.getByText("Approved", { exact: true })).toBeVisible();
  expect(held.top).toBe(pressed.top);
  await expect.poll(async () => (await place()).below).toBeLessThanOrEqual(2);
  await expect(reply).toHaveAttribute("aria-busy", "true");
});

test("a reply which is still written ends in a caret, which goes when it is done", async ({
  page,
}) => {
  const { area, log, reply } = await open(page);
  await area.fill(uniqueTitle("slow caret"));
  await area.press("Enter");

  const bubble = reply.locator(":scope > div").nth(1);
  await expect(reply).toHaveAttribute("aria-busy", "true");
  await expect(reply).toContainText("You said");
  expect(await caretOf(bubble)).toBe(CARET);

  await expect(reply).not.toHaveAttribute("aria-busy", { timeout: 15_000 });
  expect(await caretOf(bubble)).toBeNull();

  // code in a bubble stands on the surface, over the rules of markdown, and a block of it wraps
  const looks = await bubble.evaluate((element) => {
    const prose = element.firstElementChild;
    const paragraph = document.createElement("p");
    paragraph.append(document.createElement("code"));
    const block = document.createElement("pre");
    block.textContent = "x";
    prose.append(paragraph, block);
    const code = getComputedStyle(paragraph.firstElementChild);
    const pre = getComputedStyle(block);
    return {
      code: code.backgroundColor,
      pre: pre.backgroundColor,
      wrap: pre.whiteSpace,
    };
  });
  const surface = await log.evaluate((element) => getComputedStyle(element).backgroundColor);
  expect(looks).toEqual({ code: surface, pre: surface, wrap: "pre-wrap" });
});

test("only the first choice of an approval is sent while its answer is on its way", async ({
  page,
}) => {
  const choices = [];
  let release = () => undefined;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  await page.route("**/chat/refund/**", async (route) => {
    choices.push(new URL(route.request().url()).pathname.split("/").pop());
    await gate;
    await route.continue();
  });
  const { refund } = await open(page);
  await refund.getByRole("button", { exact: true, name: "Approve" }).click();
  await expect.poll(() => choices.length).toBe(1);
  await refund.getByRole("button", { exact: true, name: "Reject" }).click();
  release();

  await expect(refund.getByText("Approved", { exact: true })).toBeVisible();
  expect(choices).toEqual(["approve"]);
});
