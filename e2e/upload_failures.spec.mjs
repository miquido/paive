import { expect } from "@playwright/test";
import { HTTP, scan, TITLE } from "./fixtures.mjs";
import {
  atRest,
  cancelOf,
  drop,
  file,
  holdFiles,
  names,
  STAGE,
  sendMessage,
  TIMED_OUT,
  test,
  upload,
  ZONE,
} from "./uploads.mjs";

// What a drop zone says and refuses around its upload, and the limit of time of an upload. The
// server of these tests reads an upload as far as a test says, and the test answers it
// (uploads.mjs): a large file stands still wherever the server stops reading
const SENDING = "sending";
const PROCESSING = "processing";
const EMPTY = { status: 204 };
const PART = 0.1; // the share of a large file read to have it moving
const PARTS = [PART, 0.22, 0.34];
const BUSY = "Files can be added once the upload has ended.";
const NOT_SENT = "The files were not sent. Try again.";
const NOT_RECEIVED = "The answer was not received. Check whether the files were saved.";
const NOT_TAKEN = "run.exe is not a type of file this field takes.";
const HINT = /only the names are kept/u;
const NO_MESSAGE = /^\s*$/u;
const LATE = { name: "late.txt", text: "late", type: "text/plain" };
const PROGRAM = { name: "run.exe", text: "x", type: "application/x-msdownload" };
const UNKNOWN = 999;
const LARGE_ALONE = ["large.txt"];

const partsOf = (page) => ({
  error: page.locator("#pv-attachments-error"),
  hint: page.locator("#pv-attachments-hint"),
  input: page.getByLabel("Attachments"),
  list: page.locator("#pv-attachments-files"),
});

const save = (page) => page.getByRole("button", { name: "Save" }).click();

// an attempt to add a file is told, the message of the one before taken away first, and the input
// holds what it did
const refused = async (page, attempt) => {
  const { error, input } = partsOf(page);
  await error.evaluate((element) => element.replaceChildren());
  await attempt();
  await expect(error).toHaveText(BUSY);
  expect(await names(input)).toEqual(LARGE_ALONE);
};

const takesFiles = async (page) => {
  const { hint, input } = partsOf(page);
  await expect(input).not.toHaveAttribute("aria-disabled");
  await input.setInputFiles(file("n.txt"));
  await expect.poll(() => names(input)).toEqual(["large.txt", "n.txt"]);
  await expect(hint).toBeVisible();
};

for (const { share, stage } of [
  { share: PART, stage: SENDING },
  { share: 1, stage: PROCESSING },
]) {
  test(`no file is taken while the files are ${stage}, and an attempt is told`, async ({
    page,
    uploads,
  }) => {
    const dialogs = [];
    page.on("filechooser", (chooser) => dialogs.push(chooser));
    const { sent, zone } = await upload(page, uploads);
    await sent.read(share);
    await expect(zone).toHaveAttribute(STAGE, stage);
    const { error, hint, input, list } = partsOf(page);
    await expect(input).toHaveAttribute("aria-disabled", "true");
    // not disabled: it keeps the focus, and another request of the form carries its files
    expect(await input.evaluate((element) => element.disabled)).toBe(false);
    await expect(error).toHaveText(NO_MESSAGE);

    await refused(page, () => input.evaluate((element) => element.click()));
    // its label reads as disabled too, which Playwright would wait to end
    await refused(page, () => zone.locator("label").click({ force: true }));
    await input.focus();
    for (const key of ["Enter", "Space"]) {
      await refused(page, () => page.keyboard.press(key));
      await expect(input).toBeFocused();
    }
    for (const target of [zone, input]) {
      await refused(page, () => drop(target, [LATE]));
      await expect(zone).not.toHaveAttribute("data-dragging");
    }
    // a dialog which was open as the upload began: nobody hears of a change
    await page.evaluate(() => {
      globalThis.changes = [];
      for (const kind of ["input", "change"]) {
        document.addEventListener(kind, () => globalThis.changes.push(kind));
      }
    });
    await refused(page, () => input.setInputFiles(file("late.txt")));
    expect(await page.evaluate(() => globalThis.changes)).toEqual([]);
    expect(dialogs).toEqual([]);

    await expect(error).toHaveAttribute("role", "alert");
    await expect(input).toHaveAttribute("aria-invalid", "true");
    await expect(input).toHaveAccessibleDescription(new RegExp(BUSY, "u"));
    await expect(hint).toBeHidden();
    await expect(list.getByRole("listitem")).toHaveCount(1);
    await expect(list.getByRole("button", { name: "Remove large.txt" })).toBeHidden();

    await sent.read(1);
    sent.answer(EMPTY);
    await atRest(zone);
    await expect(error).toHaveText(NO_MESSAGE);
    await expect(input).not.toHaveAttribute("aria-invalid");
    await expect(hint).toBeVisible();
    await expect(input).toHaveAccessibleDescription(HINT);
    await takesFiles(page);
  });
}

