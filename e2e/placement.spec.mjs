import { expect } from "@playwright/test";
import { createTask, test, uniqueTitle } from "./fixtures.mjs";

// The panels placed by script (tooltips, menus and popovers where the browser cannot anchor them,
// combobox lists) are placed by a rule of a constructed stylesheet, never by a "style" attribute:
// htmx copies the "style" of an element onto the one of the same id which replaces it, which the
// content security policy refuses, and takes a "style" written meanwhile away. The fixture fails
// every test on a violation, so a swap around a panel which trips it fails here.

const TASK = "/tasks/1";
const REGION = "pv-region";
const REFRESH = "pv-refresh";
const TIP = "#estimate-help";
const PANELS =
  "[role=tooltip][style], [data-menu][style], [data-popover][style], [data-combobox-part=list][style]";
const NEAR = 12;
const SETTLED_MS = 50;

const team = (page) => page.getByRole("combobox", { name: "Team" });
const trigger = (page) => page.getByRole("button", { name: "Estimate?" });
const tip = (page) => page.locator(TIP);

// the region of /tasks/1 which holds the tooltip: the live one gets an id for a swap to name it
const markRegion = (page) =>
  page.evaluate(
    ([id, selector]) => {
      document.querySelector(selector).closest("div").id = id;
    },
    [REGION, TIP],
  );

// a control which swaps as given, once its click is made by script: the pointer stays where it is.
// Resolves a moment after the swap is settled, when what it set going (the placement) is done
const swapBy = (page, attributes) =>
  page.evaluate(
    ([id, attrs, wait]) =>
      new Promise((resolve) => {
        document.getElementById(id)?.remove();
        const control = document.createElement("button");
        control.id = id;
        control.type = "button";
        for (const [name, value] of Object.entries(attrs)) {
          control.setAttribute(name, value);
        }
        document.body.append(control);
        globalThis.htmx.process(control);
        document.addEventListener(
          "htmx:after:settle",
          () => {
            setTimeout(resolve, wait);
          },
          { once: true },
        );
        control.click();
      }),
    [REFRESH, attributes, SETTLED_MS],
  );

// the region taken from the server again, in place
const refreshRegion = (page) =>
  swapBy(page, {
    "hx-get": TASK,
    "hx-select": `div:has(> span > ${TIP})`,
    "hx-swap": "outerHTML",
    "hx-target": `#${REGION}`,
  });

const adjacent = async (page, panel, anchor) => {
  const tipBox = await panel.boundingBox();
  const anchorBox = await anchor.boundingBox();
  expect(tipBox).not.toBeNull();
  expect(anchorBox).not.toBeNull();
  const touching =
    Math.abs(tipBox.y + tipBox.height - anchorBox.y) <= NEAR ||
    Math.abs(tipBox.y - (anchorBox.y + anchorBox.height)) <= NEAR;
  expect(touching, `tip ${JSON.stringify(tipBox)} next to ${JSON.stringify(anchorBox)}`).toBe(true);
  expect(tipBox.x < anchorBox.x + anchorBox.width && tipBox.x + tipBox.width > anchorBox.x).toBe(
    true,
  );
};

const noStyle = (page) => expect(page.locator(PANELS)).toHaveCount(0);

// the browser cannot anchor: menus and popovers are placed by script
const withoutAnchoring = (page) =>
  page.addInitScript(() => {
    const supports = CSS.supports.bind(CSS);
    CSS.supports = (...args) => !String(args[0]).includes("position-area") && supports(...args);
  });

test("a live check of the combobox swaps the field with no violation and keeps the focus", async ({
  page,
}) => {
  await page.goto("/tasks/new");
  const input = team(page);
  await input.click();
  await Promise.all([
    page.waitForResponse((response) => response.url().includes("/tasks/validate-team")),
    page.getByRole("listbox", { name: "Team" }).getByRole("option").first().click(),
  ]);
  await expect(input).not.toHaveValue("");
  await expect(input).toBeFocused();
  await input.press("ArrowDown");
  await expect(page.getByRole("listbox", { name: "Team" })).toBeVisible();
  await page.keyboard.press("Escape");
  await noStyle(page);
});

test("a tooltip survives the swap of its region, open and closed", async ({ page }) => {
  await page.goto(TASK);
  await markRegion(page);
  await trigger(page).hover();
  await expect(tip(page)).toBeVisible();
  await adjacent(page, tip(page), trigger(page));

  // open while the region is swapped, the pointer still over the trigger
  await refreshRegion(page);
  await markRegion(page);
  await page.mouse.move(0, 0);
  await expect(tip(page)).toBeHidden();
  await trigger(page).hover();
  await expect(tip(page)).toBeVisible();
  await adjacent(page, tip(page), trigger(page));

  // closed: the pointer left, the tip went
  await page.mouse.move(0, 0);
  await expect(tip(page)).toBeHidden();
  await refreshRegion(page);
  await markRegion(page);
  await trigger(page).hover();
  await expect(tip(page)).toBeVisible();
  await adjacent(page, tip(page), trigger(page));
  await page.mouse.move(0, 0);
  await expect(tip(page)).toBeHidden();
  await noStyle(page);
});

