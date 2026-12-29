import { expect } from "@playwright/test";
import { contrast, test } from "./fixtures.mjs";

// The bars of the page of tasks in the forced colours of the system, as they are drawn: their parts
// are of the browser, which computes no style of them for a script
const READABLE = 3; // the least contrast of a mark

// the colour a bar is drawn in at a share of its width
const drawnAt = async (page, bar, share) => {
  const png = await bar.screenshot();
  return page.evaluate(
    async ([bytes, at]) => {
      const image = await createImageBitmap(new Blob([new Uint8Array(bytes)]));
      const drawing = new OffscreenCanvas(image.width, image.height).getContext("2d");
      drawing.drawImage(image, 0, 0);
      const x = Math.floor(image.width * at);
      const [red, green, blue] = drawing.getImageData(x, Math.floor(image.height / 2), 1, 1).data;
      return `rgb(${red}, ${green}, ${blue})`;
    },
    [[...png], share],
  );
};

for (const colorScheme of ["light", "dark"]) {
  for (const role of ["progressbar", "meter"]) {
    test(`the fill of a ${role} shows on its track in forced colours (${colorScheme})`, async ({
      browserName,
      page,
    }) => {
      test.skip(browserName !== "chromium", "WebKit has no forced colours");
      await page.emulateMedia({ colorScheme, forcedColors: "active" });
      await page.goto("/");
      const bar = page.getByRole(role).first();
      const share = await bar.evaluate(({ max, value }) => value / max);
      expect(share).toBeGreaterThan(0);
      expect(share).toBeLessThan(1);
      const fill = await drawnAt(page, bar, share / 2);
      const track = await drawnAt(page, bar, (1 + share) / 2);
      expect(contrast(fill, track)).toBeGreaterThanOrEqual(READABLE);
    });
  }
}
