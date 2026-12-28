import { expect } from "@playwright/test";
import { HTTP, test, uniqueTitle } from "./fixtures.mjs";

const EMPTY = /Write a message first\./u;
const NOT_SENT = /Not sent\. Check the connection and try again\./u;
const HINT = "Text, Markdown, CSV, PDF or images, up to 1 MB each.";
const KEYS = "Enter sends, Shift+Enter adds a line";
const TOO_LONG = /The message is too long\./u;
const YOU = /^You/u;
const BODY_LIMIT = 9000; // above the 8 KiB limit of the body in the showcase

// the page: the log, the composer and the area of its text; the showcase pushes messages into the
// log by itself, so a spec looks only for what it sent
const open = async (page) => {
  await page.goto("/chat");
  return {
    area: page.getByRole("textbox", { name: "Your message" }),
    composer: page.locator("[data-chat-composer]"),
    log: page.getByRole("log", { name: "Conversation with support" }),
  };
};

// the message of the user (its author is "You"), not the reply which quotes it
const sent = (log, text) =>
  log.getByRole("article").filter({ hasText: YOU }).filter({ hasText: text });

// the server refuses every message, as the showcase refuses a blank one
const refuseAll = (page) =>
  page.route("**/chat/send", (route) =>
    route.fulfill({
      body: "Write a message first.",
      contentType: "text/html",
      status: HTTP.unprocessable,
    }),
  );

test("a blank message is not sent, by Send or by Enter: no request leaves", async ({ page }) => {
  let requests = 0;
  await page.route("**/chat/send", (route) => {
    requests += 1;
    return route.continue();
  });
  const { area, composer, log } = await open(page);
  await area.fill("   ");
  await page.getByRole("button", { name: "Send" }).click();
  await area.press("Enter");

  await expect(area).toHaveValue("   ");
  await expect(area).not.toHaveAttribute("aria-invalid", "true");
  await expect(composer.getByText(EMPTY)).toHaveCount(0);
  await expect(log.getByRole("article").filter({ hasText: YOU })).toHaveCount(0);
  expect(requests).toBe(0);
});

test("Send is quiet while the field is empty and turns primary with a text", async ({ page }) => {
  const { area } = await open(page);
  const send = page.getByRole("button", { name: "Send" });
  const fill = () => send.evaluate((element) => getComputedStyle(element).backgroundColor);
  const quiet = await fill();
  await expect(send).toBeEnabled();
  await area.fill("Hello");
  await expect.poll(fill).not.toBe(quiet);
  const primary = await fill();
  const accent = await page.evaluate(() =>
    getComputedStyle(document.documentElement).getPropertyValue("--pv-accent").trim(),
  );
  expect(primary).toBe(
    await page.evaluate((color) => {
      const probe = document.createElement("span");
      probe.style.color = color;
      document.body.append(probe);
      const value = getComputedStyle(probe).color;
      probe.remove();
      return value;
    }, accent),
  );
  // only whitespace is no message: quiet again
  await area.fill("  ");
  await expect.poll(fill).toBe(quiet);
});

test("the keys are told under the field in place of the hint while it holds a text", async ({
  page,
}) => {
  const { area, composer } = await open(page);
  const hint = composer.getByText(HINT);
  const keys = composer.getByText(KEYS);
  await expect(hint).toBeVisible();
  await expect(keys).toBeHidden();
  await area.fill("Hello");
  await expect(keys).toBeVisible();
  await expect(hint).toBeHidden();
  await expect(area).toHaveAccessibleDescription(`${HINT} ${KEYS}`);
  await area.fill("");
  await expect(hint).toBeVisible();
  await expect(keys).toBeHidden();
});

test("a refused message shows its error in the composer, keeps the text and adds nothing", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable);
  await refuseAll(page);
  const { area, composer, log } = await open(page);
  await area.fill("Refused");
  await page.getByRole("button", { name: "Send" }).click();

  await expect(composer.getByText(EMPTY)).toBeVisible();
  await expect(area).toHaveAccessibleDescription(new RegExp(`${EMPTY.source}$`, "u"));
  await expect(area).toHaveAttribute("aria-invalid", "true");
  await expect(area).toHaveValue("Refused");
  await expect(area).toBeFocused();
  // the error replaces the hints under the field
  await expect(composer.getByText(HINT)).toBeHidden();
  await expect(composer.getByText(KEYS)).toBeHidden();
  await expect(log.getByText(EMPTY)).toHaveCount(0);
  await expect(log.getByRole("article").filter({ hasText: YOU })).toHaveCount(0);
});

