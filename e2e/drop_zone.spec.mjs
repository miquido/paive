import { expect } from "@playwright/test";
import { DIALOG_OPENED } from "../client/hooks.js";
import { HTTP, scan, TASK_PAGE, TITLE, uniqueTitle } from "./fixtures.mjs";
import {
  advance,
  atLeast,
  cancelOf,
  contrastOf,
  drawnOf,
  holdFiles,
  measureOf,
  NOTHING,
  STAGE,
  test,
  traceOf,
  watch,
  ZONE,
} from "./uploads.mjs";

const NOT_TAKEN = /not a type of file/u;
const TOO_LARGE = /larger than 1 MB/u;
const TOO_MANY = /the limit is 4/u;
const NO_MESSAGE = /^\s*$/u;
const MAX_TABS = 60;
// the showcase takes a file of 1 MB (a fifth of what it reads of a form) and four of them
const OVER_A_MEGABYTE = 1_000_001;
const ALMOST_A_MEGABYTE = 999_950;
const GROUPED = 123_450;
const TEXT = "text/plain";

const file = (name, text = name) => ({ buffer: Buffer.from(text), mimeType: TEXT, name });

// the list 0.5rem under the zone, its files 0.25rem apart
const BELOW_THE_ZONE = 8;
const BETWEEN_FILES = 4;
const NO_CONTENT = 204;
const TAKEN = 4;
const BOTH_REFUSED = /not a type of file.*larger than 1 MB/u;
const NEW_TASK = /\/tasks\/new$/u;

const open = async (page, query = "") => {
  await page.goto(`/tasks/new${query}`);
  return {
    error: page.locator("#pv-attachments-error"),
    input: page.getByLabel("Attachments"),
    list: page.locator("#pv-attachments-files"),
    refused: page.locator("#pv-attachments-refused"),
    zone: page.locator("[data-drop-zone]"),
  };
};

// the request of the form held until the test lets it go - answered with nothing, which leaves the
// form in place - or the browser aborts it
const holdTheForm = async (page) => {
  const held = Promise.withResolvers();
  const sent = Promise.withResolvers();
  await page.route("**/tasks", async (route) => {
    if (route.request().method() !== "POST") {
      await route.fallback();
      return;
    }
    sent.resolve(route.request());
    await held.promise;
    // an aborted request cannot be answered any more
    await route.fulfill({ body: "", status: NO_CONTENT }).catch(() => undefined);
  });
  return { release: () => held.resolve(), sent: sent.promise };
};

// a drop of files made in the page, as a browser makes it when they come from the desktop
const drop = (zone, files) =>
  zone.evaluate((element, given) => {
    const transfer = new DataTransfer();
    for (const { name, text, type } of given) {
      transfer.items.add(new File([text], name, { type }));
    }
    for (const kind of ["dragenter", "dragover", "drop"]) {
      element.dispatchEvent(
        new DragEvent(kind, { bubbles: true, cancelable: true, dataTransfer: transfer }),
      );
    }
  }, files);

const names = (input) =>
  input.evaluate((element) => [...element.files].map((chosen) => chosen.name));

test("files chosen in the input are listed with their size", async ({ page }) => {
  const { input, list } = await open(page);
  await expect(list).toBeHidden();
  await input.setInputFiles([file("one.txt"), file("two.txt", "two two")]);

  const items = list.getByRole("listitem");
  await expect(items).toHaveCount(2);
  await expect(items.first()).toContainText("one.txt");
  await expect(items.first()).toContainText("7 byte");
  await expect(list.getByRole("button", { name: "Remove two.txt" })).toBeVisible();
  expect(await names(input)).toEqual(["one.txt", "two.txt"]);
});

test("a size is written in the words and marks of the server, its thousands grouped", async ({
  page,
}) => {
  const { input, list, zone } = await open(page);
  // a thousand megabytes cannot be made here: with a megabyte of 100 bytes a small file has them
  await zone.evaluate((element) => {
    element.setAttribute("data-drop-zone-kilobyte", "10");
    element.setAttribute("data-drop-zone-megabyte", "100");
  });
  await input.setInputFiles([file("large.txt", "x".repeat(GROUPED))]);
  await expect(list.getByRole("listitem")).toContainText("1 234.5 MB");
});

test("a size which rounds to a megabyte is written as one", async ({ page }) => {
  const { input, list } = await open(page);
  await input.setInputFiles([
    file("below.txt", "x".repeat(ALMOST_A_MEGABYTE - 1)),
    file("large.txt", "x".repeat(ALMOST_A_MEGABYTE)),
  ]);
  await expect(list.getByRole("listitem")).toContainText(["999.9 kB", "1 MB"]);
});

test("files dropped on the zone are added, and the zone shows the drag", async ({ page }) => {
  const { input, list, zone } = await open(page);
  await input.setInputFiles([file("one.txt")]);
  await drop(zone, [{ name: "dropped.txt", text: "dropped", type: TEXT }]);

  await expect(list.getByRole("listitem")).toHaveCount(2);
  await expect(zone).not.toHaveAttribute("data-dragging");
  expect(await names(input)).toEqual(["one.txt", "dropped.txt"]);
});

test("the zone is highlighted while files are over it", async ({ page }) => {
  const { zone } = await open(page);
  const over = (kind) =>
    zone.evaluate((element, name) => {
      const transfer = new DataTransfer();
      transfer.items.add(new File(["x"], "x.txt", { type: "text/plain" }));
      element.dispatchEvent(
        new DragEvent(name, { bubbles: true, cancelable: true, dataTransfer: transfer }),
      );
    }, kind);
  await over("dragenter");
  await expect(zone).toHaveAttribute("data-dragging");
  await over("dragleave");
  await expect(zone).not.toHaveAttribute("data-dragging");
});

test("a wrong type and a large file are refused and told, the valid ones kept", async ({
  page,
}) => {
  const { error, input, list, zone } = await open(page);
  await drop(zone, [
    { name: "ok.txt", text: "ok", type: TEXT },
    { name: "run.exe", text: "x", type: "application/x-msdownload" },
  ]);

  await expect(list.getByRole("listitem")).toHaveCount(1);
  await expect(error).toHaveText(NOT_TAKEN);
  await expect(error).toHaveAttribute("role", "alert");
  await expect(input).toHaveAttribute("aria-invalid", "true");
  await expect(input).toHaveAccessibleDescription(NOT_TAKEN);

  await input.setInputFiles([file("huge.txt", "x".repeat(OVER_A_MEGABYTE))]);
  await expect(error).toHaveText(TOO_LARGE);
  // the file of before is still held
  expect(await names(input)).toEqual(["ok.txt"]);

  // the next choice which is all valid clears the message
  await input.setInputFiles([file("more.txt")]);
  await expect(error).toHaveText(NO_MESSAGE);
  await expect(input).not.toHaveAttribute("aria-invalid");
  expect(await names(input)).toEqual(["ok.txt", "more.txt"]);
});

