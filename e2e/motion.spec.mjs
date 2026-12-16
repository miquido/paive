import { expect } from "@playwright/test";
import { ENTER, TOAST_FADE } from "../client/hooks.js";
import { createTask, test, uniqueTitle } from "./fixtures.mjs";

// The motion of the components: dialogs, menus and popovers fade in by a transition of their
// opacity, and fade out where the browser can hold the display for it (Chromium; WebKit closes at
// once); a toast fades in by ENTER and a status toast out by TOAST_FADE. A listener added before
// the page script records each opacity transition and each entrance as it begins and holds it
// there, so what is checked does not race its end; nothing waits on the clock.
const DURATION_MS = 200; // --pv-duration
const FADE_MS = 8000; // the default fade of a status toast
const PROBE_MS = 3000;
const LATE = 0.9; // a point of the fade after its 85% of full opacity
const EARLY = 0.1; // a point of the entrance near its start
const PROBE = "pv-probe-toast";
const ANY = /.*/u;

const recordMotion = (page) =>
  page.addInitScript(
    ({ enter }) => {
      const seen = [];
      const name = (element) => element.id || element.getAttribute("role") || element.localName;
      globalThis.pvMotion = { clear: () => seen.splice(0), seen };
      document.addEventListener(
        "transitionrun",
        (event) => {
          if (event.propertyName !== "opacity" || event.pseudoElement !== "") {
            return;
          }
          for (const animation of event.target.getAnimations()) {
            if (animation instanceof CSSTransition && animation.transitionProperty === "opacity") {
              animation.pause();
            }
          }
          seen.push(`transition ${name(event.target)}`);
        },
        true,
      );
      document.addEventListener(
        "animationstart",
        (event) => {
          if (event.animationName !== enter) {
            return;
          }
          for (const animation of event.target.getAnimations()) {
            if (animation.animationName === enter) {
              animation.pause();
            }
          }
          seen.push(`${enter} ${name(event.target)}`);
        },
        true,
      );
    },
    { enter: ENTER },
  );

const seen = (page) => page.evaluate(() => [...globalThis.pvMotion.seen]);
const clear = (page) => page.evaluate(() => globalThis.pvMotion.clear());

// the opacity transitions of the element itself, as their state and duration
const fades = (locator) =>
  locator.evaluate((element) =>
    element
      .getAnimations()
      .filter(
        (animation) =>
          animation instanceof CSSTransition && animation.transitionProperty === "opacity",
      )
      .map((animation) => [animation.playState, animation.effect.getComputedTiming().duration]),
  );

const finish = (locator) =>
  locator.evaluate((element) => {
    for (const animation of element.getAnimations()) {
      animation.finish();
    }
  });

const openDialog = async (page) => {
  await page.goto(await createTask(page, uniqueTitle("Motion")));
  const opener = page.getByRole("button", { exact: true, name: "Details" });
  await opener.click();
  const dialog = page.getByRole("dialog", { name: "Details" });
  await expect(dialog).toBeVisible();
  return { dialog, opener };
};

const openMenu = async (page) => {
  const title = uniqueTitle("Motion menu");
  await createTask(page, title);
  await page.goto(`/tasks?q=${encodeURIComponent(title)}`);
  await page.getByRole("button", { name: `More actions for ${title}` }).click();
  const menu = page.getByRole("menu", { name: `More actions for ${title}` });
  await expect(menu).toBeVisible();
  return menu;
};

const openPopover = async (page) => {
  await page.goto("/tasks/1");
  await page.getByRole("button", { name: "Labels?" }).click();
  const panel = page.locator("#labels-help");
  await expect(panel).toBeVisible();
  return panel;
};

const notify = async (page) => {
  await page.goto("/lab");
  await page.getByRole("button", { exact: true, name: "Notify" }).click();
  const toast = page.locator("#toasts [data-toast]").filter({ hasText: "Done." });
  await expect(toast).toBeVisible();
  return toast;
};

// the animations of a toast by name, with their durations
const toastAnimations = (toast) =>
  toast.evaluate((element) =>
    element
      .getAnimations()
      .map((animation) => [animation.animationName, animation.effect.getComputedTiming().duration]),
  );

// the opacity of a status toast at a point of its fade after the toast began to go
const lateOpacity = (toast) =>
  toast.evaluate(
    (element, { fade, late }) => {
      const animation = element.getAnimations().find((each) => each.animationName === fade);
      animation.pause();
      animation.currentTime = animation.effect.getComputedTiming().duration * late;
      return Number(getComputedStyle(element).opacity);
    },
    { fade: TOAST_FADE, late: LATE },
  );

const finishFade = (toast) =>
  toast.evaluate((element, fade) => {
    for (const animation of element.getAnimations()) {
      if (animation.animationName === fade) {
        animation.finish();
      }
    }
  }, TOAST_FADE);

// the suite runs under reduced motion (playwright.config.mjs): these tests ask for motion
test.use({ contextOptions: { reducedMotion: "no-preference" } });

