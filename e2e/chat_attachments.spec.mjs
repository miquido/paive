import { expect } from "@playwright/test";
import { HTTP, scan, uniqueTitle } from "./fixtures.mjs";
import {
  advance,
  atLeast,
  cancelOf,
  contrastOf,
  drawnOf,
  drop,
  file,
  holdFiles,
  measureOf,
  names,
  STAGE,
  sendMessage,
  test,
  ZONE,
} from "./uploads.mjs";

// The composer of the showcase takes three files of 100 kB at most, of a few types
// (ChatAttachments); the server shows the files of a sent message as chips. A message with
// "broken" in it fails before anything is answered, one with "slow" is answered slowly.
const FIXTURE = "e2e/upload-fixture.txt";
const FIXTURE_NAME = "upload-fixture.txt";
const NOT_TAKEN = /not a type of file/u;
const TOO_LARGE = /larger than 1 MB/u;
const TOO_MANY = /the limit is 3/u;
const NO_MESSAGE = /^\s*$/u;
const BYTES = /\d+ byte/u;
const YOU = /^You/u;
const ENDED = "Press Stop to end it early";
const OVER_THE_LIMIT = 1_000_001; // bytes: one above the limit of a file in the showcase
const ALONE = /^alone\.txt\s*11 byte$/u;
const REPLY = 'article[id^="chat-reply-"]';
const AT_THE_CHAT = /\/chat$/u;
const SLOW_REPLY = 60_000; // ms: a slow reply takes about fifteen seconds
const TEXT = "text/plain";
const PUT_BACK = "one.txt and two.txt attached";
const HALF_UP = 1150; // bytes: 1.15 kB, which is 1.2 rounded half up
const SIZES = ["7 byte", "1,2 kB"];
const ALMOST_A_MEGABYTE = 999_950; // bytes: 999.95 kB, which is a megabyte rounded half up

const open = async (page) => {
  await page.goto("/chat");
  const composer = page.locator("[data-chat-composer]");
  return {
    // where the files added are told, other than by a choice in the dialog
    added: composer.getByRole("status"),
    area: page.getByRole("textbox", { name: "Your message" }),
    chips: page.locator("#pv-message-attachments-files"),
    composer,
    error: page.locator("#pv-message-attachments-error"),
    input: page.getByLabel("Attach files"),
    log: page.getByRole("log", { name: "Conversation with support" }),
  };
};

// the message of the user (its author is "You") which carries the file `name`
const sentWith = (log, name) =>
  log.getByRole("article").filter({ hasText: YOU }).filter({ hasText: name });

// files pasted in an element of the composer, as the browser gives them, with a text too, when one is given, as cells copied from a spreadsheet are (text and a
// picture); true when the script took the paste for itself (cancelled it)
const paste = (target, files, plain = "") =>
  target.evaluate(
    (element, [given, text]) => {
      const transfer = new DataTransfer();
      for (const { name, text: content, type } of given) {
        transfer.items.add(new File([content], name, { type }));
      }
      if (text !== "") {
        transfer.setData("text/plain", text);
      }
      // a paste event made in the page carries no clipboard of its own in every browser
      const event = new Event("paste", { bubbles: true, cancelable: true });
      Object.defineProperty(event, "clipboardData", { value: transfer });
      return !element.dispatchEvent(event);
    },
    [files, plain],
  );

test("a file chosen is a chip with its name and size, and its button removes it", async ({
  page,
}) => {
  const { chips, input } = await open(page);
  await expect(chips).toBeHidden();
  await input.setInputFiles(FIXTURE);

  const chip = chips.getByRole("listitem");
  await expect(chip).toHaveCount(1);
  await expect(chip).toContainText(FIXTURE_NAME);
  await expect(chip).toContainText(BYTES);
  // the chip clips nothing, so the focus ring of its button is drawn whole
  expect(await chip.evaluate((element) => getComputedStyle(element).overflow)).toBe("visible");
  await chips.getByRole("button", { name: `Remove ${FIXTURE_NAME}` }).click();
  await expect(chips).toBeHidden();
  expect(await names(input)).toEqual([]);
  await expect(input).toBeFocused();
});