test("no more files than the limit are taken", async ({ page }) => {
  const { error, input, list } = await open(page);
  await input.setInputFiles(["a", "b", "c", "d", "e"].map((name) => file(`${name}.txt`)));
  await expect(list.getByRole("listitem")).toHaveCount(4);
  await expect(error).toHaveText(TOO_MANY);
});

test("removing a file updates the list and moves the focus", async ({ page }) => {
  const { input, list } = await open(page);
  await input.setInputFiles([file("a.txt"), file("b.txt"), file("c.txt")]);

  await list.getByRole("button", { name: "Remove a.txt" }).click();
  await expect(list.getByRole("listitem")).toHaveCount(2);
  expect(await names(input)).toEqual(["b.txt", "c.txt"]);
  await expect(list.getByRole("button", { name: "Remove b.txt" })).toBeFocused();

  await list.getByRole("button", { name: "Remove c.txt" }).click();
  await expect(list.getByRole("button", { name: "Remove b.txt" })).toBeFocused();

  await list.getByRole("button", { name: "Remove b.txt" }).click();
  await expect(list).toBeHidden();
  await expect(input).toBeFocused();
  expect(await names(input)).toEqual([]);
});

test("the files which remain are uploaded with the form", async ({ page }) => {
  const typed = uniqueTitle("Dropped files");
  const { input, list } = await open(page);
  await page.getByRole("textbox", { name: TITLE }).fill(typed);
  await input.setInputFiles([file("keep.txt"), file("drop-me.txt")]);
  await list.getByRole("button", { name: "Remove drop-me.txt" }).click();
  await page.getByRole("button", { name: "Save" }).click();

  await expect(page).toHaveURL(TASK_PAGE);
  await page.getByRole("button", { name: "Attachments" }).click();
  const dialog = page.getByRole("dialog", { name: "Attachments" });
  await expect(dialog.getByText("keep.txt")).toBeVisible();
  await expect(dialog.getByText("drop-me.txt")).toBeHidden();
});

test("a swap elsewhere between mousedown and mouseup does not lose the click on a remove button", async ({
  page,
}) => {
  const { input, list } = await open(page);
  const held = Promise.withResolvers();
  const asked = Promise.withResolvers();
  await page.route("**/tasks/validate-title", async (route) => {
    asked.resolve();
    await held.promise;
    await route.fallback();
  });
  await page.evaluate(() => {
    window.swapped = new Promise((resolve) => {
      document.addEventListener("htmx:after:swap", resolve, { once: true });
    });
  });
  // the blur which the mousedown causes validates the title: its answer is a swap on the page
  await page.getByRole("textbox", { name: TITLE }).fill("Keep the click");
  await input.setInputFiles([file("keep.txt"), file("drop-me.txt")]);
  await list.getByRole("button", { name: "Remove drop-me.txt" }).hover();
  await page.mouse.down();
  await asked.promise;
  held.resolve();
  await page.evaluate(() => window.swapped);
  await page.mouse.up();

  await expect(list.getByRole("listitem")).toHaveCount(1);
  expect(await names(input)).toEqual(["keep.txt"]);
});

test("an error the script writes replaces the hint, and the end of it brings the hint back", async ({
  page,
}) => {
  const { error, input, zone } = await open(page);
  const hint = page.locator("#pv-attachments-hint");
  await expect(hint).toBeVisible();
  await expect(input).toHaveAccessibleDescription(/Text, PDF or image files/u);

  await drop(zone, [{ name: "run.exe", text: "x", type: "application/x-msdownload" }]);
  await expect(error).toHaveText(NOT_TAKEN);
  await expect(hint).toBeHidden();
  await expect(input).not.toHaveAccessibleDescription(/Text, PDF or image files/u);
  await expect(input).toHaveAccessibleDescription(NOT_TAKEN);

  await input.setInputFiles([file("fine.txt")]);
  await expect(error).toHaveText(NO_MESSAGE);
  await expect(hint).toBeVisible();
  await expect(input).toHaveAccessibleDescription(/Text, PDF or image files/u);
});

test("a form reset clears the list and the message", async ({ page }) => {
  const { error, input, list, zone } = await open(page);
  await drop(zone, [
    { name: "ok.txt", text: "ok", type: TEXT },
    { name: "run.exe", text: "x", type: "application/x-msdownload" },
  ]);
  await expect(list.getByRole("listitem")).toHaveCount(1);
  await expect(error).toHaveText(NOT_TAKEN);

  await page.locator("form", { has: input }).evaluate((form) => form.reset());
  await expect(list).toBeHidden();
  await expect(error).toHaveText(NO_MESSAGE);
  await expect(input).not.toHaveAttribute("aria-invalid");
  expect(await names(input)).toEqual([]);
});

test("the input is reached by the keyboard, in the focus ring of the zone", async ({
  browserName,
  page,
}) => {
  const { input } = await open(page);
  await page.getByRole("textbox", { name: TITLE }).focus();
  // WebKit tabs to a control only with Alt
  const tab = browserName === "webkit" ? "Alt+Tab" : "Tab";
  for (let press = 0; press < MAX_TABS; press += 1) {
    if (await input.evaluate((element) => element === document.activeElement)) {
      break;
    }
    await page.keyboard.press(tab);
  }
  await expect(input).toBeFocused();
});

test("the page passes axe with files listed and an error shown", async ({ page }) => {
  const { input, zone } = await open(page);
  await drop(zone, [{ name: "run.exe", text: "x", type: "application/x-msdownload" }]);
  await input.setInputFiles([file("a.txt")]);
  expect(await scan(page)).toEqual([]);
});

test("a single-file zone replaces its file, and keeps it when the choice is refused", async ({
  page,
}) => {
  const { error, input, list, zone } = await open(page);
  // the showcase zone takes four files: it is made a single-file one the way the server writes it
  await zone.evaluate((element) => {
    element.setAttribute("data-drop-zone-max-files", "1");
    element.querySelector("input[type=file]").multiple = false;
  });
  await input.setInputFiles([file("first.txt")]);
  await input.setInputFiles([file("second.txt")]);
  await expect(list.getByRole("listitem")).toHaveCount(1);
  expect(await names(input)).toEqual(["second.txt"]);

  await drop(zone, [{ name: "run.exe", text: "x", type: "application/x-msdownload" }]);
  await expect(error).toHaveText(NOT_TAKEN);
  expect(await names(input)).toEqual(["second.txt"]);
  await expect(list.getByRole("listitem")).toHaveCount(1);

  await input.setInputFiles([file("huge.txt", "x".repeat(OVER_A_MEGABYTE))]);
  await expect(error).toHaveText(TOO_LARGE);
  expect(await names(input)).toEqual(["second.txt"]);
});

