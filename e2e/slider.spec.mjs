import { expect } from "@playwright/test";
import { test } from "./fixtures.mjs";

const PUT_BACK = 7;

const open = async (page) => {
  await page.goto("/tasks/new");
  const slider = page.getByRole("slider", { name: "Estimate (hours)" });
  return { output: page.locator('output[for="pv-estimate"]'), slider };
};

// where the fill ends and where the thumb stands, as shares of the track
const places = (slider) =>
  slider.evaluate((input) => ({
    fill: Number(input.style.getPropertyValue("--slider-value")),
    thumb: (Number(input.value) - Number(input.min)) / (Number(input.max) - Number(input.min)),
  }));

test("a slider of a page the browser restored shows the value it put back", async ({ page }) => {
  const { output, slider } = await open(page);
  await slider.fill(String(PUT_BACK));
  await page.goto("/tasks");
  await page.goBack();
  await expect(slider).toHaveValue(String(PUT_BACK));
  await expect(output).toHaveText(String(PUT_BACK));
  const { fill, thumb } = await places(slider);
  expect(thumb).toBeGreaterThan(0);
  expect(fill).toBeCloseTo(thumb);
});

test("a swap refills only the sliders which it wrote anew", async ({ page }) => {
  const { slider } = await open(page);
  await slider.fill(String(PUT_BACK));
  await page.evaluate(() => {
    globalThis.filled = 0;
    const write = CSSStyleDeclaration.prototype.setProperty;
    CSSStyleDeclaration.prototype.setProperty = function setProperty(name, ...rest) {
      globalThis.filled += name === "--slider-value" ? 1 : 0;
      return write.call(this, name, ...rest);
    };
  });
  const swap = (selector) =>
    page.evaluate(
      (target) =>
        globalThis.htmx.ajax("GET", "/tasks/new", {
          select: target,
          source: document.body,
          swap: "outerMorph",
          target,
        }),
      selector,
    );
  await swap("[data-drop-zone]");
  expect(await page.evaluate(() => globalThis.filled)).toBe(0);

  // the slider itself, morphed into the one of the server: its fill was the style taken away
  await swap("#planning");
  await expect.poll(() => page.evaluate(() => globalThis.filled)).toBe(1);
  const { fill, thumb } = await places(slider);
  expect(fill).toBeCloseTo(thumb);
});