test("a file too large, one of a wrong type and one too many are refused and told", async ({
  page,
}) => {
  const { chips, error, input } = await open(page);
  await input.setInputFiles([file("huge.txt", "x".repeat(OVER_THE_LIMIT))]);
  await expect(error).toHaveText(TOO_LARGE);
  await expect(error).toHaveAttribute("role", "alert");
  await expect(input).toHaveAttribute("aria-invalid", "true");
  await expect(input).toHaveAccessibleDescription(TOO_LARGE);
  await expect(chips).toBeHidden();

  await input.setInputFiles([
    { buffer: Buffer.from("x"), mimeType: "application/x-msdownload", name: "run.exe" },
  ]);
  await expect(error).toHaveText(NOT_TAKEN);

  await input.setInputFiles(["a", "b", "c", "d"].map((name) => file(`${name}.txt`)));
  await expect(error).toHaveText(TOO_MANY);
  await expect(chips.getByRole("listitem")).toHaveCount(3);

  // a choice which is all valid clears the message
  await chips.getByRole("button", { name: "Remove a.txt" }).click();
  await expect(error).toHaveText(NO_MESSAGE);
  await expect(input).not.toHaveAttribute("aria-invalid");
});

test("a text with a file is sent, the chips appear on the message and leave the composer", async ({
  page,
}) => {
  const { area, chips, input, log } = await open(page);
  const text = uniqueTitle("With a file");
  await area.fill(text);
  await input.setInputFiles(FIXTURE);
  await page.getByRole("button", { name: "Send" }).click();

  const sent = sentWith(log, text);
  await expect(sent).toHaveCount(1);
  await expect(sent.getByRole("listitem")).toContainText(FIXTURE_NAME);
  await expect(sent.getByRole("listitem")).toContainText(BYTES);
  // the showcase keeps no file: a chip of a sent message has nothing to save
  await expect(sent.getByRole("link")).toHaveCount(0);
  await expect(chips).toBeHidden();
  expect(await names(input)).toEqual([]);
  await expect(area).toHaveValue("");
  await expect(area).toBeFocused();
});

test("Enter sends a message of files alone, which has chips and no text", async ({ page }) => {
  const { area, chips, input, log } = await open(page);
  await input.setInputFiles([file("alone.txt", "just a file")]);
  await area.press("Enter");

  const sent = sentWith(log, "alone.txt");
  await expect(sent).toHaveCount(1);
  await expect(sent.getByRole("listitem")).toHaveText(ALONE);
  await expect(chips).toBeHidden();
  await expect(log.locator(REPLY)).toContainText(ENDED);
  // without files Enter sends no blank message
  await area.press("Enter");
  await expect(log.getByRole("article").filter({ hasText: YOU })).toHaveCount(1);
});

test("a file shows the same size held and sent, in the words and marks of the server", async ({
  page,
}) => {
  // the Polish page has the default words of a size and its own marks: what the browser would
  // write there differs ("7 B"), and so would its rounding of a half ("1,1 kB")
  await page.goto("/chat?lang=pl");
  const chips = page.locator("#pv-message-attachments-files");
  const log = page.getByRole("log");
  const sizes = (list) => list.locator("li > span:nth-of-type(2)");
  await page
    .locator("#pv-message-attachments")
    .setInputFiles([file("small.txt", "7 bytes"), file("half.txt", "x".repeat(HALF_UP))]);
  await expect(sizes(chips)).toHaveText(SIZES);

  await page.locator("#pv-message").press("Enter");
  const sent = sentWith(log, "half.txt");
  await expect(sent).toHaveCount(1);
  await expect(sizes(sent)).toHaveText(SIZES);
});

