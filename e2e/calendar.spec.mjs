import { expect } from "@playwright/test";
import { DIALOG_OPENED } from "../client/hooks.js";
import { guard, PHONE, scan, test } from "./fixtures.mjs";

// The calendar of the date field of the lab. A test gives the field the values it needs; the days
// are read by their dates, never by the order of the segments of the input, which differs.
const FIELD = "#pv-review";
const BUTTON = "#pv-review-calendar-button";
const PANEL = "#pv-review-calendar";
const HEADING = "#pv-review-calendar-heading";
const VALUE = "2026-03-10";
// the smallest target of WCAG 2.2
const TARGET = 24;
const WEEKS = 6;
const WEEK = 7;

const field = (page) => page.locator(FIELD);
const button = (page) => page.locator(BUTTON);
const panel = (page) => page.locator(PANEL);
const heading = (page) => page.locator(HEADING);
const day = (page, date) => page.locator(`${PANEL} [data-calendar-day="${date}"]`);
const step = (page, name) => panel(page).getByRole("button", { exact: true, name });

const set = (page, { dir, today, ...values }) =>
  page.evaluate(
    ([selector, given, marked, direction]) => {
      const input = document.querySelector(selector);
      for (const [name, value] of Object.entries(given)) {
        if (name === "value") {
          input.value = value;
        } else {
          input.setAttribute(name, value);
        }
      }
      if (marked) {
        document.querySelector(`${selector}-calendar`).dataset.calendarToday = marked;
      }
      if (direction) {
        document.documentElement.dir = direction;
      }
    },
    [FIELD, values, today, dir],
  );

const visit = async (page, values = {}, address = "/lab") => {
  await page.goto(address);
  await expect(button(page)).toBeVisible();
  await set(page, { max: "", min: "", ...values });
};

const open = async (page, values) => {
  await visit(page, values);
  await button(page).click();
  await expect(panel(page)).toBeVisible();
};

const press = async (page, keys) => {
  for (const key of keys.split(" ")) {
    await page.keyboard.press(key);
  }
};

const nativeOpen = (page) => field(page).evaluate((input) => input.matches(":open"));

// the events of the field, as they bubble to the document, with its value at each
const record = (page) =>
  page.evaluate((selector) => {
    globalThis.pickerEvents = [];
    for (const name of ["input", "change"]) {
      document.addEventListener(name, (event) => {
        if (event.target.matches(selector)) {
          globalThis.pickerEvents.push(`${name} ${event.target.value}`);
        }
      });
    }
  }, FIELD);
const recorded = (page) => page.evaluate(() => globalThis.pickerEvents);

const ajax = (page, options) =>
  page.evaluate((given) => globalThis.htmx.ajax("GET", "/lab", given), options);

// -- opening

test("the button opens the calendar on the chosen day and gives the focus back", async ({
  page,
}) => {
  await open(page, { today: "2026-03-18", value: VALUE });
  await expect(button(page)).toHaveAttribute("aria-expanded", "true");
  await expect(day(page, VALUE)).toBeFocused();
  await expect(day(page, VALUE)).toHaveAttribute("aria-selected", "true");
  await expect(day(page, "2026-03-18")).toHaveAttribute("aria-current", "date");
  await expect(panel(page).locator("[aria-selected]")).toHaveCount(1);
  await expect(panel(page).locator("[aria-current]")).toHaveCount(1);
  await expect(heading(page)).toHaveText("March 2026");
  await expect(panel(page).getByRole("grid")).toHaveAccessibleName("March 2026");
  await expect(page.getByRole("dialog", { name: "Choose Review day" })).toBeVisible();
  await expect(panel(page).getByRole("columnheader").first()).toHaveAccessibleName("Monday");

  await press(page, "Escape");
  await expect(panel(page)).toBeHidden();
  await expect(button(page)).toBeFocused();
  await expect(button(page)).toHaveAttribute("aria-expanded", "false");
  await expect(field(page)).toHaveValue(VALUE);
});

test("Space, F4 and Alt+Down open it from the field, never the picker of the browser", async ({
  page,
}) => {
  await visit(page, { value: VALUE });
  for (const key of ["Space", "F4", "Alt+ArrowDown"]) {
    await field(page).focus();
    await press(page, key);
    await expect(day(page, VALUE)).toBeFocused();
    expect(await nativeOpen(page), key).toBe(false);
    await press(page, "Escape");
    await expect(panel(page)).toBeHidden();
    await expect(field(page)).toBeFocused();
    expect(await nativeOpen(page), key).toBe(false);
  }
  await field(page).focus();
  await press(page, "Space");
  await press(page, "ArrowRight Space");
  await expect(panel(page)).toBeHidden();
  await expect(field(page)).toBeFocused();
  await expect(field(page)).toHaveValue("2026-03-11");
  expect(await nativeOpen(page)).toBe(false);
});

test("a key which is held opens the calendar and picks nothing", async ({ page }) => {
  await visit(page, { value: VALUE });
  await set(page, { value: "" });
  await field(page).focus();
  await page.keyboard.down("Space");
  await expect(panel(page)).toBeVisible();
  await page.keyboard.down("Space");
  await page.keyboard.up("Space");
  await expect(panel(page)).toBeVisible();
  await expect(field(page)).toHaveValue("");
});

