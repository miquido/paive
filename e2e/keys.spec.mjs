import { expect } from "@playwright/test";
import { test } from "./fixtures.mjs";

const lefts = (keys) =>
  keys.evaluateAll((all) => all.map((key) => key.getBoundingClientRect().left));

test("the keys of a text keep its line and the order they are written in", async ({ page }) => {
  await page.goto("/lab");
  const line = page.getByRole("paragraph").filter({ hasText: "Copy the selected text with" });
  const keys = line.locator("kbd");
  await expect(keys).toHaveText(["Control", "C", "Meta", "C"]);
  const plain = page.getByRole("paragraph").filter({ hasText: "Body text, inline emphasis" });
  expect((await line.boundingBox()).height).toBe((await plain.boundingBox()).height);

  for (const dir of ["ltr", "rtl"]) {
    await page.evaluate((value) => {
      document.documentElement.dir = value;
    }, dir);
    const places = await lefts(keys);
    expect(places).toEqual([...places].sort((one, other) => one - other));
  }
});

test("the keys of a menu entry are drawn as the text of its hint", async ({ page }) => {
  await page.goto("/lab");
  const differing = await page.locator("[role=menuitem] kbd").evaluateAll(
    (all) =>
      all.filter((key) => {
        const own = getComputedStyle(key);
        const hint = getComputedStyle(key.parentElement);
        return (
          ["fontFamily", "fontSize", "fontWeight", "lineHeight", "color"].some(
            (name) => own[name] !== hint[name],
          ) || own.borderTopWidth !== "0px"
        );
      }).length,
  );
  expect(await page.locator("[role=menuitem] kbd").count()).toBeGreaterThan(0);
  expect(differing).toBe(0);
});