test("a size which rounds to a megabyte is one, held and sent", async ({ page }) => {
  await page.goto("/chat");
  const chips = page.locator("#pv-message-attachments-files");
  const log = page.getByRole("log");
  const sizes = (list) => list.locator("li > span:nth-of-type(2)");
  await page
    .locator("#pv-message-attachments")
    .setInputFiles([file("almost.txt", "x".repeat(ALMOST_A_MEGABYTE))]);
  await expect(sizes(chips)).toHaveText(["1 MB"]);

  await page.locator("#pv-message").press("Enter");
  const sent = sentWith(log, "almost.txt");
  await expect(sent).toHaveCount(1);
  await expect(sizes(sent)).toHaveText(["1 MB"]);
});

test("a send which placed nothing, or was refused, puts the text and the files back", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable);
  const { added, area, chips, input, log } = await open(page);
  const text = uniqueTitle("broken");
  await area.fill(text);
  await input.setInputFiles([file("one.txt"), file("two.txt")]);
  await area.press("Enter");

  // the answer streamed nothing of the message: the log says it was interrupted
  await expect(log.getByText("Interrupted")).toBeVisible();
  await expect(area).toHaveValue(text);
  await expect(chips.getByRole("listitem")).toHaveCount(2);
  expect(await names(input)).toEqual(["one.txt", "two.txt"]);
  // the files put back are told, as they come back without a choice of the user
  await expect(added).toHaveText(PUT_BACK);

  await page.route("**/chat/send", (route) =>
    route.fulfill({ body: "Not now.", contentType: "text/html", status: HTTP.unprocessable }),
  );
  await area.fill("");
  await area.press("Enter");
  await expect(page.getByText("Not now.")).toBeVisible();
  await expect(chips.getByRole("listitem")).toHaveCount(2);
  expect(await names(input)).toEqual(["one.txt", "two.txt"]);
  await expect(sentWith(log, "one.txt")).toHaveCount(0);
});

test("files on their way are chips marked Uploading, and their cancel gives the message back", async ({
  page,
}) => {
  const requests = [];
  await page.route("**/chat/send", (route) => {
    // held back until the test ends: the request is in flight until it is cancelled
    requests.push(route);
  });
  const { area, chips, input, log } = await open(page);
  const text = uniqueTitle("Cancelled");
  await area.fill(text);
  await input.setInputFiles([file("one.txt"), file("two.txt")]);
  await area.press("Enter");

  const items = chips.getByRole("listitem");
  await expect(items).toHaveCount(2);
  await expect(items.first().getByText("Uploading")).toBeVisible();
  await expect(items.first().locator("[data-loader]").last()).toBeVisible();
  await expect(area).toHaveValue("");
  // the field takes no other file while these are on their way
  await expect(input).toBeDisabled();

  await items.first().getByRole("button", { name: "Cancel upload one.txt" }).click();
  await expect(area).toHaveValue(text);
  await expect(items).toHaveCount(2);
  await expect(items.first().getByText("Uploading")).toBeHidden();
  await expect(items.first().getByRole("button", { name: "Remove one.txt" })).toBeFocused();
  await expect(input).toBeEnabled();
  expect(await names(input)).toEqual(["one.txt", "two.txt"]);
  await expect(sentWith(log, "one.txt")).toHaveCount(0);
  expect(requests).toHaveLength(1);
});

test("files on their way are kept as chips and come back when the send fails", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  let release = () => undefined;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  await page.route("**/chat/send", async (route) => {
    await gate;
    await route.fulfill({ body: "Not now.", contentType: "text/html", status: HTTP.unprocessable });
  });
  const { chips, input, area } = await open(page);
  await input.setInputFiles([file("sent.txt")]);
  await area.press("Enter");
  await expect(chips.getByRole("listitem").getByText("Uploading")).toBeVisible();
  release();

  await expect(page.getByText("Not now.")).toBeVisible();
  await expect(chips.getByRole("listitem")).toHaveCount(1);
  await expect(chips.getByRole("listitem").getByText("Uploading")).toBeHidden();
  expect(await names(input)).toEqual(["sent.txt"]);
});

