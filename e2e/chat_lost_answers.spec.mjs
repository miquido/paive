import { expect } from "@playwright/test";
import {
  CHAT_END,
  CHAT_INTERRUPTED,
  CHAT_OWN,
  CHAT_PENDING,
  DROP_ZONE_CANCEL,
  DROP_ZONE_PART,
  STREAM_END,
} from "../client/hooks.js";
import { HTTP } from "./fixtures.mjs";
import { file, holdFiles, names, TIMED_OUT, test, ZONE } from "./uploads.mjs";

// A message whose answer began and broke off: the server may have taken it. The server of these
// tests hands each send of the composer to the test, which answers it (uploads.mjs), also with an
// event stream. A failed message is given back whole or not at all, whatever it failed by
const NOT_SENT = "Not sent. Check the connection and try again.";
const NOT_RECEIVED = "The answer was not received. Check whether the message was sent.";
const NOTHING_SAID = /^\s*$/u;
const TEXT = "hello there";
const FILE = "notes.txt";
const SMALL = 1000; // bytes
const LIMIT = 2000; // ms
// as htmx logs a stream which broke off
const BROKE_OFF = /^htmx: htmx:sse:error/u;
const TYPED = "the next one";
const ATTACHED = "next.txt";
// what a stream sends: its opening, the reader's own message, a reply being written and a whole one
const OPENED = ":\n\n";
const DONE = `event: ${STREAM_END}\ndata: \n\n`;
const placed = (html) => `data: ${html}\n\n`;
const OWN = placed(`<article id="own" data-${CHAT_OWN}>Mine</article>`);
const PARTLY = placed(
  `<article id="reply" data-${CHAT_PENDING}>Half<p hidden data-${CHAT_END}="${CHAT_INTERRUPTED}">Interrupted</p></article>`,
);
const REPLY = placed('<article id="reply">Whole</article>');
const UNNAMED = placed("<article>Whole</article>");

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
const send = async (page, uploads, { files, limit, text = TEXT }) => {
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
    for (const name of [
      "htmx:before:response",
      "htmx:finally:request",
      "htmx:sse:after:connection",
    ]) {
      document.addEventListener(name, () => globalThis.events.push(name));
    }
  });
  await parts.area.fill(text);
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

// an answer which is an event stream: opened, with what it sent shown
const stream = async (page, sent, items) => {
  sent.stream(OPENED + items.join(""));
  await reached(page, "htmx:sse:after:connection");
  await expect(
    page.getByRole("log").locator("article", { hasText: /Mine|Half|Whole/u }),
  ).toHaveCount(items.filter((item) => item !== DONE).length);
};

const abort = (area) =>
  area.evaluate((element) => element.form.dispatchEvent(new CustomEvent("htmx:abort")));

const stop = ({ page }) => page.getByRole("button", { name: "Stop" }).click();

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

for (const files of [false, true]) {
  const held = files ? [FILE] : [];
  const kind = files ? "a message with a file" : "a message";

  for (const { cause, end = ({ sent }) => sent.cut(), given, items } of [
    { cause: "broke off before any message", given: true, items: [] },
    { cause: "broke off after the reader's own message", given: false, items: [OWN] },
    {
      cause: "was ended by something between, without its last event,",
      end: ({ sent }) => sent.end(),
      given: false,
      items: [OWN],
    },
  ]) {
    test(`${kind} whose stream ${cause} is told`, async ({ page, uploads }) => {
      page.tolerateNetworkFailure();
      page.tolerateError(BROKE_OFF);
      const { area, chips, error, input, sent } = await send(page, uploads, { files });
      await stream(page, sent, items);
      await expect(error).toHaveText(NOTHING_SAID);
      await end({ sent });

      await expect(error).toHaveText(NOT_RECEIVED);
      await expect(area).toHaveAttribute("aria-invalid", "true");
      await expect(area).toHaveValue(given ? TEXT : "");
      await expect(area).toBeFocused();
      expect(await names(input)).toEqual(given ? held : []);
      await expect(chips).toHaveCount(given ? held.length : 0);
      await expect(page.getByRole("button", { name: "Stop" })).toBeHidden();
    });
  }

  for (const { cause, end = ({ sent }) => sent.cut(), given = false, items, shown } of [
    { cause: "broke off in a reply", items: [OWN, PARTLY], shown: "Interrupted" },
    { cause: "broke off after a whole reply", items: [OWN, REPLY], shown: "Whole" },
    { cause: "broke off after a reply without an id", items: [OWN, UNNAMED], shown: "Whole" },
    {
      cause: "ended after the reader's own message",
      end: ({ sent }) => sent.end(),
      items: [OWN, DONE],
      shown: "Mine",
    },
    { cause: "ended with no message", end: ({ sent }) => sent.end(), given: true, items: [DONE] },
    { cause: "was stopped before any message", end: stop, given: true, items: [] },
    {
      cause: "was stopped after the reader's own message",
      end: stop,
      items: [OWN],
      shown: "Mine",
    },
    {
      cause: "was cancelled after the reader's own message",
      end: ({ area }) => abort(area),
      items: [OWN],
      shown: "Mine",
    },
  ]) {
    test(`${kind} whose stream ${cause} is not told as lost`, async ({ page, uploads }) => {
      page.tolerateNetworkFailure();
      page.tolerateError(BROKE_OFF);
      const { area, error, input, sent } = await send(page, uploads, { files });
      await stream(page, sent, items);
      await end({ area, page, sent });
      await reached(page, "htmx:finally:request");

      await expect(error).toHaveText(NOTHING_SAID);
      await expect(area).not.toHaveAttribute("aria-invalid");
      await expect(area).toHaveValue(given ? TEXT : "");
      expect(await names(input)).toEqual(given ? held : []);
      if (shown) {
        await expect(page.getByRole("log").getByText(shown, { exact: true })).toBeVisible();
      }
    });
  }
}

