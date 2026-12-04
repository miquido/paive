import { expect } from "@playwright/test";
import { test } from "./fixtures.mjs";

const POLISH_URL = /[?&]lang=pl(?:&|$)/u;

test("the switch makes the page Polish, and an action of the page stays Polish", async ({
  page,
}) => {
  await page.goto("/tasks/1");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");

  await page.getByRole("link", { name: "Polski" }).click();
  await expect(page).toHaveURL(POLISH_URL);
  await expect(page.locator("html")).toHaveAttribute("lang", "pl");
  await expect(page.getByRole("link", { name: "Zadania" })).toBeVisible();

  // the fragment of the action asks without the parameter of its own, from a page which has it
  await page.getByRole("button", { exact: true, name: "Edytuj" }).click();
  await expect(page.getByRole("button", { name: "Zapisz" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Anuluj" })).toBeVisible();
  await page.getByRole("button", { name: "Anuluj" }).click();
  await expect(page.getByRole("button", { exact: true, name: "Edytuj" })).toBeVisible();

  // and back: the default language needs no parameter
  await page.getByRole("link", { name: "English" }).click();
  await expect(page).not.toHaveURL(POLISH_URL);
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
});

test("an error page of a Polish request is Polish", async ({ page }) => {
  page.tolerate(404);
  await page.goto("/there-is-nothing-here?lang=pl");
  await expect(
    page.getByRole("heading", { level: 1, name: "Nie znaleziono strony" }),
  ).toBeVisible();
});