test("a refused file is a red chip with one word of its cause, and the reason under the field", async ({
  page,
}) => {
  const { composer, error, input } = await open(page);
  await input.setInputFiles([
    { buffer: Buffer.from("x"), mimeType: "application/x-thing", name: "odd.xyz" },
  ]);
  const refused = page.locator("#pv-message-attachments-refused").getByRole("listitem");
  await expect(refused).toHaveCount(1);
  await expect(refused).toContainText("odd.xyz");
  await expect(refused).toContainText("Not supported");
  await expect(refused).not.toContainText(NOT_TAKEN);
  // the error icon first, in the colour of the edge
  const [icon, edge] = await refused.evaluate((element) => [
    element.firstElementChild.matches("svg:has(circle)")
      ? getComputedStyle(element.firstElementChild).color
      : null,
    getComputedStyle(element).borderTopColor,
  ]);
  expect(icon).toBe(edge);
  await expect(error).toHaveText(NOT_TAKEN);
  await expect(composer.getByText(NOT_TAKEN)).toBeVisible();

  await input.setInputFiles([file("huge.txt", "x".repeat(OVER_THE_LIMIT))]);
  await expect(refused).toContainText(["Too large"]);
  await input.setInputFiles(["a", "b", "c", "d"].map((name) => file(`${name}.txt`)));
  await expect(refused).toContainText(["Too many"]);
  await expect(error).toHaveText(TOO_MANY);
});

test("files dropped on the composer or pasted in its text are held and told", async ({ page }) => {
  const { added, area, chips, composer, input } = await open(page);
  await expect(added).toHaveText(NO_MESSAGE);
  await drop(area, [{ name: "dropped.txt", text: "dropped", type: TEXT }]);
  await expect(chips.getByRole("listitem")).toHaveCount(1);
  await expect(composer.locator("[data-dragging]")).toHaveCount(0);
  await expect(added).toHaveText("dropped.txt attached");

  expect(await paste(area, [{ name: "pasted.txt", text: "pasted", type: TEXT }])).toBe(true);
  await expect(chips.getByRole("listitem")).toHaveCount(2);
  expect(await names(input)).toEqual(["dropped.txt", "pasted.txt"]);
  // only the file added is told, not the ones held before
  await expect(added).toHaveText("pasted.txt attached");
  // a paste of files writes nothing in the text
  await expect(area).toHaveValue("");
});

test("a paste with a text is the text's, though it holds a file too", async ({ page }) => {
  const { area, chips, input } = await open(page);
  // cells of a spreadsheet: their text, and a picture of them
  const cells = [{ name: "cells.png", text: "png", type: "image/png" }];
  expect(await paste(area, cells, "1\t2\n3\t4")).toBe(false);
  // a text which says more than the names of the files is a text too
  expect(await paste(area, cells, "cells.png\nas shown")).toBe(false);
  await expect(chips).toBeHidden();
  expect(await names(input)).toEqual([]);
});

test("a paste of files whose text is only their names takes the files", async ({ page }) => {
  const { area, chips, input } = await open(page);
  // a file copied in a file manager: the text is its name (Finder), one a line for several
  const one = [{ name: "copied.txt", text: "copied", type: TEXT }];
  expect(await paste(area, one, "copied.txt")).toBe(true);
  const two = [
    { name: "first.txt", text: "first", type: TEXT },
    { name: "second.txt", text: "second", type: TEXT },
  ];
  expect(await paste(area, two, "first.txt\r\nsecond.txt\n")).toBe(true);
  await expect(chips.getByRole("listitem")).toHaveCount(3);
  expect(await names(input)).toEqual(["copied.txt", "first.txt", "second.txt"]);
  await expect(area).toHaveValue("");
});

