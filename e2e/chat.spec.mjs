import { expect } from "@playwright/test";
import { HTTP, test, uniqueTitle } from "./fixtures.mjs";

const EMPTY = /Write a message first\./u;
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

test("a refused message shows its error in the composer, keeps the text and adds nothing", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable);
  const { area, composer, log } = await open(page);
  await area.fill("   ");
  await page.getByRole("button", { name: "Send" }).click();

  await expect(composer.getByText(EMPTY)).toBeVisible();
  await expect(area).toHaveAccessibleDescription(EMPTY);
  await expect(area).toHaveAttribute("aria-invalid", "true");
  await expect(area).toHaveValue("   ");
  await expect(area).toBeFocused();
  await expect(log.getByText(EMPTY)).toHaveCount(0);
  await expect(log.getByRole("article").filter({ hasText: YOU })).toHaveCount(0);
});

test("a good message after a refused one is appended, clears the area and the error", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable);
  const { area, composer, log } = await open(page);
  await area.fill(" ");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(area).toHaveAttribute("aria-invalid", "true");

  const text = uniqueTitle("Ping");
  await area.fill(text);
  await page.getByRole("button", { name: "Send" }).click();

  await expect(sent(log, text)).toBeVisible();
  await expect(area).toHaveValue("");
  await expect(area).not.toHaveAttribute("aria-invalid", "true");
  await expect(composer.getByText(EMPTY)).toHaveCount(0);
  await expect(area).toHaveAccessibleDescription(/^Enter sends, Shift\+Enter adds a line\.$/u);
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
    await route.continue();
  });
  const { area, composer } = await open(page);
  await area.fill("  ");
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

test("a request which gets no answer puts the text back and marks nothing", async ({ page }) => {
  page.tolerateNetworkFailure();
  await page.route("**/chat/send", (route) => route.abort("failed"));
  const { area, log } = await open(page);
  await area.fill("hello there");
  await page.getByRole("button", { name: "Send" }).click();

  await expect(area).toHaveValue("hello there");
  await expect(area).not.toHaveAttribute("aria-invalid", "true");
  await expect(area).toBeFocused();
  await expect(log.getByRole("article").filter({ hasText: YOU })).toHaveCount(0);
});

test("a refusal with no message to show does not leave the area marked invalid", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable, HTTP.badRequest);
  let empty = false;
  await page.route("**/chat/send", (route) =>
    empty
      ? route.fulfill({ body: "", contentType: "text/html", status: HTTP.badRequest })
      : route.continue(),
  );
  const { area, composer } = await open(page);
  await area.fill(" ");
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