for (const { end, name, said } of [
  { end: ({ zone }) => cancelOf(zone).click(), name: "was cancelled", said: NO_MESSAGE },
  { end: ({ sent }) => sent.cut(), name: "failed", said: NOT_SENT },
  { end: ({ sent }) => sent.stream(":\n\n"), name: "was answered by a stream", said: NO_MESSAGE },
]) {
  test(`an upload which ${name} leaves a zone which takes files`, async ({ page, uploads }) => {
    page.tolerateNetworkFailure();
    const { sent, zone } = await upload(page, uploads);
    await sent.read(1);
    await expect(zone).toHaveAttribute(STAGE, PROCESSING);
    await drop(zone, [LATE]);
    const { error } = partsOf(page);
    await expect(error).toHaveText(BUSY);
    await end({ sent, zone });
    await atRest(zone);
    await expect(error).toHaveText(said);
    await takesFiles(page);
    await expect(error).toHaveText(NO_MESSAGE);
  });
}

test("a zone whose files are sent looks as a disabled one and shows no drag", async ({
  page,
  uploads,
}) => {
  const lookOf = (root) =>
    root.evaluate((element) => {
      const input = element.querySelector("input");
      const box = getComputedStyle(element.firstElementChild);
      const button = getComputedStyle(input, "::file-selector-button");
      return {
        background: box.backgroundColor,
        border: box.borderColor,
        button: [button.backgroundColor, button.color, button.cursor],
        cursor: box.cursor,
        label: getComputedStyle(element.querySelector("label")).color,
        name: getComputedStyle(input).color,
      };
    });
  await page.emulateMedia({ reducedMotion: "reduce" });
  // files dragged over the zone, already as the upload begins. The effect is read back from a plain
  // object: a DataTransfer of a page keeps none
  const over = (kind) =>
    page.locator(ZONE).evaluate((element, given) => {
      const dataTransfer = { dropEffect: "move", files: [], types: ["Files"] };
      const event = new Event(given, { bubbles: true, cancelable: true });
      element.dispatchEvent(Object.defineProperty(event, "dataTransfer", { value: dataTransfer }));
      return dataTransfer.dropEffect;
    }, kind);
  const { sent, zone } = await upload(page, uploads, { prepare: () => over("dragenter") });
  await sent.read(PART);
  await expect(zone).toHaveAttribute(STAGE, SENDING);
  await expect(zone).toHaveAttribute("data-dragging");
  expect(await over("dragover")).toBe("none");
  await expect(zone).not.toHaveAttribute("data-dragging");
  await over("dragenter");
  await expect(zone).not.toHaveAttribute("data-dragging");
  const quiet = await lookOf(zone);

  await cancelOf(zone).click();
  await atRest(zone);
  expect(await lookOf(zone)).not.toEqual(quiet);
  expect(await over("dragover")).toBe("copy");
  await over("dragleave");
  await over("dragleave");
  await expect(zone).not.toHaveAttribute("data-dragging");
  await partsOf(page).input.evaluate((element) => {
    element.disabled = true;
  });
  expect(await lookOf(zone)).toEqual(quiet);
});

test("a request which replaces an upload carries the files, and the zone still takes none", async ({
  page,
  uploads,
}) => {
  const { sent: older, zone } = await upload(page, uploads, {
    prepare: (root) =>
      root.evaluate((element) => element.closest("form").setAttribute("hx-sync", "this:replace")),
  });
  await older.read(PART);
  await drop(zone, [LATE]);
  const { error, input } = partsOf(page);
  await expect(error).toHaveText(BUSY);
  await save(page);
  const newer = await uploads.next();
  await older.gone();
  expect(newer.total).toBe(older.total);
  await expect(input).toHaveAttribute("aria-disabled", "true");
  await expect(error).toHaveText(BUSY);
  await newer.read(1);
  newer.answer(EMPTY);
  await atRest(zone);
  await expect(error).toHaveText(NO_MESSAGE);
  await takesFiles(page);
});

