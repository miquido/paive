import { expect } from "@playwright/test";
import { HTTP, test } from "./fixtures.mjs";

const COMPONENTS = /^Components/u;
const TITLE = "Write the release notes #1";

const follow = async (page, link, { h1, path }) => {
  const [response] = await Promise.all([
    page.waitForResponse((reply) => reply.request().isNavigationRequest()),
    link.click(),
  ]);
  expect(response.status()).toBe(HTTP.ok);
  await expect(page).toHaveURL(path);
  await expect(page.getByRole("heading", { exact: true, level: 1, name: h1 })).toBeVisible();
};

const NAVIGATION = [
  { h1: "Dashboard", label: "Dashboard", path: "/" },
  { h1: "Tasks", label: "Tasks", path: "/tasks" },
  { h1: "Activity", label: "Activity", path: "/activity" },
  { h1: "Chat", label: "Chat", path: "/chat" },
  { h1: "Components", label: COMPONENTS, path: "/lab" },
];

for (const from of ["/tasks/1", "/tasks/1/edit"]) {
  for (const target of NAVIGATION) {
    test(`the menu of ${from} leads to ${target.path}`, async ({ page }) => {
      await page.goto(from);
      const link = page.getByRole("navigation", { name: "Main" }).getByRole("link", {
        name: target.label,
      });
      await follow(page, link, target);
    });
  }
}

test("the breadcrumbs of a task lead to the list", async ({ page }) => {
  await page.goto("/tasks/1");
  const crumbs = page.getByRole("navigation", { name: "Breadcrumb" });
  await follow(page, crumbs.getByRole("link", { name: "Tasks" }), { h1: "Tasks", path: "/tasks" });
});

test("the breadcrumbs of the edit form lead to the list and to the task", async ({ page }) => {
  await page.goto("/tasks/1/edit");
  const crumbs = page.getByRole("navigation", { name: "Breadcrumb" });
  await follow(page, crumbs.getByRole("link", { name: TITLE }), { h1: TITLE, path: "/tasks/1" });
  await page.goto("/tasks/1/edit");
  await follow(page, crumbs.getByRole("link", { name: "Tasks" }), { h1: "Tasks", path: "/tasks" });
});

test("Cancel of the edit form leads to the list", async ({ page }) => {
  await page.goto("/tasks/1/edit");
  await follow(page, page.getByRole("link", { name: "Cancel" }), { h1: "Tasks", path: "/tasks" });
});

test("the Edit button of a task opens its form", async ({ page }) => {
  await page.goto("/tasks/1");
  await follow(page, page.getByRole("link", { exact: true, name: "Edit" }), {
    h1: `Edit ${TITLE}`,
    path: "/tasks/1/edit",
  });
});