test("files the browser put back in the input are listed on a restore, once", async ({ page }) => {
  const { input, list } = await open(page);
  // files in the input without a "change", as a restore of the page leaves them
  await input.evaluate((element) => {
    const transfer = new DataTransfer();
    for (const name of ["back.txt", "forward.txt"]) {
      transfer.items.add(new File([name], name, { type: "text/plain" }));
    }
    element.files = transfer.files;
  });
  await expect(list).toBeHidden();

  const restore = () =>
    page.evaluate(() =>
      globalThis.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true })),
    );
  await restore();
  await restore();
  const items = list.getByRole("listitem");
  await expect(items).toHaveCount(2);
  await expect(list.getByRole("button", { name: "Remove back.txt" })).toBeVisible();

  await list.getByRole("button", { name: "Remove back.txt" }).click();
  await expect(items).toHaveCount(1);
  expect(await names(input)).toEqual(["forward.txt"]);
});

test("the files are listed below the zone, a file a row with its size and remove", async ({
  page,
}) => {
  const { input, list, zone } = await open(page);
  await input.setInputFiles([file("one.txt"), file("two.txt", "two two")]);
  const rows = list.getByRole("listitem");
  await expect(rows).toHaveCount(2);

  const box = await zone.locator("> div").boundingBox();
  const first = await rows.first().boundingBox();
  const second = await rows.nth(1).boundingBox();
  expect(first.y - (box.y + box.height)).toBeCloseTo(BELOW_THE_ZONE, 0);
  expect(second.y - (first.y + first.height)).toBeCloseTo(BETWEEN_FILES, 0);
  expect(first.width).toBeCloseTo(box.width, 0);

  await expect(rows.nth(1)).toContainText("7 byte");
  await expect(rows.nth(1).getByRole("button", { name: "Remove two.txt" })).toBeVisible();
  await expect(rows.nth(1).getByRole("button", { name: "Cancel upload two.txt" })).toBeHidden();
  await expect(rows.nth(1).getByText("Uploading")).toBeHidden();
});

test("a refused file is listed with why, until dismissed or the next valid choice", async ({
  page,
}) => {
  const { error, input, list, refused, zone } = await open(page);
  await input.setInputFiles([file("ok.txt")]);
  await drop(zone, [
    { name: "run.exe", text: "x", type: "application/x-msdownload" },
    { name: "huge.txt", text: "x".repeat(OVER_A_MEGABYTE), type: TEXT },
  ]);

  const rows = refused.getByRole("listitem");
  await expect(rows).toHaveCount(2);
  await expect(rows.first()).toContainText("run.exe");
  await expect(rows.first()).toContainText(NOT_TAKEN);
  await expect(rows.nth(1)).toContainText(TOO_LARGE);
  // under the files held, as one file follows another
  const held = await list.getByRole("listitem").boundingBox();
  const first = await rows.first().boundingBox();
  expect(first.y - (held.y + held.height)).toBeCloseTo(BETWEEN_FILES, 0);
  // the message and the invalid mark are what the input is described by, as before
  await expect(error).toHaveText(BOTH_REFUSED);
  await expect(input).toHaveAttribute("aria-invalid", "true");

  await rows.first().getByRole("button", { name: "Remove run.exe" }).click();
  await expect(rows).toHaveCount(1);
  await expect(refused.getByRole("button", { name: "Remove huge.txt" })).toBeFocused();
  await expect(error).toHaveText(TOO_LARGE);
  await expect(input).toHaveAttribute("aria-invalid", "true");
  expect(await names(input)).toEqual(["ok.txt"]);

  await drop(zone, [{ name: "bad.exe", text: "x", type: "application/x-msdownload" }]);
  await expect(rows).toHaveCount(1);
  await input.setInputFiles([file("more.txt")]);
  await expect(refused).toBeHidden();
  await expect(error).toHaveText(NO_MESSAGE);
  expect(await names(input)).toEqual(["ok.txt", "more.txt"]);
});

test("the last refused file dismissed hides the list and gives the focus to the input", async ({
  page,
}) => {
  const { input, refused, zone } = await open(page);
  await drop(zone, [{ name: "run.exe", text: "x", type: "application/x-msdownload" }]);
  await refused.getByRole("button", { name: "Remove run.exe" }).click();
  await expect(refused).toBeHidden();
  await expect(input).toBeFocused();
});

test("too many files are each listed as refused", async ({ page }) => {
  const { input, list, refused } = await open(page);
  await input.setInputFiles(["a", "b", "c", "d", "e", "f"].map((name) => file(`${name}.txt`)));
  await expect(list.getByRole("listitem")).toHaveCount(TAKEN);
  const rows = refused.getByRole("listitem");
  await expect(rows).toHaveCount(2);
  await expect(rows.first()).toContainText("e.txt");
  await expect(rows.nth(1)).toContainText(TOO_MANY);
});

test("while the form is sent its files show the upload, and cancel aborts the request", async ({
  page,
}) => {
  const { input, list } = await open(page);
  const { sent } = await holdTheForm(page);
  await input.setInputFiles([file("one.txt"), file("two.txt")]);
  const rows = list.getByRole("listitem");
  await page.getByRole("button", { name: "Save" }).click();
  const request = await sent;

  await expect(rows.first().getByText("Uploading")).toBeVisible();
  await expect(rows.first()).not.toContainText("3 byte");
  await expect(rows.first().getByRole("button", { name: "Remove one.txt" })).toBeHidden();
  const cancel = rows.nth(1).getByRole("button", { name: "Cancel upload two.txt" });
  await expect(cancel).toBeVisible();

  const failed = page.waitForEvent("requestfailed", (failure) => failure === request);
  await cancel.click();
  await failed;
  await expect(rows.first().getByText("Uploading")).toBeHidden();
  await expect(rows.first()).toContainText("7 byte");
  await expect(rows.nth(1).getByRole("button", { name: "Remove two.txt" })).toBeFocused();
  expect(await names(input)).toEqual(["one.txt", "two.txt"]);
  await expect(page).toHaveURL(NEW_TASK);
});

test("cancel works from the keyboard", async ({ page }) => {
  const { input, list } = await open(page);
  const { sent } = await holdTheForm(page);
  await input.setInputFiles([file("one.txt")]);
  await page.getByRole("button", { name: "Save" }).click();
  const request = await sent;

  const cancel = list.getByRole("button", { name: "Cancel upload one.txt" });
  await cancel.focus();
  const failed = page.waitForEvent("requestfailed", (failure) => failure === request);
  await page.keyboard.press("Enter");
  await failed;
  await expect(list.getByRole("button", { name: "Remove one.txt" })).toBeFocused();
  expect(await names(input)).toEqual(["one.txt"]);
});

