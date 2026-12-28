import { expect } from "@playwright/test";
import { guard, test } from "./fixtures.mjs";

const SECRET = "correct horse battery";
const NAME = "Show Passphrase";
// a selection in the middle of the secret
const SELECTION = [3, 7];

const key = (page) => page.getByRole("form", { name: "Deploy key" });
const input = (page) => page.locator("#lab-key-passphrase");
const toggle = (page) => key(page).getByRole("button", { name: NAME });

const open = async (page) => {
  await page.goto("/lab");
  await input(page).fill(SECRET);
};

const expectRevealed = async (page, revealed) => {
  await expect(input(page)).toHaveAttribute("type", revealed ? "text" : "password");
  await expect(toggle(page)).toHaveAttribute("aria-pressed", String(revealed));
  await expect(toggle(page)).toHaveAttribute(
    "title",
    revealed ? "Hide Passphrase" : "Show Passphrase",
  );
  await expect(toggle(page)).toHaveAccessibleName(NAME);
};

const reveal = async (page) => {
  await toggle(page).click();
  await expectRevealed(page, true);
};

// the type of the input at the moment htmx builds its request, after the listeners of the page
const typeAtRequest = (page) =>
  page.evaluate(() => {
    document.addEventListener("htmx:before:request", () => {
      document.body.dataset.typeSent = document.querySelector("#lab-key-passphrase").type;
    });
  });

test("the button reveals what was typed and hides it, keeping the value", async ({ page }) => {
  await open(page);
  await expectRevealed(page, false);
  await reveal(page);
  await expect(input(page)).toHaveValue(SECRET);
  await expect(input(page)).toHaveAttribute("spellcheck", "false");
  await toggle(page).click();
  await expectRevealed(page, false);
  await expect(input(page)).toHaveValue(SECRET);
});

test("a click keeps the focus and the caret in the input", async ({ page }) => {
  await open(page);
  await input(page).evaluate((element, range) => element.setSelectionRange(...range), SELECTION);
  for (const revealed of [true, false]) {
    await toggle(page).click();
    await expectRevealed(page, revealed);
    await expect(input(page)).toBeFocused();
    expect(
      await input(page).evaluate((element) => [element.selectionStart, element.selectionEnd]),
    ).toEqual(SELECTION);
  }
});

test("the keyboard reaches the button and presses it", async ({ browserName, page }) => {
  await open(page);
  await input(page).focus();
  // WebKit tabs to buttons with Alt only, as Safari does by default
  await page.keyboard.press(browserName === "webkit" ? "Alt+Tab" : "Tab");
  await expect(toggle(page)).toBeFocused();
  await page.keyboard.press("Enter");
  await expectRevealed(page, true);
  await page.keyboard.press("Space");
  await expectRevealed(page, false);
  await expect(toggle(page)).toBeFocused();
});

test("the input is a password one again once its form is sent", async ({ page }) => {
  await open(page);
  await typeAtRequest(page);
  await reveal(page);
  await key(page).getByRole("button", { name: "Save key" }).click();
  await expect(page.getByText("Key saved.")).toBeVisible();
  await expect(page.locator("body")).toHaveAttribute("data-type-sent", "password");
  await expectRevealed(page, false);
  await expect(input(page)).toHaveValue(SECRET);
});

test("a request of a button of the form hides it, one of a field does not", async ({ page }) => {
  await open(page);
  await reveal(page);
  await page.evaluate(() =>
    globalThis.htmx.ajax("GET", "/", {
      source: document.querySelector("#lab-key-passphrase"),
      swap: "none",
    }),
  );
  await expectRevealed(page, true);
  await typeAtRequest(page);
  await key(page).getByRole("button", { name: "Delete key" }).click();
  await expect(page.locator("body")).toHaveAttribute("data-type-sent", "password");
  await expectRevealed(page, false);
});

test("a reset of the form hides it", async ({ page }) => {
  await open(page);
  await reveal(page);
  await key(page).getByRole("button", { name: "Discard" }).click();
  await expectRevealed(page, false);
  await expect(input(page)).toHaveValue("");
});

test("after a morph the button is there and agrees with the input", async ({ page }) => {
  await open(page);
  await reveal(page);
  await page.evaluate(() =>
    globalThis.htmx.ajax("GET", "/lab", {
      select: "form[aria-label='Deploy key']",
      swap: "outerMorph",
      target: "form[aria-label='Deploy key']",
    }),
  );
  await expectRevealed(page, false);
  await expect(toggle(page)).toBeVisible();
  await reveal(page);
});

test("the button changes the size of nothing, and stands at the end of the input", async ({
  page,
}) => {
  await open(page);
  const box = () => input(page).locator("..").locator("..").boundingBox();
  const shown = await box();
  const hiddenBox = async () => {
    await toggle(page).evaluate((button) => {
      button.hidden = true;
    });
    return box();
  };
  const end = async () => {
    const field = await input(page).boundingBox();
    const button = await toggle(page).boundingBox();
    return { button, field };
  };
  const ltr = await end();
  expect(ltr.button.x + ltr.button.width).toBeLessThanOrEqual(ltr.field.x + ltr.field.width);
  expect(ltr.button.x).toBeGreaterThan(ltr.field.x + ltr.field.width / 2);
  await page.evaluate(() => {
    document.documentElement.dir = "rtl";
  });
  const rtl = await end();
  expect(rtl.button.x).toBeGreaterThanOrEqual(rtl.field.x);
  expect(rtl.button.x + rtl.button.width).toBeLessThan(rtl.field.x + rtl.field.width / 2);
  await page.evaluate(() => {
    document.documentElement.dir = "ltr";
  });
  expect(await hiddenBox()).toEqual(shown);
});

test("without the script it is a plain password input", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  const verify = await guard(page);
  await page.goto("/lab");
  await expect(input(page)).toHaveAttribute("type", "password");
  await expect(input(page).locator("+ button")).toBeHidden();
  const padding = await input(page).evaluate((element) => {
    const style = getComputedStyle(element);
    return [style.paddingInlineStart, style.paddingInlineEnd];
  });
  expect(padding[1]).toBe(padding[0]);
  verify();
  await context.close();
});
