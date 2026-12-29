import { expect } from "@playwright/test";
import { DROP_ZONE } from "../client/hooks.js";
import { scan, test } from "./fixtures.mjs";
import { file } from "./uploads.mjs";

const LAB = "/lab";
const FORM = "/tasks/new";
const EMOJI = "\u{1F600}";
const LIMIT = 200;
const NEAR = 180;
const PAIRS = 98; // with two line breaks and two letters, the limit
const NOTE_TITLE = "lab-note-form-title";
const TITLE_LIMIT = 40;
const PIECE_END = 3;
const INVITATION = /^Drop files here or browse/u;
const EMPTY_COUNT = /0 \/ 200$/u;
const PAUSE = 1000;
const REFUSED = 422;
const WIDE = 390;
const NARROW = 320;
const BOLD = "600";
const CONTENT_TOLERANCE = 1;
const LEFT_20 = "Characters left: 20";
const OVER_1 = "Characters over the limit: 1";

const bio = (page) => page.getByRole("textbox", { name: "About you" });
const counterOf = (page, id) => page.locator(`#${id}-count`);
const statusOf = (page, id) => page.locator(`#${id}-count ~ [role=status]`);
const zoneOf = (page) => page.locator(`[data-${DROP_ZONE}]`).first();
const listed = (page, field) => page.getByRole("listbox", { name: field }).getByRole("option");
const bolds = (option) => option.locator("b").allTextContents();

const styleOf = (locator, name) =>
  locator.evaluate((element, property) => globalThis.getComputedStyle(element)[property], name);

/** Every text a live region was given, from now on. */
const said = async (status) => {
  await status.evaluate((element) => {
    globalThis.said = [];
    new MutationObserver(() => {
      if (element.textContent) {
        globalThis.said.push(element.textContent);
      }
    }).observe(element, { characterData: true, childList: true, subtree: true });
  });
  return () => status.evaluate(() => globalThis.said);
};

