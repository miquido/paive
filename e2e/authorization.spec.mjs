import { expect } from "@playwright/test";
import { HTTP, PHONE, test } from "./fixtures.mjs";

const BASE36 = 36;
const UNSAVED = /^Unsaved changes: (?<count>\d+)$/u;
const COUNT = /^\d+ of \d+$/u;
const CURRENT = /./u;
const ROLE_PAGE = /\/authorization\/roles\/[a-z0-9-]+$/u;
const BINDINGS_PAGE = /\/authorization\/bindings$/u;
const EFFECTIVE_PAGE = /\/authorization\/effective$/u;
const PATTERN_ERROR = "Use lowercase letters, digits and hyphens";

let counter = 0;

/** A role name which no other test uses (the roles are kept in memory for the whole run). */
const uniqueName = (prefix) => {
  counter += 1;
  return `${prefix}-${Date.now().toString(BASE36)}-${counter}`;
};

/** Creates a role with `tasks:read` the way the form does and returns the path of its page. */
const createRole = async (page, name) => {
  const response = await page.request.post("/authorization/roles", {
    form: { name, permissions: "tasks:read", "pv-lists": "permissions" },
  });
  expect(response.ok()).toBe(true);
  return `/authorization/roles/${name}`;
};

const editor = (page) => page.getByRole("form", { exact: true, name: "Role" });
const group = (page, name) => page.getByRole("group", { exact: true, name });
const head = (set) => set.getByRole("checkbox", { exact: true, name: "Select all" });
// a changed option has the mark of the change after its label, which says "unsaved change"
const permission = (page, key) =>
  page.getByRole("checkbox", { name: new RegExp(`^${key}(?: unsaved change)?$`, "u") });
const count = (set) => set.getByText(COUNT);
const status = (page) => editor(page).locator("[data-unsaved]");
const saveButton = (page) => page.getByRole("button", { exact: true, name: "Save role" });
const tableRow = (page, name) => page.getByRole("row").filter({ hasText: name });
const indeterminate = (box) => box.evaluate((input) => input.indeterminate);

// the page, once the script is running (the head box of a set is shown by it)
const open = async (page, path) => {
  await page.goto(path);
  await expect(head(group(page, "tasks"))).toBeVisible();
};

test("New role opens an empty editor, and Save creates the role", async ({ page }) => {
  const name = uniqueName("made");
  await open(page, "/authorization");
  await page.getByRole("link", { exact: true, name: "New role" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "New role" })).toBeVisible();
  await expect(page.getByRole("textbox", { exact: true, name: "Name" })).toHaveValue("");
  await expect(permission(page, "tasks:read")).not.toBeChecked();
  // a role which is not saved has nothing to delete
  await expect(page.getByRole("button", { name: "Delete role" })).toBeDisabled();

  await page.getByRole("textbox", { name: "Name" }).fill(name);
  await page.getByRole("textbox", { name: "Description" }).fill("Made by a browser test");
  await permission(page, "tasks:read").check();
  await saveButton(page).click();

  await expect(page.getByText(`Role ${name} saved.`)).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`/authorization/roles/${name}$`, "u"));
  // the table shows it, 1 permission and no binding, and it is the one which is open
  await expect(tableRow(page, name)).toHaveAttribute("aria-current", CURRENT);
  await expect(tableRow(page, name).getByRole("cell").nth(0)).toHaveText("1");
  await expect(tableRow(page, name).getByRole("cell").nth(1)).toHaveText("0");
  await expect(page.getByText("Bindings of this role: 0")).toBeVisible();
});

test("the filter shows the roles which match, the open one stays current", async ({ page }) => {
  const name = uniqueName("filtered");
  await createRole(page, name);
  await open(page, "/authorization");
  const filter = page.getByRole("searchbox", { name: "Filter roles" });

  await filter.fill(name);
  await expect(page.getByRole("row")).toHaveCount(2); // the head and the role
  await expect(tableRow(page, name)).toBeVisible();
  await expect(tableRow(page, "admin")).toHaveCount(0);

  await filter.fill("no-role-has-this-name");
  await expect(page.getByText("No role matches.")).toBeVisible();

  await filter.fill("");
  await expect(tableRow(page, "admin")).toBeVisible();
  // the role which is open is marked in the answer too
  await expect(tableRow(page, "admin")).toHaveAttribute("aria-current", CURRENT);
});

