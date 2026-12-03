import { expect } from "@playwright/test";
import { HTTP, MISSING, PAGES, scan, test } from "./fixtures.mjs";

// what a page shows once its server-sent events have arrived
const SETTLED = {
  "/activity": "Deployed.",
  "/chat": "Replies usually take a minute.",
};

const MODES = [
  { colorScheme: "light", name: "light", query: "", scheme: "light" },
  { colorScheme: "light", name: "dark by the address", query: "?theme=dark", scheme: "dark" },
  { colorScheme: "dark", name: "dark by the system", query: "", scheme: "dark" },
];

const scanned = async (page, path, scheme) => {
  await page.goto(path);
  await expect(page.locator("html")).toHaveCSS("color-scheme", scheme);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  if (SETTLED[path.split("?")[0]]) {
    // the timeline says it twice: in the list and in its hidden status
    await expect(page.getByText(SETTLED[path.split("?")[0]]).first()).toBeVisible();
  }
  return scan(page);
};

for (const { colorScheme, name, query, scheme } of MODES) {
  test.describe(`axe, ${name}`, () => {
    test.use({ colorScheme });

    for (const { path } of [...PAGES, { path: MISSING }]) {
      test(`${path} has no violations`, async ({ page }) => {
        if (path === MISSING) {
          page.tolerate(HTTP.notFound);
        }
        expect(await scanned(page, `${path}${query}`, scheme)).toEqual([]);
      });
    }
  });
}
