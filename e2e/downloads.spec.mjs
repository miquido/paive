import { expect } from "@playwright/test";
import { HTTP, test } from "./fixtures.mjs";

const FILENAME = "activity.csv";
const HEADER = "when,actor,title";
const ROWS = 5;
const FIRST_LIVE_ENTRY = "Build started.";
const LAST_LIVE_ENTRY = "Deployed.";
const REFUSED = /Choose between 1 and \d+ rows\./u;
const READY = "Export ready";
const ACTIVITY_URL = /\/activity$/u;
const FAILED = "The file could not be downloaded.";
const NOT_LISTED = "That origin is not one the page saves files from.";
const SHOWN_ROWS = 3;
const SETTLE_MS = 500; // a download which would follow the toast has started by then

const open = async (page) => {
  await page.goto("/activity");
  return {
    amount: page.getByLabel("Rows to export"),
    exportAll: page.getByRole("link", { name: "Export all" }),
    exportAnswered: page.getByRole("button", { name: "Export from the file server, answered" }),
    exportElsewhere: page.getByRole("button", { name: "Export from another origin" }),
    exportExternal: page.getByRole("link", { name: "Export from the file server" }),
    exportMissing: page.getByRole("link", { name: "Export a missing file" }),
    exportPart: page.getByRole("button", { name: "Export a part" }),
    list: page.getByRole("list", { name: "Activity" }),
  };
};

const linesOf = async (download) => {
  const stream = await download.createReadStream();
  stream.setEncoding("utf8");
  let text = "";
  for await (const chunk of stream) {
    text += chunk;
  }
  // the csv module ends its lines with CRLF
  return text.trim().split("\r\n");
};

test("the download link saves the file the server names and leaves the page and its stream be", async ({
  page,
}) => {
  const { exportAll, list } = await open(page);
  // while the live feed is open, not over: a plain navigation to the file would stop it in some
  // browsers, and then its last entry would never come
  await expect(list.getByText(FIRST_LIVE_ENTRY, { exact: true })).toBeVisible();
  await expect(list.getByText(LAST_LIVE_ENTRY, { exact: true })).toHaveCount(0);
  const saved = page.waitForEvent("download");
  await exportAll.click();
  const download = await saved;

  expect(download.suggestedFilename()).toBe(FILENAME);
  const lines = await linesOf(download);
  expect(lines[0]).toBe(HEADER);
  expect(lines.length).toBeGreaterThan(ROWS);
  await expect(page).toHaveURL(ACTIVITY_URL);
  await expect(list.getByText(LAST_LIVE_ENTRY, { exact: true })).toBeVisible();
});

test("a validated export answers with the file and a toast, and the page stays", async ({
  page,
}) => {
  const { amount, exportPart, list } = await open(page);
  await expect(list.getByText(FIRST_LIVE_ENTRY, { exact: true })).toBeVisible();
  await expect(list.getByText(LAST_LIVE_ENTRY, { exact: true })).toHaveCount(0);
  await amount.fill(String(ROWS));
  const saved = page.waitForEvent("download");
  await exportPart.click();
  const download = await saved;

  expect(download.suggestedFilename()).toBe(FILENAME);
  const lines = await linesOf(download);
  expect(lines).toHaveLength(ROWS + 1);
  expect(lines[0]).toBe(HEADER);
  await expect(page.getByText(READY)).toBeVisible();
  await expect(page).toHaveURL(ACTIVITY_URL);
  await expect(list.getByText(LAST_LIVE_ENTRY, { exact: true })).toBeVisible();
});

test("a refused export answers a toast and downloads nothing", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  const downloads = [];
  page.on("download", (download) => downloads.push(download));
  const { amount, exportPart } = await open(page);
  await amount.fill("0");
  await exportPart.click();

  await expect(page.getByText(REFUSED)).toBeVisible();
  await expect(page.getByText(READY)).toHaveCount(0);
  // the toast is there: the answer was handled, and no download followed it
  await page.waitForTimeout(SETTLE_MS);
  expect(downloads).toHaveLength(0);
});

