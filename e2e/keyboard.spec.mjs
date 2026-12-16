import { expect } from "@playwright/test";
import { createTask, test, uniqueTitle } from "./fixtures.mjs";

const SECOND = 1000;

test("the row menu opens on Enter, moves on the arrows and closes on Escape", async ({ page }) => {
  const title = uniqueTitle("Menu row");
  await createTask(page, title);
  await page.goto(`/tasks?q=${encodeURIComponent(title)}`);
  const button = page.getByRole("button", { name: `More actions for ${title}` });
  await button.focus();
  await page.keyboard.press("Enter");

  const menu = page.getByRole("menu", { name: `More actions for ${title}` });
  await expect(menu).toBeVisible();
  const items = menu.getByRole("menuitem");
  await expect(items.nth(0)).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(items.nth(1)).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(items.nth(2)).toBeFocused();
  await page.keyboard.press("End");
  await expect(items.last()).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(items.first()).toBeFocused();
  await page.keyboard.press("ArrowUp");
  await expect(items.last()).toBeFocused();
  await page.keyboard.press("Home");
  await expect(items.first()).toBeFocused();

  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
  await expect(button).toBeFocused();
});

test("an entry of the row menu is activated by keyboard", async ({ page }) => {
  const title = uniqueTitle("Menu done");
  await createTask(page, title);
  await page.goto(`/tasks?q=${encodeURIComponent(title)}`);
  const row = page.getByRole("row", { name: new RegExp(title, "u") });
  await expect(row.getByRole("cell", { exact: true, name: "open" })).toBeVisible();

  await row.getByRole("button", { name: `More actions for ${title}` }).focus();
  await page.keyboard.press("Enter");
  await page.getByRole("menuitem", { name: "Mark as done" }).press("Enter");

  await expect(page.getByText(`${title} is done.`)).toBeVisible();
  // the list refreshes itself on the event of the response
  await expect(row.getByRole("cell", { exact: true, name: "done" })).toBeVisible();
});

test("the tabs move on the arrows and the lazy tab loads once", async ({ page }) => {
  await page.goto(await createTask(page, uniqueTitle("Tabs")));
  const history = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/history")) {
      history.push(request.url());
    }
  });

  const tab = (name) => page.getByRole("tab", { exact: true, name });
  await tab("Overview").focus();
  await page.keyboard.press("ArrowRight");
  await expect(tab("Description")).toBeFocused();
  await expect(tab("Description")).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("tabpanel", { name: "Description" })).toBeVisible();
  expect(history).toHaveLength(0);

  await page.keyboard.press("End");
  await expect(tab("History")).toBeFocused();
  const panel = page.getByRole("tabpanel", { name: "History" });
  await expect(panel.getByText("Created")).toBeVisible();
  expect(history).toHaveLength(1);

  await page.keyboard.press("ArrowRight");
  await expect(tab("Overview")).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await expect(tab("History")).toBeFocused();
  await page.keyboard.press("Home");
  await expect(tab("Overview")).toBeFocused();
  await expect(tab("Overview")).toHaveAttribute("aria-selected", "true");
  await expect(panel).toBeHidden();
  expect(history).toHaveLength(1);
});

test("typing in the search and pressing Enter sends the query once", async ({ page }) => {
  const title = uniqueTitle("Searched");
  await createTask(page, title);
  // the clock of the page stands still until told otherwise, so the delay of the search is ours
  await page.clock.install({ time: 0 });
  await page.clock.pauseAt(SECOND);
  await page.goto("/tasks");
  const searches = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/search") {
      searches.push(request.url());
    }
  });

  const search = page.getByRole("searchbox", { name: "Find a task" });
  await search.click();
  await search.pressSequentially(title);
  await search.press("Enter");

  await expect(
    page.getByRole("list", { name: "Found" }).getByRole("link", { name: title }),
  ).toBeVisible();
  // the delayed request of the typing, which would repeat the Enter, is due now
  await page.clock.runFor(SECOND);
  await expect(search).toBeFocused();
  await expect.poll(() => searches.length).toBe(1);

  // the control: the same wait, without Enter, does send the delayed request, so the count of one
  // above is the dropped repeat and not a clock which never fires
  await search.pressSequentially("x");
  await page.clock.runFor(SECOND);
  await expect
    .poll(() => searches.map((url) => new URL(url).searchParams.get("find")))
    .toEqual([title, `${title}x`]);
});

test("the answer region of the search is in the accessibility tree before its first answer", async ({
  page,
}) => {
  await page.goto("/tasks");
  const found = page.locator("#found");
  await expect(found).toBeEmpty();
  await expect(found).toHaveAttribute("aria-live", "polite");
  // a live region hidden until its first answer is not announced as it is filled
  const hidden = await found.evaluate((region) => {
    for (let at = region; at; at = at.parentElement) {
      const style = getComputedStyle(at);
      if (style.display === "none" || style.visibility === "hidden") {
        return true;
      }
    }
    return false;
  });
  expect(hidden).toBe(false);
});
