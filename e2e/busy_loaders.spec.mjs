import { expect } from "@playwright/test";
import { test } from "./fixtures.mjs";

// A busy area dims to 0.6 after a delay of 0.2s; what shows that something is loading (the ring of
// a spinner, a progress bar) stays at full strength, since the opacity of an area cannot be undone
// in a child: the area dims what it holds around the loader instead.
const DIMMED = 0.6;
const DELAY_MS = 400;

// the product of the opacities of an element and of everything above it - what the eye sees
const seenOpacity = (locator) =>
  locator.evaluate((element) => {
    let seen = 1;
    for (let up = element; up !== null; up = up.parentElement) {
      seen *= Number(getComputedStyle(up).opacity);
    }
    return seen;
  });

const settled = async (locator, opacity) => {
  await expect.poll(() => seenOpacity(locator), { timeout: DELAY_MS * 5 }).toBeCloseTo(opacity, 2);
};

test("a loader in a busy area stays at full strength while the text beside it dims", async ({
  page,
}) => {
  await page.goto("/lab");
  const ring = page.locator("[role=status] > [data-loader]").first();
  const area = ring.locator("xpath=../..");
  const word = area.getByText("Working");
  const beside = area.getByText("Saved.");
  await expect(beside).toBeVisible();

  await area.evaluate((element) => element.setAttribute("aria-busy", "true"));

  await settled(beside, DIMMED);
  await settled(word, DIMMED);
  expect(await seenOpacity(ring)).toBe(1);

  await area.evaluate((element) => element.removeAttribute("aria-busy"));
  await settled(beside, 1);
});

test("a progress bar in a busy area stays at full strength and an area without a loader dims", async ({
  page,
}) => {
  await page.goto("/lab");
  await page.evaluate(() => {
    const make = (id, ...children) => {
      const area = document.createElement("div");
      area.id = id;
      area.setAttribute("aria-busy", "true");
      for (const child of children) {
        area.append(child);
      }
      document.body.append(area);
    };
    const text = (word) => {
      const wrap = document.createElement("div");
      const inner = document.createElement("p");
      inner.textContent = word;
      wrap.append(inner);
      return wrap;
    };
    const wrapped = document.createElement("div");
    wrapped.append(document.createElement("progress"));
    make("with-progress", text("Beside the bar"), wrapped);
    make("without", text("Alone"));
  });

  await settled(page.locator("#with-progress progress"), 1);
  await settled(page.getByText("Beside the bar"), DIMMED);
  await settled(page.getByText("Alone"), DIMMED);
});