test("a morph of a zone whose files are sent keeps what it said", async ({ page, uploads }) => {
  const { sent, zone } = await upload(page, uploads);
  await sent.read(1);
  await refused(page, () => drop(zone, [LATE]));
  const { error, hint, input } = partsOf(page);
  await page.evaluate(async (form) => {
    await globalThis.htmx.ajax("GET", "/tasks/new", {
      select: form,
      source: document.body,
      swap: "outerMorph",
      target: form,
    });
  }, `form:has(${ZONE})`);
  await expect(error).toHaveText(BUSY);
  await expect(input).toHaveAttribute("aria-invalid", "true");
  await expect(hint).toBeHidden();
  sent.answer(EMPTY);
  await atRest(zone);
  await expect(error).toHaveText(NO_MESSAGE);
  await expect(input).not.toHaveAttribute("aria-invalid");
  await expect(hint).toBeVisible();
});

test("a morph of a zone whose files are sent leaves it taking none", async ({ page, uploads }) => {
  const { sent, zone } = await upload(page, uploads);
  // no progress comes any more, which would mark the zone again by itself
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  await zone.evaluate(async (element, selector) => {
    element.dataset.probe = "";
    await globalThis.htmx.ajax("GET", "/tasks/new", {
      select: selector,
      source: document.body,
      swap: "outerMorph",
      target: selector,
    });
  }, ZONE);
  await expect(zone).not.toHaveAttribute("data-probe");
  await expect(partsOf(page).input).toHaveAttribute("aria-disabled", "true");
  await refused(page, () => drop(zone, [LATE]));
  await cancelOf(zone).click();
  await atRest(zone);
  await expect(partsOf(page).input).not.toHaveAttribute("aria-disabled");
  await expect(partsOf(page).error).toHaveText(NO_MESSAGE);
});

test("the page passes axe with a file refused during an upload, and with an upload which failed", async ({
  page,
  uploads,
}) => {
  page.tolerateNetworkFailure();
  const { sent, zone } = await upload(page, uploads);
  await sent.read(PART);
  await drop(zone, [LATE]);
  const { error } = partsOf(page);
  await expect(error).toHaveText(BUSY);
  // the form is dimmed while it is busy, whose contrast is no part of this
  await page.locator("[aria-busy=true]").evaluate((busy) => busy.removeAttribute("aria-busy"));
  expect(await scan(page)).toEqual([]);
  sent.cut();
  await expect(error).toHaveText(NOT_SENT);
  expect(await scan(page)).toEqual([]);
});

const configured = (config) => (root) =>
  root.evaluate((element, text) => element.closest("form").setAttribute("hx-config", text), config);

// sent by an XMLHttpRequest, and by fetch, which an option only fetch has asks for
for (const { by, options } of [
  { by: "an XMLHttpRequest", options: {} },
  { by: "fetch", options: { cache: "no-store" } },
]) {
  for (const { end, name, timeout } of [
    { end: ({ sent }) => sent.cut(), name: "whose network failed" },
    { end: ({ page }) => page.evaluate(() => globalThis.stop()), name: "the browser stopped" },
    { end: () => undefined, name: "whose time ran out", timeout: 3000 },
  ]) {
    test(`an upload by ${by} ${name} is told until the files are sent again`, async ({
      page,
      uploads,
    }) => {
      page.tolerateNetworkFailure();
      page.tolerateError(TIMED_OUT);
      const { sent, zone } = await upload(page, uploads, {
        prepare: configured(JSON.stringify({ ...options, timeout })),
      });
      await sent.read(PART);
      await end({ page, sent });
      const { error, hint, input } = partsOf(page);
      await expect(error).toHaveText(NOT_SENT);
      await expect(error).toHaveAttribute("role", "alert");
      await expect(input).toHaveAttribute("aria-invalid", "true");
      await expect(hint).toBeHidden();
      await atRest(zone);
      expect(await names(input)).toEqual(LARGE_ALONE);

      await configured(JSON.stringify(options))(zone);
      await save(page);
      const again = await uploads.next();
      await expect(error).toHaveText(NO_MESSAGE);
      await expect(input).not.toHaveAttribute("aria-invalid");
      await expect(hint).toBeVisible();
      expect(again.total).toBe(sent.total);
      await again.read(1);
      again.answer(EMPTY);
      await atRest(zone);
      await expect(error).toHaveText(NO_MESSAGE);
    });
  }
}