test.beforeEach(({ page }) => recordMotion(page));

test("a dialog fades in, and out where the browser holds it", async ({ browserName, page }) => {
  const { dialog, opener } = await openDialog(page);
  const fade = `transition ${await dialog.getAttribute("id")}`;
  await expect.poll(() => seen(page)).toContain(fade);
  expect(await fades(dialog)).toEqual([["paused", DURATION_MS]]);
  await finish(dialog);
  expect(await fades(dialog)).toEqual([]);

  await clear(page);
  await page.keyboard.press("Escape");
  if (browserName === "chromium") {
    await expect.poll(() => seen(page)).toContain(fade);
    expect(await fades(dialog)).toEqual([["paused", DURATION_MS]]);
    await finish(dialog);
  }
  await expect(dialog).toBeHidden();
  await expect(opener).toBeFocused();
});

test("a menu fades in", async ({ page }) => {
  const menu = await openMenu(page);
  const id = await menu.getAttribute("id");
  await expect.poll(() => seen(page)).toContain(`transition ${id}`);
  expect(await fades(menu)).toEqual([["paused", DURATION_MS]]);
  await finish(menu);
  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
});

test("a popover fades in", async ({ page }) => {
  const panel = await openPopover(page);
  await expect.poll(() => seen(page)).toContain("transition labels-help");
  expect(await fades(panel)).toEqual([["paused", DURATION_MS]]);
  await finish(panel);
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
});

test("a status toast fades in, and is removed by the end of its fade alone", async ({ page }) => {
  const toast = await notify(page);
  await expect.poll(() => seen(page)).toContain(`${ENTER} div`);
  expect(await toastAnimations(toast)).toEqual([
    [TOAST_FADE, FADE_MS],
    [ENTER, DURATION_MS],
  ]);
  // near the start of the entrance the toast is still nearly transparent: the fade, which holds it
  // whole, does not cover the entrance
  const early = await toast.evaluate(
    (element, { enter, point }) => {
      const entrance = element.getAnimations().find((each) => each.animationName === enter);
      entrance.pause();
      entrance.currentTime = entrance.effect.getComputedTiming().duration * point;
      return Number(getComputedStyle(element).opacity);
    },
    { enter: ENTER, point: EARLY },
  );
  expect(early).toBeLessThan(0.5);
  // the entrance ends first: the toast stays until its fade ends
  await toast.evaluate(async (element, enter) => {
    const entrance = element.getAnimations().find((each) => each.animationName === enter);
    entrance.finish();
    await entrance.finished;
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  }, ENTER);
  await expect(toast).toHaveCount(1);
  expect(await lateOpacity(toast)).toBeLessThan(1);
  await finishFade(toast);
  await expect(toast).toHaveCount(0);
});

test("a toast of its own duration times its fade alone, by no style", async ({ page }) => {
  const toast = await notify(page);
  await toast.evaluate(
    (element, { id, milliseconds }) => {
      const probe = element.cloneNode(true);
      probe.id = id;
      probe.setAttribute("data-toast", String(milliseconds));
      element.after(probe);
    },
    { id: PROBE, milliseconds: PROBE_MS },
  );
  const probe = page.locator(`#${PROBE}`);
  await expect
    .poll(() => toastAnimations(probe))
    .toEqual([
      [TOAST_FADE, PROBE_MS],
      [ENTER, DURATION_MS],
    ]);
  await expect(probe).not.toHaveAttribute("style", ANY);
  await finishFade(probe);
  await expect(probe).toHaveCount(0);
  await expect(toast).toHaveCount(1);
});

test("a status toast holds its fade alone while it is hovered", async ({ page }) => {
  const toast = await notify(page);
  await toast.hover();
  const states = () =>
    toast.evaluate((element) =>
      element.getAnimations().map((animation) => [animation.animationName, animation.playState]),
    );
  // the entrance is held by the recorder; the fade by the hover
  await expect.poll(states).toContainEqual([TOAST_FADE, "paused"]);
  await page.mouse.move(0, 0);
  await expect.poll(states).toContainEqual([TOAST_FADE, "running"]);
});

test.describe("under reduced motion", () => {
  test.use({ contextOptions: { reducedMotion: "reduce" } });

  test("a dialog, a menu and a popover appear and leave at once", async ({ page }) => {
    const { dialog } = await openDialog(page);
    expect(await fades(dialog)).toEqual([]);
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    const menu = await openMenu(page);
    expect(await fades(menu)).toEqual([]);
    const panel = await openPopover(page);
    expect(await fades(panel)).toEqual([]);
    expect(await seen(page)).toEqual([]);
  });

  test("a status toast appears at once and is shown whole until its fade ends", async ({
    page,
  }) => {
    const toast = await notify(page);
    expect((await toastAnimations(toast)).filter(([, duration]) => duration > 0)).toEqual([
      [TOAST_FADE, FADE_MS],
    ]);
    expect(await lateOpacity(toast)).toBe(1);
    await finishFade(toast);
    await expect(toast).toHaveCount(0);
  });
});
