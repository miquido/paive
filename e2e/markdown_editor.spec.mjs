import { expect } from "@playwright/test";
import { scan, test } from "./fixtures.mjs";

const NAME = "Description";

// the editor of the form of a new task, once the script showed its toolbar
const open = async (page) => {
  await page.goto("/tasks/new");
  const toolbar = page.getByRole("toolbar", { name: NAME });
  await expect(toolbar).toBeVisible();
  const area = page.getByRole("textbox", { exact: true, name: NAME });
  // the value of the area at each of its input events from here on, kept by the page
  await area.evaluate((element) => {
    globalThis.inputs = [];
    element.addEventListener("input", () => globalThis.inputs.push(element.value));
  });
  const button = (name) => toolbar.getByRole("button", { exact: true, name });
  return { area, button, toolbar };
};

// the text is set by the page, not typed: no edit of the user is in the undo history before it
const write = async (area, text, start, end = start) => {
  await area.evaluate(
    (element, [value, from, to]) => {
      element.value = value;
      element.setSelectionRange(from, to);
      globalThis.inputs = [];
    },
    [text, start, end],
  );
};

/** The text of the area and its selection. */
const stateOf = (area) =>
  area.evaluate((element) => ({
    end: element.selectionEnd,
    start: element.selectionStart,
    value: element.value,
  }));

const inputsOf = (page) => page.evaluate(() => globalThis.inputs);

// each action on a selection and on nothing selected: the text before, the selection, the text
// after and the selection after
const CASES = [
  { after: ["hello **world**", 8, 13], before: ["hello world", 6, 11], button: "Bold" },
  { after: ["hello**** world", 7, 7], before: ["hello world", 5, 5], button: "Bold" },
  { after: ["_hello_ world", 1, 6], before: ["hello world", 0, 5], button: "Italic" },
  { after: ["hello world__", 12, 12], before: ["hello world", 11, 11], button: "Italic" },
  { after: ["a `b` c", 3, 4], before: ["a b c", 2, 3], button: "Code" },
  { after: ["``", 1, 1], before: ["", 0, 0], button: "Code" },
  // lines: a fenced block, each fence on a line of its own
  { after: ["x\n```\none\ntwo\n```\ny", 6, 13], before: ["x\none\ntwo\ny", 2, 9], button: "Code" },
  { after: ["a\n```\nb\nc\n```\nd", 6, 9], before: ["ab\ncd", 1, 4], button: "Code" },
  // the break which ends the selection stays out of the block
  { after: ["```\none\ntwo\n```\n", 4, 11], before: ["one\ntwo\n", 0, 8], button: "Code" },
  { after: ["see [docs](https://)", 11, 19], before: ["see docs", 4, 8], button: "Link" },
  { after: ["see [](https://)", 5, 5], before: ["see ", 4, 4], button: "Link" },
  // a line selected with its break (a triple click): the break stays out of the marks
  { after: ["**abc**\ndef", 2, 5], before: ["abc\ndef", 0, 4], button: "Bold" },
  { after: ["_abc_\ndef", 1, 4], before: ["abc\ndef", 0, 4], button: "Italic" },
  { after: ["`abc`\ndef", 1, 4], before: ["abc\ndef", 0, 4], button: "Code" },
  { after: ["[abc](https://)\ndef", 6, 14], before: ["abc\ndef", 0, 4], button: "Link" },
  {
    after: ["- one\n- two\nthree", 0, 11],
    before: ["one\ntwo\nthree", 2, 6],
    button: "Bulleted list",
  },
  {
    after: ["one\n- two\nthree", 7, 7],
    before: ["one\ntwo\nthree", 5, 5],
    button: "Bulleted list",
  },
  // not the line after a selection which ends with its break, nor a line before the first
  { after: ["- one\ntwo", 0, 5], before: ["one\ntwo", 0, 4], button: "Bulleted list" },
  { after: ["- \nabc", 2, 2], before: ["\nabc", 0, 0], button: "Bulleted list" },
];

for (const { after, before, button: name } of CASES) {
  test(`${name} turns ${JSON.stringify(before)} into ${JSON.stringify(after)}`, async ({
    page,
  }) => {
    const { area, button } = await open(page);
    await write(area, ...before);

    await button(name).click();

    const [value, start, end] = after;
    expect(await stateOf(area)).toEqual({ end, start, value });
    await expect(area).toBeFocused();
    // input events for the modules which follow what is typed - one per line the browser inserts
    // a text of several lines by - the last of them with the text as it ends
    expect((await inputsOf(page)).at(-1)).toBe(value);
  });
}

test("an edit of the toolbar is one step of the undo", async ({ page }) => {
  const { area, button } = await open(page);
  await write(area, "hello world", 6, 11);

  await button("Bold").click();
  await expect(area).toHaveValue("hello **world**");
  await page.keyboard.press("ControlOrMeta+z");
  await expect(area).toHaveValue("hello world");
});