const overflowOf = (page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

test("a counter follows the typing and counts as the server does", async ({ page }) => {
  await page.goto(LAB);
  const input = bio(page);
  const count = counterOf(page, "pv-bio");
  await expect(count).toHaveText(`0 / ${LIMIT}`);
  await expect(input).toHaveAccessibleDescription(EMPTY_COUNT);
  await input.pressSequentially("Hi");
  await expect(count).toHaveText(`2 / ${LIMIT}`);
  await input.press("Enter");
  await expect(count).toHaveText(`3 / ${LIMIT}`);
  await input.fill(`a\n${EMOJI}`);
  await expect(count).toHaveText(`4 / ${LIMIT}`);

  // at the limit, of emoji and line breaks, the server takes it; one more and both refuse
  const full = `${"\n".repeat(2)}${EMOJI.repeat(PAIRS)}xx`;
  await input.fill(full);
  await expect(count).toHaveText(`${LIMIT} / ${LIMIT}`);
  await expect(count).not.toHaveAttribute("data-counter-passed");
  await input.fill(`${full}x`);
  await expect(count).toHaveText(`${LIMIT + 1} / ${LIMIT}`);
  await expect(count).toHaveAttribute("data-counter-passed", "");
  // nothing is cut
  await expect(input).toHaveValue(`${full}x`);
  await scan(page);
});

test("the server refuses what the counter shows as too long, and counts the same", async ({
  page,
}) => {
  page.tolerate(REFUSED);
  await page.goto(LAB);
  const title = page.locator(`#${NOTE_TITLE}`);
  const send = title.locator("xpath=ancestor::form").getByRole("button").last();
  const text = `${EMOJI.repeat(TITLE_LIMIT / 2)}x`;
  await title.fill(text);
  await expect(counterOf(page, NOTE_TITLE)).toHaveText(`${TITLE_LIMIT + 1} / ${TITLE_LIMIT}`);
  await Promise.all([
    page.waitForResponse((response) => response.status() === REFUSED),
    send.click(),
  ]);
  await expect(page.locator(`#${NOTE_TITLE}-error`)).toBeVisible();
  // as the server wrote it
  await expect(counterOf(page, NOTE_TITLE)).toHaveText(`${TITLE_LIMIT + 1} / ${TITLE_LIMIT}`);

  // one character less is taken, and the fresh form counts from nothing
  await title.fill(EMOJI.repeat(TITLE_LIMIT / 2));
  await expect(counterOf(page, NOTE_TITLE)).toHaveText(`${TITLE_LIMIT} / ${TITLE_LIMIT}`);
  await send.click();
  await expect(title).toHaveValue("");
  await expect(counterOf(page, NOTE_TITLE)).toHaveText(`0 / ${TITLE_LIMIT}`);
  // and still once the pause after the typing in the form before it has ended
  await page.waitForTimeout(PAUSE * 2);
  await expect(counterOf(page, NOTE_TITLE)).toHaveText(`0 / ${TITLE_LIMIT}`);
  await expect(statusOf(page, NOTE_TITLE)).toBeEmpty();
});

test("a screen reader hears of the limit once as it nears and once as it is passed", async ({
  page,
}) => {
  await page.goto(LAB);
  const input = bio(page);
  const heard = await said(statusOf(page, "pv-bio"));
  await input.pressSequentially("Hello");
  await page.waitForTimeout(PAUSE * 2);
  expect(await heard()).toEqual([]);

  await input.fill("x".repeat(NEAR));
  await expect.poll(heard).toEqual([LEFT_20]);
  await input.pressSequentially("yyyy");
  await page.waitForTimeout(PAUSE * 2);
  expect(await heard()).toEqual([LEFT_20]);

  await input.fill("x".repeat(LIMIT + 1));
  await expect.poll(heard).toEqual([LEFT_20, OVER_1]);
  await input.pressSequentially("yy");
  await page.waitForTimeout(PAUSE * 2);
  expect(await heard()).toEqual([LEFT_20, OVER_1]);

  // short again, nothing stands in the status which is no longer so
  await input.fill("x");
  await expect(statusOf(page, "pv-bio")).toBeEmpty();
});

test("a reset brings the counter back, and says nothing", async ({ page }) => {
  await page.goto(LAB);
  const input = bio(page);
  const heard = await said(statusOf(page, "pv-bio"));
  await input.fill("x".repeat(LIMIT + 1));
  await input.evaluate((element) => element.form.reset());
  await expect(counterOf(page, "pv-bio")).toHaveText(`0 / ${LIMIT}`);
  await expect(counterOf(page, "pv-bio")).not.toHaveAttribute("data-counter-passed");
  await page.waitForTimeout(PAUSE * 2);
  expect(await heard()).toEqual([]);

  // what was said before a reset does not stay
  await input.fill("x".repeat(LIMIT + 1));
  await expect.poll(heard).toEqual([OVER_1]);
  await input.evaluate((element) => element.form.reset());
  await expect(statusOf(page, "pv-bio")).toBeEmpty();
});

test("the ends of a slider stand under its track and describe it", async ({ page }) => {
  await page.goto(FORM);
  const slider = page.getByRole("slider", { name: "Estimate (hours)" });
  await expect(slider).toHaveAccessibleDescription("An hour A week");
  const start = page.getByText("An hour", { exact: true });
  const end = page.getByText("A week", { exact: true });
  const box = await slider.boundingBox();
  for (const direction of ["ltr", "rtl"]) {
    await page.evaluate((dir) => {
      document.documentElement.dir = dir;
    }, direction);
    const [left, right] = direction === "ltr" ? [start, end] : [end, start];
    const track = await slider.boundingBox();
    const first = await left.boundingBox();
    const last = await right.boundingBox();
    expect(first.y).toBeGreaterThanOrEqual(track.y + track.height - CONTENT_TOLERANCE);
    expect(Math.abs(first.x - track.x)).toBeLessThanOrEqual(CONTENT_TOLERANCE * 2);
    expect(Math.abs(last.x + last.width - track.x - track.width)).toBeLessThanOrEqual(
      CONTENT_TOLERANCE * 2,
    );
  }
  expect(box.width).toBeGreaterThan(0);
});

test("the text typed is bold in the options of a combobox, which are read whole", async ({
  page,
}) => {
  await page.goto(FORM);
  const team = page.getByRole("combobox", { name: "Team" });
  await team.click();
  const options = listed(page, "Team");
  const all = await options.allTextContents();
  await expect(options.locator("b")).toHaveCount(0);

  const [name] = all;
  // a piece of the first name, in the other case
  const piece = name.slice(1, PIECE_END);
  await team.fill(piece.toUpperCase());
  const found = options.filter({ visible: true }).filter({ hasText: name });
  await expect(found).toHaveAccessibleName(name);
  expect(await bolds(found)).toContain(piece);
  expect(await found.textContent()).toBe(name);
  expect(await styleOf(found.locator("b").first(), "fontWeight")).toBe(BOLD);
  await scan(page);

  // chosen by the keys, its whole text is taken; the list opens plain again
  await team.press("ArrowDown");
  await expect(found).toHaveAttribute("data-active", "");
  await team.press("Enter");
  await expect(team).toHaveValue(name);
  await team.press("ArrowDown");
  await expect(options.locator("b")).toHaveCount(0);
  await expect(options.first()).not.toHaveAttribute("aria-label");
});

test("what the server suggests is marked too, without being filtered", async ({ page }) => {
  await page.goto(FORM);
  const assignee = page.getByRole("combobox", { name: "Assignee" });
  const options = listed(page, "Assignee");
  await assignee.fill("");
  await assignee.pressSequentially("tor");
  await expect(options).toHaveText(["Linus Torvalds"]);
  await expect(options.locator("b")).toHaveText("Tor");
  await expect(options).toHaveAccessibleName("Linus Torvalds");
});

test("a text with markup is marked as text", async ({ page }) => {
  await page.goto(FORM);
  const hostile = "a<b>x</b><img src=x>";
  const team = page.getByRole("combobox", { name: "Team" });
  await team.click();
  await listed(page, "Team")
    .first()
    .evaluate((element, label) => {
      element.textContent = label;
    }, hostile);
  await team.fill("<b>X");
  const option = listed(page, "Team").filter({ visible: true });
  await expect(option).toHaveText(hostile);
  expect(await bolds(option)).toEqual(["<b>x"]);
  await expect(option.locator("img")).toHaveCount(0);
});

test("a download which is not to be had is a disabled button", async ({ page }) => {
  await page.goto("/activity");
  const button = page.getByRole("button", { exact: true, name: "Export the archive" });
  await expect(button).toBeDisabled();
  await expect(button.locator("svg")).toBeVisible();
  await expect(page.getByRole("link", { name: "Export the archive" })).toHaveCount(0);
});

test("the prompt of a drop zone draws browse as a link, and says what a drop does", async ({
  page,
}) => {
  await page.goto(FORM);
  const zone = zoneOf(page);
  const input = zone.locator("input[type=file]").first();
  const prompt = page.locator("#pv-attachments-prompt");
  const word = prompt.getByText("browse", { exact: true });
  const drop = zone.getByText("Drop to upload");
  await expect(prompt).toHaveText("Drop files here or browse");
  await expect(input).toHaveAccessibleDescription(INVITATION);
  expect(await styleOf(word, "textDecorationLine")).toBe("underline");
  expect(await styleOf(word, "color")).not.toBe(await styleOf(prompt, "color"));
  await expect(drop).toBeHidden();

  // a drawing: no second stop of the keys, and a click on it is one on the input
  await expect(zone.getByRole("link")).toHaveCount(0);
  await word.scrollIntoViewIfNeeded();
  const { height, width, x, y } = await word.boundingBox();
  const [chooser] = await Promise.all([
    page.waitForEvent("filechooser"),
    page.mouse.click(x + width / 2, y + height / 2),
  ]);
  await chooser.setFiles(file("one.txt"));
  await expect(zone).toContainText("one.txt");

  const before = await zone.boundingBox();
  const drag = (kind) =>
    zone.evaluate((element, name) => {
      const dataTransfer = new DataTransfer();
      dataTransfer.items.add(new File(["x"], "x.txt", { type: "text/plain" }));
      element.dispatchEvent(new DragEvent(name, { bubbles: true, cancelable: true, dataTransfer }));
    }, kind);
  await drag("dragenter");
  await expect(drop).toBeVisible();
  await expect(prompt).toBeHidden();
  // the zone keeps its size under the pointer
  expect(await zone.boundingBox()).toEqual(before);
  await drag("dragleave");
  await expect(prompt).toBeVisible();
  await expect(drop).toBeHidden();
});

for (const width of [WIDE, NARROW]) {
  test(`the counter, the ends and the zone fit a page ${width} wide`, async ({ page }) => {
    await page.setViewportSize({ height: 800, width });
    // the lab last: leaving it breaks its live trace off, which WebKit logs
    for (const path of [FORM, LAB]) {
      await page.goto(path);
      expect(await overflowOf(page)).toBeLessThanOrEqual(0);
    }
  });
}
