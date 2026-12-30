import { expect } from "@playwright/test";
import { scan, test } from "./fixtures.mjs";

const PAGE = "/lab";
const NARROW = 320;
const SAME = 0.5;
const GAP = 4;

const field = (page, name) => page.getByRole("combobox", { name });
const list = (page, name) => page.getByRole("listbox", { name });
const option = (page, name) => page.getByRole("listbox").getByRole("option", { exact: true, name });
const chips = (page, name) => page.getByRole("list", { exact: true, name }).getByRole("listitem");
const sent = (page, id) =>
  page
    .locator(`#${id}-native`)
    .evaluate((select) => [...select.selectedOptions].map(({ value }) => value));
const box = (page, name) => field(page, name).locator("..");
const top = async (locator) => (await locator.boundingBox()).y;

test("the list stays open and where it is while options are picked by the pointer", async ({
  page,
}) => {
  // so narrow that the chips take more lines
  await page.setViewportSize({ height: 900, width: NARROW });
  await page.goto(PAGE);
  await field(page, "Modules").click();
  const list0 = await top(list(page, "Modules"));
  const { height } = await box(page, "Modules").boundingBox();
  await expect(option(page, "Instructions")).toHaveAttribute("aria-selected", "true");

  for (const name of ["Knowledge", "Evaluation", "Guardrails"]) {
    await option(page, name).click();
    await expect(option(page, name)).toHaveAttribute("aria-selected", "true");
    expect(Math.abs((await top(list(page, "Modules"))) - list0)).toBeLessThan(SAME);
  }
  await expect(field(page, "Modules")).toHaveAttribute("aria-expanded", "true");
  await expect(field(page, "Modules")).toBeFocused();
  await expect(chips(page, "Modules")).toHaveText([
    "Instructions",
    "Knowledge",
    "Evaluation",
    "Guardrails",
  ]);
  const grown = await box(page, "Modules").boundingBox();
  expect(grown.height).toBeGreaterThan(height);

  // once the pointer leaves it, the list is under the box again
  await page.mouse.move(1, 1);
  await expect
    .poll(async () => (await top(list(page, "Modules"))) - (grown.y + grown.height))
    .toBeLessThanOrEqual(GAP);
  expect(await top(list(page, "Modules"))).toBeGreaterThanOrEqual(grown.y + grown.height);

  // again takes the choice back, and a disabled one is none
  await option(page, "Knowledge").click();
  await expect(option(page, "Knowledge")).toHaveAttribute("aria-selected", "false");
  await option(page, "Observability").click({ force: true });
  await expect(option(page, "Observability")).toHaveAttribute("aria-selected", "false");
  expect(await sent(page, "pv-modules")).toEqual(["Instructions", "Evaluation", "Guardrails"]);

  // a click elsewhere closes it
  await page.mouse.click(1, 1);
  await expect(list(page, "Modules")).toBeHidden();
});

test("Enter picks and takes back, and Escape and Tab close the list", async ({ page }) => {
  await page.goto(PAGE);
  const input = field(page, "Modules");
  await input.focus();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(option(page, "Knowledge")).toHaveAttribute("aria-selected", "true");
  // the option stays the one reached, so the keys go on from it
  await expect(option(page, "Knowledge")).toHaveAttribute("data-active", "");
  await expect(input).toHaveAttribute(
    "aria-activedescendant",
    await option(page, "Knowledge").getAttribute("id"),
  );
  await page.keyboard.press("Enter");
  await expect(option(page, "Knowledge")).toHaveAttribute("aria-selected", "false");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  expect(await sent(page, "pv-modules")).toEqual(["Instructions", "Evaluation"]);
  await page.keyboard.press("Escape");
  await expect(list(page, "Modules")).toBeHidden();
  await expect(input).toBeFocused();

  await page.keyboard.press("ArrowDown");
  await expect(list(page, "Modules")).toBeVisible();
  await page.keyboard.press("Shift+Tab");
  await expect(list(page, "Modules")).toBeHidden();
  await input.focus();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Tab");
  await expect(list(page, "Modules")).toBeHidden();
});

test("the text narrows the list while options are picked and the next one replaces it", async ({
  page,
}) => {
  await page.goto(PAGE);
  const input = field(page, "Modules");
  await input.click();
  await input.pressSequentially("ua");
  await expect(list(page, "Modules").getByRole("option")).toHaveText(["Evaluation", "Guardrails"]);
  await option(page, "Evaluation").click();
  await option(page, "Guardrails").click();
  await expect(input).toHaveValue("ua");
  await input.pressSequentially("know");
  await expect(input).toHaveValue("know");
  await expect(list(page, "Modules").getByRole("option")).toHaveText(["Knowledge"]);
  // leaving it takes the text away, and offers everything again
  await page.keyboard.press("Tab");
  await expect(input).toHaveValue("");
  await input.click();
  await expect(list(page, "Modules").getByRole("option")).toHaveCount(5);
  // with no text Backspace removes the last chip, and the open list follows
  await page.keyboard.press("Backspace");
  await expect(option(page, "Guardrails")).toHaveAttribute("aria-selected", "false");
  await expect(list(page, "Modules")).toBeVisible();
  expect(await sent(page, "pv-modules")).toEqual(["Instructions", "Evaluation"]);
  // and so it does the button of a chip
  await page.getByRole("button", { name: "Remove Instructions" }).click();
  await expect(option(page, "Instructions")).toHaveAttribute("aria-selected", "false");
  await expect(input).toBeFocused();
});

