import { expect } from "@playwright/test";
import { DESKTOP, PHONE, scan, test } from "./fixtures.mjs";

// the charts of the dashboard: their values come from the tasks, which other specs add to, so a
// test reads what to expect from the data table of the figure, as the client script does
const BARS = "Tasks by status";
const DONUT = "Tasks by assignee";
const STACKS = "Tasks per assignee and status";
const LINES = "Tasks finished per week";
const PENDING = "Reviews being counted";
const FADED = "0.35";
const MARGIN = 8;
const SHARE = /^\d+(?:\.\d)?%$/u;

const chart = (page, title) => page.getByRole("group", { exact: true, name: title });
const figureOf = (wrapper) => wrapper.locator("xpath=ancestor::figure[1]");
const tipOf = (wrapper) => wrapper.locator("[data-chart-tip]");
const crossOf = (wrapper) => wrapper.locator("[data-chart-cross]");

// the cells of the row of the data table, by their text content (the table is folded)
const rowOf = (wrapper, index) =>
  figureOf(wrapper)
    .locator("details tbody tr")
    .nth(index)
    .evaluate((row) => [...row.cells].map((cell) => cell.textContent));

// what the tip of a bar of one series shows: its row, and its share of the total
const barOf = async (wrapper, index) => {
  const share = await wrapper
    .locator(`[data-chart-mark="${index}"]`)
    .getAttribute("data-chart-share");
  expect(share).toMatch(SHARE);
  return [...(await rowOf(wrapper, index)), share];
};

// what the tip shows: its head and its values
const tipText = (wrapper) =>
  tipOf(wrapper).evaluate((tip) => [
    tip.querySelector("[data-chart-head]").textContent,
    ...[...tip.querySelectorAll("[data-chart-value]")].map((value) => value.textContent),
  ]);

const isOpen = (wrapper) => tipOf(wrapper).evaluate((tip) => tip.matches(":popover-open"));

// the tip is in the viewport, and on top at its middle: no card clips or covers it
const inSight = (wrapper) =>
  tipOf(wrapper).evaluate((tip, margin) => {
    const box = tip.getBoundingClientRect();
    const top = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
    return (
      box.width > 0 &&
      box.left >= margin - 1 &&
      box.top >= margin - 1 &&
      box.right <= document.documentElement.clientWidth - margin + 1 &&
      box.bottom <= window.innerHeight - margin + 1 &&
      tip.contains(top)
    );
  }, MARGIN);

// how each mark is seen: a slice, or the bars within a mark, which has to be of one opacity
const opacities = (wrapper) =>
  wrapper.locator("[data-chart-mark]").evaluateAll((marks) =>
    marks.map((mark) => {
      const shapes = mark.matches("path") ? [mark] : [...mark.querySelectorAll("path, rect")];
      return [...new Set(shapes.map((shape) => getComputedStyle(shape).opacity))].join(" ");
    }),
  );

// the opacity each value written at the bars is seen with
const valueOpacities = (wrapper) =>
  wrapper.locator("[data-chart-mark] text").evaluateAll((values) =>
    values.map((value) => {
      let seen = 1;
      for (let up = value; up !== null; up = up.parentElement) {
        seen *= Number(getComputedStyle(up).opacity);
      }
      return seen;
    }),
  );

// the place on the screen of the point "index" of the first line
const pointOf = (wrapper, index) =>
  wrapper
    .locator("polyline")
    .first()
    .evaluate((line, at) => {
      const point = line.points.getItem(at);
      const { x, y } = new DOMPoint(point.x, point.y).matrixTransform(line.getScreenCTM());
      return { x, y };
    }, index);

const pointCount = (wrapper) =>
  wrapper
    .locator("polyline")
    .first()
    .evaluate((line) => line.points.numberOfItems);

// Safari takes the elements of a page into the tab order with Option held
const tabKey = (browserName) => (browserName === "webkit" ? "Alt+Tab" : "Tab");

// the focus of the keyboard on the chart: from the control before it, the summary of the data of
// the chart before
const tabTo = async (page, browserName, before, wrapper) => {
  await figureOf(chart(page, before)).locator("summary").focus();
  await page.keyboard.press(tabKey(browserName));
  await expect(wrapper).toBeFocused();
};

