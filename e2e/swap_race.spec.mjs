import { expect } from "@playwright/test";
import { HTTP, TASK_PAGE, TITLE, test, uniqueTitle } from "./fixtures.mjs";

const SETTLE_MS = 500;
const SUMMARY = { name: "There is a problem" };

// Runs in the page before its scripts. For the first refused form the page shows, a
// MutationObserver - so right after the insertion, before the next task - does what `action` says:
// "focus-later" focuses the title from a timer, "click-save" clicks Save.
const onRefusedForm = (page, action) =>
  page.addInitScript((what) => {
    let done = false;
    addEventListener("DOMContentLoaded", () => {
      new MutationObserver(() => {
        const title = document.getElementById("pv-title");
        if (done || title?.getAttribute("aria-invalid") !== "true") {
          return;
        }
        done = true;
        if (what === "focus-later") {
          setTimeout(() => title.focus(), 0);
        } else {
          document.querySelector("button[type=submit]").click();
        }
      }).observe(document, { childList: true, subtree: true });
    });
  }, action);

test("the focus a script gives the title of a refused form is not taken away", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  // the first task after the insertion, where the browser's own autofocus, or one of htmx after
  // its settle delay, used to take the focus from what was focused meanwhile
  await onRefusedForm(page, "focus-later");
  await page.goto("/tasks/new");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("textbox", { name: TITLE })).toHaveAttribute("aria-invalid", "true");

  // well after both of them would have moved it
  await page.waitForTimeout(SETTLE_MS);
  const title = page.getByRole("textbox", { name: TITLE });
  await expect(title).toBeFocused();
  const typed = uniqueTitle("Kept");
  await title.fill(typed);
  await page.waitForTimeout(SETTLE_MS);
  await expect(title).toHaveValue(typed);
  await expect(title).toBeFocused();
});

test("the summary takes the focus of a refused form, once", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  await page.addInitScript(() => {
    globalThis.focused = [];
    document.addEventListener("focusin", (event) => globalThis.focused.push(event.target.id), true);
  });
  await page.goto("/tasks/new");
  await page.getByRole("button", { name: "Save" }).click();
  const summary = page.getByRole("group", SUMMARY);
  await expect(summary).toBeFocused();
  await page.waitForTimeout(SETTLE_MS);
  await expect(summary).toBeFocused();
  // the Save button which was clicked, then the summary: nothing in between and nothing after
  const id = await summary.getAttribute("id");
  const focused = await page.evaluate(() => globalThis.focused);
  expect(focused.filter((one) => one === id)).toHaveLength(1);
  expect(focused.at(-1)).toBe(id);
});

test("a click on Save right after the form was swapped in is sent by htmx", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  const requests = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/tasks") {
      requests.push(`${request.method()} ${request.url()}`);
    }
  });
  // the click is made in the observer of the insertion: where the new form was visible but not
  // yet wired by htmx, it was a native submit, a GET with every field in the address
  await onRefusedForm(page, "click-save");
  await page.goto("/tasks/new");
  const posted = () => requests.filter((request) => request.startsWith("POST ")).length;
  await page.getByRole("button", { name: "Save" }).click();
  await expect.poll(posted).toBe(2);

  expect(requests.every((request) => request.startsWith("POST "))).toBe(true);
  await expect(page).toHaveURL("/tasks/new");
  await expect(page.getByRole("group", SUMMARY)).toBeVisible();
});

test("a form which is accepted after a refusal still goes through", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  await page.goto("/tasks/new");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("group", SUMMARY)).toBeFocused();
  await page.getByRole("textbox", { name: TITLE }).fill(uniqueTitle("After refusal"));
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page).toHaveURL(TASK_PAGE);
});
