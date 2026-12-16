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
      await row.getByRole("button", { name: `More actions for ${title}` }).click();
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

  // typed and sent again, the form is replaced once more and keeps what was typed
  const typed = uniqueTitle("Second try");
  await page.getByRole("textbox", { name: TITLE }).fill(typed);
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

const ADDED = "#lab-added";
const AT_END = "Reviewer added at the end";
const AT_START = "Reviewer added at the start";
const SETTLED_MS = 300;
const LIST_OF_OPTIONS = /-list$/u;

const addReviewer = async (page, where) => {
  await Promise.all([
    page.waitForResponse((response) => response.url().includes("/lab/reviewers")),
    page.getByRole("button", { name: `Add at the ${where}` }).click(),
  ]);
};

test("an answer which adds to an element places its nodes at the end or the start, set up", async ({
  page,
}) => {
  await page.goto("/lab");
  const added = page.locator(ADDED);
  await addReviewer(page, "end");
  await addReviewer(page, "start");
  await addReviewer(page, "end");

  // the newest at an end, the others and what was there before left as they are
  const expected = [AT_START, AT_END, AT_END];
  const fields = added.locator("input[data-combobox-part=input]");
  await expect(fields).toHaveCount(expected.length);
  expect(await added.locator("label").allTextContents()).toEqual(expected);
  await expect(added.locator(":scope > *").nth(1)).toHaveText("Add a reviewer at either end.");
  // the script of the page set up each added field, as it does for a replaced one
  for (const field of await fields.all()) {
    await expect(field).not.toHaveAttribute("list");
    await expect(field).toHaveAttribute("aria-controls", LIST_OF_OPTIONS);
  }
  await added.getByRole("combobox", { name: AT_START }).fill("Knuth");
  await expect(page.getByRole("option", { name: "Donald Knuth" })).toBeVisible();
});

test("an addition to an element the page does not hold is warned of, and changes nothing", async ({
  page,
}) => {
  const warnings = [];
  page.on("console", (message) => {
    if (message.type() === "warning") {
      warnings.push(message.text());
    }
  });
  await page.goto("/lab");
  await page.locator(ADDED).evaluate((element) => element.remove());
  await addReviewer(page, "end");

  await expect.poll(() => warnings.some((text) => text.includes(ADDED))).toBe(true);
  await expect(page.getByRole("combobox", { name: AT_END })).toHaveCount(0);
});

const announceTasksChanged = (page) =>
  page.evaluate(() => document.dispatchEvent(new CustomEvent("tasks:changed")));

test("the list asks for itself again when the tasks change", async ({ page }) => {
  const { common, titles } = await createTasks(page, "Refreshed", 1);
  await listOf(page, common);
  await expect(page.getByRole("link", { name: titles[0] })).toBeVisible();

  // made elsewhere: the page knows nothing of it until a change is announced
  const later = `${common} #02`;
  await createTask(page, later);
  await expect(page.getByRole("link", { name: later })).toHaveCount(0);
  await announceTasksChanged(page);
  await expect(page.getByRole("link", { name: later })).toBeVisible();
  await expect(page.locator("#tasks")).toHaveCount(1);
});

test("the newest refresh of the list replaces one which is still running", async ({ page }) => {
  const { common, titles } = await createTasks(page, "Newest", 1);
  await listOf(page, common);
  await expect(page.getByRole("link", { name: titles[0] })).toBeVisible();

  let release = () => undefined;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  let asked = 0;
  let held = Promise.resolve();
  await page.route("**/tasks/list?**", (route) => {
    asked += 1;
    if (asked > 1) {
      return route.continue();
    }
    // the first answer comes last, and would put a stale list in place of the newer one
    held = (async () => {
      await gate;
      try {
        await route.fulfill({
          body: '<hx-partial hx-target="#tasks" hx-swap="outerHTML"><div id="tasks">Stale</div></hx-partial>',
          contentType: "text/html",
          headers: { "HX-Reswap": "none" },
        });
      } catch {
        // the request was given up by the page
      }
    })();
    return held;
  });

  const first = page.waitForRequest((request) => request.url().includes("/tasks/list?"));
  await announceTasksChanged(page);
  await first;
  const [answer] = await Promise.all([
    page.waitForResponse(
      (response) => response.url().includes("/tasks/list?") && response.status() === HTTP.ok,
    ),
    announceTasksChanged(page),
  ]);
  expect(answer.headers()["hx-reswap"]).toBe("none");
  release();
  await held;
  await page.waitForTimeout(SETTLED_MS);

  expect(asked).toBe(2);
  await expect(page.getByText("Stale", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("link", { name: titles[0] })).toBeVisible();
});

test("lazy content replaces its placeholder once, after it appears", async ({ page }) => {
  let release = () => undefined;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  let asked = 0;
  await page.route("**/lab/figures", async (route) => {
    asked += 1;
    await gate;
    await route.continue();
  });
  await page.goto("/lab");
  const section = page.locator("section", {
    has: page.getByRole("heading", { name: "Loaded later" }),
  });
  await expect(section.getByRole("status")).toHaveText("Loading…");

  release();
  await expect(section.getByText("Reviews")).toBeVisible();
  await expect(section.getByRole("status")).toHaveCount(0);
  await page.waitForTimeout(SETTLED_MS);
  expect(asked).toBe(1);
});