for (const { from, keys, opener } of [
  { from: "field", keys: ["Space", "Enter"], opener: FIELD },
  { from: "button", keys: ["Space", "Enter"], opener: BUTTON },
]) {
  for (const key of keys) {
    test(`${key} held on a day picks it and does nothing after, from the ${from}`, async ({
      page,
    }) => {
      await visit(page, { value: VALUE });
      await page.evaluate((selector) => {
        const wrapper = document.querySelector(selector).closest("div").parentElement;
        const form = document.createElement("form");
        globalThis.sent = 0;
        form.addEventListener("submit", (event) => {
          event.preventDefault();
          globalThis.sent += 1;
        });
        wrapper.replaceWith(form);
        form.append(wrapper);
        globalThis.opened = 0;
        document.addEventListener(
          "beforetoggle",
          ({ newState }) => {
            globalThis.opened += newState === "open" ? 1 : 0;
          },
          true,
        );
      }, FIELD);
      await page.locator(opener).focus();
      await press(page, from === "field" ? "F4" : "Enter");
      await expect(day(page, VALUE)).toBeFocused();
      await press(page, "ArrowRight");
      await page.keyboard.down(key);
      await expect(page.locator(opener)).toBeFocused();
      for (let repeats = 0; repeats < 5; repeats += 1) {
        await page.keyboard.down(key);
      }
      await page.keyboard.up(key);
      await expect(panel(page)).toBeHidden();
      expect(await nativeOpen(page)).toBe(false);
      await expect(field(page)).toHaveValue("2026-03-11");
      expect(await page.evaluate(() => [globalThis.opened, globalThis.sent])).toEqual([1, 0]);
      // pressed again, it opens it, or sends the form from the field
      await press(page, key);
      await expect(panel(page)).toBeVisible({ visible: from === "button" || key === "Space" });
    });
  }
}

test("a click in the field opens neither", async ({ page }) => {
  await visit(page, { value: VALUE });
  const { height, width } = await field(page).boundingBox();
  for (const x of [height, width / 2]) {
    await field(page).click({ position: { x, y: height / 2 } });
    expect(await nativeOpen(page)).toBe(false);
    await expect(panel(page)).toBeHidden();
    await expect(field(page)).toBeFocused();
  }
});

for (const { name, opened, values } of [
  { name: "none", opened: "2026-03-18", values: {} },
  { name: "none, today before the min", opened: "2026-04-05", values: { min: "2026-04-05" } },
  { name: "none, today after the max", opened: "2026-02-05", values: { max: "2026-02-05" } },
  {
    name: "one after the max",
    opened: "2030-06-15",
    values: { max: "2026-04-05", value: "2030-06-15" },
  },
]) {
  test(`it opens for a value of ${name}`, async ({ page }) => {
    await open(page, { today: "2026-03-18", value: "", ...values });
    await expect(day(page, opened)).toBeFocused();
  });
}

test("a date typed in part stays until a day is picked", async ({ page }) => {
  await visit(page, { today: "2026-03-18", value: "" });
  const partly = () => field(page).evaluate((input) => [input.value, input.validity.badInput]);
  await field(page).focus();
  await page.keyboard.type("1");
  expect(await partly()).toEqual(["", true]);
  await press(page, "F4");
  await expect(day(page, "2026-03-18")).toBeFocused();
  await press(page, "Escape");
  await expect(field(page)).toBeFocused();
  expect(await partly()).toEqual(["", true]);
  await press(page, "F4 Enter");
  await expect(panel(page)).toBeHidden();
  expect(await partly()).toEqual(["2026-03-18", false]);
});

// -- the keys

const MOVES = [
  ["2026-03-10", "ArrowRight", "2026-03-11"],
  ["2026-03-10", "ArrowLeft", "2026-03-09"],
  ["2026-03-10", "ArrowUp", "2026-03-03"],
  ["2026-03-10", "ArrowDown", "2026-03-17"],
  ["2026-03-31", "ArrowRight", "2026-04-01"],
  ["2026-03-01", "ArrowLeft", "2026-02-28"],
  ["2026-03-03", "ArrowUp", "2026-02-24"],
  ["2026-12-31", "ArrowDown", "2027-01-07"],
  ["2026-03-11", "Home", "2026-03-09"],
  ["2026-03-11", "End", "2026-03-15"],
  ["2026-03-01", "Home", "2026-02-23"],
  ["2026-03-31", "End", "2026-04-05"],
  ["2026-03-31", "PageUp", "2026-02-28"],
  ["2028-03-31", "PageUp", "2028-02-29"],
  ["2026-01-31", "PageDown", "2026-02-28"],
  ["2026-12-15", "PageDown", "2027-01-15"],
  ["2026-01-15", "PageUp", "2025-12-15"],
  ["2028-02-29", "Shift+PageUp", "2027-02-28"],
  ["2028-02-29", "Shift+PageDown", "2029-02-28"],
  ["2026-03-10", "Shift+PageDown", "2027-03-10"],
  // the ends of the calendar
  ["0001-01-01", "ArrowLeft", "0001-01-01"],
  ["0001-01-05", "ArrowUp", "0001-01-01"],
  ["0001-01-05", "PageUp", "0001-01-05"],
  ["0001-01-05", "PageDown", "0001-02-05"],
  ["9999-12-31", "ArrowRight", "9999-12-31"],
  ["9999-12-30", "ArrowDown", "9999-12-31"],
  ["9999-12-28", "End", "9999-12-31"],
  ["9999-12-05", "Shift+PageDown", "9999-12-05"],
  // the years which a Date reads as those of the last century
  ["0099-12-31", "ArrowRight", "0100-01-01"],
];

test("the keys move by day, week, month and year, to the ends of the calendar", async ({
  page,
}) => {
  await visit(page);
  for (const [from, key, to] of MOVES) {
    await set(page, { value: from });
    await button(page).click();
    await expect(day(page, from), from).toBeFocused();
    await press(page, key);
    await expect(day(page, to), `${from} ${key}`).toBeFocused();
    await expect(panel(page).locator("[tabindex='0']")).toHaveCount(1);
    await press(page, "Escape");
    await expect(panel(page)).toBeHidden();
    await expect(field(page)).toHaveValue(from);
  }
});

test("Left and Right follow a right-to-left text, and so does the look", async ({ page }) => {
  await open(page, { dir: "rtl", value: VALUE });
  await press(page, "ArrowLeft");
  await expect(day(page, "2026-03-11")).toBeFocused();
  await press(page, "ArrowRight ArrowRight");
  await expect(day(page, "2026-03-09")).toBeFocused();
  // the first day of the week is at the right, as is the button to the past
  const [first, next, past, future] = await Promise.all(
    [
      day(page, "2026-03-09"),
      day(page, "2026-03-10"),
      step(page, "Previous year"),
      step(page, "Next year"),
    ].map((element) => element.boundingBox()),
  );
  expect(first.x).toBeGreaterThan(next.x);
  expect(past.x).toBeGreaterThan(future.x);
  await expect(step(page, "Next year").locator("svg").first()).toHaveCSS("scale", "-1 1");
});

