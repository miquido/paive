import { expect } from "@playwright/test";
import {
  DROP_ZONE,
  DROP_ZONE_MAX_SIZE,
  DROP_ZONE_PART,
  DROP_ZONE_UPLOADING,
} from "../client/hooks.js";
import { startUploadServer } from "../tools/upload_server.mjs";
import { test as base, contrast } from "./fixtures.mjs";

// What the specs of uploads share. A file is large beside what the browser and the system take in
// before the server reads it (Linux lets a connection hold up to 32 MB), so its upload stands still
// wherever the server stops reading, in the first third of it
const LARGE = 64_000_000; // bytes
// as htmx logs it: the reason of the abort, or the error WebKit gives a fetch aborted for any
const TIMED_OUT = /^htmx: htmx:error: (?:timeout\b|Fetch is aborted)/u;
const NOTHING = 0.1; // the share of a large file read to have its upload begin

const ZONE = `[data-${DROP_ZONE}]`;
const STAGE = `data-${DROP_ZONE_UPLOADING}`;

/** `test` with `uploads`, the server which hands the uploads of a page to the test. */
const test = base.extend({
  uploads: async ({ baseURL }, use) => {
    const server = await startUploadServer(baseURL);
    await use(server);
    server.close();
  },
});

/**
 * Drops files of `size` bytes together on a zone whose limit is raised to take them. They are made
 * in the page: Playwright takes no file of this size.
 */
const holdFiles = (zone, names, size = LARGE) =>
  zone.evaluate(
    (element, [given, bytes, limit]) => {
      element.setAttribute(limit, String(bytes));
      const transfer = new DataTransfer();
      for (const name of given) {
        transfer.items.add(new File([new Uint8Array(bytes)], name, { type: "text/plain" }));
      }
      element.dispatchEvent(
        new DragEvent("drop", { bubbles: true, cancelable: true, dataTransfer: transfer }),
      );
    },
    [names, Math.ceil(size / names.length), `data-${DROP_ZONE_MAX_SIZE}`],
  );

/** A small file of text, as `setInputFiles` takes it, which holds its name unless a text is given. */
const file = (name, text = name) => ({
  buffer: Buffer.from(text),
  mimeType: "text/plain",
  name,
});

/** The names of the files an input holds. */
const names = (input) =>
  input.evaluate((element) => [...element.files].map((chosen) => chosen.name));

/** The value of the first bar of a zone, `null` while it has none. */
const measureOf = (zone) =>
  zone
    .getByRole("progressbar")
    .first()
    .evaluate((bar) => {
      const value = bar.getAttribute("aria-valuenow");
      return value === null ? null : Number(value);
    });

/** Reads up to the share of the upload and gives the value of the bar once it is there. */
const advance = async (zone, upload, share, above = 0) => {
  await upload.read(share);
  // the browser may have sent more than was read, never less
  const least = Math.max(above + 1, Math.floor(share * 10) * 10);
  await expect.poll(() => measureOf(zone)).toBeGreaterThanOrEqual(least);
  return measureOf(zone);
};

/** Records every state and every value the bars of a zone go through, for `traceOf`. */
const watch = (zone) =>
  zone.evaluate((element, stage) => {
    const trace = { stages: [], values: [] };
    element.uploadTrace = trace;
    new MutationObserver((records) => {
      for (const { attributeName } of records) {
        const [seen, now] =
          attributeName === stage
            ? [trace.stages, element.getAttribute(stage)]
            : [trace.values, element.querySelector("[aria-valuenow]")?.ariaValueNow];
        if (now !== undefined && seen.at(-1) !== now) {
          seen.push(now);
        }
      }
    }).observe(element, { attributeFilter: [stage, "aria-valuenow"], subtree: true });
  }, STAGE);

const traceOf = (zone) => zone.evaluate((element) => element.uploadTrace);

/** Whether a share of a bar as it is drawn is at least the value it says, in percent. */
const atLeast = (share, value) => share * 100 > value - 1;

/** The parts of the first bar of a zone which are shown: each with its place on the track. */
const drawnOf = (zone) =>
  zone
    .getByRole("progressbar")
    .first()
    .evaluate((bar) => {
      const track = bar.getBoundingClientRect();
      return [...bar.children]
        .filter((part) => part.checkVisibility())
        .map((part) => {
          const { left, right, width } = part.getBoundingClientRect();
          const { animationName } = getComputedStyle(part);
          return {
            fromLeft: left - track.left,
            fromRight: track.right - right,
            runs: animationName !== "none",
            share: width / track.width,
          };
        });
    });

/** The contrast of the part of the first bar of a zone which is shown to its track. */
const contrastOf = async (zone) => {
  const colors = await zone
    .getByRole("progressbar")
    .first()
    .evaluate((bar) =>
      [bar, [...bar.children].find((part) => part.checkVisibility())].map(
        (element) => getComputedStyle(element).backgroundColor,
      ),
    );
  return contrast(...colors);
};

const cancelOf = (zone) => zone.locator(`[data-${DROP_ZONE_PART}="cancel"]`).first();

/**
 * The page of a new task with files held, large ones unless a size is given, and sent; the upload of
 * large ones stands still at its start.
 */
const upload = async (page, uploads, { names: given = ["large.txt"], prepare, size } = {}) => {
  await page.goto(`${uploads.origin}/tasks/new`);
  const zone = page.locator(ZONE);
  await holdFiles(zone, given, size);
  await prepare?.(zone);
  await watch(zone);
  await page.getByRole("button", { name: "Save" }).click();
  return { list: page.locator("#pv-attachments-files"), sent: await uploads.next(), zone };
};

/** The page of the chat with a message of a large file sent, whose upload stands still at its start. */
const sendMessage = async (page, uploads, text, query = "") => {
  await page.goto(`${uploads.origin}/chat${query}`);
  const zone = page.locator("[data-chat-composer]").locator(ZONE);
  const area = page.locator("#pv-message");
  await area.fill(text);
  await holdFiles(zone, ["large.txt"]);
  await area.press("Enter");
  return { area, log: page.getByRole("log"), sent: await uploads.next(), zone };
};

/** Expects the files of a zone listed as before their upload. */
const atRest = async (zone, name = "large.txt") => {
  await expect(zone).not.toHaveAttribute(STAGE);
  await expect(zone.getByRole("progressbar")).toHaveCount(0);
  await expect(zone.getByRole("button", { name: `Remove ${name}` })).toBeVisible();
  await expect(zone.getByRole("button", { name: `Cancel upload ${name}` })).toBeHidden();
};

/** A drop of files made in the page, as a browser makes it when they come from the desktop. */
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

export {
  advance,
  atLeast,
  atRest,
  cancelOf,
  contrastOf,
  drawnOf,
  drop,
  file,
  holdFiles,
  measureOf,
  NOTHING,
  names,
  STAGE,
  sendMessage,
  TIMED_OUT,
  test,
  traceOf,
  upload,
  watch,
  ZONE,
};