test.beforeEach(async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto("/");
  await expect(chart(page, BARS)).toBeVisible();
});

test("the bar under the pointer stays, the others fade, and a tip beside it says its row and its share", async ({
  page,
}) => {
  const wrapper = chart(page, BARS);
  const marks = wrapper.locator("[data-chart-mark]");
  expect(await opacities(wrapper)).not.toContain(FADED);
  expect(await isOpen(wrapper)).toBe(false);
  // the last status with a bar: the one hovered is any one which is drawn
  const drawn = marks.filter({ has: page.locator("path, rect") });
  const hovered = drawn.last();
  const index = Number(await hovered.getAttribute("data-chart-mark"));
  await hovered.locator("path, rect").first().hover();
  await expect(hovered).toHaveAttribute("data-chart-active", "");
  await expect.poll(() => isOpen(wrapper)).toBe(true);
  const faded = await opacities(wrapper);
  expect(faded.filter((opacity) => opacity === FADED)).toHaveLength(faded.length - 1);
  expect(faded[index]).toBe("1");
  // the values beside the bars are not faded: they are read against one another
  const values = await valueOpacities(wrapper);
  expect(values).toEqual(values.map(() => 1));
  expect(values.length).toBeGreaterThan(1);
  expect(await tipText(wrapper)).toEqual(await barOf(wrapper, index));
  expect(await inSight(wrapper)).toBe(true);
  // the tip stands after the bar and its value, on their line, so it covers no other bar
  const tip = await tipOf(wrapper).boundingBox();
  const bar = await hovered.boundingBox();
  expect(tip.x).toBeGreaterThanOrEqual(bar.x + bar.width - 1);
  expect(tip.y).toBeLessThan(bar.y + bar.height);
  expect(tip.y + tip.height).toBeGreaterThan(bar.y);
  // away from the chart, the tip goes and nothing fades
  await page.mouse.move(1, 1);
  await expect.poll(() => isOpen(wrapper)).toBe(false);
  await expect(marks.and(page.locator("[data-chart-active]"))).toHaveCount(0);
  expect(await opacities(wrapper)).not.toContain(FADED);
});

test("the tip of a column stands above it", async ({ page }) => {
  const wrapper = chart(page, STACKS);
  const column = wrapper
    .locator("[data-chart-mark]")
    .filter({ has: page.locator("path, rect") })
    .last();
  await column.locator("path, rect").first().hover();
  await expect.poll(() => isOpen(wrapper)).toBe(true);
  expect(await inSight(wrapper)).toBe(true);
  const tip = await tipOf(wrapper).boundingBox();
  const bar = await column.boundingBox();
  expect(tip.y + tip.height).toBeLessThanOrEqual(bar.y + 1);
});

test("the tip of a long bar goes above it where there is no room beside it", async ({ page }) => {
  await page.setViewportSize(PHONE);
  const wrapper = chart(page, BARS);
  const marks = wrapper.locator("[data-chart-mark]");
  const widths = await marks.evaluateAll((all) =>
    all.map((mark) => mark.getBoundingClientRect().right),
  );
  const longest = marks.nth(widths.indexOf(Math.max(...widths)));
  await longest.locator("path, rect").first().hover();
  await expect.poll(() => isOpen(wrapper)).toBe(true);
  expect(await inSight(wrapper)).toBe(true);
  const tip = await tipOf(wrapper).boundingBox();
  const bar = await longest.boundingBox();
  expect(tip.y + tip.height).toBeLessThanOrEqual(bar.y + 1);
});

test("the labels of a chart keep their places in a page written right to left", async ({
  page,
}) => {
  const placesOf = () =>
    page.evaluate(() =>
      [...document.querySelectorAll("[data-chart] > svg text")].map((text) => {
        const { left, right } = text.getBoundingClientRect();
        const drawing = text.ownerSVGElement.getBoundingClientRect();
        return [Math.round(left - drawing.left), Math.round(right - drawing.left)];
      }),
    );
  const written = await placesOf();
  await page.evaluate(() => {
    document.documentElement.dir = "rtl";
  });
  expect(await placesOf()).toEqual(written);
});