test("Tab goes round the buttons and the grid, both ways", async ({ page }) => {
  await open(page, { value: VALUE });
  await press(page, "ArrowRight");
  const stops = [
    step(page, "Previous year"),
    step(page, "Previous month"),
    step(page, "Next month"),
    step(page, "Next year"),
    day(page, "2026-03-11"),
  ];
  for (const stop of [...stops, stops[0]]) {
    await press(page, "Tab");
    await expect(stop).toBeFocused();
  }
  for (const stop of [stops.at(-1), ...stops.toReversed().slice(1)]) {
    await press(page, "Shift+Tab");
    await expect(stop).toBeFocused();
  }
});

test("the buttons change the month, keep the focus and say it once", async ({ page }) => {
  await open(page, { value: "2028-01-31" });
  await page.evaluate((selector) => {
    globalThis.said = [];
    const region = document.querySelector(selector);
    new MutationObserver(() => globalThis.said.push(region.textContent)).observe(region, {
      childList: true,
    });
  }, HEADING);
  const { height } = await panel(page).boundingBox();
  for (const [name, shown] of [
    ["Next month", "February 2028"],
    ["Next year", "February 2029"],
    ["Previous month", "January 2029"],
    ["Previous year", "January 2028"],
  ]) {
    await step(page, name).click();
    await expect(heading(page)).toHaveText(shown);
    await expect(step(page, name)).toBeFocused();
    // the height does not depend on the weeks of the month
    expect((await panel(page).boundingBox()).height).toBe(height);
    await expect(panel(page).locator("tbody tr")).toHaveCount(WEEKS);
  }
  expect(await page.evaluate(() => globalThis.said)).toEqual([
    "February 2028",
    "February 2029",
    "January 2029",
    "January 2028",
  ]);
  await press(page, "Enter");
  await expect(heading(page)).toHaveText("January 2027");
  // the 31st became the 29th in February 2028, and the 28th a year later
  await expect(panel(page).locator("[tabindex='0']")).toHaveText("28");
});

test("a button at an end of the calendar says it does nothing and keeps the focus", async ({
  page,
}) => {
  await open(page, { value: "9999-12-15" });
  const next = step(page, "Next month");
  await expect(next).toHaveAttribute("aria-disabled", "true");
  await next.focus();
  await press(page, "Enter");
  await expect(heading(page)).toHaveText("December 9999");
  await expect(next).toBeFocused();
  await expect(step(page, "Previous month")).toHaveAttribute("aria-disabled", "false");
});

// -- picking

test("a day picked by a key fires one input and one change and closes the calendar", async ({
  page,
}) => {
  await open(page, { value: VALUE });
  await record(page);
  await press(page, "ArrowDown Enter");
  await expect(panel(page)).toBeHidden();
  await expect(button(page)).toBeFocused();
  await expect(field(page)).toHaveValue("2026-03-17");
  expect(await recorded(page)).toEqual(["input 2026-03-17", "change 2026-03-17"]);
});

test("a day picked by the pointer, also of the month beside, does the same", async ({ page }) => {
  await open(page, { value: VALUE });
  await record(page);
  await day(page, "2026-04-02").click();
  await expect(panel(page)).toBeHidden();
  await expect(button(page)).toBeFocused();
  await expect(field(page)).toHaveValue("2026-04-02");
  expect(await recorded(page)).toEqual(["input 2026-04-02", "change 2026-04-02"]);
});

test("picking the chosen day closes the calendar and fires nothing", async ({ page }) => {
  await open(page, { value: VALUE });
  await record(page);
  await press(page, "Enter");
  await expect(panel(page)).toBeHidden();
  await expect(field(page)).toHaveValue(VALUE);
  expect(await recorded(page)).toEqual([]);
});

test("a day the field refuses can be reached and not picked", async ({ page }) => {
  // every third day from the min
  await open(page, { max: "2026-03-20", min: "2026-03-04", step: "3", value: VALUE });
  await record(page);
  const refused = panel(page).locator("[aria-disabled='true'][data-calendar-day]");
  await expect(refused).toHaveCount(WEEK * WEEKS - 6);
  for (const taken of ["04", "07", "10", "13", "16", "19"]) {
    await expect(day(page, `2026-03-${taken}`)).not.toHaveAttribute("aria-disabled");
  }
  await press(page, "ArrowRight");
  await expect(day(page, "2026-03-11")).toBeFocused();
  await press(page, "Enter Space");
  // Playwright waits for what is aria-disabled to be enabled, unless forced
  await day(page, "2026-03-12").click({ force: true });
  await expect(day(page, "2026-03-12")).toBeFocused();
  // a refused day of the month beside takes no focus either
  await day(page, "2026-04-01").click({ force: true });
  await expect(day(page, "2026-03-12")).toBeFocused();
  await expect(panel(page)).toBeVisible();
  await expect(field(page)).toHaveValue(VALUE);
  expect(await recorded(page)).toEqual([]);
  // the keys go on from the day the pointer reached
  await press(page, "ArrowRight Enter");
  await expect(field(page)).toHaveValue("2026-03-13");
});

test("a press on the heading keeps the focus, one outside closes the calendar", async ({
  page,
}) => {
  await open(page, { value: VALUE });
  await heading(page).click();
  await expect(day(page, VALUE)).toBeFocused();
  await page.getByRole("heading", { name: "A calendar" }).click();
  await expect(panel(page)).toBeHidden();
});

test("the picked date is what the form sends and what an unsaved status counts", async ({
  page,
}) => {
  await visit(page);
  await page.evaluate((selector) => {
    const form = document.createElement("form");
    form.id = "own";
    const input = document.querySelector(selector);
    const wrapper = input.closest("div").parentElement;
    wrapper.replaceWith(form);
    form.innerHTML = '<div data-unsaved="Changed: {count}"><span></span></div>';
    form.append(wrapper);
  }, FIELD);
  await button(page).click();
  await press(page, "ArrowRight Enter");
  await expect(page.locator("#own [data-unsaved] span")).toHaveText("Changed: 1");
  expect(
    await page.evaluate(() => [...new FormData(document.querySelector("#own")).entries()]),
  ).toEqual([["review", "2026-03-11"]]);
  // a reset brings the date back
  await page.evaluate(() => document.querySelector("#own").reset());
  await button(page).click();
  await expect(day(page, VALUE)).toBeFocused();
});

