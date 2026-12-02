import { expect } from "@playwright/test";
import { createTask, test, uniqueTitle } from "./fixtures.mjs";

const TAB_STEPS = 6;

const OVERLAYS = [
  { dialog: "Details", opener: "Details", role: "dialog" },
  { dialog: "Attachments", opener: "Attachments", role: "dialog" },
  { dialog: "Delete the task?", opener: "Delete", role: "alertdialog" },
];

// A modal dialog makes the page behind it inert: Tab runs through the dialog and then through the
// browser itself (the document is the active element), never to a control of the page.
const focusStaysIn = (dialog) =>
  expect
    .poll(() =>
      dialog.evaluate(
        (element) =>
          document.activeElement === document.body || element.contains(document.activeElement),
      ),
    )
    .toBe(true);

for (const { dialog: name, opener: label, role } of OVERLAYS) {
  test(`${name} keeps the focus inside, closes on Escape and gives the focus back`, async ({
    page,
  }) => {
    await page.goto(await createTask(page, uniqueTitle("Overlay")));
    const opener = page.getByRole("button", { exact: true, name: label });
    await opener.click();

    const dialog = page.getByRole(role, { name });
    await expect(dialog).toBeVisible();
    await expect(dialog.locator(":focus")).toHaveCount(1);

    for (let step = 0; step < TAB_STEPS; step += 1) {
      await page.keyboard.press("Tab");
      await focusStaysIn(dialog);
    }
    for (let step = 0; step < TAB_STEPS; step += 1) {
      await page.keyboard.press("Shift+Tab");
      await focusStaysIn(dialog);
    }

    // still open: the focus never closed it, it only passed through the browser
    await expect(dialog).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(opener).toBeFocused();
  });
}

test("the lazy details of a dialog are loaded when it opens", async ({ page }) => {
  await page.goto(await createTask(page, uniqueTitle("Overlay details")));
  await page.getByRole("button", { exact: true, name: "Details" }).click();
  const dialog = page.getByRole("dialog", { name: "Details" });
  await expect(dialog.getByText("Priority")).toBeVisible();
  await expect(dialog.getByText("low", { exact: true })).toBeVisible();
});

test("a reused dialog shows its first content again and is busy while its load runs", async ({
  page,
}) => {
  await page.goto(await createTask(page, uniqueTitle("Overlay stale")));
  const opener = page.getByRole("button", { exact: true, name: "Details" });
  await opener.click();
  const dialog = page.getByRole("dialog", { name: "Details" });
  await expect(dialog.getByText("Priority")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();

  // the second answer is held back: the dialog is open, shows its placeholder again and is busy
  // until it arrives
  let release = () => undefined;
  const held = new Promise((resolve) => {
    release = resolve;
  });
  await page.route("**/details", async (route) => {
    await held;
    await route.continue();
  });
  await opener.click();
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText("Priority")).toHaveCount(0);
  await expect(dialog.getByRole("status")).toHaveText("Loading…");
  await expect(dialog.locator("[aria-busy='true']")).toHaveCount(1);
  release();
  await expect(dialog.getByText("Priority")).toBeVisible();
  await expect(dialog.locator("[aria-busy]")).toHaveCount(0);
});

test("the confirm dialog can be cancelled and then confirmed", async ({ page }) => {
  await page.goto(await createTask(page, uniqueTitle("Overlay confirm")));
  const opener = page.getByRole("button", { exact: true, name: "Delete" });
  await opener.click();
  const dialog = page.getByRole("alertdialog", { name: "Delete the task?" });
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  await expect(opener).toBeFocused();

  await opener.click();
  await dialog.getByRole("button", { exact: true, name: "Delete" }).click();
  await expect(page).toHaveURL("/tasks");
});
