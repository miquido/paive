// The collapse of the side column from 900px (paive.pages.SideCollapse): the showcase's side
// collapses. The drawer under 900px is page_side.spec.mjs's.
import { expect } from "@playwright/test";
import { FADE, PAGE_SIDE_CLIPPED } from "../client/hooks.js";
import { BEST_PRACTICE_TAGS, DESKTOP, PHONE, scan, test } from "./fixtures.mjs";

const SIDE_WIDTH = 256;
const COLLAPSED_WIDTH = 56;
const TIP_GAP = 8;
const AWAY = 600;
const STORED = "paive:page-side-collapsed";
// a fade out which lasts beyond the test
const FADE_MS = 60_000;
const PROBE = "pv-probe-fading";
const TASKS = /\/tasks$/u;
const MODES = [
  { colorScheme: "light", name: "light", query: "" },
  { colorScheme: "light", name: "dark by the address", query: "?theme=dark" },
  { colorScheme: "dark", name: "dark by the system", query: "" },
];

const side = (page) => page.locator("[data-page-side]");
const toggle = (page) => page.locator("[data-page-side-toggle]");
const tip = (page) => page.locator("[data-page-side-tip]");
const sideLink = (page, name) => side(page).getByRole("link", { name });
const sideWidth = async (page) => (await side(page).boundingBox()).width;

const collapse = async (page) => {
  await toggle(page).click();
  await expect(toggle(page)).toHaveAttribute("aria-expanded", "false");
  await expect.poll(() => sideWidth(page)).toBeCloseTo(COLLAPSED_WIDTH, 0);
};

const expectCollapsed = async (page) => {
  await expect(toggle(page)).toHaveAttribute("aria-expanded", "false");
  expect(await sideWidth(page)).toBeCloseTo(COLLAPSED_WIDTH, 0);
};

// a desktop, unless a group says otherwise
test.use({ viewport: DESKTOP });

test("collapses and expands by its button, by the mouse and the keyboard", async ({ page }) => {
  await page.goto("/");
  await expect(toggle(page)).toHaveAccessibleName("Sidebar");
  await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
  await expect(toggle(page)).toHaveAttribute("aria-controls", "side");
  expect(await sideWidth(page)).toBeCloseTo(SIDE_WIDTH, 0);
  await collapse(page);
  await expect(toggle(page)).toHaveAccessibleName("Sidebar");
  await page.keyboard.press("Enter");
  await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
  await expect(toggle(page)).toHaveAccessibleName("Sidebar");
  await expect.poll(() => sideWidth(page)).toBeCloseTo(SIDE_WIDTH, 0);
  await page.keyboard.press("Space");
  await expect(toggle(page)).toHaveAttribute("aria-expanded", "false");
  await expect.poll(() => sideWidth(page)).toBeCloseTo(COLLAPSED_WIDTH, 0);
  // the main fills what the side leaves
  expect((await page.locator("main").boundingBox()).x).toBeCloseTo(COLLAPSED_WIDTH, 0);
});

test("keeps the names of the items and the groups, collapsed", async ({ page }) => {
  await page.goto("/tasks");
  await collapse(page);
  const nav = side(page).getByRole("navigation", { name: "Main" });
  await expect(nav.getByRole("link", { name: "Tasks" })).toHaveAttribute("aria-current", "page");
  await expect(nav.getByRole("list", { name: "Work" })).toHaveCount(1);
  // the label takes no room: the icon is in the middle of the item
  const link = nav.getByRole("link", { name: "Activity" });
  expect((await link.locator("[data-side-label]").boundingBox())?.width ?? 0).toBe(0);
  const linkBox = await link.boundingBox();
  const iconBox = await link.locator("svg").boundingBox();
  expect(iconBox.x + iconBox.width / 2).toBeCloseTo(linkBox.x + linkBox.width / 2, 0);
});

// what of the side a collapsed column clips is inert, and the rest is not: an element of the side
// which is no item, no group title and not the tip, holds none of those and is in no inert element
const clipped = (page) =>
  side(page).evaluate((root) => {
    const SHOWN = "[data-side-item], [data-side-title]";
    const KEPT = `${SHOWN}, [data-page-side-tip]`;
    const elements = [...root.querySelectorAll("*")];
    const open = elements.filter(
      (element) =>
        element.closest(KEPT) === null &&
        element.querySelector(SHOWN) === null &&
        element.closest("[inert]") === null,
    );
    return {
      inert: root.querySelectorAll("[inert]").length,
      kept: elements.filter((element) => element.matches(KEPT) && element.closest("[inert]"))
        .length,
      open: open.length,
    };
  });