// -- fields which take no date

test("a field closed by a script, or by its fieldset, opens nothing", async ({ page }) => {
  await visit(page, { value: VALUE });
  await set(page, { readonly: "" });
  await field(page).focus();
  await press(page, "Space F4 Alt+ArrowDown");
  await button(page).click();
  await expect(panel(page)).toBeHidden();
  await expect(button(page)).toHaveAttribute("aria-expanded", "false");
  expect(await nativeOpen(page)).toBe(false);

  await page.evaluate((selector) => {
    const input = document.querySelector(selector);
    input.removeAttribute("readonly");
    input.disabled = true;
  }, FIELD);
  await button(page).click();
  await expect(panel(page)).toBeHidden();

  await page.evaluate((selector) => {
    const input = document.querySelector(selector);
    input.disabled = false;
    const wrapper = input.closest("div").parentElement;
    const fieldset = document.createElement("fieldset");
    fieldset.disabled = true;
    wrapper.replaceWith(fieldset);
    fieldset.append(wrapper);
  }, FIELD);
  await expect(button(page)).toBeDisabled();
  // the one way past the disabled button is a script
  await page.evaluate((selector) => document.querySelector(selector).showPopover(), PANEL);
  await expect(panel(page)).toBeHidden();
});

// -- swaps

const WRAPPER = "[data-review-wrapper]";
// the field as the server writes it, in a wrapper of its own a swap can name
const wrap = (page) =>
  page.evaluate((selector) => {
    document.querySelector(selector).closest("div").parentElement.dataset.reviewWrapper = "";
  }, FIELD);
// the field of the answer of the lab, as a live validation places it
const SELECT = "div:has(> div > #pv-review)";

for (const swap of ["outerMorph", "outerHTML"]) {
  test(`after ${swap} the button is there and the calendar opens`, async ({ page }) => {
    await visit(page);
    await wrap(page);
    await ajax(page, { select: SELECT, swap, target: WRAPPER });
    await expect(button(page)).toBeVisible();
    await button(page).click();
    await expect(day(page, VALUE)).toBeFocused();
    await press(page, "ArrowRight Enter");
    await expect(field(page)).toHaveValue("2026-03-11");
  });

  test(`${swap} of the field leaves an open calendar as it was`, async ({ page }) => {
    await visit(page);
    await wrap(page);
    await field(page).focus();
    await press(page, "F4 PageDown ArrowRight");
    await expect(day(page, "2026-04-11")).toBeFocused();
    await ajax(page, { select: SELECT, swap, target: WRAPPER });
    await expect(panel(page)).toBeVisible();
    await expect(day(page, "2026-04-11")).toBeFocused();
    await expect(heading(page)).toHaveText("April 2026");
    await expect(button(page)).toBeVisible();
    await expect(button(page)).toHaveAttribute("aria-expanded", "true");
    await press(page, "ArrowRight");
    await expect(day(page, "2026-04-12")).toBeFocused();

    // with the focus on a button of it
    await step(page, "Next month").click();
    await wrap(page);
    await ajax(page, { select: SELECT, swap, target: WRAPPER });
    await expect(step(page, "Next month")).toBeFocused();
    await expect(heading(page)).toHaveText("May 2026");
    const near = await Promise.all([button(page).boundingBox(), panel(page).boundingBox()]);
    expect(near[0].x).toBeLessThan(near[1].x + near[1].width);

    // it was opened from the field, which has the focus again
    await press(page, "Escape");
    await expect(panel(page)).toBeHidden();
    await expect(field(page)).toBeFocused();
  });

  test(`${swap} of a field with the focus on its button keeps it there`, async ({ page }) => {
    await visit(page);
    await wrap(page);
    await button(page).focus();
    await ajax(page, { select: SELECT, swap, target: WRAPPER });
    await expect(button(page)).toBeFocused();
  });

  test(`${swap} which brings the field closed takes the calendar away`, async ({ page }) => {
    await visit(page);
    await wrap(page);
    await page.route("**/lab", async (route) => {
      const response = await route.fetch();
      const body = (await response.text()).replace('id="pv-review"', '$& disabled=""');
      await route.fulfill({ body, response });
    });
    await button(page).click();
    await expect(panel(page)).toBeVisible();
    await ajax(page, { select: SELECT, swap, target: WRAPPER });
    await expect(field(page)).toBeDisabled();
    await expect(panel(page)).toBeHidden();
  });
}

test("a swap elsewhere on the page does not touch an open calendar", async ({ page }) => {
  await open(page, { value: VALUE });
  await press(page, "ArrowRight");
  await page.evaluate((date) => {
    document.querySelector(`[data-calendar-day="${date}"]`).dataset.kept = "";
  }, "2026-03-11");
  await ajax(page, {
    select: "form[aria-label='Deploy key']",
    swap: "outerHTML",
    target: "form[aria-label='Deploy key']",
  });
  await expect(day(page, "2026-03-11")).toBeFocused();
  await expect(day(page, "2026-03-11")).toHaveAttribute("data-kept", "");
});

// the view transitions of the page run and end when the test says: "run" makes the change of the
// page, "end" ends the transition, so what is between the two events of a swap can be tried
const holdTransitions = (page) =>
  page.addInitScript(() => {
    const gates = { end: Promise.withResolvers(), run: Promise.withResolvers() };
    globalThis.transition = gates;
    document.startViewTransition = (update) => {
      globalThis.transitionAsked = true;
      const run = async () => {
        await gates.run.promise;
        await update();
        globalThis.transitionRan = true;
        await gates.end.promise;
      };
      return { finished: run() };
    };
  });
const transitionTo = (page, stage) =>
  page.evaluate((name) => globalThis.transition[name].resolve(), stage);