test("a tooltip opened while its region settles is placed next to the trigger", async ({
  page,
}) => {
  await page.goto(TASK);
  await markRegion(page);
  await trigger(page).hover();
  await expect(tip(page)).toBeVisible();
  await refreshRegion(page);
  // the pointer moves a little over the new trigger: the new tip opens
  const box = await trigger(page).boundingBox();
  await page.mouse.move(box.x + 2, box.y + 2);
  await page.mouse.move(box.x + 4, box.y + 4);
  await expect(tip(page)).toBeVisible();
  await adjacent(page, tip(page), trigger(page));
});

test("menus and popovers placed by script survive the swap of their region", async ({ page }) => {
  await withoutAnchoring(page);
  const title = uniqueTitle("Placement row");
  await createTask(page, title);
  await page.goto(`/tasks?q=${encodeURIComponent(title)}`);
  const button = page.getByRole("button", { name: `More actions for ${title}` });
  const menu = page.getByRole("menu", { name: `More actions for ${title}` });
  await button.click();
  await expect(menu).toBeVisible();
  await adjacent(page, menu, button);
  // open, the region is swapped; the menu is the new, closed one
  await swapBy(page, {
    "hx-get": `/tasks?q=${encodeURIComponent(title)}`,
    "hx-select": "#tasks",
    "hx-swap": "outerHTML",
    "hx-target": "#tasks",
  });
  await expect(menu).toBeHidden();
  await button.click();
  await expect(menu).toBeVisible();
  await adjacent(page, menu, button);
  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
  await swapBy(page, {
    "hx-get": `/tasks?q=${encodeURIComponent(title)}`,
    "hx-select": "#tasks",
    "hx-swap": "outerHTML",
    "hx-target": "#tasks",
  });
  await button.click();
  await expect(menu).toBeVisible();
  await adjacent(page, menu, button);
  await page.keyboard.press("Escape");
  await noStyle(page);

  await page.goto(TASK);
  await markRegion(page);
  const opener = page.getByRole("button", { name: "Labels?" });
  const panel = page.locator("#labels-help");
  await opener.click();
  await expect(panel).toBeVisible();
  await adjacent(page, panel, opener);
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  await refreshRegion(page);
  await markRegion(page);
  await opener.click();
  await expect(panel).toBeVisible();
  await adjacent(page, panel, opener);
  await page.keyboard.press("Escape");
  await noStyle(page);
});

test("an out-of-band swap of the region while a tip is open raises no violation", async ({
  page,
}) => {
  await page.goto(TASK);
  await markRegion(page);
  const markup = await page.evaluate(
    async ([id, selector]) => {
      const text = await (await fetch(location.pathname)).text();
      const region = new DOMParser()
        .parseFromString(text, "text/html")
        .querySelector(selector)
        .closest("div");
      region.id = id;
      region.setAttribute("hx-swap-oob", "outerHTML");
      return region.outerHTML;
    },
    [REGION, TIP],
  );
  await page.route("**/pv-oob", (route) =>
    route.fulfill({ body: markup, contentType: "text/html" }),
  );
  await trigger(page).hover();
  await expect(tip(page)).toBeVisible();
  await swapBy(page, { "hx-get": "/pv-oob", "hx-swap": "none" });
  await trigger(page).hover();
  await expect(trigger(page)).toBeVisible();
  const box = await trigger(page).boundingBox();
  await page.mouse.move(box.x + 3, box.y + 3);
  await expect(tip(page)).toBeVisible();
  await adjacent(page, tip(page), trigger(page));
  await noStyle(page);
});

test("a swap which appends into the region keeps the open tip placed", async ({ page }) => {
  await page.goto(TASK);
  await markRegion(page);
  await page.route("**/pv-append", (route) =>
    route.fulfill({ body: "<span>Added</span>", contentType: "text/html" }),
  );
  await trigger(page).hover();
  await expect(tip(page)).toBeVisible();
  await swapBy(page, {
    "hx-get": "/pv-append",
    "hx-swap": "beforeend",
    "hx-target": `#${REGION}`,
  });
  await expect(tip(page)).toBeVisible();
  await adjacent(page, tip(page), trigger(page));
  await page.mouse.move(0, 0);
  await expect(tip(page)).toBeHidden();
  await noStyle(page);
});

test("no panel carries a style attribute after it was opened and closed", async ({ page }) => {
  await withoutAnchoring(page);
  await page.goto(TASK);
  await trigger(page).hover();
  await expect(tip(page)).toBeVisible();
  await expect(tip(page)).not.toHaveAttribute("style", /.*/u);
  await page.mouse.move(0, 0);
  await expect(tip(page)).toBeHidden();
  const opener = page.getByRole("button", { name: "Labels?" });
  await opener.click();
  await expect(page.locator("#labels-help")).toBeVisible();
  await expect(page.locator("#labels-help")).not.toHaveAttribute("style", /.*/u);
  await page.keyboard.press("Escape");
  await noStyle(page);

  await page.goto("/tasks/new");
  await team(page).click();
  await expect(page.getByRole("listbox", { name: "Team" })).toBeVisible();
  await expect(page.locator("[data-combobox-part=list][style]")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await noStyle(page);
});