// every text the error of the zone holds from now on
const watchError = (page) =>
  partsOf(page).error.evaluate((element) => {
    globalThis.said = [];
    new MutationObserver(() => globalThis.said.push(element.textContent.trim())).observe(element, {
      childList: true,
      subtree: true,
    });
  });

const saidOf = (page) => page.evaluate(() => globalThis.said);

for (const { end, name } of [
  { end: ({ zone }) => cancelOf(zone).click(), name: "which was cancelled" },
  {
    end: ({ sent }) => sent.answer({ headers: { "HX-Reswap": "none" }, status: 422 }),
    name: "refused with a 422",
  },
  {
    end: ({ sent }) => sent.answer({ headers: { "HX-Reswap": "none" }, status: 500 }),
    name: "answered with a 500",
  },
  {
    end: ({ sent }) => sent.answer({ headers: { "HX-Reswap": "none" }, status: UNKNOWN }),
    name: "answered with a status which is none of HTTP",
  },
]) {
  test(`an upload ${name} is not told as one which was not sent`, async ({ page, uploads }) => {
    page.tolerate(HTTP.unprocessable, HTTP.serverError, UNKNOWN);
    const { sent, zone } = await upload(page, uploads);
    await sent.read(1);
    await expect(zone).toHaveAttribute(STAGE, PROCESSING);
    await watchError(page);
    await end({ sent, zone });
    await atRest(zone);
    expect(await saidOf(page)).toEqual([]);
    await expect(partsOf(page).error).toHaveText(NO_MESSAGE);
  });
}

// the whole of an upload read and the start of its answer sent, which has reached the page
const answerBegins = async (sent, zone, status = 200) => {
  await sent.read(1);
  sent.begin({ body: '<p id="part">A part of the answer</p>', status });
  await expect(cancelOf(zone)).toHaveAttribute("aria-disabled", "true");
};

for (const { by, options } of [
  { by: "an XMLHttpRequest", options: {} },
  { by: "fetch", options: { cache: "no-store" } },
]) {
  for (const { cause, end, status, timeout } of [
    { cause: "the connection failed", end: ({ sent }) => sent.cut() },
    { cause: "the connection failed in a refusal", end: ({ sent }) => sent.cut(), status: 422 },
    { cause: "its time ran out", end: () => undefined, timeout: 3000 },
  ]) {
    test(`an upload by ${by} whose answer broke off as ${cause} is told until it is sent again`, async ({
      page,
      uploads,
    }) => {
      page.tolerate(HTTP.unprocessable);
      page.tolerateNetworkFailure();
      page.tolerateError(TIMED_OUT);
      const { sent, zone } = await upload(page, uploads, {
        prepare: configured(JSON.stringify({ ...options, timeout })),
      });
      await answerBegins(sent, zone, status);
      await end({ sent });
      const { error, hint, input } = partsOf(page);
      await expect(error).toHaveText(NOT_RECEIVED);
      await expect(input).toHaveAttribute("aria-invalid", "true");
      await expect(hint).toBeHidden();
      await atRest(zone);
      await expect(page.locator("#part")).toHaveCount(0);

      await configured(JSON.stringify(options))(zone);
      await save(page);
      const again = await uploads.next();
      await expect(error).toHaveText(NO_MESSAGE);
      await again.read(1);
      again.answer(EMPTY);
      await atRest(zone);
      await expect(error).toHaveText(NO_MESSAGE);
      await expect(input).not.toHaveAttribute("aria-invalid");
    });
  }
}

test("an upload whose answer broke off is told until the files are changed", async ({
  page,
  uploads,
}) => {
  page.tolerateNetworkFailure();
  const { sent, zone } = await upload(page, uploads);
  await answerBegins(sent, zone);
  sent.cut();
  const { error } = partsOf(page);
  await expect(error).toHaveText(NOT_RECEIVED);
  await takesFiles(page);
  await expect(error).toHaveText(NO_MESSAGE);
});

