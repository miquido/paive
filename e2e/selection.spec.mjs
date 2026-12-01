import AxeBuilder from "@axe-core/playwright";
import { expect } from "@playwright/test";
import { createTasks, test } from "./fixtures.mjs";

const TAGS = ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"];
const PER_PAGE = 8;
const FIRST = 0;
const SECOND = 1;
const THIRD = 2;
const FOURTH = 3;

/** The tasks of one spec, listed alone: the list is filtered by their common title. */
const open = async (page, total) => {
  const { common, titles } = await createTasks(page, "Bulk", total);
  await page.goto(`/tasks?q=${encodeURIComponent(common)}`);
  await expect(page.getByRole("checkbox", { name: `Select ${titles[FIRST]}` })).toBeVisible();
  return { common, titles };
};

const bar = (page, name = "Bulk actions") => page.getByRole("form", { name });
const count = (page, name) => bar(page, name).getByRole("status");
const row = (page, title) => page.getByRole("checkbox", { name: `Select ${title}` });
const pagination = (page) => page.getByRole("navigation", { name: "Pagination" });
const indeterminate = (box) => box.evaluate((input) => input.indeterminate);

test("a row is selected by its checkbox, which is named by the row, and counted", async ({
  page,
}) => {
  const { titles } = await open(page, 4);
  await expect(count(page)).toHaveText("Selected: 0");
  const done = bar(page).getByRole("button", { name: "Mark done" });
  await expect(done).toHaveAttribute("aria-disabled", "true");
  // dimmed for assistive technology, never disabled: it keeps the focus
  await expect(done).toHaveJSProperty("disabled", false);

  await row(page, titles[FIRST]).check();
  await row(page, titles[THIRD]).check();
  await expect(count(page)).toHaveText("Selected: 2");
  await expect(done).not.toHaveAttribute("aria-disabled", "true");
  await expect(row(page, titles[SECOND])).not.toBeChecked();

  await row(page, titles[FIRST]).uncheck();
  await expect(count(page)).toHaveText("Selected: 1");
  await row(page, titles[THIRD]).uncheck();
  await expect(count(page)).toHaveText("Selected: 0");
  await expect(done).toHaveAttribute("aria-disabled", "true");
});

test("the count is a polite status which is there from the start", async ({ page }) => {
  await open(page, 2);
  await expect(count(page)).toBeVisible();
  // the role "status" is a polite live region: nothing else is needed for it to be announced
  await expect(bar(page).locator("[role=status]")).toHaveCount(1);
  await expect(bar(page).locator("[aria-live=assertive]")).toHaveCount(0);
});

test("select all selects the rows shown and is partly checked for some", async ({ page }) => {
  const { titles } = await open(page, 4);
  const all = page.getByRole("checkbox", { name: "Select all shown rows" });
  await all.check();
  for (const title of titles) {
    await expect(row(page, title)).toBeChecked();
  }
  await expect(count(page)).toHaveText("Selected: 4");
  await expect(all).toBeChecked();
  expect(await indeterminate(all)).toBe(false);

  await row(page, titles[SECOND]).uncheck();
  await expect(all).not.toBeChecked();
  expect(await indeterminate(all)).toBe(true);
  await expect(count(page)).toHaveText("Selected: 3");

  await all.check();
  await expect(count(page)).toHaveText("Selected: 4");
  await all.uncheck();
  await expect(count(page)).toHaveText("Selected: 0");
  expect(await indeterminate(all)).toBe(false);
});

test("Shift selects the range since the last row, by click and by keyboard", async ({ page }) => {
  const { titles } = await open(page, 6);
  await row(page, titles[FIRST]).click();
  await row(page, titles[FOURTH]).click({ modifiers: ["Shift"] });
  await expect(count(page)).toHaveText("Selected: 4");
  await expect(row(page, titles[THIRD])).toBeChecked();
  await expect(row(page, titles[4])).not.toBeChecked();

  await bar(page).getByRole("button", { name: "Clear selection" }).click();
  await expect(count(page)).toHaveText("Selected: 0");
  await expect(row(page, titles[SECOND])).not.toBeChecked();

  // the keyboard: Space, then Shift and Space on a row further down
  await row(page, titles[SECOND]).focus();
  await page.keyboard.press("Space");
  await row(page, titles[4]).focus();
  await page.keyboard.press("Shift+Space");
  await expect(count(page)).toHaveText("Selected: 4");
  await expect(row(page, titles[FOURTH])).toBeChecked();
});

