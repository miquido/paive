import AxeBuilder from "@axe-core/playwright";
import { expect } from "@playwright/test";
import { HTTP, PAGES, test } from "./fixtures.mjs";

const MISSING = "/tasks/999999";
const TAGS = ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"];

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

const scan = async (page, path, scheme) => {
  await page.goto(path);
  await expect(page.locator("html")).toHaveCSS("color-scheme", scheme);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  if (SETTLED[path.split("?")[0]]) {
    // the timeline says it twice: in the list and in its hidden status
    await expect(page.getByText(SETTLED[path.split("?")[0]]).first()).toBeVisible();
  }
  const { violations } = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  return violations.map(({ help, id, nodes }) => ({
    help,
    id,
    targets: nodes.map((node) => node.target.join(" ")),
  }));
};

for (const { colorScheme, name, query, scheme } of MODES) {
  test.describe(`axe, ${name}`, () => {
    test.use({ colorScheme });

    for (const { path } of [...PAGES, { path: MISSING }]) {
      test(`${path} has no violations`, async ({ page }) => {
        if (path === MISSING) {
          page.tolerate(HTTP.notFound);
        }
        expect(await scan(page, `${path}${query}`, scheme)).toEqual([]);
      });
    }
  });
}