test("a link of the table opens the role: its row is current", async ({ page }) => {
  const name = uniqueName("opened");
  await createRole(page, name);
  await open(page, "/authorization");
  await expect(tableRow(page, name)).not.toHaveAttribute("aria-current", CURRENT);

  await page.getByRole("link", { exact: true, name }).click();
  await expect(page).toHaveURL(ROLE_PAGE);
  await expect(page.getByRole("heading", { level: 2, name })).toBeVisible();
  await expect(tableRow(page, name)).toHaveAttribute("aria-current", CURRENT);
  await expect(page.getByRole("textbox", { exact: true, name: "Name" })).toHaveValue(name);
  await expect(permission(page, "tasks:read")).toBeChecked();
});

test("the head box of a group is mixed, checked and cleared, and counts", async ({ page }) => {
  await open(page, await createRole(page, uniqueName("grouped")));
  const tasks = group(page, "tasks");
  await expect(count(tasks)).toHaveText("1 of 4");
  expect(await indeterminate(head(tasks))).toBe(true);

  await head(tasks).click();
  await expect(head(tasks)).toBeChecked();
  expect(await indeterminate(head(tasks))).toBe(false);
  await expect(count(tasks)).toHaveText("4 of 4");
  for (const key of ["tasks:read", "tasks:write", "tasks:assign", "tasks:delete"]) {
    await expect(permission(page, key)).toBeChecked();
  }

  await head(tasks).click();
  await expect(count(tasks)).toHaveText("0 of 4");
  await expect(head(tasks)).not.toBeChecked();
});

test("the unsaved status counts the changes, and Discard takes them back", async ({ page }) => {
  await open(page, await createRole(page, uniqueName("discarded")));
  const tasks = group(page, "tasks");
  await expect(status(page)).toHaveText("");

  await head(tasks).click();
  // the three options which were not checked differ
  await expect(status(page)).toHaveText("Unsaved changes: 3");
  await permission(page, "files:read").check();
  await expect(status(page)).toHaveText("Unsaved changes: 4");

  await page.getByRole("button", { exact: true, name: "Discard" }).click();
  await expect(status(page)).toHaveText("");
  await expect(count(tasks)).toHaveText("1 of 4");
  await expect(permission(page, "tasks:read")).toBeChecked();
  await expect(permission(page, "tasks:write")).not.toBeChecked();
  await expect(permission(page, "files:read")).not.toBeChecked();
});

test("a change is saved: the table and a reload show it", async ({ page }) => {
  const name = uniqueName("changed");
  const path = await createRole(page, name);
  await open(page, path);
  await permission(page, "files:read").check();
  await permission(page, "files:upload").check();
  await saveButton(page).click();
  await expect(page.getByText(`Role ${name} saved.`)).toBeVisible();
  await expect(status(page)).toHaveText("");
  await expect(tableRow(page, name).getByRole("cell").nth(0)).toHaveText("3");

  await page.reload();
  await expect(head(group(page, "tasks"))).toBeVisible();
  await expect(permission(page, "files:read")).toBeChecked();
  await expect(permission(page, "files:upload")).toBeChecked();
  await expect(permission(page, "files:delete")).not.toBeChecked();
  await expect(count(group(page, "files"))).toHaveText("2 of 3");
});

test("a rename is saved under the new name, with its place in the page", async ({ page }) => {
  const name = uniqueName("before");
  const renamed = uniqueName("after");
  await open(page, await createRole(page, name));
  await page.getByRole("textbox", { exact: true, name: "Name" }).fill(renamed);
  await saveButton(page).click();

  await expect(page.getByText(`Role ${renamed} saved.`)).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: renamed })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`/authorization/roles/${renamed}$`, "u"));
  await expect(tableRow(page, renamed)).toHaveAttribute("aria-current", CURRENT);
  await expect(tableRow(page, name)).toHaveCount(0);
});