test("a message replaced while its answer streamed is not told", async ({ page, uploads }) => {
  page.tolerateNetworkFailure();
  const { area, error, sent } = await send(page, uploads, { files: true });
  await stream(page, sent, [OWN]);
  await area.evaluate((element) => element.form.setAttribute("hx-sync", "this:replace"));
  await area.fill(TYPED);
  // Enter sends nothing while an answer streams: sent by the script of an application
  await area.evaluate((element) => element.form.requestSubmit());
  const newer = await uploads.next();
  await reached(page, "htmx:finally:request");
  await expect(error).toHaveText(NOTHING_SAID);
  await newer.read(1);
  newer.answer({ body: "", status: HTTP.ok });
  await expect(area).toHaveValue("");
  await expect(error).toHaveText(NOTHING_SAID);
});

// every way a send fails: how far its answer came before the composer is written in, and its end
const FAILURES = [
  {
    answered: false,
    before: () => undefined,
    cause: "got no answer",
    end: ({ sent }) => sent.cut(),
    said: NOT_SENT,
  },
  {
    answered: false,
    before: () => undefined,
    cause: "was refused",
    end: ({ sent }) => sent.answer({ body: "Not now.", status: HTTP.unprocessable }),
    said: "Not now.",
  },
  {
    answered: true,
    before: ({ page, sent }) => begin(page, sent),
    cause: "had its answer broken off",
    end: ({ sent }) => sent.cut(),
    said: NOT_RECEIVED,
  },
  {
    answered: true,
    before: ({ page, sent }) => stream(page, sent, []),
    cause: "had a stream which placed nothing",
    end: ({ sent }) => {
      sent.stream(DONE);
      sent.end();
    },
    said: NOTHING_SAID,
  },
  {
    answered: false,
    before: () => undefined,
    cause: "was cancelled",
    end: ({ zone }) => zone.locator(`[data-${DROP_ZONE_PART}="${DROP_ZONE_CANCEL}"]`).click(),
    said: NOTHING_SAID,
  },
];

for (const { answered, before, cause, end, said } of FAILURES) {
  const fail = async (page, uploads, { meanwhile = () => undefined, text } = {}) => {
    page.tolerate(HTTP.unprocessable);
    page.tolerateNetworkFailure();
    const parts = await send(page, uploads, { files: true, text });
    await before({ page, ...parts });
    await meanwhile(parts);
    await end({ page, ...parts });
    await reached(page, "htmx:finally:request");
    await expect(parts.error).toHaveText(said);
    return parts;
  };

  test(`the file of a message which ${cause} does not join what was typed meanwhile`, async ({
    page,
    uploads,
  }) => {
    const { area, chips, input } = await fail(page, uploads, {
      meanwhile: (parts) => parts.area.fill(TYPED),
    });
    await expect(chips).toHaveCount(0);
    expect(await names(input)).toEqual([]);
    await expect(input).toBeEnabled();
    await expect(area).toHaveValue(TYPED);
    await expect(area).toBeFocused();
  });

  test(`files alone which ${cause} are given back to an empty composer`, async ({
    page,
    uploads,
  }) => {
    const { area, chips, input } = await fail(page, uploads, { text: "" });
    await expect(chips).toHaveCount(1);
    expect(await names(input)).toEqual([FILE]);
    await expect(input).toBeEnabled();
    await expect(area).toHaveValue("");
  });

  // before an answer the composer takes no file
  if (answered) {
    test(`a message which ${cause} does not join a file attached meanwhile`, async ({
      page,
      uploads,
    }) => {
      const { area, chips, input } = await fail(page, uploads, {
        meanwhile: (parts) => parts.input.setInputFiles(file(ATTACHED)),
      });
      await expect(area).toHaveValue("");
      await expect(chips).toHaveCount(1);
      expect(await names(input)).toEqual([ATTACHED]);
    });
  }
}

test("the files of a message with no answer leave a composer which became another", async ({
  page,
  uploads,
}) => {
  page.tolerateNetworkFailure();
  const { area, chips, error, input, sent } = await send(page, uploads, { files: true });
  await area.evaluate((element) => element.form.setAttribute("hx-post", "/other/send"));
  sent.cut();
  await reached(page, "htmx:finally:request");
  await expect(chips).toHaveCount(0);
  expect(await names(input)).toEqual([]);
  await expect(area).toHaveValue("");
  await expect(error).toHaveText(NOTHING_SAID);
});
