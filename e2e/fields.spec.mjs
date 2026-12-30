import { expect } from "@playwright/test";
import { guard, HTTP, TITLE, test } from "./fixtures.mjs";
import { file, names } from "./uploads.mjs";

const NARROW = { height: 800, width: 320 };
const FOCUS_BAR = "100% 2px";
const RING = "2px";
// the middle of the button which clears a search is this far from the end edge, and its cross as large
const FROM_THE_END = 20;
const CROSS = 8;
const LONG_NAME = "a-label-without-a-space-which-is-far-longer-than-the-box-it-is-chosen-in";
const CORNER = 6;
// a rounded pixel
const ROUNDING = 1;

const computed = (locator, name, pseudo) =>
  locator.evaluate(
    (element, [property, part]) => getComputedStyle(element, part)[property],
    [name, pseudo],
  );

const box = (locator) => locator.evaluate((element) => element.getBoundingClientRect().toJSON());

/** Shows the focus the keyboard gives: the browser rings what is focused after a key. */
const focusByKey = async (page, control) => {
  await page.keyboard.press("Shift");
  await control.focus();
  await expect(control).toBeFocused();
};

test("a checkbox, a radio and a switch in the focus have one ring", async ({ page }) => {
  await page.goto("/tasks/new");
  for (const control of [
    page.getByRole("checkbox", { name: "Urgent" }),
    page.getByRole("switch", { name: "Notify me about changes" }),
    page.getByRole("radio").first(),
  ]) {
    await focusByKey(page, control);
    expect(await computed(control, "outlineStyle", "::before")).toBe("solid");
    expect(await computed(control, "outlineWidth", "::before")).toBe(RING);
    expect(await computed(control, "outlineStyle")).toBe("none");
  }
});

for (const [label, type] of [
  ["Stand-up", "time"],
  ["Release: date", "date"],
]) {
  test(`an input of type ${type} shows the bar of the focus`, async ({ page }) => {
    await page.goto("/lab");
    const input = page.getByLabel(label, { exact: true });
    await expect(input).toHaveAttribute("type", type);
    const bars = async () => (await computed(input, "backgroundSize")).split(",")[0];
    expect(await bars()).not.toBe(FOCUS_BAR);
    // WebKit gives the focus to a part of the input, and says no ":focus-visible" of the input
    await focusByKey(page, input);
    await expect.poll(bars).toBe(FOCUS_BAR);
  });
}

test("a chosen label longer than the box wraps in its chip", async ({ page }) => {
  await page.setViewportSize(NARROW);
  await page.goto("/tasks/new");
  const input = page.getByRole("combobox", { name: "Labels" });
  await input.click();
  await page
    .getByRole("listbox", { name: "Labels" })
    .getByRole("option", { name: "feature" })
    .click();
  const chip = page.getByRole("list", { name: "Labels" }).getByRole("listitem");
  const short = await box(chip);
  await chip.evaluate((element, name) => {
    const text = document.createTreeWalker(element, NodeFilter.SHOW_TEXT).nextNode();
    text.data = name;
  }, LONG_NAME);

  const long = await box(chip);
  expect(long.height).toBeGreaterThan(short.height);
  const text = await chip.evaluate((element) => {
    const range = document.createRange();
    range.selectNodeContents(element);
    return range.getBoundingClientRect().toJSON();
  });
  expect(text.right).toBeLessThanOrEqual(long.right + ROUNDING);
  expect(text.bottom).toBeLessThanOrEqual(long.bottom + ROUNDING);
  const field = await box(input.locator(".."));
  expect(long.right).toBeLessThanOrEqual(field.right);
  expect(long.bottom).toBeLessThanOrEqual(field.bottom);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(NARROW.width);
});

/** Whether anything is drawn in the middle of the place of the button of a search. */
const drawsCross = async (page, search) => {
  const png = await search.screenshot();
  const { height } = await box(search);
  return page.evaluate(
    async ([bytes, css, fromTheEnd, size]) => {
      const image = await createImageBitmap(new Blob([new Uint8Array(bytes)]));
      const drawing = new OffscreenCanvas(image.width, image.height).getContext("2d");
      drawing.drawImage(image, 0, 0);
      const scale = image.height / css;
      const side = size * scale;
      const left = image.width - fromTheEnd * scale - side / 2;
      const { data } = drawing.getImageData(left, (image.height - side) / 2, side, side);
      return new Set(new Uint32Array(data.buffer)).size > 1;
    },
    [[...png], height, FROM_THE_END, CROSS],
  );
};