test("a block of several lines is one step of the undo too", async ({ page }) => {
  const { area, button } = await open(page);
  await write(area, "one\ntwo\nthree", 0, 13);

  await button("Bulleted list").click();
  await expect(area).toHaveValue("- one\n- two\n- three");
  await page.keyboard.press("ControlOrMeta+z");
  await expect(area).toHaveValue("one\ntwo\nthree");
});

test("the address of a new link is selected, so what is typed replaces it", async ({ page }) => {
  const { area, button } = await open(page);
  await write(area, "see docs", 4, 8);

  await button("Link").click();
  await page.keyboard.type("example.com");
  await expect(area).toHaveValue("see [docs](example.com)");
});

test("the toolbar is one stop of the tab order, which the arrows, Home and End move", async ({
  page,
}) => {
  const { area, button } = await open(page);
  await write(area, "hello world", 6, 11);

  await page.getByRole("tab", { exact: true, name: "Write" }).focus();
  await page.keyboard.press("Tab");
  await expect(button("Bold")).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(button("Italic")).toBeFocused();
  await page.keyboard.press("End");
  await expect(button("Code")).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(button("Bold")).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await expect(button("Code")).toBeFocused();
  await page.keyboard.press("Home");
  await expect(button("Bold")).toBeFocused();
  await page.keyboard.press("ArrowRight");
  // the next Tab leaves the toolbar for the text area, and the stop stays on the button used last
  await page.keyboard.press("Tab");
  await expect(area).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(button("Italic")).toBeFocused();
  await expect(button("Bold")).toHaveAttribute("tabindex", "-1");

  // Enter and Space press a button, which gives the focus back to the text area
  await area.evaluate((element) => element.setSelectionRange(6, 11));
  await page.keyboard.press("Enter");
  expect(await stateOf(area)).toEqual({ end: 12, start: 7, value: "hello _world_" });
  await expect(area).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(button("Italic")).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("Space");
  expect(await stateOf(area)).toEqual({ end: 14, start: 9, value: "hello _**world**_" });
  await expect(area).toBeFocused();
  expect((await inputsOf(page)).at(-1)).toBe("hello _**world**_");
});

test("Write and Preview still switch by the keyboard, the toolbar shown with Write", async ({
  page,
}) => {
  const { area, toolbar } = await open(page);
  await write(area, "Some **bold** text", 0);
  const preview = page.getByRole("tabpanel", { name: "Preview" });

  const tab = (name) => page.getByRole("tab", { exact: true, name });
  await tab("Write").focus();
  await page.keyboard.press("ArrowRight");
  await expect(tab("Preview")).toBeFocused();
  await expect(tab("Preview")).toHaveAttribute("aria-selected", "true");
  await expect(preview.locator("strong")).toHaveText("bold");
  await expect(toolbar).toBeHidden();

  await page.keyboard.press("Home");
  await expect(tab("Write")).toHaveAttribute("aria-selected", "true");
  await expect(toolbar).toBeVisible();
  await expect(area).toHaveValue("Some **bold** text");
});

test.describe("without the script", () => {
  test.use({ javaScriptEnabled: false });

  test("the toolbar is hidden, and the text area is there", async ({ page }) => {
    await page.goto("/tasks/new");
    await expect(page.getByRole("textbox", { exact: true, name: NAME })).toBeVisible();
    await expect(page.locator("[role=toolbar]")).toBeHidden();
  });
});

const MODES = [
  { colorScheme: "light", name: "light", query: "" },
  { colorScheme: "light", name: "dark by the address", query: "?theme=dark" },
  { colorScheme: "dark", name: "dark by the system", query: "" },
];

for (const { colorScheme, name, query } of MODES) {
  test.describe(`axe, ${name}`, () => {
    test.use({ colorScheme });

    test("the editor with its toolbar and its preview has no violations", async ({ page }) => {
      await page.goto(`/tasks/new${query}`);
      const toolbar = page.getByRole("toolbar", { name: NAME });
      await expect(toolbar).toBeVisible();
      const editor = "form div:has(> div > [role=tablist])";
      await toolbar.getByRole("button", { exact: true, name: "Bold" }).focus();
      expect(await scan(page, { scope: editor })).toEqual([]);

      await page.getByRole("tab", { exact: true, name: "Preview" }).click();
      await expect(page.getByRole("tabpanel", { name: "Preview" })).toBeVisible();
      await expect(page.getByRole("tabpanel", { name: "Preview" }).getByRole("status")).toHaveCount(
        0,
      );
      expect(await scan(page, { scope: editor })).toEqual([]);
    });
  });
}