test("a chart whose data is on the way is not dimmed, and says its labels", async ({ page }) => {
  const figure = page.locator("figure").filter({ hasText: PENDING });
  await expect(figure).toHaveAttribute("aria-busy", "true");
  // the dimming of a busy area starts after a moment
  await page.waitForTimeout(500);
  const seen = await figure.evaluate((element) =>
    [element, ...element.querySelectorAll("figcaption, div, svg, text, path")].map(
      (part) => getComputedStyle(part).opacity,
    ),
  );
  expect(new Set(seen)).toEqual(new Set(["1"]));
  await expect(figure.locator("svg text")).not.toHaveCount(0);
});

test("the legend of bars and lines is a row over the plot", async ({ page }) => {
  for (const title of [STACKS, LINES]) {
    const wrapper = chart(page, title);
    const legend = await figureOf(wrapper).locator("ul").first().boundingBox();
    const drawing = await wrapper.locator("svg").first().boundingBox();
    expect(legend.y + legend.height).toBeLessThanOrEqual(drawing.y);
  }
});

test("the control of the data shows the focus of the keyboard", async ({ browserName, page }) => {
  await chart(page, STACKS).focus();
  await page.keyboard.press(tabKey(browserName));
  const summary = figureOf(chart(page, STACKS)).locator("summary");
  await expect(summary).toBeFocused();
  await expect(summary).toHaveCSS("outline-style", "solid");
  await expect(summary).toHaveCSS("outline-width", "2px");
});

test("a slice has the tip of its row, of the row it stands for", async ({ page }) => {
  const wrapper = chart(page, DONUT);
  const slices = wrapper.locator("[data-chart-mark]");
  const last = slices.last();
  const index = Number(await last.getAttribute("data-chart-mark"));
  await wrapper.scrollIntoViewIfNeeded();
  const box = await last.boundingBox();
  // a point inside the slice: the tasks of earlier tests change its size, so it may be a thin
  // sliver - points of its edge are moved into it by a few steps, towards the middle of the
  // drawing or away from it, until one lies in its fill
  const point = await last.evaluate((slice) => {
    const total = slice.getTotalLength();
    const { width } = slice.ownerSVGElement.viewBox.baseVal;
    const candidates = Array.from({ length: 40 }, (_, at) =>
      slice.getPointAtLength((total * at) / 40),
    ).flatMap((edge) => {
      const toMiddle = new DOMPoint(width / 2 - edge.x, width / 2 - edge.y);
      const length = Math.hypot(toMiddle.x, toMiddle.y) || 1;
      return [10, -10, 4, -4, 1, -1].map(
        (step) =>
          new DOMPoint(
            edge.x + (toMiddle.x * step) / length,
            edge.y + (toMiddle.y * step) / length,
          ),
      );
    });
    const inside = candidates.find((candidate) => slice.isPointInFill(candidate));
    if (inside === undefined) {
      throw new Error(`no point inside the slice ${slice.getAttribute("d")}`);
    }
    const { x, y } = inside.matrixTransform(slice.getScreenCTM());
    return { x, y };
  });
  expect(box.width).toBeGreaterThan(0);
  await page.mouse.move(point.x, point.y);
  await expect(last).toHaveAttribute("data-chart-active", "");
  expect(await tipText(wrapper)).toEqual(await rowOf(wrapper, index));
  expect(await inSight(wrapper)).toBe(true);
});