test("the selection survives sorting and paging, rows which are not shown included", async ({
  page,
}) => {
  const { titles } = await open(page, PER_PAGE + 2);
  const [first] = titles;
  const last = titles.at(-1);
  await row(page, first).check();
  await row(page, titles[SECOND]).check();
  await expect(count(page)).toHaveText("Selected: 2");

  await pagination(page).getByRole("button", { name: "Next" }).click();
  await expect(page.getByText("Page 2 of 2")).toBeVisible();
  // the keys of the page left are kept, and their rows are not here
  await expect(row(page, first)).toHaveCount(0);
  await expect(count(page)).toHaveText("Selected: 2");
  await row(page, last).check();
  await expect(count(page)).toHaveText("Selected: 3");

  await pagination(page).getByRole("button", { name: "Previous" }).click();
  await expect(page.getByText("Page 1 of 2")).toBeVisible();
  await expect(row(page, first)).toBeChecked();
  await expect(row(page, titles[SECOND])).toBeChecked();
  await expect(row(page, titles[THIRD])).not.toBeChecked();
  await expect(count(page)).toHaveText("Selected: 3");

  // sorted the other way: the last title is the first row now, and it is still selected
  await page.getByRole("button", { name: "Title" }).click();
  await expect(page.getByRole("columnheader", { name: "Title" })).toHaveAttribute(
    "aria-sort",
    "descending",
  );
  await expect(row(page, last)).toBeChecked();
  await expect(count(page)).toHaveText("Selected: 3");
  const submitted = await page.evaluate(
    () => new FormData(document.getElementById("tasks-bulk")).getAll("selected").length,
  );
  expect(submitted).toBe(3);
});

test("a bulk action acts on the keys of every page and leaves nothing selected", async ({
  page,
}) => {
  const { titles } = await open(page, PER_PAGE + 2);
  const last = titles.at(-1);
  await row(page, titles[FIRST]).check();
  await pagination(page).getByRole("button", { name: "Next" }).click();
  await expect(page.getByText("Page 2 of 2")).toBeVisible();
  await row(page, last).check();
  await expect(count(page)).toHaveText("Selected: 2");

  await bar(page).getByRole("button", { name: "Mark done" }).click();
  await expect(page.getByText("Marked done: 2.")).toBeVisible();
  await expect(count(page)).toHaveText("Selected: 0");
  await expect(row(page, last)).not.toBeChecked();
  await expect(
    page.getByRole("row", { name: new RegExp(last, "u") }).getByRole("cell", { name: "done" }),
  ).toBeVisible();
  await expect(bar(page).getByRole("button", { name: "Mark done" })).toHaveAttribute(
    "aria-disabled",
    "true",
  );
  // the first task, on the other page, was marked too
  await pagination(page).getByRole("button", { name: "Previous" }).click();
  await expect(
    page.getByRole("row", { name: new RegExp(titles[FIRST], "u") }).getByRole("cell", {
      name: "done",
    }),
  ).toBeVisible();
  await expect(count(page)).toHaveText("Selected: 0");
});

test("a confirmed DELETE sends the keys of the selection and removes the rows", async ({
  page,
}) => {
  const { titles } = await open(page, 4);
  await row(page, titles[SECOND]).check();
  await row(page, titles[THIRD]).check();
  const requests = [];
  page.on("request", (request) => {
    if (request.method() === "DELETE") {
      requests.push(request.url());
    }
  });
  page.once("dialog", (dialog) => dialog.accept());
  await bar(page).getByRole("button", { name: "Delete" }).click();

  await expect(page.getByText("Deleted: 2.")).toBeVisible();
  await expect(row(page, titles[SECOND])).toHaveCount(0);
  await expect(row(page, titles[THIRD])).toHaveCount(0);
  await expect(row(page, titles[FIRST])).toBeVisible();
  await expect(count(page)).toHaveText("Selected: 0");
  expect(requests).toHaveLength(1);
});

test("a refused confirmation sends nothing and keeps the selection", async ({ page }) => {
  const { titles } = await open(page, 3);
  await row(page, titles[FIRST]).check();
  page.once("dialog", (dialog) => dialog.dismiss());
  await bar(page).getByRole("button", { name: "Delete" }).click();
  await expect(count(page)).toHaveText("Selected: 1");
  await expect(row(page, titles[FIRST])).toBeChecked();
});

