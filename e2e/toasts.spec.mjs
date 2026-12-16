import { expect } from "@playwright/test";
import { TOAST_FADE } from "../client/hooks.js";
import { DESKTOP, HTTP, PHONE, test } from "./fixtures.mjs";

const FADE_MS = 8000; // the default fade of a status toast
const TOO_LONG_LENGTH = 9000;
const REFUSALS = 3; // the error toasts of the refused action of the lab, besides two others
const REFUSED = "This action is refused.";
const TOO_LONG = "x".repeat(TOO_LONG_LENGTH); // the chat refuses a message above 8 KB with an alert toast and the error of its composer

test("a status toast appears without taking the focus and fades away", async ({ page }) => {
  await page.goto("/lab");
  const notify = page.getByRole("button", { name: "Notify" });
  await notify.click();

  // the toast itself, which the fade animates: its text is a part of it
  const toast = page.locator("#toasts [data-toast]").filter({ hasText: "Done." });
  await expect(toast).toBeVisible();
  // no live region is nested: the region has none, its polite child holds the status toasts
  await expect(page.locator("#toasts")).not.toHaveAttribute("aria-live");
  await expect(
    page.locator("#toasts > [data-toast-statuses][aria-live='polite'] > [data-toast]"),
  ).toHaveCount(1);
  await expect(notify).toBeFocused();
  await expect(toast.getByRole("button")).toHaveCount(0);

  // the fade is a CSS animation of 8 seconds, which the clock of Playwright does not drive: the
  // animation is finished instead of waited for, and the script of the page removes the toast at
  // its end, as it does at the end of the 8 seconds
  const duration = await toast.evaluate(
    (element, fade) =>
      element
        .getAnimations()
        .find((animation) => animation.animationName === fade)
        ?.effect?.getComputedTiming().duration,
    TOAST_FADE,
  );
  expect(duration).toBe(FADE_MS);
  await toast.evaluate((element) => {
    for (const animation of element.getAnimations()) {
      animation.finish();
    }
  });
  await expect(toast).toHaveCount(0);
  await expect(notify).toBeFocused();
});

const alertToast = async (page) => {
  page.tolerate(HTTP.tooLarge);
  await page.goto("/chat");
  const composer = page.getByRole("textbox", { name: "Your message" });
  await composer.fill(TOO_LONG);
  await composer.press("Enter");
  return composer;
};

test("an alert toast stays, is dismissed by keyboard and gives the focus back", async ({
  page,
}) => {
  const composer = await alertToast(page);
  const toast = page
    .locator("#toasts")
    .getByRole("alert")
    .filter({ hasText: "The message is too long." });
  await expect(toast).toBeVisible();
  await expect(composer).toBeFocused();
  // the alert is in the region itself, outside its polite child
  await expect(page.locator("#toasts > [role='alert']")).toHaveCount(1);
  await expect(page.locator("#toasts [aria-live] [role='alert']")).toHaveCount(0);

  const dismiss = toast.getByRole("button", { name: "Dismiss" });
  await dismiss.focus();
  await page.keyboard.press("Enter");
  await expect(toast).toHaveCount(0);
  // back to the element focused before the toast appeared
  await expect(composer).toBeFocused();
});

test("dismissing one of two alerts moves the focus to the Dismiss of the other", async ({
  page,
}) => {
  const composer = await alertToast(page);
  const toasts = page
    .locator("#toasts")
    .getByRole("alert")
    .filter({ hasText: "The message is too long." });
  await expect(toasts).toHaveCount(1);
  // the refused text was put back into the area; the second send is the same one
  await expect(composer).toHaveValue(TOO_LONG);
  await composer.press("Enter");
  await expect(toasts).toHaveCount(2);

  await toasts.first().getByRole("button", { name: "Dismiss" }).focus();
  await page.keyboard.press("Space");
  await expect(toasts).toHaveCount(1);
  await expect(toasts.getByRole("button", { name: "Dismiss" })).toBeFocused();

  await page.keyboard.press("Enter");
  await expect(toasts).toHaveCount(0);
  await expect(composer).toBeFocused();
});

// every toast on the page - of any tone, with a title and an action or from a refusal - stands
// apart from the others: no two of them overlap, wide or narrow
for (const viewport of [DESKTOP, PHONE]) {
  test(`toasts of every kind stack without overlapping, ${viewport.width}px wide`, async ({
    page,
  }) => {
    page.tolerate(HTTP.unprocessable);
    await page.setViewportSize(viewport);
    await page.goto("/lab");
    const toasts = page.locator("[data-toast-region] [data-toast]");
    // a page holds one region: every toast, of any kind, is in it
    await page.getByRole("button", { exact: true, name: "Notify" }).click();
    await page.getByRole("button", { exact: true, name: "Warn, with an action" }).click();
    await expect(toasts).toHaveCount(2);
    for (let refused = 1; refused <= REFUSALS; refused += 1) {
      await page.getByRole("button", { exact: true, name: "Refuse" }).click();
      await expect(page.getByRole("alert").filter({ hasText: REFUSED })).toHaveCount(refused);
    }
    await expect(page.locator("[data-toast-region]")).toHaveCount(1);
    await expect(page.locator("#toasts [data-toast]")).toHaveCount(2 + REFUSALS);
    const boxes = await Promise.all((await toasts.all()).map((toast) => toast.boundingBox()));
    for (const [index, box] of boxes.entries()) {
      for (const other of boxes.slice(index + 1)) {
        const apart =
          box.y + box.height <= other.y ||
          other.y + other.height <= box.y ||
          box.x + box.width <= other.x ||
          other.x + other.width <= box.x;
        expect(apart, JSON.stringify([box, other])).toBe(true);
      }
    }
  });
}