test("the crosshair of the lines follows the pointer, with one tip for every series", async ({
  page,
}) => {
  const wrapper = chart(page, LINES);
  const cross = crossOf(wrapper);
  await expect(cross).toBeHidden();
  const count = await pointCount(wrapper);
  await wrapper.scrollIntoViewIfNeeded();
  const drawing = await wrapper.locator("svg").first().boundingBox();
  for (const index of [1, count - 1, 0]) {
    const { x, y } = await pointOf(wrapper, index);
    // a little off the point, nearer to it than to the next one, anywhere up the drawing
    await page.mouse.move(x + 3, drawing.y + drawing.height / 3);
    await expect(cross).toHaveAttribute("data-chart-active", String(index));
    await expect(cross).toBeVisible();
    expect(await tipText(wrapper)).toEqual(await rowOf(wrapper, index));
    expect(await inSight(wrapper)).toBe(true);
    // the crosshair and the marker of the first line are at the point
    const line = await cross.locator("line").boundingBox();
    expect(Math.abs(line.x - x)).toBeLessThan(2);
    const marker = await cross.locator("circle").boundingBox();
    expect(Math.abs(marker.x + marker.width / 2 - x)).toBeLessThan(2);
    expect(Math.abs(marker.y + marker.height / 2 - y)).toBeLessThan(2);
  }
  // one tip for all the series: a line of values for each
  expect(await tipText(wrapper)).toHaveLength(1 + (await wrapper.locator("polyline").count()));
  // the marks of the lines do not fade
  expect(await opacities(wrapper)).toEqual([]);
  await page.mouse.move(1, 1);
  await expect(cross).toBeHidden();
  expect(await isOpen(wrapper)).toBe(false);
});

test("the keys move between the points, say them politely, and Escape hides the tip", async ({
  browserName,
  page,
}) => {
  const wrapper = chart(page, LINES);
  const cross = crossOf(wrapper);
  const status = wrapper.getByRole("status");
  const count = await pointCount(wrapper);
  await tabTo(page, browserName, STACKS, wrapper);
  // the focus of the keyboard shows the first point
  await expect(cross).toHaveAttribute("data-chart-active", "0");
  const said = async (index) => {
    const [head, ...values] = await rowOf(wrapper, index);
    const names = await tipOf(wrapper)
      .locator("[data-chart-value]")
      .evaluateAll((all) => all.map((value) => value.previousElementSibling.textContent));
    return `${head}: ${names.map((name, at) => `${name} ${values[at]}`).join(", ")}`;
  };
  await expect(status).toHaveText(await said(0));
  await page.keyboard.press("ArrowRight");
  await expect(cross).toHaveAttribute("data-chart-active", "1");
  await expect(status).toHaveText(await said(1));
  expect(await tipText(wrapper)).toEqual(await rowOf(wrapper, 1));
  await page.keyboard.press("End");
  await expect(cross).toHaveAttribute("data-chart-active", String(count - 1));
  // past the last, the first
  await page.keyboard.press("ArrowRight");
  await expect(cross).toHaveAttribute("data-chart-active", "0");
  await page.keyboard.press("ArrowLeft");
  await expect(cross).toHaveAttribute("data-chart-active", String(count - 1));
  await page.keyboard.press("Home");
  await expect(cross).toHaveAttribute("data-chart-active", "0");
  expect(await inSight(wrapper)).toBe(true);
  await page.keyboard.press("Escape");
  await expect.poll(() => isOpen(wrapper)).toBe(false);
  await expect(cross).toBeHidden();
  await expect(wrapper).toBeFocused();
  // the keys show it again
  await page.keyboard.press("ArrowRight");
  await expect(cross).toHaveAttribute("data-chart-active", "0");
  // the focus leaving takes the tip along
  await page.keyboard.press(tabKey(browserName));
  await expect.poll(() => isOpen(wrapper)).toBe(false);
});

test("the keys move between the bars, and the ones not shown fade", async ({
  browserName,
  page,
}) => {
  const wrapper = chart(page, STACKS);
  const marks = wrapper.locator("[data-chart-mark]");
  await tabTo(page, browserName, DONUT, wrapper);
  await expect(marks.first()).toHaveAttribute("data-chart-active", "");
  await page.keyboard.press("ArrowRight");
  await expect(marks.nth(1)).toHaveAttribute("data-chart-active", "");
  await expect(marks.first()).not.toHaveAttribute("data-chart-active", "");
  expect(await tipText(wrapper)).toEqual(await rowOf(wrapper, 1));
  const faded = await opacities(wrapper);
  expect(faded[1]).toBe("1");
  expect(faded.filter((opacity) => opacity === FADED)).toHaveLength(faded.length - 1);
  expect(await inSight(wrapper)).toBe(true);
  // with the tip shown, the page has no violations
  expect(await scan(page)).toEqual([]);
});

