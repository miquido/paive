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
const SETTLE_MS = 500; // a download which would follow the toast has started by then

const open = async (page) => {
  await page.goto("/activity");
  return {
    amount: page.getByLabel("Rows to export"),
    exportAll: page.getByRole("link", { name: "Export all" }),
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