const asked = (page) => page.waitForFunction(() => globalThis.transitionAsked);
const ran = (page) => page.waitForFunction(() => globalThis.transitionRan);
// a swap which the test does not wait for, and its end
const start = (page, options, address = "/lab") =>
  page.evaluate(
    ([url, given]) => {
      globalThis.swapped = globalThis.htmx.ajax("GET", url, given);
    },
    [address, options],
  );
const ended = (page) => page.evaluate(() => globalThis.swapped);

const KEY_FORM = "form[aria-label='Deploy key']";
const elsewhere = (modifiers = "") => ({
  select: KEY_FORM,
  swap: `outerHTML${modifiers}`,
  target: KEY_FORM,
});

test("a dialog an answer opens closes the calendar, which stays closed", async ({ page }) => {
  await visit(page, { value: VALUE });
  const { promise, resolve } = Promise.withResolvers();
  await page.route("**/lab/contact?*", async (route) => {
    await promise;
    await route.fallback();
  });
  await page.evaluate(() => {
    globalThis.swaps = 0;
    document.addEventListener("htmx:finally:swap", () => {
      globalThis.swaps += 1;
    });
  });
  await page.getByRole("button", { name: "Edit contact" }).click();
  await button(page).click();
  await expect(day(page, VALUE)).toBeFocused();
  resolve();
  const dialog = page.getByRole("dialog", { name: "Edit the contact" });
  await expect(dialog).toBeVisible();
  await page.waitForFunction(() => globalThis.swaps > 0);
  await expect(panel(page)).toBeHidden();
  await expect(dialog.locator(":focus")).toHaveCount(1);
});

test("a dialog a script opens while a swap waits closes the calendar as well", async ({ page }) => {
  await holdTransitions(page);
  await open(page, { value: VALUE });
  await start(page, elsewhere(" transition:true"));
  await asked(page);
  await page.evaluate(() => {
    const dialog = document.createElement("dialog");
    dialog.id = "own";
    dialog.innerHTML = '<button type="button">Fine</button>';
    document.body.append(dialog);
    dialog.showModal();
  });
  await transitionTo(page, "run");
  await transitionTo(page, "end");
  await ended(page);
  await expect(panel(page)).toBeHidden();
  await expect(page.locator("#own button")).toBeFocused();
});

for (const { closing, name, value } of [
  { closing: "Escape", name: "closed", value: VALUE },
  { closing: "ArrowRight Enter", name: "picked in", value: "2026-03-11" },
]) {
  for (const stage of ["waits", "runs"]) {
    test(`a calendar ${name} while a transition elsewhere ${stage} stays closed`, async ({
      page,
    }) => {
      await holdTransitions(page);
      await open(page, { value: VALUE });
      await start(page, elsewhere(" transition:true"));
      await asked(page);
      if (stage === "runs") {
        await transitionTo(page, "run");
        await ran(page);
      }
      await press(page, closing);
      await expect(panel(page)).toBeHidden();
      await transitionTo(page, "run");
      await transitionTo(page, "end");
      await ended(page);
      await expect(panel(page)).toBeHidden();
      await expect(button(page)).toBeFocused();
      await expect(field(page)).toHaveValue(value);
    });
  }
}

for (const swap of ["outerMorph", "outerHTML"]) {
  test(`${swap} of the field leaves a calendar closed before it so`, async ({ page }) => {
    await holdTransitions(page);
    await open(page);
    await wrap(page);
    await start(page, { select: SELECT, swap: `${swap} transition:true`, target: WRAPPER });
    await asked(page);
    await press(page, "Escape");
    await expect(button(page)).toBeFocused();
    await transitionTo(page, "run");
    await transitionTo(page, "end");
    await ended(page);
    await expect(button(page)).toBeVisible();
    await expect(panel(page)).toBeHidden();
    await expect(button(page)).toBeFocused();
  });

  test(`${swap} of the field keeps what was done in the calendar before it`, async ({ page }) => {
    await holdTransitions(page);
    await visit(page);
    await wrap(page);
    await start(page, { select: SELECT, swap: `${swap} transition:true`, target: WRAPPER });
    await asked(page);
    // opened while the answer waits
    await button(page).click();
    await expect(day(page, VALUE)).toBeFocused();
    await press(page, "ArrowRight");
    await step(page, "Next month").click();
    await transitionTo(page, "run");
    await ran(page);
    // there as soon as the page changed, not once the transition ended
    await expect(heading(page)).toHaveText("April 2026");
    await expect(step(page, "Next month")).toBeFocused();
    await step(page, "Next month").click();
    await expect(heading(page)).toHaveText("May 2026");
    await transitionTo(page, "end");
    await ended(page);
    await expect(heading(page)).toHaveText("May 2026");
    await expect(panel(page).locator("[tabindex='0']")).toHaveText("11");
  });

  test(`a partial which brings the field by ${swap} leaves an open calendar`, async ({ page }) => {
    await visit(page);
    await wrap(page);
    const content = await page.evaluate(async (selector) => {
      const response = await fetch("/lab");
      const answer = new DOMParser().parseFromString(await response.text(), "text/html");
      return answer.querySelector(selector).outerHTML;
    }, SELECT);
    await page.route("**/answer", (route) =>
      route.fulfill({
        body: `<hx-partial hx-target="${WRAPPER}" hx-swap="${swap}">${content}</hx-partial>`,
        contentType: "text/html",
      }),
    );
    await button(page).click();
    await press(page, "ArrowRight");
    await start(page, { swap: "none" }, "/answer");
    await ended(page);
    await expect(day(page, "2026-03-11")).toBeFocused();
    await step(page, "Next month").click();
    await expect(heading(page)).toHaveText("April 2026");
  });

  test(`${swap} of a field with "autofocus" keeps the focus in the calendar`, async ({ page }) => {
    await visit(page);
    await wrap(page);
    await page.route("**/lab", async (route) => {
      const response = await route.fetch();
      const body = (await response.text()).replace('id="pv-review"', '$& autofocus=""');
      await route.fulfill({ body, response });
    });
    await button(page).click();
    await press(page, "ArrowRight");
    await ajax(page, { select: SELECT, swap, target: WRAPPER });
    await expect(day(page, "2026-03-11")).toBeFocused();
  });

  test(`a swap which starts while ${swap} of the field ends finds the calendar`, async ({
    page,
  }) => {
    await holdTransitions(page);
    await open(page);
    await wrap(page);
    await start(page, { select: SELECT, swap: `${swap} transition:true`, target: WRAPPER });
    await asked(page);
    await transitionTo(page, "run");
    await ran(page);
    // from an element of its own: htmx runs the requests of one element after each other
    await ajax(page, { ...elsewhere(), source: KEY_FORM });
    await transitionTo(page, "end");
    await ended(page);
    await expect(day(page, VALUE)).toBeFocused();
    await press(page, "ArrowRight");
    await expect(day(page, "2026-03-11")).toBeFocused();
  });
}