test("the pointer reaches the tip over the gap, and Escape keeps it hidden on the same bar", async ({
  page,
}) => {
  const wrapper = chart(page, STACKS);
  const marks = wrapper.locator("[data-chart-mark]");
  const drawn = marks.filter({ has: page.locator("path, rect") });
  const first = drawn.first();
  await wrapper.scrollIntoViewIfNeeded();
  const bar = await first.boundingBox();
  await page.mouse.move(bar.x + bar.width / 2, bar.y + 2);
  await expect.poll(() => isOpen(wrapper)).toBe(true);
  // up from the bar, over the gap and onto the tip: it waits, and stays while the pointer is on it
  const tip = await tipOf(wrapper).boundingBox();
  await page.mouse.move(bar.x + bar.width / 2, bar.y - 3);
  expect(await isOpen(wrapper)).toBe(true);
  await page.mouse.move(tip.x + tip.width / 2, tip.y + tip.height / 2, { steps: 4 });
  await page.waitForTimeout(500);
  expect(await isOpen(wrapper)).toBe(true);
  await expect(first).toHaveAttribute("data-chart-active", "");
  // off the bar and the tip, it hides after a moment
  await page.mouse.move(bar.x + bar.width / 2, bar.y - 3);
  await expect.poll(() => isOpen(wrapper)).toBe(false);

  // Escape hides it: a small move on the same bar does not show it again, another bar does
  await page.mouse.move(bar.x + bar.width / 2, bar.y + 2);
  await expect.poll(() => isOpen(wrapper)).toBe(true);
  await page.keyboard.press("Escape");
  await expect.poll(() => isOpen(wrapper)).toBe(false);
  await page.mouse.move(bar.x + bar.width / 2 + 1, bar.y + 3);
  await page.waitForTimeout(100);
  expect(await isOpen(wrapper)).toBe(false);
  const other = await drawn.nth(1).boundingBox();
  await page.mouse.move(other.x + other.width / 2, other.y + other.height - 2);
  await expect.poll(() => isOpen(wrapper)).toBe(true);
  // and after the pointer left the chart, the first bar shows it again
  await page.keyboard.press("Escape");
  await page.mouse.move(1, 1);
  await page.mouse.move(bar.x + bar.width / 2, bar.y + 2);
  await expect.poll(() => isOpen(wrapper)).toBe(true);
});

test("a swap while the tip waits to hide does not keep it open", async ({ page }) => {
  const wrapper = chart(page, STACKS);
  await wrapper.scrollIntoViewIfNeeded();
  const bar = await wrapper
    .locator("[data-chart-mark]")
    .filter({ has: page.locator("path, rect") })
    .first()
    .boundingBox();
  await page.mouse.move(bar.x + bar.width / 2, bar.y + 2);
  await expect.poll(() => isOpen(wrapper)).toBe(true);
  // off the chart, then a swap somewhere on the page within the wait: the tip still hides
  await page.mouse.move(1, 1);
  await page.evaluate(() =>
    globalThis.htmx.ajax("GET", "/", { select: "h1", swap: "outerHTML", target: "h1" }),
  );
  await page.waitForTimeout(600);
  expect(await isOpen(wrapper)).toBe(false);
});

test("up and down move between the bars as left and right do, and the page stays", async ({
  browserName,
  page,
}) => {
  const wrapper = chart(page, STACKS);
  const marks = wrapper.locator("[data-chart-mark]");
  await tabTo(page, browserName, DONUT, wrapper);
  await expect(marks.first()).toHaveAttribute("data-chart-active", "");
  const scrolled = await page.evaluate(() => window.scrollY);
  await page.keyboard.press("ArrowDown");
  await expect(marks.nth(1)).toHaveAttribute("data-chart-active", "");
  await page.keyboard.press("ArrowUp");
  await expect(marks.first()).toHaveAttribute("data-chart-active", "");
  expect(await page.evaluate(() => window.scrollY)).toBe(scrolled);
});