// a screenshot in WebKit toggles a style sheet, which the policy of the page refuses: the page of
// this test is one of a context which does not apply the policy
test("the button of a search is drawn while there is a text, and clears it", async ({
  baseURL: base,
  browser,
}) => {
  const context = await browser.newContext({ ["baseURL"]: base, ["bypassCSP"]: true });
  try {
    const page = await context.newPage();
    await page.goto("/authorization");
    const search = page.getByRole("searchbox", { name: "Filter roles" });
    // neither the pointer nor the focus is on the search
    const leave = async () => {
      await page.getByRole("heading", { level: 1 }).click();
      await page.mouse.move(0, 0);
      await expect(search).not.toBeFocused();
    };
    await leave();
    expect(await drawsCross(page, search)).toBe(false);
    await search.fill("admin");
    await leave();
    expect(await drawsCross(page, search)).toBe(true);

    const { height, width } = await box(search);
    await search.click({ position: { x: width - FROM_THE_END, y: height / 2 } });
    await expect(search).toHaveValue("");
  } finally {
    await context.close();
  }
});

test("the button of a search and the icon of an error are drawn in forced colours", async ({
  browserName,
  page,
}) => {
  test.skip(browserName !== "chromium", "WebKit has no forced colours");
  await page.emulateMedia({ forcedColors: "active" });
  await page.goto("/authorization");
  const search = page.getByRole("searchbox", { name: "Filter roles" });
  await search.fill("admin");
  expect(await drawsCross(page, search)).toBe(true);

  page.tolerate(HTTP.unprocessable);
  await page.goto("/tasks/new");
  await page.getByRole("button", { name: "Save" }).click();
  const error = page.locator("#pv-title-error");
  await expect(error).not.toBeEmpty();
  // a gradient is dropped unless the icon opts out, which takes a colour of the system then
  expect(await computed(error, "forcedColorAdjust", "::before")).toBe("none");
  const system = await page.locator("body").evaluate((body) => getComputedStyle(body).color);
  expect(await computed(error, "color", "::before")).toBe(system);
});

test("the chevron of a combobox opens its list and points up while it is open", async ({
  page,
}) => {
  await page.goto("/tasks/new");
  for (const name of ["Team", "Labels"]) {
    const input = page.getByRole("combobox", { name });
    const chevron = input.locator("xpath=following-sibling::span");
    await expect(chevron).toBeVisible();
    await chevron.scrollIntoViewIfNeeded();
    const down = await computed(chevron, "transform");
    const { height, width, x, y } = await box(chevron);
    await page.mouse.click(x + width / 2, y + height / 2);
    await expect(input).toHaveAttribute("aria-expanded", "true");
    expect(await computed(chevron, "transform")).not.toBe(down);
    await page.keyboard.press("Escape");
    await expect(input).toHaveAttribute("aria-expanded", "false");
    expect(await computed(chevron, "transform")).toBe(down);
  }
});

test("the whole drop zone shows the focus of its input, and opens the dialog of the files as its label does", async ({
  page,
}) => {
  await page.goto("/tasks/new");
  const input = page.getByLabel("Attachments");
  const zone = input.locator("..");
  await focusByKey(page, input);
  expect(await computed(zone, "outlineStyle")).toBe("solid");
  expect(await computed(zone, "outlineWidth")).toBe(RING);

  await zone.scrollIntoViewIfNeeded();
  const { height, width } = await box(zone);
  for (const [x, y] of [
    [CORNER, CORNER],
    [width - CORNER, height - CORNER],
    [width / 2, height / 2],
  ]) {
    const [chooser] = await Promise.all([
      page.waitForEvent("filechooser"),
      zone.click({ force: true, position: { x, y } }),
    ]);
    expect(chooser.isMultiple()).toBe(true);
  }
  await Promise.all([
    page.waitForEvent("filechooser"),
    page.getByText("Attachments", { exact: true }).click(),
  ]);
});

test("without the script a drop zone shows the input of the browser", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  const verify = await guard(page);
  await page.goto("/tasks/new");
  const input = page.getByLabel("Attachments");
  await expect(input).toHaveCSS("opacity", "1");
  await expect(input).toHaveCSS("position", "static");
  await input.setInputFiles([file("a.txt")]);
  expect(await names(input)).toEqual(["a.txt"]);
  await expect(page.getByRole("textbox", { name: TITLE })).toBeVisible();
  verify();
  await context.close();
});