test("an upload cancelled or replaced while its answer is read is not told", async ({
  page,
  uploads,
}) => {
  // Chromium has htmx log the abort as a failure
  page.tolerateNetworkFailure();
  const { sent, zone } = await upload(page, uploads, {
    prepare: (root) =>
      root.evaluate((element) => element.closest("form").setAttribute("hx-sync", "this:replace")),
  });
  await answerBegins(sent, zone);
  await watchError(page);
  await save(page);
  const newer = await uploads.next();
  await answerBegins(newer, zone);
  await zone.evaluate((element) =>
    element.closest("form").dispatchEvent(new CustomEvent("htmx:abort")),
  );
  await atRest(zone);
  expect(await saidOf(page)).toEqual([]);
});

test("an upload answered by a stream which broke off is not told", async ({ page, uploads }) => {
  page.tolerateNetworkFailure();
  const { sent, zone } = await upload(page, uploads);
  await sent.read(1);
  await watchError(page);
  sent.stream(":\n\n");
  await atRest(zone);
  await page.evaluate(() => {
    document.addEventListener("htmx:finally:request", () => {
      globalThis.ended = true;
    });
  });
  sent.cut();
  await expect.poll(() => page.evaluate(() => globalThis.ended)).toBe(true);
  expect(await saidOf(page)).toEqual([]);
});

test("an upload which failed is told until the next choice, removal or reset", async ({
  page,
  uploads,
}) => {
  page.tolerateNetworkFailure();
  const zone = page.locator(ZONE);
  const { error, hint, input } = partsOf(page);
  for (const clear of [
    () => drop(zone, [LATE]),
    () => zone.getByRole("button", { name: "Remove large.txt" }).click(),
    () => input.evaluate((element) => element.form.reset()),
  ]) {
    const { sent } = await upload(page, uploads);
    await sent.read(PART);
    sent.cut();
    await expect(error).toHaveText(NOT_SENT);
    await clear();
    await expect(error).toHaveText(NO_MESSAGE);
    await expect(input).not.toHaveAttribute("aria-invalid");
    await expect(hint).toBeVisible();
  }
});

test("the message of a refused file stays beside what is said of the upload, and after it", async ({
  page,
  uploads,
}) => {
  page.tolerateNetworkFailure();
  const { sent, zone } = await upload(page, uploads, { prepare: (root) => drop(root, [PROGRAM]) });
  const { error, hint, input } = partsOf(page);
  await sent.read(PART);
  await expect(error).toHaveText(NOT_TAKEN);
  await drop(zone, [LATE]);
  await expect(error).toHaveText(`${NOT_TAKEN} ${BUSY}`);
  sent.cut();
  await expect(error).toHaveText(`${NOT_TAKEN} ${NOT_SENT}`);
  await expect(page.locator("#pv-attachments-refused").getByRole("listitem")).toHaveCount(1);
  await save(page);
  const again = await uploads.next();
  await expect(error).toHaveText(NOT_TAKEN);
  await again.read(1);
  again.answer(EMPTY);
  await atRest(zone);
  await expect(error).toHaveText(NOT_TAKEN);
  await expect(input).toHaveAttribute("aria-invalid", "true");
  await expect(hint).toBeHidden();
});

test("an upload which failed is not told while another of the zone goes on", async ({
  page,
  uploads,
}) => {
  page.tolerateNetworkFailure();
  await page.goto(`${uploads.origin}/tasks/new`);
  const zone = page.locator(ZONE);
  await holdFiles(zone, LARGE_ALONE);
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
  await older.read(PART);
  const newer = await send("main");
  await watchError(page);
  await page.evaluate(() => {
    document.addEventListener("htmx:finally:request", () => {
      globalThis.ended = true;
    });
  });
  older.cut();
  await expect.poll(() => page.evaluate(() => globalThis.ended)).toBe(true);
  await expect(partsOf(page).input).toHaveAttribute("aria-disabled", "true");
  await newer.read(1);
  newer.answer(EMPTY);
  await atRest(zone);
  expect(await saidOf(page)).toEqual([]);
});

test("a composer whose upload failed shows its own message only", async ({ page, uploads }) => {
  page.tolerateNetworkFailure();
  const { sent, zone } = await sendMessage(page, uploads, "With a file");
  await sent.read(PART);
  sent.cut();
  await expect(page.locator("#pv-message-error")).toHaveText(
    "Not sent. Check the connection and try again.",
  );
  await expect(zone).not.toHaveAttribute(STAGE);
  await expect(page.locator("#pv-message-attachments-error")).toHaveText(NO_MESSAGE);
  await expect(page.getByText(NOT_SENT)).toHaveCount(0);
});