test("makes what the collapsed column clips inert, only from 900px", async ({ page }) => {
  await page.goto("/");
  expect((await clipped(page)).inert).toBe(0);
  await collapse(page);
  const collapsed = await clipped(page);
  expect(collapsed.inert).toBeGreaterThan(0);
  expect([collapsed.kept, collapsed.open]).toEqual([0, 0]);
  // as the page loads collapsed
  await page.reload();
  await expectCollapsed(page);
  expect(await clipped(page)).toEqual(collapsed);
  // under 900px the side is the drawer, shown whole; and clipped again when the window widens
  await page.setViewportSize(PHONE);
  await expect.poll(async () => (await clipped(page)).inert).toBe(0);
  await page.setViewportSize(DESKTOP);
  await expect.poll(() => clipped(page)).toEqual(collapsed);
  await toggle(page).click();
  await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
  expect((await clipped(page)).inert).toBe(0);
});

test("never lifts an inert of the application", async ({ page }) => {
  await page.goto("/");
  await collapse(page);
  // the first element the side made inert is made inert by the application as well
  await side(page).evaluate((root, marker) => {
    root.querySelector(`[data-${marker}]`).removeAttribute(`data-${marker}`);
  }, PAGE_SIDE_CLIPPED);
  await toggle(page).click();
  await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
  expect((await clipped(page)).inert).toBe(1);
  await toggle(page).click();
  await toggle(page).click();
  expect((await clipped(page)).inert).toBe(1);
});

test("makes what follows the label of a collapsed item inert, as it is hidden", async ({
  page,
}) => {
  await page.goto("/");
  // the trailing controls of a row: after the part of the item which holds its label
  const action = await side(page).evaluateHandle((root) => {
    const row = root.querySelector("li[data-side-item]");
    const trailing = document.createElement("div");
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = "Row action";
    trailing.append(button);
    row.append(trailing);
    return button;
  });
  const inert = (handle) => handle.evaluate((element) => element.closest("[inert]") !== null);
  const label = await side(page).evaluateHandle((root) =>
    root.querySelector("li[data-side-item] [data-side-label]"),
  );
  await collapse(page);
  expect([await inert(action), await inert(label)]).toEqual([true, false]);
  await toggle(page).click();
  await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
  expect(await inert(action)).toBe(false);
});

test("stays collapsed after a reload and a navigation", async ({ page }) => {
  await page.goto("/");
  await collapse(page);
  expect(await page.evaluate((key) => localStorage.getItem(key), STORED)).toBe("1");
  await page.reload();
  await expectCollapsed(page);
  // a page without a stream, which a reload would cut and the browser log
  await sideLink(page, "Tasks").click();
  await expect(page).toHaveURL(TASKS);
  await expectCollapsed(page);
  await toggle(page).click();
  await page.reload();
  await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
  expect(await sideWidth(page)).toBeCloseTo(SIDE_WIDTH, 0);
});

test("collapses the side a boosted navigation swaps in", async ({ page }) => {
  await page.goto("/");
  await collapse(page);
  await page.evaluate(() => {
    const nav = document.querySelector("[data-page-side] nav");
    nav.setAttribute("hx-boost:inherited", "true");
    globalThis.htmx.process(nav);
    globalThis.pvSamePage = true;
  });
  await sideLink(page, "Tasks").click();
  await expect(page).toHaveURL(TASKS);
  // the same document, with the side of the page which was loaded
  expect(await page.evaluate(() => globalThis.pvSamePage)).toBe(true);
  await expect(side(page).locator("nav")).not.toHaveAttribute("hx-boost:inherited");
  await expectCollapsed(page);
});