test("with nothing selected a bulk action sends nothing and keeps the focus", async ({ page }) => {
  await open(page, 2);
  const requests = [];
  const dialogs = [];
  page.on("request", (request) => {
    if (request.url().includes("/tasks/bulk")) {
      requests.push(request.url());
    }
  });
  page.on("dialog", (dialog) => {
    dialogs.push(dialog.message());
    dialog.dismiss();
  });
  const done = bar(page).getByRole("button", { name: "Mark done" });
  await done.focus();
  await page.keyboard.press("Enter");
  // the click is forced: a control which is aria-disabled is not "enabled" for the test
  await done.click({ force: true });
  // a confirmation which would ask about nothing is not shown either
  await bar(page).getByRole("button", { name: "Delete" }).click({ force: true });
  await expect(page.getByText("Marked done")).toHaveCount(0);
  expect(requests).toEqual([]);
  expect(dialogs).toEqual([]);
  await expect(bar(page).getByRole("button", { name: "Delete" })).toBeFocused();
});

test("clear selection unselects every row, the ones not shown too", async ({ page }) => {
  const { titles } = await open(page, PER_PAGE + 1);
  await row(page, titles[FIRST]).check();
  await pagination(page).getByRole("button", { name: "Next" }).click();
  await row(page, titles.at(-1)).check();
  await expect(count(page)).toHaveText("Selected: 2");
  await bar(page).getByRole("button", { name: "Clear selection" }).click();
  await expect(count(page)).toHaveText("Selected: 0");
  await pagination(page).getByRole("button", { name: "Previous" }).click();
  await expect(row(page, titles[FIRST])).not.toBeChecked();
  await expect(count(page)).toHaveText("Selected: 0");
});