test("a long series name wraps within the tip, and its value stays whole", async ({ page }) => {
  const wrapper = chart(page, STACKS);
  await wrapper.locator("[data-chart-mark] :is(path, rect)").first().hover();
  await expect.poll(() => isOpen(wrapper)).toBe(true);
  const fits = await tipOf(wrapper).evaluate((tip) => {
    const value = tip.querySelector("[data-chart-value]");
    const name = value.previousElementSibling;
    name.textContent = "Revenue from subscriptions renewed yearly";
    const edge = tip.getBoundingClientRect();
    const words = name.getBoundingClientRect();
    const figure = value.getBoundingClientRect();
    return {
      name: words.right <= edge.right + 0.5 && words.left >= edge.left - 0.5,
      value: figure.right <= edge.right + 0.5 && value.scrollWidth <= value.clientWidth + 0.5,
      wrapped: words.height > figure.height,
    };
  });
  expect(fits).toEqual({ name: true, value: true, wrapped: true });
});

test.describe("dark", () => {
  test.use({ colorScheme: "dark" });

  test("the tip turns light on a dark page", async ({ page }) => {
    const wrapper = chart(page, BARS);
    await wrapper.locator("[data-chart-mark] :is(path, rect)").first().hover();
    await expect.poll(() => isOpen(wrapper)).toBe(true);
    const tip = tipOf(wrapper);
    await expect(tip).toHaveCSS("background-color", "rgb(255, 255, 255)");
    await expect(tip).toHaveCSS("color", "rgb(23, 23, 23)");
  });
});

test("the tip is light-on-dark on a light page", async ({ page }) => {
  const wrapper = chart(page, BARS);
  await wrapper.locator("[data-chart-mark] :is(path, rect)").first().hover();
  await expect.poll(() => isOpen(wrapper)).toBe(true);
  await expect(tipOf(wrapper)).toHaveCSS("background-color", "rgb(9, 9, 9)");
  await expect(tipOf(wrapper)).toHaveCSS("color", "rgb(255, 255, 255)");
});

test("the script makes the drawing a stop of the focus, described by the words of the keys", async ({
  page,
}) => {
  const wrapper = chart(page, BARS);
  await expect(wrapper).toHaveAttribute("tabindex", "0");
  const hint = await wrapper.getAttribute("aria-describedby");
  expect(hint).toMatch(/-keys$/u);
  await expect(wrapper.locator(`[id="${hint}"]`)).toHaveText("Arrow keys move between the values.");
});

test("the tip has the metrics of the chart tip", async ({ page }) => {
  const wrapper = chart(page, STACKS);
  await wrapper.locator("[data-chart-mark] :is(path, rect)").first().hover();
  await expect.poll(() => isOpen(wrapper)).toBe(true);
  const tip = tipOf(wrapper);
  await expect(tip).toHaveCSS("padding", "6px 8px");
  await expect(tip).toHaveCSS("border-radius", "6px");
  await expect(tip).toHaveCSS("font-size", "12px");
  await expect(tip).toHaveCSS("line-height", "16px");
  const swatch = await tip.locator("svg").first().boundingBox();
  expect([swatch.width, swatch.height]).toEqual([8, 8]);
});

test("a key held down says only the value it stops at", async ({ browserName, page }) => {
  const wrapper = chart(page, STACKS);
  const marks = wrapper.locator("[data-chart-mark]");
  await tabTo(page, browserName, DONUT, wrapper);
  await expect(marks.first()).toHaveAttribute("data-chart-active", "");
  const status = wrapper.getByRole("status");
  await expect(status).not.toHaveText("");
  // every text the live region takes from here, and the repeats of a key held down
  const said = await wrapper.evaluate(async (element) => {
    const region = element.querySelector("[data-chart-status]");
    const texts = [];
    const observer = new MutationObserver(() => {
      if (region.textContent !== "") {
        texts.push(region.textContent);
      }
    });
    observer.observe(region, { characterData: true, childList: true, subtree: true });
    for (let press = 0; press < 3; press += 1) {
      element.dispatchEvent(
        new KeyboardEvent("keydown", { bubbles: true, key: "ArrowRight", repeat: press > 0 }),
      );
    }
    await new Promise((resolve) => setTimeout(resolve, 300));
    observer.disconnect();
    return texts;
  });
  await expect(marks.nth(3 % (await marks.count()))).toHaveAttribute("data-chart-active", "");
  expect(said).toEqual([await status.textContent()]);
  const [head] = await rowOf(wrapper, 3 % (await marks.count()));
  expect(said[0].startsWith(`${head}:`)).toBe(true);
});