for (const swap of ["outerMorph", "outerHTML"]) {
  test(`${swap} of the field beside another one which fades out finds the calendar`, async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "no-preference" });
    await visit(page);
    await wrap(page);
    const content = await page.evaluate((selector) => {
      const wrapper = document.querySelector(selector);
      const leaving = document.createElement("div");
      leaving.id = "leaving";
      leaving.innerHTML = wrapper.outerHTML.replaceAll("pv-review", "pv-leaving");
      leaving.firstElementChild.removeAttribute("data-review-wrapper");
      wrapper.before(leaving);
      return wrapper.outerHTML;
    }, WRAPPER);
    await page.route("**/answer", (route) =>
      route.fulfill({
        body: `<hx-partial hx-target="#leaving" hx-swap="delete pvFade:2s"></hx-partial>
          <hx-partial hx-target="${WRAPPER}" hx-swap="${swap}">${content}</hx-partial>`,
        contentType: "text/html",
      }),
    );
    await button(page).click();
    await press(page, "ArrowRight");
    await start(page, { swap: "none" }, "/answer");
    // while the other one fades
    await expect(day(page, "2026-03-11")).toBeFocused();
    await expect(button(page)).toBeVisible();
    await ajax(page, { ...elsewhere(), source: KEY_FORM });
    await ended(page);
    await expect(page.locator("#leaving")).toHaveCount(0);
    await press(page, "ArrowRight");
    await expect(day(page, "2026-03-12")).toBeFocused();
  });
}

test("a swap which waits over a navigation opens nothing in the new page", async ({ page }) => {
  // the stream of the lab breaks as its element is replaced
  page.tolerateNetworkFailure();
  await holdTransitions(page);
  await open(page);
  await start(page, { ...elsewhere(" transition:true"), source: KEY_FORM });
  await asked(page);
  await ajax(page, { source: "main", swap: "innerHTML", target: "body" });
  await expect(panel(page)).toBeHidden();
  await transitionTo(page, "run");
  await transitionTo(page, "end");
  await ended(page);
  await expect(button(page)).toBeVisible();
  await expect(panel(page)).toBeHidden();
  await expect(page.locator("body")).toBeFocused();
});

test("a swap gives no focus back to a button the reader left", async ({ page }) => {
  await holdTransitions(page);
  await visit(page);
  await button(page).focus();
  await start(page, elsewhere(" transition:true"));
  await asked(page);
  await page.getByRole("heading", { exact: true, name: "A calendar" }).click();
  await expect(button(page)).not.toBeFocused();
  await transitionTo(page, "run");
  await transitionTo(page, "end");
  await ended(page);
  await expect(button(page)).not.toBeFocused();
});

for (const swap of ["innerHTML", "outerHTML", "outerMorph"]) {
  test(`a navigation by ${swap} brings the page with the calendar closed`, async ({ page }) => {
    // the stream of the lab breaks as its element is replaced
    page.tolerateNetworkFailure();
    await open(page);
    await ajax(page, { swap, target: "body" });
    await expect(button(page)).toBeVisible();
    await expect(panel(page)).toBeHidden();
    await expect(button(page)).toHaveAttribute("aria-expanded", "false");
    await expect(page.locator("body")).toBeFocused();
    await button(page).click();
    await expect(day(page, VALUE)).toBeFocused();
  });
}

test("the live validation of a typed date answers under an open calendar", async ({ page }) => {
  await visit(page);
  const { promise, resolve } = Promise.withResolvers();
  await page.route("**/check-review", async (route) => {
    await promise;
    const response = await route.fetch({ method: "GET", postData: null, url: "/lab" });
    await route.fulfill({ response });
  });
  await wrap(page);
  await page.evaluate(
    ([selector, select, target]) => {
      const input = document.querySelector(selector);
      for (const [name, value] of Object.entries({
        "hx-post": "/check-review",
        "hx-select": select,
        "hx-swap": "outerHTML",
        "hx-target": target,
        "hx-trigger": "change",
      })) {
        input.setAttribute(name, value);
      }
      globalThis.htmx.process(input);
    },
    [FIELD, SELECT, WRAPPER],
  );
  const asked = page.waitForRequest("**/check-review");
  await button(page).click();
  await press(page, "ArrowRight Enter");
  await asked;
  await expect(button(page)).toBeFocused();
  await press(page, "Enter");
  await expect(day(page, "2026-03-11")).toBeFocused();
  resolve();
  // the answer has the date of the page again
  await expect(field(page)).toHaveValue(VALUE);
  await expect(day(page, "2026-03-11")).toBeFocused();
  await expect(day(page, VALUE)).toHaveAttribute("aria-selected", "true");
  await press(page, "Escape");
  await expect(button(page)).toBeFocused();
});

test("in a dialog an answer opened, Escape closes the calendar, then the dialog", async ({
  page,
}) => {
  await visit(page);
  const content = await page.evaluate((selector) => {
    const wrapper = document.querySelector(selector).closest("div").parentElement;
    const { outerHTML } = wrapper;
    wrapper.remove();
    // as the server writes it
    return outerHTML.replace("<button ", '<button hidden="" ');
  }, FIELD);
  await page.route("**/answer", (route) =>
    route.fulfill({
      body: [
        '<hx-partial hx-target="body" hx-swap="beforeend">',
        `<dialog id="asked" aria-label="Asked" data-${DIALOG_OPENED}="">${content}</dialog>`,
        "</hx-partial>",
      ].join(""),
      contentType: "text/html",
      headers: { "HX-Reswap": "none" },
    }),
  );
  await page.evaluate(() => globalThis.htmx.ajax("GET", "/answer", { swap: "none" }));
  const dialog = page.getByRole("dialog", { exact: true, name: "Asked" });
  await expect(dialog).toBeVisible();
  await button(page).click();
  await expect(day(page, VALUE)).toBeFocused();
  await day(page, "2026-03-20").click({ trial: true });
  await press(page, "Escape");
  await expect(panel(page)).toBeHidden();
  await expect(dialog).toBeVisible();
  await expect(button(page)).toBeFocused();
  await press(page, "Enter ArrowRight Enter");
  await expect(field(page)).toHaveValue("2026-03-11");
  await expect(dialog).toBeVisible();
  await press(page, "Escape");
  await expect(page.locator("#asked")).toHaveCount(0);
});