test("a good message after a refused one is appended, clears the area and the error", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable);
  await refuseAll(page);
  const { area, composer, log } = await open(page);
  await area.fill("Refused");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(area).toHaveAttribute("aria-invalid", "true");
  await page.unrouteAll();

  const text = uniqueTitle("Ping");
  await area.fill(text);
  await page.getByRole("button", { name: "Send" }).click();

  await expect(sent(log, text)).toBeVisible();
  await expect(area).toHaveValue("");
  await expect(area).not.toHaveAttribute("aria-invalid", "true");
  await expect(composer.getByText(EMPTY)).toHaveCount(0);
  await expect(area).toHaveAccessibleDescription(`${HINT} ${KEYS}`);
  await expect(area).toBeFocused();
});

test("a message refused as too large shows the error and is put back", async ({ page }) => {
  page.tolerate(HTTP.tooLarge);
  const { area, composer, log } = await open(page);
  const long = "x".repeat(BODY_LIMIT);
  await area.fill(long);
  await page.getByRole("button", { name: "Send" }).click();

  await expect(composer.getByText(TOO_LONG)).toBeVisible();
  await expect(area).toHaveAttribute("aria-invalid", "true");
  await expect(area).toHaveValue(long);
  const caret = await area.evaluate((element) => [element.selectionStart, element.selectionEnd]);
  expect(caret).toEqual([long.length, long.length]);
  await expect(area).toBeFocused();
  await expect(log.getByText(TOO_LONG)).toHaveCount(0);
});

test("text typed while a refusal is on its way is kept", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  let release = () => undefined;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  await page.route("**/chat/send", async (route) => {
    await gate;
    await route.fulfill({
      body: "Write a message first.",
      contentType: "text/html",
      status: HTTP.unprocessable,
    });
  });
  const { area, composer } = await open(page);
  await area.fill("Refused");
  await page.getByRole("button", { name: "Send" }).click();
  // the area was cleared when the request was built; the answer is held back
  await expect(area).toHaveValue("");
  await area.fill("typed meanwhile");
  release();

  await expect(composer.getByText(EMPTY)).toBeVisible();
  await expect(area).toHaveValue("typed meanwhile");
  await expect(area).toHaveAttribute("aria-invalid", "true");
});

test("a server failure shows its error in the composer, puts the text back and adds nothing", async ({
  page,
}) => {
  page.tolerate(HTTP.serverError);
  await page.route("**/chat/send", (route) =>
    route.fulfill({ body: "Try again later.", contentType: "text/html", status: HTTP.serverError }),
  );
  const { area, composer, log } = await open(page);
  await area.fill("hello there");
  await page.getByRole("button", { name: "Send" }).click();

  await expect(composer.getByText("Try again later.")).toBeVisible();
  await expect(area).toHaveAccessibleDescription(/Try again later\./u);
  await expect(area).toHaveAttribute("aria-invalid", "true");
  await expect(area).toHaveValue("hello there");
  await expect(area).toBeFocused();
  await expect(log.getByText("Try again later.")).toHaveCount(0);
  await expect(log.getByRole("article").filter({ hasText: YOU })).toHaveCount(0);
});

test("a request which gets no answer says it was not sent and puts the text back", async ({
  page,
}) => {
  page.tolerateNetworkFailure();
  let failing = true;
  await page.route("**/chat/send", (route) => (failing ? route.abort("failed") : route.continue()));
  const { area, composer, log } = await open(page);
  await area.fill("hello there");
  await page.getByRole("button", { name: "Send" }).click();

  await expect(composer.getByText(NOT_SENT)).toBeVisible();
  await expect(area).toHaveAttribute("aria-invalid", "true");
  await expect(area).toHaveAccessibleDescription(new RegExp(`${NOT_SENT.source}$`, "u"));
  await expect(area).toHaveValue("hello there");
  await expect(area).toBeFocused();
  await expect(log.getByRole("article").filter({ hasText: YOU })).toHaveCount(0);

  // the next send which is answered clears it
  failing = false;
  await area.press("Enter");
  await expect(sent(log, "hello there")).toBeVisible();
  await expect(composer.getByText(NOT_SENT)).toHaveCount(0);
  await expect(area).not.toHaveAttribute("aria-invalid", "true");
});