test("once the answer comes, cancel does nothing and says so, until the request ends", async ({
  page,
}) => {
  const { input, list } = await open(page);
  const { release, sent } = await holdTheForm(page);
  await input.setInputFiles([file("one.txt")]);
  await page.getByRole("button", { name: "Save" }).click();
  await sent;
  const cancel = list.getByRole("button", { name: "Cancel upload one.txt" });
  await expect(cancel).toHaveAttribute("aria-disabled", "false");
  // the cancel button as the answer comes, clicked then: the answer is still swapped
  await page.evaluate(() => {
    const button = document.querySelector('[data-drop-zone-part="cancel"]');
    globalThis.trace = [];
    document.addEventListener(
      "htmx:before:response",
      () => {
        globalThis.trace.push(`disabled ${button.getAttribute("aria-disabled")}`);
        button.click();
      },
      { once: true },
    );
    document.addEventListener(
      "htmx:after:request",
      ({ detail }) => globalThis.trace.push(`answered ${detail.ctx.response.status}`),
      { once: true },
    );
  });

  const answered = page.waitForResponse((response) => response.status() === NO_CONTENT);
  release();
  await answered;
  await expect(list.getByText("Uploading")).toBeHidden();
  expect(await page.evaluate(() => globalThis.trace)).toEqual([
    "disabled true",
    `answered ${NO_CONTENT}`,
  ]);
  await expect(cancel).toBeHidden();
  expect(await names(input)).toEqual(["one.txt"]);
});

test("the files are at rest again when the request ends with the form in place", async ({
  page,
}) => {
  const { input, list } = await open(page);
  const { release, sent } = await holdTheForm(page);
  await input.setInputFiles([file("one.txt")]);
  await page.getByRole("button", { name: "Save" }).click();
  await sent;
  await expect(list.getByText("Uploading")).toBeVisible();

  const answered = page.waitForResponse((response) => response.status() === NO_CONTENT);
  release();
  await answered;
  await expect(list.getByText("Uploading")).toBeHidden();
  await expect(list.getByRole("button", { name: "Remove one.txt" })).toBeVisible();
  expect(await names(input)).toEqual(["one.txt"]);
});

test("a morph of the zone while its files are sent leaves them uploading", async ({ page }) => {
  const { input, list, zone } = await open(page);
  const { release, sent } = await holdTheForm(page);
  await input.setInputFiles([file("one.txt")]);
  await page.getByRole("button", { name: "Save" }).click();
  await sent;
  await expect(list.getByText("Uploading")).toBeVisible();

  // the zone as the server writes it, at rest, morphed over the one being sent
  await page.evaluate(async () => {
    const root = document.querySelector("[data-drop-zone]");
    root.dataset.probe = "";
    await globalThis.htmx.ajax("GET", "/tasks/new", {
      select: "[data-drop-zone]",
      source: document.body,
      swap: "outerMorph",
      target: "[data-drop-zone]",
    });
  });
  await expect(zone).not.toHaveAttribute("data-probe");
  await expect(list.getByText("Uploading")).toBeVisible();
  await expect(list.getByRole("button", { name: "Remove one.txt" })).toBeHidden();
  await expect(list.getByRole("button", { name: "Cancel upload one.txt" })).toHaveAttribute(
    "aria-disabled",
    "false",
  );

  release();
  await expect(list.getByText("Uploading")).toBeHidden();
  await expect(list.getByRole("button", { name: "Remove one.txt" })).toBeVisible();
});

test("of two uploads at once, one answered leaves the files uploading and to be cancelled", async ({
  page,
}) => {
  const { input, list } = await open(page);
  await input.setInputFiles([file("one.txt")]);
  const held = [];
  await page.route("**/tasks/check**", async (route) => {
    const gate = Promise.withResolvers();
    held.push(gate);
    await gate.promise;
    await route.fulfill({ body: "", status: NO_CONTENT }).catch(() => undefined);
  });
  // what the cancel button says as each answer comes
  await page.evaluate(() => {
    globalThis.trace = [];
    document.addEventListener("htmx:before:response", () => {
      const button = document.querySelector('[data-drop-zone-part="cancel"]');
      globalThis.trace.push(button.getAttribute("aria-disabled"));
    });
  });
  // each request synchronized with another element, so neither replaces the other
  for (const [index, scope] of ["body", "main"].entries()) {
    await input.evaluate((element, other) => {
      element.form.setAttribute("hx-sync", `${other}:drop`);
      globalThis.htmx.ajax("POST", "/tasks/check", { source: element.form, swap: "none" });
    }, scope);
    await expect.poll(() => held.length).toBe(index + 1);
  }

  const cancel = list.getByRole("button", { name: "Cancel upload one.txt" });
  held[0].resolve();
  await expect.poll(() => page.evaluate(() => globalThis.trace)).toEqual(["false"]);
  await expect(list.getByText("Uploading")).toBeVisible();
  await expect(cancel).toHaveAttribute("aria-disabled", "false");

  held[1].resolve();
  await expect(list.getByText("Uploading")).toBeHidden();
  expect(await page.evaluate(() => globalThis.trace)).toEqual(["false", "true"]);
});

test("of two zones of one name, only the one whose files are sent shows the upload", async ({
  page,
}) => {
  const { input, zone } = await open(page);
  // another zone of the same name, whose files the form does not send, as its input is disabled
  await zone.evaluate((element) => {
    const other = element.cloneNode(true);
    other.id = "other-zone";
    for (const part of other.querySelectorAll("[id]")) {
      part.id = `other-${part.id}`;
    }
    element.after(other);
  });
  const other = page.locator("#other-zone");
  const first = page.locator("[data-drop-zone]:not(#other-zone)");
  await other.locator("input").setInputFiles([file("two.txt")]);
  await other.locator("input").evaluate((element) => {
    element.disabled = true;
  });
  await input.first().setInputFiles([file("one.txt")]);

  const { release, sent } = await holdTheForm(page);
  await page.getByRole("button", { name: "Save" }).click();
  await sent;
  await expect(first.getByText("Uploading")).toBeVisible();
  await expect(other.getByText("two.txt")).toBeVisible();
  await expect(other.getByText("Uploading")).toBeHidden();
  release();
  await expect(first.getByText("Uploading")).toBeHidden();
});