test("a paste takes a file whose name the clipboard writes in another Unicode form", async ({
  page,
}) => {
  const { area, input } = await open(page);
  const name = "résumé.txt";
  const copied = [{ name: name.normalize("NFD"), text: "copied", type: TEXT }];
  expect(await paste(area, copied, name.normalize("NFC"))).toBe(true);
  expect(await names(input)).toEqual([name.normalize("NFD")]);
});

test("a file dropped on the log is refused, a text is left alone", async ({ page }) => {
  const { input, log } = await open(page);
  // whether the page took the event from the browser, which would open the file, and by what effect
  const given = (type) =>
    log.evaluate((element, carried) => {
      const results = [];
      for (const name of ["dragover", "drop"]) {
        const transfer = new DataTransfer();
        if (carried === "file") {
          transfer.items.add(new File(["x"], "x.txt", { type: "text/plain" }));
        } else {
          transfer.setData("text/plain", "x");
        }
        const event = new DragEvent(name, {
          bubbles: true,
          cancelable: true,
          dataTransfer: transfer,
        });
        element.dispatchEvent(event);
        results.push(event.defaultPrevented);
      }
      return results;
    }, type);
  expect(await given("file")).toEqual([true, true]);
  expect(await given("text")).toEqual([false, false]);
  expect(await names(input)).toEqual([]);
});

test("what a log holds takes the files dropped on it: a file input, a listener", async ({
  page,
}) => {
  const { log } = await open(page);
  // a file input takes a drop by itself, which a cancelled event would stop
  const inInput = await log.evaluate((element) => {
    const field = document.createElement("input");
    field.type = "file";
    element.append(field);
    const transfer = new DataTransfer();
    transfer.items.add(new File(["x"], "x.txt", { type: "text/plain" }));
    return ["dragover", "drop"].map((name) => {
      const event = new DragEvent(name, {
        bubbles: true,
        cancelable: true,
        dataTransfer: transfer,
      });
      field.dispatchEvent(event);
      return event.defaultPrevented;
    });
  });
  expect(inInput).toEqual([false, false]);

  // a listener of the application which takes the files keeps the effect it chose
  const effect = await log.evaluate((element) => {
    element.addEventListener("dragover", (event) => {
      event.preventDefault();
      event.dataTransfer.dropEffect = "copy";
    });
    const transfer = new DataTransfer();
    transfer.items.add(new File(["x"], "x.txt", { type: "text/plain" }));
    const written = [];
    Object.defineProperty(transfer, "dropEffect", { set: (value) => written.push(value) });
    const event = new DragEvent("dragover", { bubbles: true, cancelable: true });
    Object.defineProperty(event, "dataTransfer", { value: transfer });
    element.dispatchEvent(event);
    return written;
  });
  expect(effect).toEqual(["copy"]);
});

test("the file of a chip is saved while a reply streams, which goes on to its end", async ({
  page,
}) => {
  test.setTimeout(SLOW_REPLY);
  const { area, log } = await open(page);
  await area.fill(uniqueTitle("slow file"));
  await area.press("Enter");
  const stop = page.getByRole("button", { name: "Stop" });
  await expect(stop).toBeVisible();

  const saved = page.waitForEvent("download");
  await log.getByRole("link", { name: "Download activity.csv" }).click();
  expect((await saved).suggestedFilename()).toBe("activity.csv");

  // the stream was not stopped by the download: the reply arrives whole and Stop goes away
  await expect(log.locator(REPLY)).toContainText(ENDED, { timeout: SLOW_REPLY });
  await expect(stop).toBeHidden();
  await expect(page).toHaveURL(AT_THE_CHAT);
});