// the next four are files of another origin (the same server under the name `localhost`, listed in
// `DownloadSources`), saved through a hidden frame: a navigation would stop the live feed in
// WebKit, and replace the page by the answer of the file server when it is an error

test("a link to a file of another origin saves it and leaves the page and its stream be", async ({
  page,
}) => {
  const { exportExternal, list } = await open(page);
  await expect(list.getByText(FIRST_LIVE_ENTRY, { exact: true })).toBeVisible();
  await expect(list.getByText(LAST_LIVE_ENTRY, { exact: true })).toHaveCount(0);
  const saved = page.waitForEvent("download");
  await exportExternal.click();
  const download = await saved;

  expect(download.suggestedFilename()).toBe(FILENAME);
  const lines = await linesOf(download);
  expect(lines).toHaveLength(SHOWN_ROWS + 1);
  expect(lines[0]).toBe(HEADER);
  await expect(page).toHaveURL(ACTIVITY_URL);
  await expect(list.getByText(LAST_LIVE_ENTRY, { exact: true })).toBeVisible();
  await expect(page.getByText(FAILED)).toHaveCount(0);
});

test("an answer with a file of another origin saves it and leaves the page and its stream be", async ({
  page,
}) => {
  const { exportAnswered, list } = await open(page);
  await expect(list.getByText(FIRST_LIVE_ENTRY, { exact: true })).toBeVisible();
  await expect(list.getByText(LAST_LIVE_ENTRY, { exact: true })).toHaveCount(0);
  const saved = page.waitForEvent("download");
  await exportAnswered.click();
  const download = await saved;

  expect(download.suggestedFilename()).toBe(FILENAME);
  const lines = await linesOf(download);
  expect(lines).toHaveLength(SHOWN_ROWS + 1);
  await expect(page.getByText(READY)).toBeVisible();
  await expect(page).toHaveURL(ACTIVITY_URL);
  await expect(list.getByText(LAST_LIVE_ENTRY, { exact: true })).toBeVisible();
});

test("a missing file of another origin shows a toast and keeps the page", async ({ page }) => {
  page.tolerate(HTTP.notFound);
  const downloads = [];
  page.on("download", (download) => downloads.push(download));
  const { exportMissing, list } = await open(page);
  await expect(list.getByText(FIRST_LIVE_ENTRY, { exact: true })).toBeVisible();
  await exportMissing.click();

  await expect(page.getByText(FAILED)).toBeVisible();
  await expect(page).toHaveURL(ACTIVITY_URL);
  await expect(list.getByText(LAST_LIVE_ENTRY, { exact: true })).toBeVisible();
  expect(downloads).toHaveLength(0);
});

test("an origin which is not listed is refused by the server and nothing is followed", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable);
  const downloads = [];
  page.on("download", (download) => downloads.push(download));
  const { exportElsewhere } = await open(page);
  await exportElsewhere.click();

  await expect(page.getByText(NOT_LISTED)).toBeVisible();
  await page.waitForTimeout(SETTLE_MS);
  expect(downloads).toHaveLength(0);
  await expect(page.locator("iframe")).toHaveCount(0);
  await expect(page).toHaveURL(ACTIVITY_URL);
});

test("a link of another origin which is no download button is left as it is", async ({ page }) => {
  await open(page);
  // the link is the application's own, so the script leaves its click alone: it keeps no frame and
  // does not prevent the default. The test stops the navigation itself, after reading that
  const seen = await page.evaluate(() => {
    const link = document.createElement("a");
    link.href = `http://localhost:${location.port}/activity/export?rows=3`;
    link.download = "";
    document.body.append(link);
    let prevented = null;
    document.addEventListener(
      "click",
      (event) => {
        prevented = event.defaultPrevented;
        event.preventDefault();
      },
      { once: true },
    );
    link.click();
    return { frames: document.querySelectorAll("iframe").length, prevented };
  });

  expect(seen).toEqual({ frames: 0, prevented: false });
});