test("the tabs which do not fit stay on one line and scroll to the chosen one", async ({
  page,
}) => {
  await page.setViewportSize(NARROW);
  await page.goto("/authorization/effective");
  const list = page.getByRole("navigation", { name: "Authorization views" });
  const tabs = list.getByRole("button");
  const inView = async (tab) => {
    const [outer, inner] = [await box(list), await box(tab)];
    return inner.left >= outer.left - ROUNDING && inner.right <= outer.right + ROUNDING;
  };
  const tops = await tabs.evaluateAll((all) => all.map((tab) => tab.getBoundingClientRect().top));
  expect(new Set(tops).size).toBe(1);
  expect(await list.evaluate((element) => element.scrollWidth > element.clientWidth)).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(NARROW.width);

  // the last one is chosen as the page opens
  await expect(tabs.last()).toHaveAttribute("aria-current", "true");
  await expect.poll(() => inView(tabs.last())).toBe(true);
  await tabs.first().click();
  await expect(tabs.first()).toHaveAttribute("aria-current", "true");
  await expect.poll(() => inView(tabs.first())).toBe(true);
});

test("every stop of the keyboard in a date and a time is seen", async ({ browserName, page }) => {
  test.skip(browserName !== "chromium", "only Chromium has a button in the input");
  await page.goto("/lab");
  for (const label of ["Stand-up", "Release: date", "Release: time", "Billing month", "Sprint"]) {
    const input = page.getByLabel(label, { exact: true });
    // the end of the box, where the button is
    const shot = async () => (await input.screenshot()).toString("base64");
    const focused = () => input.evaluate((element) => element === document.activeElement);
    await page.mouse.move(0, 0);
    // the end of the loop before left the focus in this one
    await page.evaluate(() => document.activeElement.blur());
    const rest = await shot();
    await input.focus();
    let stops = 0;
    while (await focused()) {
      // each part highlights itself, and the button has the ring
      expect(await shot(), `${label}, stop ${stops}`).not.toBe(rest);
      await page.keyboard.press("Tab");
      stops += 1;
    }
    expect(stops).toBeGreaterThan(1);
  }
});

const LONG_TAB = "A label which is long";

test("tabs in a form scroll, and leave the page as wide as it is", async ({ page }) => {
  await page.setViewportSize(NARROW);
  await page.goto("/lab");
  const list = page.getByRole("tablist", { name: "Sections" });
  await list.evaluate((element, text) => {
    for (const tab of element.children) {
      tab.append(` ${text} ${text}`);
    }
    const forms = [...document.querySelectorAll("main form")];
    forms.find((form) => getComputedStyle(form).display === "grid").append(element.parentElement);
  }, LONG_TAB);
  expect(await list.evaluate((element) => element.scrollWidth > element.clientWidth)).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(NARROW.width);
});

test("a tab chosen in a hidden panel is in view once the panel is shown", async ({ page }) => {
  await page.setViewportSize(NARROW);
  await page.goto("/lab");
  await Promise.all([
    page.waitForEvent("requestfinished"),
    page.getByRole("tab", { name: "Figures" }).click(),
  ]);
  await expect(page.getByRole("tabpanel", { name: "Figures" })).not.toHaveAttribute("aria-busy");
  // at once: the page has a stream, whose swaps look at the tabs again
  const scrolled = await page.evaluate((text) => {
    const list = document.querySelector('[role="tablist"][aria-label="Measures"]');
    for (const tab of list.children) {
      tab.append(` ${text} ${text}`);
    }
    const outer = document.querySelector('[role="tablist"][aria-label="Sections"]');
    outer.parentElement.querySelector('[role="tabpanel"]').append(list.parentElement);
    list.lastElementChild.click();
    outer.firstElementChild.click();
    return list.scrollLeft;
  }, LONG_TAB);
  expect(scrolled).toBeGreaterThan(0);
});

test("a search which cannot be changed has no button to clear it", async ({
  browserName,
  page,
}) => {
  test.skip(browserName !== "chromium", "a screenshot in WebKit breaks the policy of the page");
  await page.goto("/authorization");
  const search = page.getByRole("searchbox", { name: "Filter roles" });
  await search.fill("admin");
  await search.evaluate((input) => {
    input.readOnly = true;
  });
  expect(await drawsCross(page, search)).toBe(false);
});

const UNBROKEN = "x".repeat(70);

test("a long name in the error of a drop zone wraps in it", async ({ page }) => {
  await page.setViewportSize(NARROW);
  await page.goto("/tasks/new");
  const input = page.getByLabel("Attachments");
  await input.setInputFiles([
    { buffer: Buffer.from("x"), mimeType: "application/x-msdownload", name: `${UNBROKEN}.exe` },
  ]);
  await expect(page.locator("#pv-attachments-error")).toContainText(UNBROKEN);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(NARROW.width);
});
