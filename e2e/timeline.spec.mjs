import { expect } from "@playwright/test";
import { LOAD_MORE, scan, test } from "./fixtures.mjs";

const DEPLOYED = "Deployed.";
// the activity of the showcase, newest first from the 12th of March, a new entry on the 13th
const NEXT_DAY = "2026-03-13";
const DAY = "2026-03-12";
const PAGE_BOUNDARY_DAY = "2026-03-10";
const FIRST = 0;
const THIRD = 2;
const MAX_PAGES = 6;
const SCROLL_TIMEOUT = 2000;
// 40 older entries and the 3 of the stream
const ENTRIES = 43;

// the list, and what it holds, read in one go: its children as (kind, day, text)
const list = (page) => page.getByRole("list", { name: "Activity" });
const children = (timeline) =>
  timeline.evaluate((element) => {
    const kindOf = (child) => {
      if (child.matches("[data-day-heading]")) {
        return "heading";
      }
      return child.matches("[data-day]") ? "entry" : "other";
    };
    return [...element.children].map((child) => ({
      day: child.dataset.day ?? child.dataset.dayHeading ?? null,
      kind: kindOf(child),
      text: child.textContent.trim(),
    }));
  });

// every heading is unique and directly followed by an entry of its day, and every entry is under the
// heading of its day: no stale heading, no duplicate, no entry without one
const grouped = (items) => {
  const days = [];
  for (const [index, item] of items.entries()) {
    if (item.kind === "heading") {
      days.push(item.day);
      if (items[index + 1]?.kind !== "entry" || items[index + 1].day !== item.day) {
        return false;
      }
    } else if (item.kind === "entry" && items[index - 1]?.day !== item.day) {
      // the entry before it is of the same day (a heading or an entry), else it needs a heading
      return false;
    }
  }
  return new Set(days).size === days.length;
};

// a page loaded as a reader loads it: the button sends its request once it comes into view
// (`intersect once`), so a click would race it - the scroll of the click loads the page, the
// answer replaces the button before the click lands, and each retry scrolls the next button in and
// loads one page more, until the pages run out. Scrolling is the load; it may find the button
// already replaced, which is the load done
const loadByScrolling = async (page) => {
  await page
    .getByRole("button", { name: LOAD_MORE })
    .scrollIntoViewIfNeeded({ timeout: SCROLL_TIMEOUT })
    .catch(() => undefined);
};

// the streamed entries have arrived
const settled = async (page) => {
  await page.goto("/activity");
  await expect(list(page).getByText(DEPLOYED, { exact: true })).toBeVisible();
  return list(page);
};

test("live entries come in at the top, each under the heading of its day", async ({ page }) => {
  const timeline = await settled(page);
  await expect(timeline.getByText("Build started.", { exact: true })).toBeVisible();

  const items = await children(timeline);
  // the last stream message is on a day of its own, so it has a heading of its own on top
  expect(items.slice(FIRST, THIRD + 1).map(({ kind, text }) => [kind, text])).toEqual([
    ["heading", NEXT_DAY],
    ["entry", expect.stringContaining(DEPLOYED)],
    ["heading", DAY],
  ]);
  expect(items[THIRD + 1].text).toContain("Tests passed.");
  expect(items[THIRD + 2].text).toContain("Build started.");
  expect(grouped(items)).toBe(true);
  // no heading was duplicated by the live entries on the day of the newest older one
  expect(items.filter(({ kind, day }) => kind === "heading" && day === DAY)).toHaveLength(1);
});

test("the day headings are headings of the level the list asks for", async ({ page }) => {
  const timeline = await settled(page);
  await expect(timeline.getByRole("heading", { level: 2, name: NEXT_DAY })).toBeVisible();
  await expect(timeline.getByRole("heading", { level: 2, name: DAY })).toHaveCount(1);
  await expect(timeline.getByRole("heading", { level: 3 })).toHaveCount(0);
});

test("the newest live entry is announced by a hidden status, the list is no live region", async ({
  page,
}) => {
  const timeline = await settled(page);
  await expect(page.getByRole("status").filter({ hasText: DEPLOYED })).toHaveText(DEPLOYED);
  expect(await timeline.getAttribute("aria-live")).toBeNull();
  await expect(page.locator("[data-timeline-status]")).toHaveText(DEPLOYED);
});

test("paging appends older entries under one heading per day, across the page boundary", async ({
  page,
}) => {
  // a short window keeps the button below the fold, so nothing loads before it is brought in
  await page.setViewportSize({ height: 300, width: 1280 });
  const timeline = await settled(page);
  const before = await children(timeline);
  expect(
    before.filter(({ day, kind }) => kind === "heading" && day === PAGE_BOUNDARY_DAY),
  ).toHaveLength(1);

  await loadByScrolling(page);
  await expect
    .poll(async () => (await children(timeline)).filter(({ kind }) => kind === "entry").length)
    .toBeGreaterThan(before.filter(({ kind }) => kind === "entry").length);

  const after = await children(timeline);
  // the first page ends and the second begins inside this day: still one heading
  expect(
    after.filter(({ day, kind }) => kind === "heading" && day === PAGE_BOUNDARY_DAY),
  ).toHaveLength(1);
  expect(grouped(after.filter(({ kind }) => kind !== "other"))).toBe(true);
  // what was there stays where it was, at the top
  expect(after.slice(FIRST, before.length - 1)).toEqual(before.slice(FIRST, before.length - 1));
});

test("every page loaded keeps the days in order, to the last entry", async ({ page }) => {
  await page.setViewportSize({ height: 300, width: 1280 });
  const timeline = await settled(page);
  const button = page.getByRole("button", { name: LOAD_MORE });
  for (let loaded = 0; loaded < MAX_PAGES && (await button.count()) > 0; loaded += 1) {
    const count = (await children(timeline)).length;
    // the button loads as it comes into view (auto): scrolling to it is what loads the page, and
    // a click could find it already replaced - WebKit swaps it during the scroll of a click
    await button.scrollIntoViewIfNeeded({ timeout: SCROLL_TIMEOUT }).catch(() => undefined);
    await expect.poll(async () => (await children(timeline)).length).toBeGreaterThan(count);
  }
  await expect(button).toHaveCount(0);

  const items = (await children(timeline)).filter(({ kind }) => kind !== "other");
  expect(grouped(items)).toBe(true);
  const days = items.filter(({ kind }) => kind === "heading").map(({ day }) => day);
  expect([...days].toSorted((a, b) => b.localeCompare(a))).toEqual(days);
  expect(items.filter(({ kind }) => kind === "entry")).toHaveLength(ENTRIES);
});

test("the timeline has no accessibility violations after live entries and a page", async ({
  page,
}) => {
  await page.setViewportSize({ height: 300, width: 1280 });
  await settled(page);
  await loadByScrolling(page);
  await expect(page.getByRole("heading", { level: 2, name: "2026-03-09" })).toBeVisible();
  expect(await scan(page)).toEqual([]);
});

test("a focused load more button hands the focus to the first entry of the page", async ({
  page,
}) => {
  await page.setViewportSize({ height: 300, width: 1280 });
  const timeline = await settled(page);
  await page.getByRole("button", { name: LOAD_MORE }).focus();
  await expect(timeline.getByRole("listitem").filter({ hasText: "task #16" })).toBeFocused();
});