// the composer became the one of another conversation while the send was on its way (as a morph
// does it: the same elements, another id or address)
for (const [how, become] of [
  ["by its id", (area) => area.evaluate((element) => element.setAttribute("id", "other-message"))],
  [
    "by its address",
    (area) => area.evaluate((element) => element.form.setAttribute("hx-post", "/other/send")),
  ],
]) {
  test(`a send which failed is not put back into a composer which became another ${how}`, async ({
    page,
  }) => {
    page.tolerateNetworkFailure();
    let release = () => undefined;
    const gate = new Promise((resolve) => {
      release = resolve;
    });
    await page.route("**/chat/send", async (route) => {
      await gate;
      await route.abort("failed");
    });
    const { area, composer } = await open(page);
    // the end of the request, after the listeners of the composer
    await composer.evaluate((form) => {
      document.addEventListener("htmx:finally:request", () => {
        form.dataset.testEnded = "";
      });
    });
    await area.fill("hello there");
    await area.press("Enter");
    await expect(area).toHaveValue("");

    await become(area);
    release();

    // the area, which its label no longer finds by another id
    const text = composer.locator("textarea");
    await expect(composer).toHaveAttribute("data-test-ended", "");
    await expect(text).toHaveValue("");
    await expect(composer.getByText(NOT_SENT)).toHaveCount(0);
    await expect(text).not.toHaveAttribute("aria-invalid", "true");
  });
}

test("a refusal with no message to show does not leave the area marked invalid", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable, HTTP.badRequest);
  let empty = false;
  await page.route("**/chat/send", (route) =>
    route.fulfill(
      empty
        ? { body: "", contentType: "text/html", status: HTTP.badRequest }
        : { body: "Write a message first.", contentType: "text/html", status: HTTP.unprocessable },
    ),
  );
  const { area, composer } = await open(page);
  await area.fill("Refused");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(area).toHaveAttribute("aria-invalid", "true");

  empty = true;
  await area.fill("hello there");
  await page.getByRole("button", { name: "Send" }).click();

  await expect(area).toHaveValue("hello there");
  await expect(area).not.toHaveAttribute("aria-invalid", "true");
  await expect(composer.getByText(EMPTY)).toHaveCount(0);
});

test("a step with details opens on click and the pushed announcements still arrive", async ({
  page,
}) => {
  const { log } = await open(page);
  const step = log.locator("details").filter({ hasText: "Looked up your order" });
  await expect(step).not.toHaveAttribute("open", "");
  await expect(step.getByText("Items")).toBeHidden();
  await step.getByText("Looked up your order").click();

  await expect(step).toHaveAttribute("open", "");
  await expect(step.getByText("Items")).toBeVisible();
  await expect(log.getByText("Checked the delivery status")).toBeVisible();
  await expect(log.getByText("Earlier messages were archived.")).toBeVisible();
  await expect(log.getByText("Replies usually take a minute.")).toBeVisible();
});

test("a message sent while one is on its way is not sent and stays in the area", async ({
  page,
}) => {
  const bodies = [];
  let release = () => undefined;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  await page.route("**/chat/send", async (route) => {
    bodies.push(route.request().postData() ?? "");
    await gate;
    await route.continue();
  });
  const { area, log } = await open(page);
  const first = uniqueTitle("First");
  await area.fill(first);
  await area.press("Enter");
  await expect.poll(() => bodies.length).toBe(1);
  await expect(area).toHaveValue("");

  const second = uniqueTitle("Second");
  await area.fill(second);
  await area.press("Enter");
  await page.getByRole("button", { name: "Send" }).click();
  release();

  await expect(sent(log, first)).toBeVisible();
  await expect(area).toHaveValue(second);
  expect(bodies).toHaveLength(1);
  expect(bodies[0]).toContain(first);
});

test("a text the browser puts back in the composer counts as a message", async ({ page }) => {
  // WebKit logs the stream of the page which is left
  page.tolerateNetworkFailure();
  const { area, composer } = await open(page);
  const text = uniqueTitle("Draft");
  await area.fill(text);
  await page.goto("/tasks");
  await page.goBack();
  await expect(area).toHaveValue(text);
  await expect(composer).toHaveAttribute("data-chat-filled");
});
