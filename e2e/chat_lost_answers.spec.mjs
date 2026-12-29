import { expect } from "@playwright/test";
import { HTTP } from "./fixtures.mjs";
import { file, holdFiles, names, TIMED_OUT, test, ZONE } from "./uploads.mjs";

// A message whose answer began and broke off: the server may have taken it. The server of these
// tests hands each send of the composer to the test, which answers it (uploads.mjs)
const NOT_SENT = "Not sent. Check the connection and try again.";
const NOT_RECEIVED = "The answer was not received. Check whether the message was sent.";
const NOTHING_SAID = /^\s*$/u;
const TEXT = "hello there";
const FILE = "notes.txt";
const SMALL = 1000; // bytes
const LIMIT = 2000; // ms

const partsOf = (page) => {
  const zone = page.locator("[data-chat-composer]").locator(ZONE);
  return {
    area: page.locator("#pv-message"),
    chips: page.locator("#pv-message-attachments-files").getByRole("listitem"),
    error: page.locator("#pv-message-error"),
    input: zone.locator("input[type=file]"),
    zone,
  };
};

// a message sent, with a file or without, and read whole by the server
const send = async (page, uploads, { files, limit }) => {
  await page.goto(`${uploads.origin}/chat`);
  const parts = partsOf(page);
  if (limit) {
    await parts.area.evaluate(
      (element, timeout) => element.form.setAttribute("hx-config", JSON.stringify({ timeout })),
      limit,
    );
  }
  await page.evaluate(() => {
    globalThis.events = [];
    for (const name of ["htmx:before:response", "htmx:finally:request"]) {
      document.addEventListener(name, () => globalThis.events.push(name));
    }
  });
  await parts.area.fill(TEXT);
  if (files) {
    await holdFiles(parts.zone, [FILE], SMALL);
  }
  await parts.area.press("Enter");
  const sent = await uploads.next();
  await sent.read(1);
  return { ...parts, sent };
};

const reached = (page, name) =>
  expect.poll(() => page.evaluate(() => globalThis.events)).toContain(name);

// the start of the answer, which has reached the page
const begin = async (page, sent, status = HTTP.ok) => {
  sent.begin({ body: '<p id="part">A part of the answer</p>', status });
  await reached(page, "htmx:before:response");
};

for (const files of [false, true]) {
  const held = files ? [FILE] : [];
  const kind = files ? "a message with a file" : "a message";

  for (const { cause, end, limit, status } of [
    { cause: "broke off", end: ({ sent }) => sent.cut() },
    { cause: "took too long to read", end: () => undefined, limit: LIMIT },
    {
      cause: "was a refusal which broke off",
      end: ({ sent }) => sent.cut(),
      status: HTTP.unprocessable,
    },
  ]) {
    test(`${kind} whose answer ${cause} is given back, and told`, async ({ page, uploads }) => {
      page.tolerate(HTTP.unprocessable);
      page.tolerateNetworkFailure();
      page.tolerateError(TIMED_OUT);
      const { area, chips, error, input, sent } = await send(page, uploads, { files, limit });
      await expect(area).toHaveValue("");
      await begin(page, sent, status);
      await end({ sent });

      await expect(error).toHaveText(NOT_RECEIVED);
      await expect(area).toHaveAttribute("aria-invalid", "true");
      await expect(area).toHaveValue(TEXT);
      await expect(area).toBeFocused();
      expect(await names(input)).toEqual(held);
      await expect(chips).toHaveCount(held.length);
      await expect(input).toBeEnabled();
      await expect(page.locator("#part")).toHaveCount(0);

      // sent again it carries the same, and an answer takes the message of the loss away
      await area.evaluate((element) => element.form.removeAttribute("hx-config"));
      await area.press("Enter");
      const again = await uploads.next();
      expect(again.total).toBe(sent.total);
      await again.read(1);
      again.answer({ body: "", status: HTTP.ok });
      await expect(error).toHaveText(NOTHING_SAID);
      await expect(area).not.toHaveAttribute("aria-invalid");
      await expect(area).toHaveValue("");
      expect(await names(input)).toEqual([]);
    });
  }

  test(`${kind} which got no answer at all is told as not sent`, async ({ page, uploads }) => {
    page.tolerateNetworkFailure();
    const { area, error, input, sent } = await send(page, uploads, { files });
    sent.cut();
    await expect(error).toHaveText(NOT_SENT);
    await expect(area).toHaveValue(TEXT);
    expect(await names(input)).toEqual(held);
  });

  test(`${kind} which was cancelled while its answer was read is not told`, async ({
    page,
    uploads,
  }) => {
    // Chromium has htmx log the abort as a failure
    page.tolerateNetworkFailure();
    const { area, error, sent } = await send(page, uploads, { files });
    await begin(page, sent);
    await area.evaluate((element) => element.form.dispatchEvent(new CustomEvent("htmx:abort")));
    await reached(page, "htmx:finally:request");
    await expect(error).toHaveText(NOTHING_SAID);
    await expect(area).not.toHaveAttribute("aria-invalid");
  });
}

test("a message whose answer broke off is not given back to a composer which became another", async ({
  page,
  uploads,
}) => {
  page.tolerateNetworkFailure();
  const { area, error, input, sent } = await send(page, uploads, { files: true });
  await begin(page, sent);
  // as a morph does it: the same elements, another address
  await area.evaluate((element) => element.form.setAttribute("hx-post", "/other/send"));
  sent.cut();
  await reached(page, "htmx:finally:request");
  await expect(error).toHaveText(NOTHING_SAID);
  await expect(area).toHaveValue("");
  expect(await names(input)).toEqual([]);
});

test("a message replaced while its answer was read is not told", async ({ page, uploads }) => {
  // Chromium has htmx log the abort as a failure
  page.tolerateNetworkFailure();
  const { area, error, sent } = await send(page, uploads, { files: true });
  await begin(page, sent);
  await area.evaluate((element) => element.form.setAttribute("hx-sync", "this:replace"));
  await area.fill("the next one");
  await area.press("Enter");
  const newer = await uploads.next();
  await reached(page, "htmx:finally:request");
  await expect(error).toHaveText(NOTHING_SAID);
  await newer.read(1);
  newer.answer({ body: "", status: HTTP.ok });
  await expect(area).toHaveValue("");
  await expect(error).toHaveText(NOTHING_SAID);
});

test("what was typed and attached while the answer was read stays", async ({ page, uploads }) => {
  page.tolerateNetworkFailure();
  const { area, chips, error, input, sent } = await send(page, uploads, { files: true });
  await begin(page, sent);
  await area.fill("the next one");
  await input.setInputFiles(file("next.txt"));
  sent.cut();
  await expect(error).toHaveText(NOT_RECEIVED);
  await expect(area).toHaveValue("the next one");
  expect(await names(input)).toEqual(["next.txt"]);
  await expect(chips).toHaveCount(1);
});