test("a file chosen while a reply to files streams is held, not on its way", async ({ page }) => {
  test.setTimeout(SLOW_REPLY);
  const { area, chips, input, log } = await open(page);
  await input.setInputFiles([file("first.txt")]);
  await area.fill(uniqueTitle("slow files"));
  await area.press("Enter");
  const stop = page.getByRole("button", { name: "Stop" });
  await expect(stop).toBeVisible();
  await expect(chips).toBeHidden();

  await input.setInputFiles([file("second.txt")]);
  const chip = chips.getByRole("listitem");
  await expect(chip).toContainText("second.txt");
  await expect(chip.getByText("Uploading")).toBeHidden();
  await expect(chip.getByRole("button", { name: "Cancel upload second.txt" })).toBeHidden();
  await chip.getByRole("button", { name: "Remove second.txt" }).click();
  await expect(chips).toBeHidden();

  // the reply goes on to its end
  await expect(log.locator(REPLY)).toContainText(ENDED, { timeout: SLOW_REPLY });
  await expect(stop).toBeHidden();
});

test("the page passes axe with chips held and an error shown", async ({ page }) => {
  const { input } = await open(page);
  await input.setInputFiles([
    { buffer: Buffer.from("x"), mimeType: "application/x-msdownload", name: "run.exe" },
  ]);
  await input.setInputFiles([file("a-file-with-a-rather-long-name-which-is-cut-short.txt")]);
  expect(await scan(page)).toEqual([]);
});

// How much of a message was sent: the server of these tests reads it as far as a test says, and the
// test answers it (uploads.mjs)
const PARTS = [0.1, 0.22, 0.34];
const HALF = 0.5;
const READABLE = 3; // the least contrast of a mark
const PENDING_REPLY =
  '<article id="chat-reply-held" data-chat-pending="" aria-busy="true">On it</article>';

test("the chips of a message show how much of it was sent, then Stop ends its stream", async ({
  page,
  uploads,
}) => {
  const { area, log, sent, zone } = await sendMessage(page, uploads, "Measured");
  let value = 0;
  for (const share of PARTS) {
    value = await advance(zone, sent, share, value);
    expect(value).toBeLessThan(100);
  }
  await expect(zone.getByRole("progressbar", { name: "Upload of large.txt" })).toBeVisible();
  await expect(zone.getByText("Uploading")).toBeVisible();
  const [fill, ...others] = await drawnOf(zone);
  expect(others).toEqual([]);
  expect(fill.runs).toBe(false);
  expect(atLeast(fill.share, value)).toBe(true);

  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, "processing");
  await expect(zone.getByText("Processing")).toBeVisible();
  expect(await measureOf(zone)).toBeNull();
  const [stripe] = await drawnOf(zone);
  expect(stripe.runs).toBe(true);
  expect(stripe.share).toBeLessThan(HALF);

  // the stream opens before its first message: the files are gone and Stop is there
  const stop = page.getByRole("button", { name: "Stop" });
  await expect(stop).toBeHidden();
  sent.stream(":\n\n");
  await expect(stop).toBeVisible();
  await expect(zone.getByRole("listitem")).toHaveCount(0);
  await expect(zone).not.toHaveAttribute(STAGE);

  // a message cut within a character comes whole
  const [head, tail] = [Buffer.from("data: <p>€"), Buffer.from(" 😀</p>\n\n")];
  sent.stream(head.subarray(0, -1));
  sent.stream(Buffer.concat([head.subarray(-1), tail]));
  await expect(log.getByText("€ 😀")).toBeVisible();
  sent.stream(`data: ${PENDING_REPLY}\n\n`);
  await expect(log.getByText("On it")).toBeVisible();
  await stop.click();
  await expect(stop).toBeHidden();
  await sent.gone();
  await expect(log.locator("#chat-reply-held")).not.toHaveAttribute("aria-busy");
  await expect(area).toHaveValue("");
});