test("in a form which Escape cancels, it closes the calendar only", async ({ page }) => {
  await visit(page);
  await page.evaluate((selector) => {
    const wrapper = document.querySelector(selector).closest("div").parentElement;
    const form = document.createElement("form");
    form.dataset.editForm = "";
    wrapper.replaceWith(form);
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.dataset.editCancel = "";
    cancel.addEventListener("click", () => {
      form.dataset.cancelled = "";
    });
    form.append(wrapper, cancel);
  }, FIELD);
  await field(page).focus();
  await press(page, "F4 Escape");
  await expect(panel(page)).toBeHidden();
  await expect(page.locator("form[data-cancelled]")).toHaveCount(0);
  await expect(field(page)).toBeFocused();
  await press(page, "Escape");
  await expect(page.locator("form[data-cancelled]")).toHaveCount(1);
});

test("after a return to the page it works as before", async ({ page }) => {
  // the stream of the lab breaks as the page is left
  page.tolerateNetworkFailure();
  await visit(page);
  await button(page).click();
  await press(page, "ArrowRight Enter");
  await page.goto("/guarded");
  await page.goBack();
  await expect(button(page)).toBeVisible();
  const kept = await field(page).inputValue();
  await button(page).click();
  await expect(day(page, kept)).toBeFocused();
  await press(page, "ArrowRight Enter");
  await expect(field(page)).not.toHaveValue(kept);
});

// -- where the picker of the browser stays

// the width of the input with the button of paive as it is and the other way round. The one of the
// browser takes room beside the text only where it is drawn (in Chromium)
const widths = (page) =>
  field(page).evaluate((input) => {
    const own = input.nextElementSibling;
    input.style.width = "max-content";
    input.style.padding = "0";
    const now = input.getBoundingClientRect().width;
    own.hidden = !own.hidden;
    const other = input.getBoundingClientRect().width;
    own.hidden = !own.hidden;
    return { now, other };
  });

const otherwise = async (browser, options, run) => {
  const context = await browser.newContext(options);
  const page = await context.newPage();
  const verify = await guard(page);
  await page.goto("/lab");
  await run(page);
  verify();
  await context.close();
};

test("on a touch screen the picker of the browser is the only one", async ({
  browser,
  browserName,
}) => {
  await otherwise(browser, { hasTouch: true, isMobile: true, viewport: PHONE }, async (page) => {
    expect(await page.evaluate(() => matchMedia("(pointer: fine)").matches)).toBe(false);
    await expect(button(page)).toBeHidden();
    await page.evaluate((selector) => document.querySelector(selector).showPopover(), PANEL);
    await expect(panel(page)).toBeHidden();
    if (browserName === "chromium") {
      const { now, other } = await widths(page);
      expect(now).toBeGreaterThan(other);
    }
    await field(page).focus();
    await press(page, "Space");
    await expect(panel(page)).toBeHidden();
    expect(await nativeOpen(page)).toBe(true);
  });
});

test("without the script the picker of the browser is the only one", async ({
  browser,
  browserName,
}) => {
  await otherwise(browser, { javaScriptEnabled: false }, async (page) => {
    await expect(field(page)).toHaveAttribute("type", "date");
    await expect(field(page)).toHaveValue(VALUE);
    await expect(button(page)).toBeHidden();
    await expect(panel(page)).toBeHidden();
    if (browserName === "chromium") {
      const { now, other } = await widths(page);
      expect(now).toBeGreaterThan(other);
    }
  });
});

test("while the button is shown the one of the browser is not", async ({ browserName, page }) => {
  await visit(page);
  if (browserName === "chromium") {
    const { now, other } = await widths(page);
    expect(now).toBeLessThan(other);
  }
  const box = () => field(page).locator("..").boundingBox();
  const shown = await box();
  await button(page).evaluate((element) => {
    element.hidden = true;
  });
  expect(await box()).toEqual(shown);
});

// a pointer which becomes a coarse one, as a tablet whose mouse is taken away
const watchPointer = (page) =>
  page.addInitScript(() => {
    const own = globalThis.matchMedia.bind(globalThis);
    const fine = Object.assign(new EventTarget(), { matches: true });
    globalThis.matchMedia = (query) => (query === "(pointer: fine)" ? fine : own(query));
    globalThis.setFine = (matches) => {
      fine.matches = matches;
      fine.dispatchEvent(new Event("change"));
    };
  });

test("a change of the pointer closes the calendar and changes the picker", async ({ page }) => {
  await watchPointer(page);
  await open(page, { value: VALUE });
  await page.evaluate(() => globalThis.setFine(false));
  await expect(panel(page)).toBeHidden();
  await expect(button(page)).toBeHidden();
  await expect(field(page)).toBeFocused();
  await page.evaluate(() => globalThis.setFine(true));
  await expect(button(page)).toBeVisible();
  await button(page).click();
  await expect(day(page, VALUE)).toBeFocused();
});

// -- the words and the look

test("it speaks the language of the page", async ({ page }) => {
  await visit(page, { value: VALUE }, "/lab?lang=pl");
  await page.getByRole("button", { name: "Wybierz: Review day" }).click();
  await expect(heading(page)).toHaveText("Marzec 2026");
  await expect(panel(page).getByRole("columnheader").first()).toHaveAccessibleName("Poniedziałek");
  await step(page, "Następny miesiąc").click();
  await expect(heading(page)).toHaveText("Kwiecień 2026");
});

