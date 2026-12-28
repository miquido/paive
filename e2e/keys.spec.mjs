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

test("a combination of keys stays on one line however narrow the text is", async ({ page }) => {
  await page.goto("/lab");
  const line = page.getByRole("paragraph").filter({ hasText: "Copy the selected text with" });
  const lines = await line.evaluate((element) => {
    const found = [];
    for (let width = 100; width <= 400; width += 5) {
      element.style.width = `${width}px`;
      const [control, first, meta, second] = [...element.querySelectorAll("kbd")].map(
        (key) => key.getBoundingClientRect().top,
      );
      found.push({ apart: control !== meta, together: control === first && meta === second });
    }
    return found;
  });
  expect(lines.every(({ together }) => together)).toBe(true);
  // the alternatives may be on lines of their own
  expect(lines.some(({ apart }) => apart)).toBe(true);
});

test("the keys of a menu entry are drawn as the text of its hint", async ({ page }) => {
  await page.goto("/lab");
  const differing = await page.locator("[role=menuitem] kbd").evaluateAll(
    (all) =>
      all.filter((key) => {
        const own = getComputedStyle(key);
        const hint = getComputedStyle(key.closest("[aria-hidden]"));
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