test("a morph of the chart keeps what it shows, and the focus", async ({ browserName, page }) => {
  const wrapper = chart(page, STACKS);
  const marks = wrapper.locator("[data-chart-mark]");
  await tabTo(page, browserName, DONUT, wrapper);
  await page.keyboard.press("ArrowRight");
  await expect(marks.nth(1)).toHaveAttribute("data-chart-active", "");
  // the same chart again from the server, morphed over this one
  const selector = `[data-chart][aria-label="${STACKS}"]`;
  await page.evaluate(
    (at) => globalThis.htmx.ajax("GET", "/", { select: at, swap: "outerMorph", target: at }),
    selector,
  );
  await page.waitForTimeout(100);
  await expect(marks.nth(1)).toHaveAttribute("data-chart-active", "");
  expect(await isOpen(wrapper)).toBe(true);
  expect(await tipText(wrapper)).toEqual(await rowOf(wrapper, 1));
  await expect(wrapper).toBeFocused();
  await expect(wrapper).toHaveAttribute("tabindex", "0");
  // the keys go on from there
  await page.keyboard.press("ArrowRight");
  await expect(marks.nth(2)).toHaveAttribute("data-chart-active", "");
});

test("the tip of the lines stays off the legend and the lines, at either end", async ({ page }) => {
  const wrapper = chart(page, LINES);
  const legend = figureOf(wrapper).locator("ul").first();
  const count = await pointCount(wrapper);
  // with room under the chart: without it the tip goes above the plot
  await wrapper.evaluate((element) => element.scrollIntoView({ block: "center" }));
  const drawing = await wrapper.locator("svg").first().boundingBox();
  for (const index of [count - 1, 0]) {
    const { x } = await pointOf(wrapper, index);
    await page.mouse.move(x, drawing.y + drawing.height / 2);
    await expect(crossOf(wrapper)).toHaveAttribute("data-chart-active", String(index));
    const line = await crossOf(wrapper).locator("line").boundingBox();
    expect(await inSight(wrapper)).toBe(true);
    const tip = await tipOf(wrapper).boundingBox();
    const list = await legend.boundingBox();
    const apart =
      tip.x + tip.width <= list.x ||
      list.x + list.width <= tip.x ||
      tip.y + tip.height <= list.y ||
      list.y + list.height <= tip.y;
    expect(apart).toBe(true);
    // below the plot, and within the width of the drawing
    expect(tip.y).toBeGreaterThanOrEqual(line.y + line.height - 1);
    expect(tip.x).toBeGreaterThanOrEqual(drawing.x - 1);
    expect(tip.x + tip.width).toBeLessThanOrEqual(drawing.x + drawing.width + 1);
  }
});

test.describe("touch", () => {
  test.use({ hasTouch: true });

  test("a tap shows the tip of the bar under it, and a tap elsewhere hides it", async ({
    page,
  }) => {
    const wrapper = chart(page, BARS);
    const drawn = wrapper.locator("[data-chart-mark]").filter({ has: page.locator("path, rect") });
    const tapped = drawn.last();
    const index = Number(await tapped.getAttribute("data-chart-mark"));
    await wrapper.scrollIntoViewIfNeeded();
    const bar = await tapped.boundingBox();
    await page.touchscreen.tap(bar.x + bar.width / 2, bar.y + bar.height / 2);
    await expect(tapped).toHaveAttribute("data-chart-active", "");
    await expect.poll(() => isOpen(wrapper)).toBe(true);
    expect(await tipText(wrapper)).toEqual(await barOf(wrapper, index));
    // the finger is gone, the tip stays
    await page.waitForTimeout(600);
    expect(await isOpen(wrapper)).toBe(true);
    const caption = await figureOf(wrapper).locator("figcaption").boundingBox();
    await page.touchscreen.tap(caption.x + 4, caption.y + caption.height / 2);
    await expect.poll(() => isOpen(wrapper)).toBe(false);
    await expect(tapped).not.toHaveAttribute("data-chart-active", "");
  });
});