test("the days stand under the names of theirs, whatever the week begins with", async ({
  page,
}) => {
  await visit(page, { value: VALUE });
  for (const start of [0, 1, 5, 6]) {
    await page.evaluate(
      ([selector, value]) => {
        document.querySelector(selector).dataset.calendarWeekStart = value;
      },
      [PANEL, `${start}`],
    );
    await button(page).click();
    const first = await panel(page)
      .locator("tbody tr:first-child td:first-child")
      .getAttribute("data-calendar-day");
    expect(new Date(first).getUTCDay()).toBe(start);
    expect(first <= "2026-03-01" && first > "2026-02-22").toBe(true);
    await press(page, "Escape");
    await expect(panel(page)).toBeHidden();
  }
});

test("at a large zoom the day the keys reach scrolls into view", async ({ page }) => {
  await page.setViewportSize({ height: 360, width: 640 });
  await open(page, { value: VALUE });
  const inView = () =>
    panel(page).evaluate((element) => {
      const cell = document.activeElement.getBoundingClientRect();
      const box = element.getBoundingClientRect();
      const [top, bottom] = [Math.max(box.top, 0), Math.min(box.bottom, window.innerHeight)];
      return cell.top >= top && cell.bottom <= bottom && element.contains(document.activeElement);
    });
  for (const [key, times] of [
    ["ArrowDown", 5],
    ["ArrowUp", 8],
    ["PageDown", 1],
    ["ArrowDown", 2],
  ]) {
    for (let time = 0; time < times; time += 1) {
      await press(page, key);
      await expect.poll(inView, { message: `${key} ${time}` }).toBe(true);
    }
  }
});

test("on a narrow screen it fits, with targets large enough", async ({ page }) => {
  await page.setViewportSize({ height: 640, width: 320 });
  await open(page, { value: VALUE });
  const box = await panel(page).boundingBox();
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(320);
  const sizes = await panel(page).evaluate((element) => ({
    scrolls:
      element.scrollHeight > element.clientHeight || element.scrollWidth > element.clientWidth,
    small: [...element.querySelectorAll("button, td")]
      .map((target) => target.getBoundingClientRect())
      .map(({ height, width }) => Math.min(height, width)),
  }));
  expect(sizes.scrolls).toBe(false);
  expect(Math.min(...sizes.small)).toBeGreaterThanOrEqual(TARGET);
});

for (const colorScheme of ["light", "dark"]) {
  test(`axe finds nothing in the open calendar, ${colorScheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme });
    await open(page, {
      max: "2026-04-02",
      min: "2026-03-04",
      today: "2026-03-18",
      value: VALUE,
    });
    await expect(page.locator("html")).toHaveCSS("color-scheme", colorScheme);
    expect(await scan(page, { scope: PANEL })).toEqual([]);
    // today is the chosen day, and a value the field refuses
    await press(page, "Escape");
    await set(page, { max: "2026-03-09", today: VALUE });
    await button(page).click();
    await expect(day(page, VALUE)).toBeFocused();
    expect(await scan(page, { scope: PANEL })).toEqual([]);
  });
}

// the relative luminance of a colour as WCAG 2.2 defines it, and the contrast of two
const luminance = (color) => {
  const [red, green, blue] = color.match(/[\d.]+/gu).map((part) => {
    const share = Number(part) / 255;
    return share <= 0.040_45 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
};
const contrast = (one, other) => {
  const [dark, light] = [luminance(one), luminance(other)].sort((a, b) => a - b);
  return (light + 0.05) / (dark + 0.05);
};
// the contrast of what is not text
const VISIBLE = 3;

for (const palette of ["light", "dark"]) {
  for (const theme of ["light", "dark"]) {
    test(`in forced colours, ${palette}, the ring shows and the days differ, theme ${theme}`, async ({
      browserName,
      page,
    }) => {
      test.skip(browserName !== "chromium", "WebKit has no forced colours");
      await page.emulateMedia({ colorScheme: palette, forcedColors: "active" });
      await visit(page, { max: "2026-04-02", today: "2026-03-18", value: VALUE });
      // the theme the page is fixed to
      await page.evaluate((name) => {
        document.documentElement.dataset.theme = name;
      }, theme);
      await button(page).click();
      const [canvas, highlight] = await page.evaluate(() => {
        const probe = document.createElement("i");
        document.body.append(probe);
        const colors = ["Canvas", "Highlight"].map((name) => {
          probe.style.color = name;
          return globalThis.getComputedStyle(probe).color;
        });
        probe.remove();
        return colors;
      });
      const look = (date) =>
        day(page, date).evaluate((cell) => {
          const { color, fontSize, fontStyle, textDecorationLine } =
            globalThis.getComputedStyle(cell);
          return { color, fontSize, fontStyle, textDecorationLine };
        });
      // the chosen day, a plain one and a refused one
      for (const key of ["Shift", "ArrowRight", "PageDown"]) {
        await press(page, key);
        const ring = await panel(page)
          .locator(":focus")
          .evaluate((cell) => {
            const { outlineColor, outlineOffset, outlineStyle } = globalThis.getComputedStyle(cell);
            return { color: outlineColor, gap: Number.parseFloat(outlineOffset), outlineStyle };
          });
        expect(ring.outlineStyle).toBe("solid");
        expect(contrast(ring.color, canvas), key).toBeGreaterThanOrEqual(VISIBLE);
        // beside the fill of the chosen day, with the canvas between them
        expect(ring.color).not.toBe(highlight);
        expect(ring.gap).toBeGreaterThanOrEqual(1);
      }
      await press(page, "PageUp");
      const [inside, outside, refused] = await Promise.all(
        ["2026-03-12", "2026-04-01", "2026-04-03"].map(look),
      );
      expect(inside.fontStyle).toBe("normal");
      expect(outside.fontStyle).toBe("italic");
      expect(Number.parseFloat(outside.fontSize)).toBeLessThan(Number.parseFloat(inside.fontSize));
      expect([outside.color, outside.textDecorationLine]).toEqual([inside.color, "none"]);
      expect(refused.textDecorationLine).toBe("line-through");
    });
  }
}