test("what the server suggested stays while options are picked from it", async ({ page }) => {
  await page.goto(PAGE);
  const input = field(page, "Members");
  await input.click();
  await expect(list(page, "Members").getByRole("option")).toHaveCount(2);
  await input.pressSequentially("lin");
  await expect(list(page, "Members").getByRole("option")).toHaveText(["Linus Torvalds"]);
  await option(page, "Linus Torvalds").click();
  await expect(option(page, "Linus Torvalds")).toHaveAttribute("aria-selected", "true");
  expect(await sent(page, "pv-members")).toEqual(["Linus Torvalds"]);
  await option(page, "Linus Torvalds").click();
  await expect(option(page, "Linus Torvalds")).toHaveAttribute("aria-selected", "false");
  expect(await sent(page, "pv-members")).toEqual([]);
  await option(page, "Linus Torvalds").click();
  await page.keyboard.press("Tab");

  // what was picked is among the options of the page from then on, checked
  await input.click();
  await expect(option(page, "Linus Torvalds")).toHaveAttribute("aria-selected", "true");
  await expect(list(page, "Members").getByRole("option")).toHaveCount(3);
});

test("the list keeps its side as the box grows by the keys", async ({ page }) => {
  await page.setViewportSize({ height: 900, width: NARROW });
  await page.goto(PAGE);
  const input = field(page, "Modules");
  // the list fits under the box, but not once the box is a few lines higher
  const height = await (async () => {
    await input.click();
    const shown = await list(page, "Modules").boundingBox();
    await page.keyboard.press("Escape");
    return shown.height;
  })();
  await box(page, "Modules").evaluate((element, wanted) => {
    const { bottom } = element.getBoundingClientRect();
    window.scrollBy(0, bottom - (window.innerHeight - wanted));
  }, height + 16);
  await input.focus();
  await page.keyboard.press("ArrowDown");
  const under = async () => {
    const above = await box(page, "Modules").boundingBox();
    return (await top(list(page, "Modules"))) - above.y - above.height;
  };
  expect(await under()).toBeGreaterThanOrEqual(0);
  for (let count = 0; count < 3; count += 1) {
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("Enter");
    const gap = await under();
    expect(gap).toBeGreaterThanOrEqual(0);
    expect(gap).toBeLessThanOrEqual(GAP);
  }
});

for (const colorScheme of ["light", "dark"]) {
  test(`axe finds nothing in an open list with checkboxes (${colorScheme})`, async ({ page }) => {
    await page.emulateMedia({ colorScheme });
    await page.goto(PAGE);
    await field(page, "Modules").click();
    await option(page, "Evaluation").click();
    expect(await scan(page)).toEqual([]);
  });
}

test("the box of a chosen option differs in forced colours", async ({ browserName, page }) => {
  test.skip(browserName !== "chromium", "WebKit has no forced colours");
  await page.emulateMedia({ forcedColors: "active" });
  await page.goto(PAGE);
  await field(page, "Modules").click();
  const fill = (name) =>
    option(page, name).evaluate((element) => getComputedStyle(element, "::before").backgroundColor);
  expect(await fill("Instructions")).not.toBe(await fill("Evaluation"));
});

test.describe("by touch", () => {
  test.use({ hasTouch: true });

  for (const width of [390, 320]) {
    test(`the open list never covers the box as chips are added, ${width}px`, async ({ page }) => {
      await page.setViewportSize({ height: 900, width });
      await page.goto(PAGE);
      await field(page, "Modules").tap();
      const { height } = await box(page, "Modules").boundingBox();
      for (const name of ["Knowledge", "Evaluation", "Guardrails"]) {
        await option(page, name).tap();
        await expect(option(page, name)).toHaveAttribute("aria-selected", "true");
        const around = await box(page, "Modules").boundingBox();
        const open = await list(page, "Modules").boundingBox();
        expect(open.y >= around.y + around.height || open.y + open.height <= around.y).toBe(true);
      }
      expect((await box(page, "Modules").boundingBox()).height).toBeGreaterThan(height);
      await expect(field(page, "Modules")).toBeFocused();
    });
  }
});