// The limit of time of an upload, by the clock of the page, which stands still but for what a test
// lets pass. The upload itself is a real one
const LIMIT = 60_000; // ms: the one of htmx, which no form of the showcase changes
const MOST = 50_000; // ms: less than the limit, twice it is more
const REST = 20_000; // ms: what is left of the limit after most of it
const AHEAD = 5000; // ms: more than it takes to stop the clock

// the events of the uploads and the context of the request, for the page to be asked of
const listen = (page) =>
  page.addInitScript(() => {
    const native = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function opened(...given) {
      globalThis.sending = this.upload;
      globalThis.moved = 0;
      this.upload.addEventListener("progress", ({ loaded }) => {
        globalThis.moved = loaded;
      });
      return native.apply(this, given);
    };
    document.addEventListener("htmx:before:request", ({ detail }) => {
      globalThis.sent = detail.ctx;
    });
  });

const stopClock = async (page) =>
  page.clock.pauseAt((await page.evaluate(() => Date.now())) + AHEAD);

const movedOf = (page) => page.evaluate(() => globalThis.moved);

/** Reads up to the share of the upload, which has the browser send more. */
const move = async (page, sent, share) => {
  const before = await movedOf(page);
  await sent.read(share);
  await expect.poll(() => movedOf(page)).toBeGreaterThan(before);
};

const tell = (page, bytes, kind = "progress") =>
  page.evaluate(
    ([loaded, type]) => {
      globalThis.sending.dispatchEvent(new ProgressEvent(type, { loaded }));
    },
    [bytes, kind],
  );

for (const { name, stage } of [
  { name: "known", stage: SENDING },
  { name: "not known", stage: "" },
]) {
  test(`an upload whose length is ${name} gets through while it moves, over the limit`, async ({
    page,
    uploads,
  }) => {
    await listen(page);
    if (stage === "") {
      await page.addInitScript(() => {
        Object.defineProperty(ProgressEvent.prototype, "lengthComputable", { get: () => false });
      });
    }
    await page.clock.install();
    const { sent, zone } = await upload(page, uploads);
    await stopClock(page);
    for (const share of PARTS) {
      await move(page, sent, share);
      await page.clock.runFor(MOST);
      await expect(zone).toHaveAttribute(STAGE, stage);
    }
    await sent.read(1);
    await expect(zone).toHaveAttribute(STAGE, PROCESSING);
    await page.clock.runFor(MOST);
    await expect(zone).toHaveAttribute(STAGE, PROCESSING);
    await page.clock.resume();
    sent.answer(EMPTY);
    await atRest(zone);
    await expect(partsOf(page).error).toHaveText(NO_MESSAGE);
  });
}

test("an upload which stands still ends at the limit", async ({ page, uploads }) => {
  page.tolerateError(TIMED_OUT);
  await listen(page);
  await page.clock.install();
  const { sent, zone } = await upload(page, uploads);
  await stopClock(page);
  await move(page, sent, PART);
  await page.clock.runFor(MOST);
  // what the system still took in after the last read may have moved the end
  await expect
    .poll(async () => {
      await page.clock.runFor(LIMIT);
      return partsOf(page).error.textContent();
    })
    .toContain(NOT_SENT);
  await atRest(zone);
  await sent.gone();
});

test("a server which never answers has the limit from the last byte", async ({ page, uploads }) => {
  page.tolerateError(TIMED_OUT);
  await listen(page);
  await page.clock.install();
  const { sent, zone } = await upload(page, uploads, { prepare: configured('{"timeout": "10s"}') });
  await stopClock(page);
  await move(page, sent, PART);
  await page.clock.runFor(4000);
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  await page.clock.runFor(9999);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  await page.clock.runFor(1);
  await expect(partsOf(page).error).toHaveText(NOT_SENT);
  await atRest(zone);
  await sent.gone();
});

test("only a progress of another number of bytes, and the end, start the limit again", async ({
  page,
  uploads,
}) => {
  page.tolerateError(TIMED_OUT);
  await listen(page);
  await page.clock.install();
  const { sent, zone } = await upload(page, uploads, { size: 1 });
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  await stopClock(page);
  const goesOn = async () => {
    await page.clock.runFor(MOST);
    expect(await page.evaluate(() => globalThis.sent.request.signal.aborted)).toBe(false);
  };
  // more, then fewer as a request sent again from its start
  for (const loaded of [5000, 2000]) {
    await tell(page, loaded);
    await goesOn();
  }
  await tell(page, 2000, "load");
  await goesOn();
  await tell(page, 2000);
  await page.clock.runFor(LIMIT - MOST - 1);
  expect(await page.evaluate(() => globalThis.sent.request.signal.aborted)).toBe(false);
  await page.clock.runFor(1);
  await expect(partsOf(page).error).toHaveText(NOT_SENT);
});