// a request of the form which does not carry its files: a check sent by GET, whose body is the
// query, and a POST whose files an extension took out of the body before it is sent
for (const { method, name, withoutFiles } of [
  { method: "GET", name: "a check sent by GET", withoutFiles: false },
  { method: "POST", name: "a save without the files", withoutFiles: true },
]) {
  test(`${name} leaves the files at rest`, async ({ page }) => {
    const { input, list, zone } = await open(page);
    await input.setInputFiles([file("one.txt")]);
    const held = Promise.withResolvers();
    const sent = Promise.withResolvers();
    await page.route("**/tasks/check**", async (route) => {
      sent.resolve(route.request());
      await held.promise;
      await route.fulfill({ body: "", status: NO_CONTENT });
    });
    await input.evaluate(
      (element, [verb, strip]) => {
        if (strip) {
          document.addEventListener(
            "htmx:config:request",
            ({ detail }) => detail.ctx.request.body.delete(element.name),
            { once: true },
          );
        }
        globalThis.htmx.ajax(verb, "/tasks/check", { source: element.form, swap: "none" });
      },
      [method, withoutFiles],
    );
    const request = await sent.promise;
    expect(request.method()).toBe(method);
    expect(request.postData() ?? "").not.toContain("one.txt");

    await expect(zone).not.toHaveAttribute("data-drop-zone-uploading");
    await expect(list.getByText("Uploading")).toBeHidden();
    await expect(list.getByRole("button", { name: "Cancel upload one.txt" })).toBeHidden();
    await expect(list.getByRole("button", { name: "Remove one.txt" })).toBeVisible();

    const answered = page.waitForResponse((response) => response.status() === NO_CONTENT);
    held.resolve();
    await answered;
    expect(await names(input)).toEqual(["one.txt"]);
  });
}

for (const { colorScheme, name, query, scheme } of [
  { colorScheme: "light", name: "light", query: "", scheme: "light" },
  { colorScheme: "light", name: "dark by the address", query: "?theme=dark", scheme: "dark" },
  { colorScheme: "dark", name: "dark by the system", query: "", scheme: "dark" },
]) {
  test.describe(`the rows pass axe, ${name}`, () => {
    test.use({ colorScheme });

    test("held, refused and uploading", async ({ page }) => {
      const { input, list, zone } = await open(page, query);
      await expect(page.locator("html")).toHaveCSS("color-scheme", scheme);
      await input.setInputFiles([file("a.txt")]);
      await drop(zone, [{ name: "run.exe", text: "x", type: "application/x-msdownload" }]);
      expect(await scan(page)).toEqual([]);

      const { sent } = await holdTheForm(page);
      await page.getByRole("button", { name: "Save" }).click();
      await sent;
      await expect(list.getByText("Uploading")).toBeVisible();
      expect(await scan(page)).toEqual([]);
    });
  });
}

// How much of the files was sent: the server of these tests reads an upload as far as a test says,
// and the test answers it (uploads.mjs)
const PARTS = [0.1, 0.22, 0.34];
const EMPTY = { status: NO_CONTENT };
const SENDING = "sending";
const PROCESSING = "processing";
const FULL = 100;
const NEAR = 1; // px: a rounded place on the page
const READABLE = 3; // the least contrast of a mark
const REFUSED_STATUS = 999; // a Response takes 200 to 599

// the page of a new task with files held, large ones unless a size is given, and sent; the upload of
// large ones stands still at its start
const upload = async (page, uploads, { names: given = ["large.txt"], prepare, size } = {}) => {
  await page.goto(`${uploads.origin}/tasks/new`);
  const zone = page.locator(ZONE);
  await holdFiles(zone, given, size);
  await prepare?.(zone);
  await watch(zone);
  await page.getByRole("button", { name: "Save" }).click();
  return { list: page.locator("#pv-attachments-files"), sent: await uploads.next(), zone };
};

const atRest = async (zone, name = "large.txt") => {
  await expect(zone).not.toHaveAttribute(STAGE);
  await expect(zone.getByRole("progressbar")).toHaveCount(0);
  await expect(zone.getByRole("button", { name: `Remove ${name}` })).toBeVisible();
  await expect(zone.getByRole("button", { name: `Cancel upload ${name}` })).toBeHidden();
};

test("the bars of the files show how much of the request was sent, then that it is processed", async ({
  page,
  uploads,
}) => {
  const { sent, zone } = await upload(page, uploads, { names: ["one.txt", "two.txt"] });
  let value = 0;
  for (const share of PARTS) {
    value = await advance(zone, sent, share, value);
    expect(value).toBeLessThan(FULL);
  }
  await expect(zone).toHaveAttribute(STAGE, SENDING);
  // one request, so one measure for both, each bar named by its file
  for (const name of ["one.txt", "two.txt"]) {
    const bar = zone.getByRole("progressbar", { name: `Upload of ${name}` });
    await expect(bar).toHaveAttribute("aria-valuenow", String(value));
    await expect(bar).toHaveAttribute("aria-valuemax", String(FULL));
  }
  await expect(zone.getByText("Uploading")).toHaveCount(2);
  await expect(zone.getByText("Uploading").first()).toBeVisible();
  await expect(zone.getByText("Processing").first()).toBeHidden();
  // drawn as a measure, from the start of the line: no stripe
  const [fill, ...others] = await drawnOf(zone);
  expect(others).toEqual([]);
  expect(fill.runs).toBe(false);
  expect(fill.fromLeft).toBeCloseTo(0, 0);
  expect(atLeast(fill.share, value)).toBe(true);
  expect(fill.share).toBeLessThan(1);

  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  await expect(zone.getByText("Processing").first()).toBeVisible();
  await expect(zone.getByText("Uploading").first()).toBeHidden();
  expect(await measureOf(zone)).toBeNull();
  // the stripe again, never a full bar
  const [stripe, ...rest] = await drawnOf(zone);
  expect(rest).toEqual([]);
  expect(stripe.runs).toBe(true);
  expect(stripe.share).toBeLessThan(1 / 2);
  await expect(cancelOf(zone)).toHaveAttribute("aria-disabled", "false");

  sent.answer(EMPTY);
  await atRest(zone, "one.txt");
  const { stages, values } = await traceOf(zone);
  expect(stages).toEqual(["", SENDING, PROCESSING, null]);
  // whole tens, only ever more, and never all of it
  expect(values).toEqual([...new Set(values)].toSorted((first, second) => first - second));
  expect(values.every((shown) => shown % 10 === 0 && Number(shown) < FULL)).toBe(true);
});

// the files at rest are sent again, another upload
const sendAgain = async (page, uploads, zone) => {
  await page.getByRole("button", { name: "Save" }).click();
  const again = await uploads.next();
  await advance(zone, again, PARTS[0]);
  await again.read(1);
  again.answer(EMPTY);
  await atRest(zone);
};

// told of the end of a request: globalThis.ended
const watchEnd = (page) =>
  page.evaluate(() => {
    document.addEventListener("htmx:finally:request", () => {
      globalThis.ended = true;
    });
  });

const endedOf = (page) => page.evaluate(() => globalThis.ended);

