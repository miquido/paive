import { expect } from "@playwright/test";
import { HTTP, PAGES, test } from "./fixtures.mjs";

const ANYTHING = /.*/u;

for (const { h1, path } of PAGES) {
  test(`${path} loads visible with its heading`, async ({ page }) => {
    const response = await page.goto(path);
    expect(response.status()).toBe(HTTP.ok);
    await expect(page.getByRole("heading", { exact: true, level: 1, name: h1 })).toBeVisible();
    await expect(page.locator("body")).toBeVisible();
    await expect(page.locator("body[hidden]")).toHaveCount(0);
    await expect(page.getByText("JavaScript is required")).toHaveCount(0);
  });
}

test("/guarded is shown by its own script", async ({ page }) => {
  await page.goto("/guarded");
  await expect(page.locator("body")).not.toHaveAttribute("hidden", ANYTHING);
  await expect(
    page.getByText("This page was rendered hidden and shown by its script."),
  ).toBeVisible();
});

test.describe("without JavaScript", () => {
  test.use({ javaScriptEnabled: false });

  test("/guarded shows the notice and nothing else", async ({ page }) => {
    await page.goto("/guarded");
    await expect(page.getByRole("alert")).toHaveText("JavaScript is required to use this page.");
    await expect(page.getByRole("heading", { level: 1 })).toBeHidden();
  });
});

for (const width of [390, 320]) {
  test(`a button of a long unbroken label does not widen a page of ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ height: 800, width });
    await page.goto("/tasks/new");
    const save = page.getByRole("button", { exact: true, name: "Save" });
    const before = await save.boundingBox();
    const { after, fits, whole } = await save.evaluate((button) => {
      button.lastChild.textContent = "UnbrokenLabel".repeat(12);
      const { clientWidth, scrollWidth } = document.documentElement;
      return {
        after: button.offsetHeight,
        fits: scrollWidth <= clientWidth,
        whole:
          button.scrollWidth <= button.offsetWidth && button.scrollHeight <= button.offsetHeight,
      };
    });
    expect(before.height).toBe(32);
    expect(after).toBeGreaterThan(before.height);
    expect({ fits, whole }).toEqual({ fits: true, whole: true });
  });
}

for (const width of [390, 320]) {
  test(`a row of buttons keeps their words and their icons whole at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ height: 800, width });
    await page.goto("/lab");
    const row = await page
      .getByRole("form", { name: "Access key" })
      .getByRole("button", { name: "Save scopes" })
      .locator("..")
      .elementHandle();
    const measured = await row.evaluate((stack) => {
      const square = document.querySelector("[data-calendar-step]").cloneNode(true);
      const [first] = stack.children;
      const label = (text) => {
        const button = first.cloneNode(true);
        button.lastChild.textContent = text;
        return button;
      };
      const text = document.createElement("p");
      text.textContent = "A text beside the buttons which takes what they leave ".repeat(3);
      const labelled = [label("Delete"), label("Duplicate it")];
      stack.replaceChildren(text, ...labelled, square);
      // the lines each word takes
      const whole = labelled.flatMap((button) => {
        const node = document.createTreeWalker(button, NodeFilter.SHOW_TEXT).nextNode();
        return [...node.data.matchAll(/\S+/gu)].map(({ 0: word, index }) => {
          const range = document.createRange();
          range.setStart(node, index);
          range.setEnd(node, index + word.length);
          return range.getClientRects().length;
        });
      });
      const box = square.getBoundingClientRect();
      const { clientWidth, scrollWidth } = document.documentElement;
      return { box: [box.width, box.height], fits: scrollWidth <= clientWidth, whole };
    });
    expect(measured).toEqual({ box: [24, 24], fits: true, whole: [1, 1, 1] });

    // one word wider than the row breaks, and widens nothing
    const long = await row.evaluate((stack) => {
      const button = stack.querySelector("button");
      button.lastChild.textContent = "UnbrokenLabel".repeat(12);
      stack.replaceChildren(button);
      const { clientWidth, scrollWidth } = document.documentElement;
      return scrollWidth <= clientWidth && button.scrollWidth <= button.offsetWidth;
    });
    expect(long).toBe(true);
  });
}

test("the ring of a button in flight stands before its label on a phone", async ({ page }) => {
  await page.setViewportSize({ height: 800, width: 390 });
  await page.goto("/tasks/new");
  const save = page.getByRole("button", { exact: true, name: "Save" });
  const heights = await save.evaluate((button) => {
    const rest = button.offsetHeight;
    button.form.classList.add("htmx-request");
    return [rest, button.offsetHeight];
  });
  expect(heights).toEqual([32, 32]);
});