test("a name which is refused is an error of its field and nothing is saved", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  const taken = uniqueName("taken");
  await createRole(page, taken);
  await open(page, await createRole(page, uniqueName("refused")));
  const field = page.getByRole("textbox", { exact: true, name: "Name" });

  await field.fill("Bad Name");
  await saveButton(page).click();
  await expect(field).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByText(PATTERN_ERROR).first()).toBeVisible();
  await expect(field).toHaveValue("Bad Name");

  // a name of another role is refused, a blank one too
  await field.fill(taken);
  await saveButton(page).click();
  await expect(page.getByText("A role of this name exists already").first()).toBeVisible();
  await field.fill("");
  await saveButton(page).click();
  await expect(page.getByText("Enter a name").first()).toBeVisible();
});

test("Delete role asks first, removes the role and shows the next one", async ({ page }) => {
  page.tolerate(HTTP.notFound);
  const name = uniqueName("deleted");
  await open(page, await createRole(page, name));
  await page.getByRole("button", { exact: true, name: "Delete role" }).click();
  const dialog = page.getByRole("alertdialog", { name: "Delete the role?" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(tableRow(page, name)).toBeVisible();

  await page.getByRole("button", { exact: true, name: "Delete role" }).click();
  await dialog.getByRole("button", { name: "Delete role" }).click();
  await expect(page.getByText(`Role ${name} deleted.`)).toBeVisible();
  await expect(tableRow(page, name)).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 2, name })).toHaveCount(0);
  // the role which took its place is the open one
  await expect(page.locator("tr[aria-current]")).toHaveCount(1);
  await page.goto(`/authorization/roles/${name}`);
  await expect(page.getByText("No such role.")).toBeVisible();
});

test("the system role cannot be deleted: the button is disabled, and the server refuses", async ({
  page,
}) => {
  await open(page, "/authorization/roles/admin");
  await expect(tableRow(page, "admin").getByText("System")).toBeVisible();
  await expect(page.getByRole("button", { exact: true, name: "Delete role" })).toBeDisabled();

  const response = await page.request.delete("/authorization/roles/admin");
  expect(response.status()).toBe(HTTP.conflict);
  await page.reload();
  await expect(tableRow(page, "admin")).toBeVisible();
});

test("the tabs switch the panel, with their icons, and are pages of their own", async ({
  page,
}) => {
  await open(page, "/authorization");
  const tabs = page.getByRole("navigation", { name: "Authorization views" });
  for (const name of ["Roles", "Bindings", "Effective permissions"]) {
    await expect(tabs.getByRole("button", { name }).locator("svg")).toBeVisible();
  }
  await expect(tabs.getByRole("button", { name: "Roles" })).toHaveAttribute(
    "aria-current",
    CURRENT,
  );

  await tabs.getByRole("button", { name: "Bindings" }).click();
  await expect(page).toHaveURL(BINDINGS_PAGE);
  await expect(tabs.getByRole("button", { name: "Bindings" })).toHaveAttribute(
    "aria-current",
    CURRENT,
  );
  await expect(page.getByRole("region", { name: "Bindings" })).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: "Ada Lovelace" })).toContainText("admin");

  await tabs.getByRole("button", { name: "Effective permissions" }).click();
  await expect(page).toHaveURL(EFFECTIVE_PAGE);
  const effective = page.getByRole("region", { name: "Effective permissions" });
  await expect(effective).toBeVisible();
  await expect(effective.getByRole("row").filter({ hasText: "audit:read" })).toContainText("admin");

  // a reload shows the same tab, and Roles is back by its tab
  await page.reload();
  await expect(page.getByRole("region", { name: "Effective permissions" })).toBeVisible();
  await tabs.getByRole("button", { name: "Roles" }).click();
  await expect(page.getByRole("form", { exact: true, name: "Role" })).toBeVisible();
});

test.describe("on a narrow screen", () => {
  test.use({ viewport: PHONE });

  test("the editor is used and nothing scrolls sideways", async ({ page }) => {
    const name = uniqueName("narrow");
    await page.goto(await createRole(page, name));
    await expect(page.getByRole("heading", { level: 2, name })).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    ).toBe(true);

    await head(group(page, "tasks")).scrollIntoViewIfNeeded();
    await head(group(page, "tasks")).click();
    await expect(status(page)).toHaveText(UNSAVED);
    // the buttons are in view without scrolling to the end of the form
    await expect(saveButton(page)).toBeInViewport();
    await saveButton(page).click();
    await expect(page.getByText(`Role ${name} saved.`)).toBeVisible();
  });
});