// the kinds of the requests which change something, as they are sent
const kindsOf = (page) => {
  const kinds = [];
  page.on("request", (request) => {
    if (request.method() === "POST") {
      kinds.push(request.resourceType());
    }
  });
  return kinds;
};

for (const { name, share, stage } of [
  { name: "sent", share: PARTS[1], stage: SENDING },
  { name: "processed", share: 1, stage: PROCESSING },
]) {
  test(`cancel while the files are ${name} ends the request and leaves them at rest`, async ({
    page,
    uploads,
  }) => {
    const { sent, zone } = await upload(page, uploads);
    await sent.read(share);
    await expect(zone).toHaveAttribute(STAGE, stage);
    await cancelOf(zone).click();
    await atRest(zone);
    await expect(zone.getByRole("button", { name: "Remove large.txt" })).toBeFocused();
    await sent.gone();
    expect(sent.received() < sent.total).toBe(share < 1);
    await expect(page).toHaveURL(NEW_TASK);

    await sendAgain(page, uploads, zone);
  });

  test(`the browser which stops while the files are ${name} leaves them at rest`, async ({
    page,
    uploads,
  }) => {
    page.tolerateNetworkFailure();
    const { sent, zone } = await upload(page, uploads);
    await watchEnd(page);
    await sent.read(share);
    await expect(zone).toHaveAttribute(STAGE, stage);
    await page.evaluate(() => globalThis.stop());
    await atRest(zone);
    expect(await endedOf(page)).toBe(true);
    await sendAgain(page, uploads, zone);
  });
}

for (const status of [HTTP.tooLarge, HTTP.unprocessable, HTTP.serverError]) {
  test(`an answer of ${status} to an upload is placed by its headers, the files at rest`, async ({
    page,
    uploads,
  }) => {
    page.tolerate(status);
    const { sent, zone } = await upload(page, uploads);
    await sent.read(1);
    await expect(zone).toHaveAttribute(STAGE, PROCESSING);
    await page.evaluate(() => {
      document.addEventListener("refused", ({ detail }) => {
        globalThis.told = detail;
      });
    });
    sent.answer({
      body: "Odmowa: za duży €😀",
      headers: {
        "HX-Reswap": "innerHTML",
        "HX-Retarget": "#pv-attachments-hint",
        "HX-Trigger": JSON.stringify({ refused: { why: "size" } }),
      },
      status,
    });
    await expect(page.locator("#pv-attachments-hint")).toHaveText("Odmowa: za duży €😀");
    await atRest(zone);
    expect(await page.evaluate(() => globalThis.told.why)).toBe("size");
  });
}

test("a network which fails during an upload is an error of the request, the files at rest", async ({
  page,
  uploads,
}) => {
  page.tolerateNetworkFailure();
  const { sent, zone } = await upload(page, uploads);
  await page.evaluate(() => {
    document.addEventListener("htmx:error", ({ detail }) => {
      globalThis.failure = `${detail.error.name} ${detail.ctx.response === undefined}`;
    });
  });
  await advance(zone, sent, PARTS[0]);
  sent.cut();
  await atRest(zone);
  expect(await page.evaluate(() => globalThis.failure)).toBe("TypeError true");
});

test("an answer of a status the page cannot read ends the request, the files at rest", async ({
  page,
  uploads,
}) => {
  page.tolerate(REFUSED_STATUS);
  page.tolerateError(/^htmx: htmx:error: .*status/iu);
  const { sent, zone } = await upload(page, uploads);
  await watchEnd(page);
  await sent.read(1);
  sent.stream("Unknown", REFUSED_STATUS);
  await atRest(zone);
  expect(await endedOf(page)).toBe(true);
  await sent.gone();
});

test("the timeout of htmx ends an upload which got no answer", async ({ page, uploads }) => {
  page.tolerateError(/^htmx: htmx:error: timeout\b/u);
  const { sent, zone } = await upload(page, uploads, {
    prepare: (root) =>
      root.evaluate((element) => {
        element.closest("form").setAttribute("hx-config", '{"timeout": 3000}');
        document.addEventListener("htmx:error", ({ detail }) => {
          globalThis.failure = detail.error;
        });
      }),
    size: 1,
  });
  await sent.read(1);
  await atRest(zone);
  await sent.gone();
  expect(await page.evaluate(() => globalThis.failure)).toBe("timeout");
  expect((await traceOf(zone)).stages).toContain(PROCESSING);
});

test("a redirect which sends the files again is followed to its answer", async ({
  page,
  uploads,
}) => {
  const { sent, zone } = await upload(page, uploads);
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  sent.answer({ headers: { Location: "/tasks/moved" }, status: 307 });
  const again = await uploads.next();
  // whether the second time is measured is up to the browser
  await again.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  again.answer(EMPTY);
  await atRest(zone);
});

test("a progress which starts again from a lower value is measured again", async ({
  page,
  uploads,
}) => {
  await page.addInitScript(() => {
    const native = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function opened(...given) {
      globalThis.sending = this.upload;
      return native.apply(this, given);
    };
  });
  const { sent, zone } = await upload(page, uploads);
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  const tell = (loaded) =>
    page.evaluate((bytes) => {
      globalThis.sending.dispatchEvent(
        new ProgressEvent("progress", { lengthComputable: true, loaded: bytes, total: 10 }),
      );
    }, loaded);
  await tell(3);
  await expect(zone).toHaveAttribute(STAGE, SENDING);
  expect(await measureOf(zone)).toBe(30);
  const [fill, ...others] = await drawnOf(zone);
  expect(others).toEqual([]);
  expect(fill.runs).toBe(false);
  await tell(10);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  sent.answer(EMPTY);
  await atRest(zone);
});

test("an upload whose length is not known runs the stripe until all of it is sent", async ({
  page,
  uploads,
}) => {
  await page.addInitScript(() => {
    Object.defineProperty(ProgressEvent.prototype, "lengthComputable", { get: () => false });
    globalThis.told = 0;
    const native = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function opened(...given) {
      this.upload.addEventListener("progress", () => {
        globalThis.told += 1;
      });
      return native.apply(this, given);
    };
  });
  const { sent, zone } = await upload(page, uploads);
  await sent.read(PARTS[1]);
  await expect.poll(() => page.evaluate(() => globalThis.told)).toBeGreaterThan(0);
  await expect(zone).toHaveAttribute(STAGE, "");
  await expect(zone.getByText("Uploading")).toBeVisible();
  expect(await measureOf(zone)).toBeNull();
  const [stripe, ...others] = await drawnOf(zone);
  expect(others).toEqual([]);
  expect(stripe.runs).toBe(true);
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  sent.answer(EMPTY);
  await atRest(zone);
});