test("the keyboard alone selects rows and runs an action", async ({ browserName, page }) => {
  const { titles } = await open(page, 3);
  const box = row(page, titles[FIRST]);
  await box.focus();
  await page.keyboard.press("Space");
  await expect(box).toBeChecked();
  // WebKit's Tab skips links and buttons, unless with Option
  await page.keyboard.press(browserName === "webkit" ? "Alt+Tab" : "Tab");
  await expect(page.getByRole("link", { name: titles[FIRST] })).toBeFocused();
  await expect(count(page)).toHaveText("Selected: 1");
  await bar(page).getByRole("button", { name: "Mark done" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Marked done: 1.")).toBeVisible();
});

test("a bar outside the table follows it when it is replaced; keys without a row are dropped", async ({
  page,
}) => {
  await page.goto("/lab");
  const people = page.getByRole("form", { name: "People" });
  const box = (name) => page.getByRole("checkbox", { name: `Select ${name}` });
  await box("Ada Lovelace").check();
  await box("Linus Torvalds").check();
  await expect(people.getByRole("status")).toHaveText("Selected: 2");

  // a table of two rows: the key of a row which is gone is dropped (scope "shown"), and the bar,
  // which the answer does not replace, shows it
  await page.getByRole("button", { exact: true, name: "Only two" }).click();
  await expect(box("Linus Torvalds")).toHaveCount(0);
  await expect(box("Ada Lovelace")).toBeChecked();
  await expect(people.getByRole("status")).toHaveText("Selected: 1");
});

test("a table of scope shown never drops a key which the server wrote in its answer", async ({
  page,
}) => {
  await page.goto("/lab");
  const people = page.getByRole("form", { name: "People" });
  await page.getByRole("checkbox", { name: "Select Margaret Hamilton" }).check();
  await expect(people.getByRole("status")).toHaveText("Selected: 1");

  // the answer shows two rows, none of them Margaret, and writes her key as a kept input itself
  await page.getByRole("button", { name: "Only two, keeping Margaret" }).click();
  await expect(page.getByRole("checkbox", { name: "Select Margaret Hamilton" })).toHaveCount(0);
  const sent = await page.evaluate(() =>
    new FormData(document.getElementById("lab-people-bar")).getAll("people"),
  );
  expect(sent).toEqual(["margaret"]);
  await expect(people.getByRole("status")).toHaveText("Selected: 1");
});

test("a bar outside the table which was answered is cleared, the keys of other pages too", async ({
  page,
}) => {
  await page.goto("/lab");
  const scientists = page.getByRole("form", { name: "Scientists" });
  const box = (name) => page.getByRole("checkbox", { name: `Select ${name}` });
  const dismiss = scientists.getByRole("button", { name: "Dismiss" });
  const posts = [];
  page.on("request", (request) => {
    if (request.method() === "POST") {
      posts.push(request.postData());
    }
  });

  // one key on each of two pages: the one of the first is kept by the bar, with no row
  await box("Katherine Johnson").check();
  await page.getByRole("button", { name: "Second page" }).click();
  await expect(box("Katherine Johnson")).toHaveCount(0);
  await box("Annie Easley").check();
  await expect(scientists.getByRole("status")).toHaveText("Selected: 2");

  await dismiss.click();
  // the answer is a table of the first page, which the bar does not belong to: it is cleared
  await expect(box("Dorothy Vaughan")).toBeVisible();
  await expect(box("Katherine Johnson")).toHaveCount(0);
  await expect(scientists.getByRole("status")).toHaveText("Selected: 0");
  expect(posts).toHaveLength(1);
  expect(posts[0]?.split("&").toSorted()).toEqual(["scientists=annie", "scientists=katherine"]);
  const sent = await page.evaluate(() =>
    new FormData(document.getElementById("lab-pages-bar")).getAll("scientists"),
  );
  expect(sent).toEqual([]);
  await expect(dismiss).toHaveAttribute("aria-disabled", "true");

  // nothing is selected, so nothing is sent again
  await dismiss.click({ force: true });
  expect(posts).toHaveLength(1);
});

test("a key is never sent twice: a kept input of a row which is shown is the row's", async ({
  page,
}) => {
  await page.goto("/lab");
  const people = page.getByRole("form", { name: "People" });
  await page.evaluate(() => {
    const kept = document.createElement("input");
    kept.type = "hidden";
    kept.name = "people";
    kept.value = "ada";
    kept.setAttribute("form", "lab-people-bar");
    kept.setAttribute("data-selection", "kept");
    document.getElementById("lab-people-bar").append(kept);
  });
  await page.getByRole("checkbox", { name: "Select Grace Hopper" }).check();
  await expect(page.getByRole("checkbox", { name: "Select Ada Lovelace" })).toBeChecked();
  await expect(people.getByRole("status")).toHaveText("Selected: 2");
  const sent = await page.evaluate(() =>
    new FormData(document.getElementById("lab-people-bar")).getAll("people"),
  );
  expect(sent.toSorted()).toEqual(["ada", "grace"]);
});

test("a swap which leaves a bar alone leaves its selection alone", async ({ page }) => {
  await page.goto("/lab");
  const people = page.getByRole("form", { name: "People" });
  await page.getByRole("checkbox", { name: "Select Ada Lovelace" }).check();
  await page.evaluate(() => {
    const kept = document.createElement("input");
    kept.type = "hidden";
    kept.name = "people";
    kept.value = "elsewhere";
    kept.setAttribute("form", "lab-people-bar");
    kept.setAttribute("data-selection", "kept");
    document.getElementById("lab-people-bar").append(kept);
  });
  // an answer of the page which has nothing to do with the table
  await page.getByRole("button", { name: "Notify" }).click();
  await expect(page.getByText("Done.")).toBeVisible();
  const sent = await page.evaluate(() =>
    new FormData(document.getElementById("lab-people-bar")).getAll("people"),
  );
  expect(sent.toSorted()).toEqual(["ada", "elsewhere"]);
  await expect(people.getByRole("status")).toHaveText("Selected: 2");
});

test("rows added to a table come unchecked, and the box of the head is partly checked", async ({
  page,
}) => {
  await page.goto("/lab");
  const people = page.getByRole("form", { name: "People" });
  const all = page
    .getByRole("region", { exact: true, name: "Team" })
    .getByRole("checkbox", { name: "Select all shown rows" });
  await all.check();
  await expect(people.getByRole("status")).toHaveText("Selected: 4");
  await page.getByRole("button", { name: "Add the rest" }).click();
  await expect(page.getByRole("checkbox", { name: "Select Alan Turing" })).not.toBeChecked();
  expect(await indeterminate(all)).toBe(true);
  await expect(people.getByRole("status")).toHaveText("Selected: 4");
  await all.check();
  await expect(people.getByRole("status")).toHaveText("Selected: 6");
  expect(await indeterminate(all)).toBe(false);
});

test("a GET and a DELETE of the bar are sent the selected keys", async ({ page }) => {
  await page.goto("/lab");
  const people = page.getByRole("form", { name: "People" });
  await page.getByRole("checkbox", { name: "Select Grace Hopper" }).check();
  await page.getByRole("checkbox", { name: "Select Margaret Hamilton" }).check();
  await people.getByRole("button", { name: "Choose" }).click();
  await expect(page.getByText("Chosen: grace, margaret")).toBeVisible();

  await people.getByRole("button", { name: "Remove" }).click();
  await expect(page.getByText("Removed: grace, margaret")).toBeVisible();
  // nothing was swapped over the table: the selection stays
  await expect(people.getByRole("status")).toHaveText("Selected: 2");
});

test("a selection has no violations of accessibility", async ({ page }) => {
  const { titles } = await open(page, 4);
  await row(page, titles[FIRST]).check();
  await row(page, titles[SECOND]).check();
  await expect(count(page)).toHaveText("Selected: 2");
  const { violations } = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(
    violations.map(({ id, nodes }) => ({
      id,
      targets: nodes.map((node) => node.target.join(" ")),
    })),
  ).toEqual([]);
});