test("an upload without a limit gets none, and one which ended starts none", async ({
  page,
  uploads,
}) => {
  await listen(page);
  await page.clock.install();
  const timerOf = () => page.evaluate(() => globalThis.sent.requestTimeout ?? null);
  const { sent, zone } = await upload(page, uploads, { prepare: configured('{"timeout": 0}') });
  await stopClock(page);
  await move(page, sent, PART);
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  expect(await timerOf()).toBeNull();
  await page.clock.runFor(10 * LIMIT);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  await cancelOf(zone).click();
  await atRest(zone);

  await configured("{}")(zone);
  await save(page);
  const again = await uploads.next();
  await move(page, again, PART);
  await cancelOf(zone).click();
  await atRest(zone);
  const last = await timerOf();
  expect(last).not.toBeNull();
  await tell(page, 1);
  expect(await timerOf()).toBe(last);
});

test("a stream which answers an upload is not cut by the limit, whatever is told late", async ({
  page,
  uploads,
}) => {
  await listen(page);
  await page.clock.install();
  const { sent, zone } = await sendMessage(page, uploads, "With a file");
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  sent.stream(":\n\n");
  await expect(page.getByRole("button", { name: "Stop" })).toBeVisible();
  await stopClock(page);
  await tell(page, 1);
  await page.clock.runFor(2 * LIMIT);
  await page.clock.resume();
  sent.stream("data: <p>Still here</p>\n\n");
  await expect(page.getByRole("log").getByText("Still here")).toBeVisible();
});

test("an upload sent by fetch has the one limit from its start", async ({ page, uploads }) => {
  page.tolerateError(TIMED_OUT);
  await page.clock.install();
  const { sent, zone } = await upload(page, uploads, {
    prepare: configured('{"cache": "no-store"}'),
  });
  await stopClock(page);
  // most of it passes before the body is read: one started again by the last byte would not end yet
  await page.clock.runFor(LIMIT - REST);
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, "");
  await page.clock.runFor(REST);
  await expect(partsOf(page).error).toHaveText(NOT_SENT);
});

test("an upload gets through a limit of real time which it takes longer than", async ({
  page,
  uploads,
}) => {
  const limit = 5000; // ms
  const pause = 1000; // ms
  const { sent, zone } = await upload(page, uploads, {
    prepare: configured(JSON.stringify({ timeout: limit })),
  });
  const began = Date.now();
  for (let part = 1; part <= 8; part += 1) {
    await page.waitForTimeout(pause);
    await sent.read(part / 9);
  }
  expect(Date.now() - began).toBeGreaterThan(limit);
  await sent.read(1);
  await expect(zone).toHaveAttribute(STAGE, PROCESSING);
  sent.answer(EMPTY);
  await atRest(zone);
  await expect(partsOf(page).error).toHaveText(NO_MESSAGE);
});

test("the showcase tells an upload it refuses unread beside the files, and keeps the form", async ({
  page,
}) => {
  page.tolerate(HTTP.tooLarge);
  await page.goto("/tasks/new");
  const title = page.getByLabel(TITLE);
  await title.fill("Too much");
  await holdFiles(page.locator(ZONE), LARGE_ALONE);
  const answered = page.waitForResponse("**/tasks");
  await save(page);
  expect((await answered).status()).toBe(HTTP.tooLarge);
  const { error, input, list } = partsOf(page);
  await expect(error).toHaveText("The files are too large. Choose smaller ones.");
  await expect(input).toHaveAttribute("aria-invalid", "true");
  // in place of the toast of the standard answer
  await expect(page.getByRole("alert").filter({ hasText: /too large/u })).toHaveCount(1);
  // the zone is a new one, which holds nothing and takes files; the rest is as it was typed
  await expect(list).toBeHidden();
  await expect(title).toHaveValue("Too much");
  await input.setInputFiles(file("small.txt"));
  await expect(list.getByRole("listitem")).toHaveCount(1);
  await expect(error).toHaveText(NO_MESSAGE);
  await save(page);
  await expect(page.getByRole("heading", { name: "Too much" })).toBeVisible();
});
