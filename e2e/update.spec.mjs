import { expect } from "@playwright/test";
import {
  createTask,
  createTasks,
  HTTP,
  PER_PAGE,
  TASK_PAGE,
  TITLE,
  test,
  uniqueTitle,
} from "./fixtures.mjs";

const UPDATE_ANSWER = /<hx-partial /u;
const REMOVABLE = /removable/iu;
const NOWHERE = "#nowhere";

const listOf = (page, common) => page.goto(`/tasks?q=${encodeURIComponent(common)}`);

test("a button with no target of its own updates the views the answer names", async ({ page }) => {
  const title = uniqueTitle("Updated by name");
  await createTask(page, title);
  await listOf(page, title);
  const row = page.getByRole("row", { name: new RegExp(title, "u") });
  await expect(row.getByRole("cell", { exact: true, name: "open" })).toBeVisible();

  const [answer] = await Promise.all([
    page.waitForResponse((response) => response.url().includes("/done")),
    (async () => {
      await row.getByRole("button", { name: `Actions for ${title}` }).click();
      await page.getByRole("menuitem", { name: "Mark as done" }).click();
    })(),
  ]);

  // the answer is a toast alone and the event, which the list listens to: nothing is swapped
  // into the menu item which asked
  expect(answer.headers()["hx-reswap"]).toBe("none");
  expect(answer.headers()["hx-trigger"]).toBe("tasks:changed");
  await expect(page.getByText(`${title} is done.`)).toBeVisible();
  await expect(row.getByRole("cell", { exact: true, name: "done" })).toBeVisible();
});

test("an answer which refuses the form replaces it by its view and focuses the summary", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable);
  await page.goto("/tasks/new");
  const [answer] = await Promise.all([
    page.waitForResponse((response) => response.request().method() === "POST"),
    page.getByRole("button", { name: "Save" }).click(),
  ]);

  expect(answer.status()).toBe(HTTP.unprocessable);
  expect(answer.headers()["hx-reswap"]).toBe("none");
  expect(await answer.text()).toMatch(UPDATE_ANSWER);
  await expect(page.getByRole("group", { name: "There is a problem" })).toBeFocused();
  await expect(page.getByRole("textbox", { name: TITLE })).toHaveAttribute("aria-invalid", "true");
  await expect(page).toHaveURL("/tasks/new");
  // one form, replaced - not a second inside the first
  await expect(page.getByRole("form", { name: "Task" })).toHaveCount(1);
});

test("a form sent again after its refusal is replaced once more and then accepted", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable);
  await page.goto("/tasks/new");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("textbox", { name: TITLE })).toHaveAttribute("aria-invalid", "true");

  // typed and sent again, the form is replaced once more and keeps what was typed. The refused
  // form is visible before htmx settles it, and the settling focuses the summary: a fill landing
  // between its focus and its typing loses the text to the summary, so it is typed until it stays
  const typed = uniqueTitle("Second try");
  const title = page.getByRole("textbox", { name: TITLE });
  await expect(async () => {
    await title.fill(typed);
    await expect(title).toHaveValue(typed, { timeout: 100 });
  }).toPass();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page).toHaveURL(TASK_PAGE);
});

test("the list answers one request by replacing its view, marking it busy meanwhile", async ({
  page,
}) => {
  const { common } = await createTasks(page, "Busy", PER_PAGE + 1);
  await listOf(page, common);
  const region = page.locator("#tasks");
  const sort = page.getByRole("button", { name: "Title" });
  await expect(region).toBeVisible();

  let release = () => undefined;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  await page.route("**/tasks/list?**", async (route) => {
    await gate;
    await route.continue();
  });
  await sort.click();

  // the button carries no target: the hint is what is marked, and the button is left alone
  await expect(region).toHaveAttribute("aria-busy", "true");
  await expect(sort).not.toHaveAttribute("aria-busy", "true");
  release();
  await expect(region).not.toHaveAttribute("aria-busy", "true");
  await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
});

test("a control with a target of its own is left alone when the answer places its parts", async ({
  page,
}) => {
  const { common, titles } = await createTasks(page, "Paged", PER_PAGE + 1);
  await listOf(page, common);
  const next = page.getByRole("navigation", { name: "Pagination" }).getByRole("button", {
    name: "Next",
  });
  await next.click();

  // the answer replaced the region the buttons are in, which holds the next page now
  await expect(page.getByRole("link", { name: titles.at(-1) })).toBeVisible();
  await expect(page.getByText("Page 2 of 2")).toBeVisible();
  // the focus of the button which was replaced goes to the control which took its place
  await expect(page.locator("#tasks :focus")).toHaveCount(1);
});

test("an answer which removes an element takes it out, the one which asked included", async ({
  page,
}) => {
  await page.goto("/lab");
  const tag = page.getByRole("button", { name: REMOVABLE });
  await expect(tag).toHaveCount(1);
  await tag.click();
  await expect(page.getByRole("button", { name: REMOVABLE })).toHaveCount(0);
});

test("a partial for an element the page does not hold is warned of, naming it", async ({
  page,
}) => {
  const warnings = [];
  page.on("console", (message) => {
    if (message.type() === "warning") {
      warnings.push(message.text());
    }
  });
  await page.route("**/lab/tag", (route) =>
    route.fulfill({
      body: [
        "<hx-partial hx-target=",
        `"${NOWHERE}"`,
        ' hx-swap="outerHTML"><p>x</p></hx-partial>',
      ].join(""),
      contentType: "text/html",
      headers: { "HX-Reswap": "none" },
    }),
  );
  await page.goto("/lab");
  await page.getByRole("button", { name: REMOVABLE }).click();

  await expect.poll(() => warnings.some((text) => text.includes(NOWHERE))).toBe(true);
  // nothing was changed by it
  await expect(page.getByRole("button", { name: REMOVABLE })).toHaveCount(1);
});

test("with several views in the answer the focus goes where it was", async ({ page }) => {
  const { common } = await createTasks(page, "Focus", PER_PAGE + 1);
  await listOf(page, common);
  await page.route("**/tasks/list?**", async (route) => {
    const response = await route.fetch();
    // a view which holds a control comes first, the one which held the focus after it
    const elsewhere = [
      '<hx-partial hx-target="#found" hx-swap="innerHTML">',
      '<button type="button">Elsewhere</button></hx-partial>',
    ].join("");
    await route.fulfill({ body: elsewhere + (await response.text()), response });
  });
  await page.getByRole("button", { name: "Title" }).click();

  await expect(page.getByRole("button", { name: "Elsewhere" })).toBeVisible();
  await expect(page.locator("#tasks :focus")).toHaveCount(1);
  await expect(page.getByRole("button", { name: "Elsewhere" })).not.toBeFocused();
});

test("a confirm dialog without a target closes on any answer and takes nothing of it", async ({
  page,
}) => {
  page.tolerate(HTTP.serverError);
  await page.goto(await createTask(page, uniqueTitle("Confirmed")));
  await page.route("**/tasks/*/delete", (route) =>
    route.fulfill({ body: "<p>Refused</p>", contentType: "text/html", status: HTTP.serverError }),
  );
  await page.getByRole("button", { exact: true, name: "Delete" }).click();
  const dialog = page.getByRole("alertdialog", { name: "Delete the task?" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { exact: true, name: "Delete" }).click();

  await expect(dialog).toBeHidden();
  // the refusal is not written into the button which asked
  await expect(page.locator("dialog").getByText("Delete", { exact: true })).toHaveCount(1);
  await expect(page.getByText("Refused")).toHaveCount(0);
  await expect(page.getByRole("button", { exact: true, name: "Delete" })).toBeFocused();
});