test("a small file is never shown as a full bar", async ({ page, uploads }) => {
  await page.goto(`${uploads.origin}/tasks/new`);
  const zone = page.locator(ZONE);
  await page.getByLabel("Attachments").setInputFiles([file("large.txt")]);
  await watch(zone);
  await page.getByRole("button", { name: "Save" }).click();
  const sent = await uploads.next();
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  expect(await measureOf(zone)).toBeNull();
  sent.answer(EMPTY);
  await atRest(zone);
  expect((await traceOf(zone)).values).not.toContain(String(FULL));
});

test("swaps and a morph during an upload keep its measure and the button under the pointer", async ({
  page,
  uploads,
}) => {
  const { sent, zone } = await upload(page, uploads);
  const value = await advance(zone, sent, PARTS[0]);
  await cancelOf(zone).evaluate((button) => {
    button.kept = true;
  });
  const swap = (target, how) =>
    page.evaluate(
      ([into, style]) =>
        globalThis.htmx.ajax("GET", "/tasks/new", {
          select: into,
          source: document.body,
          swap: style,
          target: into,
        }),
      [target, how],
    );
  // a swap elsewhere, then more of the file
  await swap("#pv-attachments-hint", "outerHTML");
  const later = await advance(zone, sent, PARTS[1], value);
  expect(await cancelOf(zone).evaluate((button) => button.kept)).toBe(true);

  // the zone written as the server does, at rest, over the one whose files are sent
  await swap(ZONE, "outerMorph");
  await expect(zone).toHaveAttribute(STAGE, SENDING);
  expect(await measureOf(zone)).toBeGreaterThanOrEqual(later);
  const [fill] = await drawnOf(zone);
  expect(atLeast(fill.share, later)).toBe(true);
  await advance(zone, sent, PARTS[2], later);
  await cancelOf(zone).click();
  await atRest(zone);
  await sent.gone();
});

test("two forms sent at once show each its own upload", async ({ page, uploads }) => {
  await page.goto(`${uploads.origin}/tasks/new`);
  // another form of the page, the same by ids of its own
  await page.locator(ZONE).evaluate((element) => {
    const form = element.closest("form");
    const other = form.cloneNode(true);
    for (const part of other.querySelectorAll("[id]")) {
      part.id = `other-${part.id}`;
    }
    other.setAttribute("hx-target", "this");
    form.after(other);
    globalThis.htmx.process(other);
  });
  const uploading = [];
  for (const form of await page.locator("form", { has: page.locator(ZONE) }).all()) {
    const zone = form.locator(ZONE);
    await holdFiles(zone, ["large.txt"]);
    await form.getByRole("button", { name: "Save" }).click();
    uploading.push({ sent: await uploads.next(), zone });
  }
  const [first, second] = uploading;
  await advance(first.zone, first.sent, PARTS[0]);
  await second.sent.read(1);
  await expect(second.zone).toHaveAttribute(STAGE, PROCESSING);
  await expect(first.zone).toHaveAttribute(STAGE, SENDING);
  second.sent.answer(EMPTY);
  await atRest(second.zone);
  await expect(first.zone).toHaveAttribute(STAGE, SENDING);
  await first.sent.read(1);
  await expect(first.zone).toHaveAttribute(STAGE, PROCESSING);
  first.sent.answer(EMPTY);
  await atRest(first.zone);
});

test("of two uploads of one zone only the newest is shown, whatever the older one does", async ({
  page,
  uploads,
}) => {
  await page.goto(`${uploads.origin}/tasks/new`);
  const zone = page.locator(ZONE);
  await holdFiles(zone, ["large.txt"]);
  // each synchronized with another element, so neither replaces the other
  const send = async (scope) => {
    await zone.evaluate((element, other) => {
      const form = element.closest("form");
      form.setAttribute("hx-sync", `${other}:drop`);
      globalThis.htmx.ajax("POST", "/tasks/check", { source: form, swap: "none" });
    }, scope);
    return uploads.next();
  };
  const older = await send("body");
  await older.read(NOTHING);
  await expect(zone).toHaveAttribute(STAGE, SENDING);
  const newer = await send("main");
  await newer.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);

  await watch(zone);
  // the older one goes on, told to the page before its end
  await page.evaluate(() => {
    document.addEventListener("htmx:before:response", ({ detail }) => {
      globalThis.last = detail.ctx.pvProgress.type;
    });
  });
  await older.read(1);
  older.answer(EMPTY);
  await expect.poll(() => page.evaluate(() => globalThis.last)).toBe("load");
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  await expect(cancelOf(zone)).toHaveAttribute("aria-disabled", "false");
  newer.answer(EMPTY);
  await atRest(zone);
  expect(await traceOf(zone)).toEqual({ stages: [PROCESSING, null], values: [] });
});

test("an upload which replaces another is the one shown when the other ends", async ({
  page,
  uploads,
}) => {
  const { sent: older, zone } = await upload(page, uploads, {
    prepare: (root) =>
      root.evaluate((element) => element.closest("form").setAttribute("hx-sync", "this:replace")),
  });
  await older.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  await page.getByRole("button", { name: "Save" }).click();
  const newer = await uploads.next();
  await older.gone();
  await advance(zone, newer, PARTS[0]);
  await expect(zone).toHaveAttribute(STAGE, SENDING);
  await newer.read(1);
  newer.answer(EMPTY);
  await atRest(zone);
});

// a dialog an answer opens, with a form whose zone is the one of the page by ids of its own
const openUploadDialog = async (page) => {
  await page.route("**/dialog", async (route) => {
    const zone = await page.locator(`main ${ZONE}`).evaluate((element) => element.outerHTML);
    await route.fulfill({
      body: [
        '<hx-partial hx-target="body" hx-swap="beforeend">',
        `<dialog id="uploads" aria-label="Uploads" data-${DIALOG_OPENED}="">`,
        '<form hx-post="/tasks/files" hx-encoding="multipart/form-data" hx-swap="none">',
        `${zone.replaceAll("pv-attachments", "dialog-files")}<button>Send</button></form>`,
        "</dialog></hx-partial>",
      ].join(""),
      contentType: "text/html",
      headers: { "HX-Reswap": "none" },
    });
  });
  const ask = () =>
    page.evaluate(() => globalThis.htmx.ajax("GET", "/dialog", { source: document.body }));
  await ask();
  const dialog = page.getByRole("dialog", { name: "Uploads" });
  await expect(dialog).toBeVisible();
  return { ask, dialog, zone: dialog.locator(ZONE) };
};

