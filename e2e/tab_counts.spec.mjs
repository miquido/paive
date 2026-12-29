import { expect } from "@playwright/test";
import { test } from "./fixtures.mjs";

// the height of a tab of each size
const MEDIUM_HEIGHT = 34;
const SMALL_HEIGHT = 26;
const DIGIT = /\d/u;

// the tabs of the showcase which have a count, each in a list with a tab without one
const MEDIUM = { list: "Sections", path: "/lab", tab: "Figures 2" };
const SMALL = { list: "Measures", path: "/lab", tab: "Traces 1 204" };

const boxes = (tabs) =>
  tabs.evaluateAll((all) =>
    all.map((tab) => {
      const { height, width, x, y } = tab.getBoundingClientRect();
      return { height, width, x, y };
    }),
  );

test("the count is a part of the name of a tab", async ({ page }) => {
  await page.goto("/lab");
  for (const { list, tab } of [MEDIUM, SMALL]) {
    const tabs = page.getByRole("tablist", { name: list });
    await expect(tabs.getByRole("tab", { exact: true, name: tab })).toBeVisible();
  }
});

test("the count is a part of the name of a nav tab", async ({ page }) => {
  await page.goto("/authorization");
  const views = page.getByRole("navigation", { name: "Authorization views" });
  await expect(
    views.getByRole("button", { exact: true, name: "Effective permissions 18" }),
  ).toBeVisible();
});

for (const [size, height, { list, path, tab }] of [
  ["medium", MEDIUM_HEIGHT, MEDIUM],
  ["small", SMALL_HEIGHT, SMALL],
]) {
  test(`a ${size} tab keeps its height with a count, and its width when selected`, async ({
    page,
  }) => {
    await page.goto(path);
    const tabs = page.getByRole("tablist", { name: list }).getByRole("tab");
    const counted = page.getByRole("tab", { exact: true, name: tab });
    const other = tabs.filter({ hasNotText: DIGIT });
    await counted.click();
    const selected = await boxes(tabs);
    for (const box of selected) {
      expect(box.height).toBe(height);
    }

    await other.click();
    await expect(counted).toHaveAttribute("aria-selected", "false");
    expect(await boxes(tabs)).toStrictEqual(selected);

    // the width reserved is that of the selected state, not more
    const spare = await counted.evaluate((element) => {
      element.setAttribute("aria-selected", "true");
      const row = element.firstElementChild;
      const label = row.querySelector("[data-label]");
      const range = document.createRange();
      range.selectNodeContents(label);
      return label.getBoundingClientRect().width - range.getClientRects()[0].width;
    });
    expect(spare).toBeGreaterThanOrEqual(0);
    expect(spare).toBeLessThanOrEqual(1);
  });
}

test("a nav tab with a count keeps the height and moves no neighbour when chosen", async ({
  page,
}) => {
  await page.goto("/authorization");
  const tabs = page.getByRole("navigation", { name: "Authorization views" }).getByRole("button");
  const before = await boxes(tabs);
  for (const box of before) {
    expect(box.height).toBe(MEDIUM_HEIGHT);
  }

  const counted = tabs.filter({ hasText: "Effective permissions" });
  await counted.click();
  await expect(counted).toHaveAttribute("aria-current", "true");
  await page.mouse.move(0, 0);
  expect(await boxes(tabs)).toStrictEqual(before);
});

for (const colorScheme of ["light", "dark"]) {
  test(`the badge of a tab keeps its weight, and takes the accent once the tab is selected, ${colorScheme}`, async ({
    page,
  }) => {
    await page.emulateMedia({ colorScheme });
    await page.goto("/lab");
    const counted = page.getByRole("tab", { exact: true, name: MEDIUM.tab });
    const look = () =>
      counted.getByText("2", { exact: true }).evaluate((badge) => {
        const { backgroundColor, color, fontWeight } = getComputedStyle(badge);
        return { backgroundColor, color, fontWeight };
      });

    const rest = await look();
    expect(rest.fontWeight).toBe("500");
    await counted.hover();
    expect(await look()).toStrictEqual(rest);
    await counted.click();
    await expect(counted).toHaveAttribute("aria-selected", "true");
    const selected = await look();
    expect(selected.fontWeight).toBe(rest.fontWeight);
    expect(selected.color).not.toBe(rest.color);
    expect(selected.backgroundColor).not.toBe(rest.backgroundColor);
  });
}