test("the browser which stops while an answer to files is streamed ends it", async ({
  page,
  uploads,
}) => {
  page.tolerateNetworkFailure();
  // the live stream of the page is stopped too
  page.tolerateError(/^htmx: htmx:sse:error: network error/u);
  const { area, log, sent, zone } = await sendMessage(page, uploads, "Cut");
  await page.evaluate(() => {
    document.addEventListener("htmx:finally:request", () => {
      globalThis.ended = true;
    });
  });
  await sent.read(1);
  sent.stream(`data: ${PENDING_REPLY}\n\n`);
  const stop = page.getByRole("button", { name: "Stop" });
  await expect(stop).toBeVisible();
  await expect(log.getByText("On it")).toBeVisible();
  await page.evaluate(() => globalThis.stop());
  await expect(stop).toBeHidden();
  await expect.poll(() => page.evaluate(() => globalThis.ended)).toBe(true);
  await expect(zone).not.toHaveAttribute(STAGE);
  await expect(log.locator("#chat-reply-held")).not.toHaveAttribute("aria-busy");

  await area.fill("Once more");
  await holdFiles(zone, ["large.txt"]);
  await area.press("Enter");
  const again = await uploads.next();
  await again.read(1);
  again.stream("data: <p>Heard</p>\n\n");
  await expect(log.getByText("Heard")).toBeVisible();
});

test("the cancel button of a chip stays in place as its word changes", async ({
  page,
  uploads,
}) => {
  // the Polish words differ in width more than the English ones
  const { sent, zone } = await sendMessage(page, uploads, "Bez ruchu", "?lang=pl");
  await advance(zone, sent, PARTS[0]);
  await expect(zone.getByText("Wysyłanie", { exact: true })).toBeVisible();
  await expect(zone.getByText("Przetwarzanie")).toBeHidden();
  const { x: sending } = await cancelOf(zone).boundingBox();
  await sent.read(1);
  await expect(zone.getByText("Przetwarzanie")).toBeVisible();
  await expect(zone.getByText("Wysyłanie", { exact: true })).toBeHidden();
  const { x: processing } = await cancelOf(zone).boundingBox();
  expect(processing).toBe(sending);
});

for (const colorScheme of ["light", "dark"]) {
  test(`the bar of a chip shows on its track in forced colours (${colorScheme})`, async ({
    browserName,
    page,
    uploads,
  }) => {
    test.skip(browserName !== "chromium", "WebKit has no forced colours");
    await page.emulateMedia({ colorScheme, forcedColors: "active" });
    const { sent, zone } = await sendMessage(page, uploads, "Seen");
    await advance(zone, sent, PARTS[0]);
    expect(await contrastOf(zone)).toBeGreaterThanOrEqual(READABLE);
  });
}

test("Stop before the first item of an answer to files gives the text and the files back", async ({
  page,
}) => {
  const { area, chips, input, log } = await open(page);
  const kinds = [];
  page.on("request", (request) => kinds.push(request.resourceType()));
  const text = uniqueTitle("late");
  await area.fill(text);
  await input.setInputFiles([file("late.txt")]);
  await area.press("Enter");
  const stop = page.getByRole("button", { name: "Stop" });
  await expect(stop).toBeVisible();
  await stop.click();

  await expect(area).toHaveValue(text);
  await expect(stop).toBeHidden();
  await expect(chips.getByRole("listitem")).toHaveCount(1);
  expect(await names(input)).toEqual(["late.txt"]);
  await expect(sentWith(log, "late.txt")).toHaveCount(0);
  expect(kinds).toContain("xhr");
});

test("the cancel of a chip while the message is sent gives it back", async ({ page, uploads }) => {
  const { area, sent, zone } = await sendMessage(page, uploads, "Taken back");
  await advance(zone, sent, PARTS[0]);
  await cancelOf(zone).click();
  await expect(area).toHaveValue("Taken back");
  await expect(zone).not.toHaveAttribute(STAGE);
  await expect(zone.getByRole("button", { name: "Remove large.txt" })).toBeFocused();
  await sent.gone();
  expect(sent.received()).toBeLessThan(sent.total);
});

