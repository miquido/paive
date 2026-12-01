import { expect } from "@playwright/test";
import { HTTP, PAGES, test } from "./fixtures.mjs";

const NAME = "Paive showcase";
const LIGHT = /\/logo\.svg\?v=\w+$/u;
const DARK = /\/logo-dark\.svg\?v=\w+$/u;
const FAVICON = /\/favicon\.svg\?v=\w+$/u;
const MISSING = "/tasks/999999";

const MODES = [
  { colorScheme: "light", name: "light by the system", query: "", shown: LIGHT },
  { colorScheme: "light", name: "dark by the address", query: "?theme=dark", shown: DARK },
  { colorScheme: "dark", name: "dark by the system", query: "", shown: DARK },
  { colorScheme: "dark", name: "light by the address", query: "?theme=light", shown: LIGHT },
];

for (const { colorScheme, name, query, shown } of MODES) {
  test.describe(`the logo, ${name}`, () => {
    test.use({ colorScheme });

    test("shows the image of the scheme alone, under its alt", async ({ page }) => {
      await page.goto(`/${query}`);
      const link = page.getByRole("link", { name: NAME });
      await expect(link).toHaveAttribute("href", "/");
      const images = link.locator("img");
      await expect(images).toHaveCount(2);
      // both are in the page, one is shown
      const visible = images.filter({ visible: true });
      await expect(visible).toHaveCount(1);
      await expect(visible).toHaveAttribute("src", shown);
      await expect(visible).toHaveAttribute("alt", NAME);
      expect(await visible.evaluate((image) => image.complete && image.naturalWidth > 0)).toBe(
        true,
      );
      // one alt for assistive technology: the hidden image is not in the accessibility tree
      await expect(page.getByRole("img", { name: NAME })).toHaveCount(1);
      await expect(page.getByRole("link", { name: NAME })).toHaveCount(1);
    });
  });
}

test("the logo keeps its space before it loads", async ({ page }) => {
  await page.goto("/");
  const image = page.getByRole("img", { name: NAME });
  await expect(image).toHaveAttribute("width", "120");
  await expect(image).toHaveAttribute("height", "32");
  await expect(image).toHaveAttribute("decoding", "async");
  await expect(image).not.toHaveAttribute("loading", /.*/u);
});

test("the logo is a link to the home page", async ({ page }) => {
  await page.goto("/tasks");
  await page.getByRole("link", { name: NAME }).click();
  await expect(page).toHaveURL("/");
  await expect(
    page.getByRole("heading", { exact: true, level: 1, name: "Dashboard" }),
  ).toBeVisible();
});

for (const { path } of [...PAGES, { path: MISSING }]) {
  test(`${path} declares the favicon of the branding`, async ({ page }) => {
    if (path === MISSING) {
      page.tolerate(HTTP.notFound);
    }
    await page.goto(path);
    await expect(page.locator('link[rel="icon"]')).toHaveCount(1);
    await expect(page.locator('link[rel="icon"]')).toHaveAttribute("href", FAVICON);
    await expect(page.getByRole("img", { name: NAME })).toHaveCount(1);
  });
}