for (const how of ["closed", "replaced"]) {
  test(`a dialog of an answer ${how} during its upload leaves nothing behind`, async ({
    page,
    uploads,
  }) => {
    await page.goto(`${uploads.origin}/tasks/new`);
    const { ask, dialog, zone } = await openUploadDialog(page);
    await holdFiles(zone, ["large.txt"]);
    await dialog.getByRole("button", { name: "Send" }).click();
    const sent = await uploads.next();
    await advance(zone, sent, PARTS[0]);
    await watchEnd(page);

    if (how === "closed") {
      await page.keyboard.press("Escape");
      await expect(page.locator("#uploads")).toHaveCount(0);
    } else {
      await ask();
      await expect(zone).not.toHaveAttribute(STAGE);
      await holdFiles(zone, ["large.txt"]);
      await page.evaluate(() => {
        globalThis.ended = false;
      });
    }
    // the request goes on without its dialog, and shows on no other zone
    await sent.read(1);
    sent.answer(EMPTY);
    await expect.poll(() => endedOf(page)).toBe(true);
    await expect(page.locator(`[${STAGE}]`)).toHaveCount(0);
    if (how === "replaced") {
      await atRest(zone);
    }
  });
}

for (const { name, prepare } of [
  {
    name: "whose fetch the application set",
    prepare: (element) => {
      element.closest("form").addEventListener("htmx:config:request", ({ detail }) => {
        // named as the fetch of htmx is, a bound "fetch"
        const client = {
          fetch(...given) {
            globalThis.taken = true;
            return globalThis.fetch(...given);
          },
        };
        detail.ctx.fetch = client.fetch.bind(client);
      });
    },
  },
  {
    name: "whose fetch the application set after every other listener",
    prepare: () => {
      globalThis.addEventListener("htmx:config:request", ({ detail }) => {
        detail.ctx.fetch = (...given) => {
          globalThis.taken = true;
          return globalThis.fetch(...given);
        };
      });
    },
  },
  {
    name: "which sets its fetch as it is issued",
    prepare: (element) => {
      element.closest("form").addEventListener("htmx:before:request", ({ detail }) => {
        detail.ctx.fetch = (...given) => {
          globalThis.taken = true;
          return globalThis.fetch(...given);
        };
      });
    },
  },
  {
    name: "which asks for an option of fetch",
    prepare: (element) => {
      element.closest("form").setAttribute("hx-config", '{"cache": "no-store"}');
      globalThis.taken = true;
    },
  },
]) {
  test(`a request ${name} is sent by it, with the stripe`, async ({ page, uploads }) => {
    const kinds = kindsOf(page);
    const { sent, zone } = await upload(page, uploads, {
      prepare: (root) => root.evaluate(prepare),
    });
    await sent.read(1);
    await expect(zone).toHaveAttribute(STAGE, "");
    expect(await page.evaluate(() => globalThis.taken)).toBe(true);
    expect(kinds).toEqual(["fetch"]);
    sent.answer(EMPTY);
    await atRest(zone);
  });
}

test("only a request which carries a chosen file is sent by an XMLHttpRequest", async ({
  page,
  uploads,
}) => {
  await page.goto(`${uploads.origin}/tasks/new`);
  const kinds = kindsOf(page);
  const zone = page.locator(ZONE);
  for (const given of [[], ["small.txt"]]) {
    await holdFiles(zone, given, 1);
    await page.getByRole("button", { name: "Save" }).click();
    const sent = await uploads.next();
    await sent.read(1);
    const ended = page.waitForEvent("requestfinished");
    sent.answer(EMPTY);
    await ended;
    await expect(zone).not.toHaveAttribute(STAGE);
  }
  expect(kinds).toEqual(["fetch", "xhr"]);
});

test("a request to another origin is left to fetch", async ({ baseURL, page, uploads }) => {
  page.tolerateNetworkFailure();
  // refused by fetch or, before it, by the policy
  page.tolerateError(/^Fetch API cannot load /u);
  page.tolerateCspViolation("connect-src");
  await page.addInitScript(() => {
    const native = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function opened(...given) {
      globalThis.opened = true;
      return native.apply(this, given);
    };
  });
  await page.goto(`${uploads.origin}/tasks/new`);
  const zone = page.locator(ZONE);
  await holdFiles(zone, ["large.txt"], 1);
  await watchEnd(page);
  await zone.evaluate((element, origin) => {
    element.closest("form").setAttribute("hx-post", `${origin}/tasks`);
  }, baseURL);
  await page.getByRole("button", { name: "Save" }).click();
  await expect.poll(() => endedOf(page)).toBe(true);
  await atRest(zone);
  expect(await page.evaluate(() => globalThis.opened)).toBeUndefined();
});

for (const colorScheme of ["light", "dark"]) {
  test(`the bar of an upload shows on its track in forced colours (${colorScheme})`, async ({
    browserName,
    page,
    uploads,
  }) => {
    test.skip(browserName !== "chromium", "WebKit has no forced colours");
    await page.emulateMedia({ colorScheme, forcedColors: "active" });
    const { sent, zone } = await upload(page, uploads);
    await advance(zone, sent, PARTS[0]);
    expect(await contrastOf(zone)).toBeGreaterThanOrEqual(READABLE);
    await sent.read(1);
    await expect(zone).toHaveAttribute(STAGE, PROCESSING);
    expect(await contrastOf(zone)).toBeGreaterThanOrEqual(READABLE);
  });
}

test("the page passes axe while files are sent and processed", async ({ page, uploads }) => {
  const { sent, zone } = await upload(page, uploads);
  await advance(zone, sent, PARTS[0]);
  // the form is dimmed while it is busy, whose contrast is no part of this
  await page.locator("[aria-busy=true]").evaluate((busy) => busy.removeAttribute("aria-busy"));
  expect(await scan(page)).toEqual([]);
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  expect(await scan(page)).toEqual([]);
});

for (const { motion, reducedMotion } of [
  { motion: "moves with the motion tokens", reducedMotion: "no-preference" },
  { motion: "steps for less motion", reducedMotion: "reduce" },
]) {
  test(`the measure of a right-to-left page fills from the right and ${motion}`, async ({
    page,
    uploads,
  }) => {
    await page.emulateMedia({ reducedMotion });
    const { sent, zone } = await upload(page, uploads, {
      prepare: () =>
        page.evaluate(() => {
          document.documentElement.dir = "rtl";
        }),
    });
    await advance(zone, sent, PARTS[1]);
    await expect.poll(async () => (await drawnOf(zone))[0].share).toBeGreaterThanOrEqual(PARTS[1]);
    const [fill] = await drawnOf(zone);
    expect(fill.fromRight).toBeCloseTo(0, 0);
    expect(fill.fromLeft).toBeGreaterThan(NEAR);
    const duration = await zone
      .getByRole("progressbar")
      .evaluate((bar) => getComputedStyle(bar.lastElementChild).transitionDuration);
    expect(duration === "0s").toBe(reducedMotion === "reduce");
  });
}