test("says the label of a collapsed item in a tip on hover", async ({ page }) => {
  await page.goto("/");
  const tasks = sideLink(page, "Tasks");
  await tasks.hover();
  await expect(tip(page)).toBeHidden();
  await collapse(page);
  await tasks.hover();
  await expect(tip(page)).toHaveText("Tasks");
  await expect(tip(page)).toBeVisible();
  const item = await tasks.boundingBox();
  const box = await tip(page).boundingBox();
  expect(box.x).toBeCloseTo(item.x + item.width + TIP_GAP, 0);
  expect(box.y + box.height / 2).toBeCloseTo(item.y + item.height / 2, 0);
  // the pointer may travel onto the tip, and Escape hides it
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await expect(tip(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(tip(page)).toBeHidden();
  await page.mouse.move(AWAY, AWAY);
  await sideLink(page, "Chat").hover();
  await expect(tip(page)).toHaveText("Chat");
});

test("closes the tip of an item which a swap or a script takes out", async ({ page }) => {
  await page.goto("/");
  await collapse(page);
  await page.mouse.move(AWAY, AWAY);
  await sideLink(page, "Tasks").focus();
  await expect(tip(page)).toHaveText("Tasks");
  // the navigation swapped for a new one, which takes the focused item out of the page
  await page.evaluate(() =>
    globalThis.htmx.ajax("GET", "/", {
      select: "[data-page-side] nav",
      swap: "outerHTML",
      target: "[data-page-side] nav",
    }),
  );
  await expect(tip(page)).toBeHidden();

  await page.mouse.move(AWAY, AWAY);
  await sideLink(page, "Chat").hover();
  await expect(tip(page)).toHaveText("Chat");
  // taken out by a script, which no event tells of: Escape still closes its tip
  await sideLink(page, "Chat").evaluate((link) => link.remove());
  await expect(tip(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(tip(page)).toBeHidden();
});

test("says the label of the collapse button in a tip while collapsed", async ({ page }) => {
  await page.goto("/");
  await toggle(page).hover();
  await expect(tip(page)).toBeHidden();
  await collapse(page);
  await page.mouse.move(AWAY, AWAY);
  await toggle(page).hover();
  await expect(tip(page)).toHaveText("Sidebar");
  await expect(tip(page)).toBeVisible();
  const button = await toggle(page).boundingBox();
  const box = await tip(page).boundingBox();
  expect(box.x).toBeCloseTo(button.x + button.width + TIP_GAP, 0);
  // expanded by its click, the button has no tip, and Escape is left to the page
  await toggle(page).click();
  await expect(tip(page)).toBeHidden();
  // the listener is in place before the key is pressed: a promise not awaited first could be
  // listening only after the key went by
  await page.evaluate(() => {
    document.addEventListener(
      "keydown",
      (event) => {
        document.documentElement.dataset.testKey = event.key;
      },
      { once: true },
    );
  });
  await page.keyboard.press("Escape");
  await expect(page.locator("html")).toHaveAttribute("data-test-key", "Escape");
  // and the keyboard focus shows the tip as well, collapsed
  await page.mouse.move(AWAY, AWAY);
  await toggle(page).click();
  await page.mouse.move(AWAY, AWAY);
  await toggle(page).blur();
  await toggle(page).focus();
  await expect(tip(page)).toHaveText("Sidebar");
  await expect(tip(page)).toBeVisible();
});

test("says the label of a collapsed item in a tip on keyboard focus", async ({ page }) => {
  await page.goto("/");
  await collapse(page);
  await sideLink(page, "Activity").focus();
  await expect(tip(page)).toHaveText("Activity");
  await expect(tip(page)).toBeVisible();
  // the next link (WebKit leaves links out of the order of Tab)
  await sideLink(page, "Flow").focus();
  await expect(tip(page)).toHaveText("Flow");
  await page.keyboard.press("Escape");
  await expect(tip(page)).toBeHidden();
  await expect(sideLink(page, "Flow")).toBeFocused();
  // expanded, no item has a tip
  await toggle(page).click();
  await sideLink(page, "Activity").focus();
  await expect(tip(page)).toBeHidden();
});

test("works without keeping the state where the storage refuses", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(globalThis, "localStorage", {
      get() {
        throw new DOMException("The storage is turned off", "SecurityError");
      },
    });
  });
  await page.goto("/");
  await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
  await collapse(page);
  await page.reload();
  await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
  expect(await sideWidth(page)).toBeCloseTo(SIDE_WIDTH, 0);
});

test("moves at once under reduced motion", async ({ page }) => {
  await page.goto("/");
  await collapse(page);
  await expect(page.locator("body")).toHaveCSS("transition-duration", "0s");
});

for (const { colorScheme, name, query } of MODES) {
  test.describe(`collapsed, ${name}`, () => {
    test.use({ colorScheme });

    test("has no accessibility violations", async ({ page }) => {
      await page.goto(`/${query}`);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await collapse(page);
      expect(await scan(page, { tags: BEST_PRACTICE_TAGS })).toEqual([]);
      await page.goto(`/tasks${query}`);
      await expectCollapsed(page);
      await sideLink(page, "Activity").focus();
      await expect(tip(page)).toBeVisible();
      expect(await scan(page, { tags: BEST_PRACTICE_TAGS })).toEqual([]);
    });
  });
}

// the first part of the side the collapsed column clips, given an id; faded out by an answer which
// removes it, as update writes one, until the fade began (its id is gone then)
const clippedPart = (page) =>
  side(page).evaluateHandle(
    (root, { marker, probe }) => {
      const element = root.querySelector(`[data-${marker}]`);
      element.id = probe;
      return element;
    },
    { marker: PAGE_SIDE_CLIPPED, probe: PROBE },
  );
const removePart = async (page) => {
  await page.route("**/probe", (route) =>
    route.fulfill({
      body: `<hx-partial hx-target="#${PROBE}" hx-swap="delete ${FADE}:${FADE_MS}ms"></hx-partial>`,
      contentType: "text/html",
      headers: { "HX-Reswap": "none" },
    }),
  );
  // not awaited: htmx is done once the element left
  await page.evaluate(() => {
    globalThis.htmx.ajax("GET", "/probe", { swap: "none" });
  });
};
const fadeOut = async (page, element) => {
  await removePart(page);
  await expect.poll(() => element.evaluate((part) => part.id)).not.toBe(PROBE);
};
// still in the page, fading, and inert
const fadingInert = (element) => element.evaluate((part) => part.isConnected && part.inert);

test.describe("fading out, with motion", () => {
  test.use({ contextOptions: { reducedMotion: "no-preference" } });

  test("never lifts the inert of a part which fades out, made inert before or after", async ({
    page,
  }) => {
    await page.goto("/");
    await collapse(page);
    const first = await clippedPart(page);
    await fadeOut(page, first);
    await toggle(page).click();
    await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
    expect(await fadingInert(first)).toBe(true);

    await page.reload();
    await collapse(page);
    const second = await clippedPart(page);
    await toggle(page).click();
    await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
    expect(await fadingInert(second)).toBe(false);
    await fadeOut(page, second);
    await toggle(page).click();
    await expect(toggle(page)).toHaveAttribute("aria-expanded", "false");
    await toggle(page).click();
    await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
    expect(await fadingInert(second)).toBe(true);
  });

  test("lifts the inert of a part whose fade a later listener cancelled", async ({ page }) => {
    await page.goto("/");
    await collapse(page);
    const part = await clippedPart(page);
    // an application's listener, added after the page script's
    await page.evaluate(() =>
      document.addEventListener("htmx:before:swap", (event) => {
        if ((event.detail.tasks ?? []).some((task) => task.swapSpec?.style === "delete")) {
          event.preventDefault();
          globalThis.pvCancelled = true;
        }
      }),
    );
    await removePart(page);
    await expect.poll(() => page.evaluate(() => globalThis.pvCancelled ?? false)).toBe(true);
    await toggle(page).click();
    await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
    expect(await part.evaluate((element) => [element.id, element.inert])).toEqual([PROBE, false]);
  });
});

test.describe("with motion", () => {
  test.use({ contextOptions: { reducedMotion: "no-preference" } });

  test("moves the width in 0.5s, by its button only", async ({ page }) => {
    await page.goto("/");
    await expect(page.locator("body")).toHaveCSS("transition-duration", "0s");
    await toggle(page).click();
    await expect(page.locator("body")).toHaveCSS("transition-duration", "0.5s");
    await expect(page.locator("body")).toHaveCSS("transition-property", "grid-template-columns");
  });

  test("is collapsed as the page loads, without moving", async ({ page }) => {
    await page.goto("/");
    await collapse(page);
    // the side laid out as the parser puts it in, as a browser may draw it: the stored state must
    // not move it then, and is applied as the parsing ends (after its last observers)
    await page.addInitScript(() => {
      globalThis.pvMoved = [];
      document.addEventListener("transitionrun", (event) => globalThis.pvMoved.push(event.type));
      const early = () => {
        globalThis.pvEarly = document.querySelector("[data-page-side-collapsed]") !== null;
      };
      document.addEventListener("readystatechange", () => queueMicrotask(early), { once: true });
      new MutationObserver((records) => {
        const nodes = records.flatMap((record) => [...record.addedNodes]);
        nodes.find((node) => node.matches?.("[data-page-side]"))?.getBoundingClientRect();
      }).observe(document, { childList: true, subtree: true });
    });
    await page.reload();
    await expectCollapsed(page);
    expect(await page.evaluate(() => [globalThis.pvEarly, globalThis.pvMoved])).toEqual([true, []]);
  });
});

test.describe("on a phone", () => {
  test.use({ viewport: PHONE });

  test("is not offered, and the drawer of a collapsed side is whole", async ({ page }) => {
    await page.goto("/");
    await page.evaluate((key) => localStorage.setItem(key, "1"), STORED);
    await page.reload();
    await page.locator("[data-page-menu]").click();
    await expect(side(page)).toBeVisible();
    await expect(toggle(page)).toBeHidden();
    // the focus goes to the first control shown, not to the hidden button
    await expect(side(page).getByRole("link").first()).toBeFocused();
    const activity = sideLink(page, "Activity");
    await expect(activity.locator("[data-side-label]")).toBeVisible();
    await activity.hover();
    await expect(tip(page)).toBeHidden();
    await page.keyboard.press("Escape");
    await expect(side(page)).toBeHidden();
  });
});