test("a message refused once all of it was sent is held again", async ({ page, uploads }) => {
  page.tolerate(HTTP.tooLarge);
  const { area, sent, zone } = await sendMessage(page, uploads, "Refused");
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, "processing");
  sent.answer({ body: "Too much.", status: HTTP.tooLarge });
  await expect(page.getByText("Too much.")).toBeVisible();
  await expect(area).toHaveValue("Refused");
  await expect(zone).not.toHaveAttribute(STAGE);
  await expect(zone.getByRole("button", { name: "Remove large.txt" })).toBeVisible();
});

test("the page passes axe while the files of a message are sent and processed", async ({
  page,
  uploads,
}) => {
  const { sent, zone } = await sendMessage(page, uploads, "Scanned");
  await advance(zone, sent, PARTS[0]);
  expect(await scan(page)).toEqual([]);
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, "processing");
  expect(await scan(page)).toEqual([]);
});

// names as cameras and exports make them, with nothing to break them at
const LONG = `${"quarterly-report-of-all-open-refunds-".repeat(4)}final.txt`;
const LONG_REFUSED = LONG.replace(".txt", ".exe");
const PHONE_HEIGHT = 700; // px

// how far the content of an element goes past its width
const overflowOf = (element) => element.scrollWidth - element.clientWidth;

for (const width of [390, 320]) {
  test(`long file names stay in a page ${width} wide, held, sent and refused`, async ({ page }) => {
    await page.setViewportSize({ height: PHONE_HEIGHT, width });
    const { area, chips, input, log } = await open(page);
    const pageOverflow = () => page.locator("html").evaluate(overflowOf);
    const refused = page.locator("#pv-message-attachments-refused").getByRole("listitem");
    await input.setInputFiles([
      { buffer: Buffer.from("x"), mimeType: "application/x-msdownload", name: LONG_REFUSED },
    ]);
    await expect(refused).toHaveCount(1);
    expect(await pageOverflow()).toBe(0);

    await input.setInputFiles([file(LONG)]);
    await expect(chips.getByRole("listitem")).toHaveCount(1);
    expect(await pageOverflow()).toBe(0);
    // down to the composer and never sideways: how far the focus scrolled the page differs
    await page.evaluate(() => globalThis.scrollTo(0, document.documentElement.scrollHeight));
    await expect(page.getByRole("button", { name: "Send" })).toBeInViewport({ ratio: 1 });
    // the name gives way, not the size nor the button after it
    await expect(chips.getByRole("button", { name: `Remove ${LONG}` })).toBeInViewport({
      ratio: 1,
    });

    // held back, so the chip shows the upload
    let release = () => undefined;
    const gate = new Promise((resolve) => {
      release = resolve;
    });
    await page.route("**/chat/send", async (route) => {
      await gate;
      await route.continue();
    });
    await area.press("Enter");
    await expect(chips.getByText("Uploading")).toBeVisible();
    expect(await pageOverflow()).toBe(0);
    release();

    await expect(sentWith(log, LONG)).toHaveCount(1);
    await expect(log.locator(REPLY)).toContainText(ENDED);
    expect(await log.evaluate(overflowOf)).toBe(0);
    // what goes past the start of the log is no part of what it scrolls
    const [start, chip] = await Promise.all(
      [log, sentWith(log, LONG).getByRole("listitem")].map((part) =>
        part.evaluate((element) => element.getBoundingClientRect().left),
      ),
    );
    expect(chip).toBeGreaterThan(start);
    expect(await pageOverflow()).toBe(0);
  });
}

test("a file held has the icon of a file, as one a message carries", async ({ page }) => {
  const { chips, input, log } = await open(page);
  await input.setInputFiles([file("held.txt")]);
  const drawn = (chip) => chip.evaluate((element) => element.firstElementChild.outerHTML);
  expect(await drawn(chips.getByRole("listitem"))).toBe(
    await drawn(log.getByRole("listitem").filter({ hasText: "activity.csv" })),
  );
});
