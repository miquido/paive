import { expect } from "@playwright/test";
import { TOAST_FADE } from "../client/hooks.js";
import { add, asking, button, opening, serve } from "./answers.mjs";
import { DESKTOP, HTTP, PHONE, scan, test } from "./fixtures.mjs";

// The toasts while a modal dialog is open: the region is in the topmost one, as all else is inert
// and under the backdrop, and goes back once the last one closed.
const REGION = "[data-toast-region]";
const TOAST = "[data-toast]";
const HELD_MS = 3000; // where the fade of a toast is put, to see whether it goes on from there
const LATER_MS = 5000; // what it has not reached a moment later
const SAID_MS = 300;
const LONG_MS = 20_000; // a duration above the default of 8 seconds

// what an address of the lab answers: a toast as the library writes it
const toastOf = (page, address) =>
  page.evaluate(async (url) => (await fetch(url, { method: "POST" })).text(), address);

const STATUS = "/lab/notice";
const ALERT = "/lab/refuse";

// a lab page with buttons for the answers of a test, which are made of its toasts
const prepare = async (page, answersOf) => {
  page.tolerate(HTTP.unprocessable);
  await page.goto("/lab");
  const answers = answersOf({
    alert: await toastOf(page, ALERT),
    status: await toastOf(page, STATUS),
  });
  await serve(page, answers);
  await add(
    page,
    Object.keys(answers)
      .map((name) => asking(name, `id="ask-${name}"`))
      .join(""),
  );
};

const open = async (page, name) => {
  await button(page, name).click();
  await expect(page.locator(`#${name}`)).toBeVisible();
};

// long enough for the toasts which are there to have been announced
const said = (page) =>
  page.evaluate((time) => new Promise((resolve) => setTimeout(resolve, time)), SAID_MS);

const region = (page, holder) => page.locator(`${holder} > ${REGION}`);

// whether a click in the middle of the toast reaches it: nothing is over it and it is not inert
const isReached = (toast) =>
  toast.evaluate((element) => {
    const { height, left, top, width } = element.getBoundingClientRect();
    return element.contains(document.elementFromPoint(left + width / 2, top + height / 2));
  });

const fadeOf = (toast) =>
  toast.evaluate((element, name) => {
    const fade = element.getAnimations().find((each) => each.animationName === name);
    return (
      fade && {
        duration: fade.effect.getTiming().duration,
        state: fade.playState,
        time: fade.currentTime,
      }
    );
  }, TOAST_FADE);

const setFade = (toast, time) =>
  toast.evaluate(
    (element, [name, at]) => {
      element.getAnimations().find((each) => each.animationName === name).currentTime = at;
    },
    [TOAST_FADE, time],
  );

const expectFadeGoesOn = async (toast) => {
  const { time } = await fadeOf(toast);
  expect(time).toBeGreaterThanOrEqual(HELD_MS);
  expect(time).toBeLessThan(LATER_MS);
};

test("a toast which arrives while a dialog is open is reached, dismissed and leaves the dialog open", async ({
  page,
}) => {
  await prepare(page, ({ alert }) => ({
    alert: { body: alert },
    held: { body: opening("held", asking("alert")) },
  }));
  await open(page, "held");
  const ask = page.locator("#held").getByRole("button", { name: "alert" });
  await ask.click();
  const toast = page.locator("#held").getByRole("alert");
  await expect(toast).toBeVisible();
  expect(await isReached(toast)).toBe(true);
  await expect(ask).toBeFocused();
  expect(await scan(page, { scope: REGION })).toEqual([]);

  // it is the next stop of the keyboard, and dismissing it gives the focus back into the dialog
  const dismiss = toast.getByRole("button", { name: "Dismiss" });
  await dismiss.focus();
  await page.keyboard.press("Enter");
  await expect(toast).toHaveCount(0);
  await expect(ask).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.locator("#held")).toHaveCount(0);
  await expect(button(page, "held")).toBeFocused();
  await expect(region(page, "body")).toHaveCount(1);
});

test("a toast which was there before a dialog goes into it and on after it, its time kept", async ({
  page,
}) => {
  await prepare(page, ({ alert, status }) => ({
    alert: { body: alert },
    held: { body: opening("held") },
    status: { body: status.replace(/data-toast="\d+"/u, `data-toast="${LONG_MS}"`) },
  }));
  await button(page, "status").click();
  const toast = page.locator(`${REGION} ${TOAST}`).first();
  await expect.poll(async () => (await fadeOf(toast))?.duration).toBe(LONG_MS);
  await setFade(toast, HELD_MS);
  await button(page, "alert").click();
  await expect(page.locator(TOAST)).toHaveCount(2);
  await said(page);

  await open(page, "held");
  await expect(region(page, "#held")).toHaveCount(1);
  expect(await isReached(toast)).toBe(true);
  expect(await isReached(page.locator(TOAST).last())).toBe(true);
  await expectFadeGoesOn(toast);
  // the focus is the dialog's; the alert was announced, and is not again as it moves
  await expect(page.locator("#held").getByRole("button", { name: "Close" }).first()).toBeFocused();
  await expect(page.locator(REGION).getByRole("alert")).toHaveCount(0);

  await page.keyboard.press("Escape");
  await expect(page.locator("#held")).toHaveCount(0);
  await expect(region(page, "body")).toHaveCount(1);
  await expect(page.locator(TOAST)).toHaveCount(2);
  await expectFadeGoesOn(toast);
  expect((await fadeOf(toast)).duration).toBe(LONG_MS);
  await expect(button(page, "held")).toBeFocused();
  // it ends as it always does
  await toast.evaluate((element) => {
    for (const animation of element.getAnimations()) {
      animation.finish();
    }
  });
  await expect(page.locator(TOAST)).toHaveCount(1);
});

test("the pause of a toast under the pointer goes on when the dialog closes", async ({ page }) => {
  await prepare(page, ({ status }) => ({
    held: { body: opening("held") },
    status: { body: status },
  }));
  await button(page, "status").click();
  const toast = page.locator(TOAST);
  await expect.poll(() => fadeOf(toast)).toBeTruthy();
  await setFade(toast, HELD_MS);
  await said(page);
  await open(page, "held");
  await toast.hover();
  await expect.poll(async () => (await fadeOf(toast)).state).toBe("paused");
  await page.keyboard.press("Escape");
  await expect(region(page, "body")).toHaveCount(1);
  await expect.poll(async () => (await fadeOf(toast)).state).toBe("paused");
  await expectFadeGoesOn(toast);
  // until the pointer leaves it, however it moves, and again when it comes back
  const { x, y } = await toast.boundingBox();
  await page.mouse.move(x + 20, y + 20);
  await page.mouse.move(x + 24, y + 20);
  expect((await fadeOf(toast)).state).toBe("paused");
  await page.mouse.move(0, 0);
  await expect.poll(async () => (await fadeOf(toast)).state).toBe("running");
  await toast.hover();
  await expect.poll(async () => (await fadeOf(toast)).state).toBe("paused");
});

for (const [kind, holder] of [
  ["closes", "body"],
  ["opens", "#next"],
]) {
  test(`a toast of the answer which ${kind} a dialog is placed where it stays, to be announced`, async ({
    page,
  }) => {
    await prepare(page, ({ alert, status }) => ({
      done: { body: alert + status, closes: ["held"] },
      held: { body: opening("held", asking("done") + asking("next")) },
      next: { body: alert + status + opening("next") },
    }));
    await open(page, "held");
    // where each toast is at each time it is placed, a moment (a frame) later: a placement which is
    // seen by a frame counts, one taken back before the frame came does not. Under load the frame may
    // come only after the toast was placed again, which is a placement of its own
    await page.evaluate((selector) => {
      globalThis.pvPlaced = [];
      const latest = new Map();
      const observer = new MutationObserver((records) => {
        for (const node of records.flatMap(({ addedNodes }) => [...addedNodes])) {
          if (node instanceof Element && node.matches(selector)) {
            const placement = {};
            latest.set(node, placement);
            requestAnimationFrame(() => {
              if (node.isConnected && latest.get(node) === placement) {
                globalThis.pvPlaced.push(node.closest("dialog")?.id ?? "body");
              }
            });
          }
        }
      });
      observer.observe(document, { childList: true, subtree: true });
    }, TOAST);
    await page
      .locator("#held")
      .getByRole("button", { name: kind === "closes" ? "done" : "next" })
      .click();
    await expect(region(page, holder).locator(TOAST)).toHaveCount(2);
    const at = holder.replace("#", "");
    // for good: nothing is placed again later
    await said(page);
    await expect.poll(() => page.evaluate(() => globalThis.pvPlaced)).toEqual([at, at]);
    // it was not announced before, so it still is an alert
    await expect(region(page, holder).getByRole("alert")).toHaveCount(1);
    expect(await isReached(page.locator(TOAST).first())).toBe(true);
  });
}

test("the toasts are in the topmost of the dialogs which are open", async ({ page }) => {
  await prepare(page, ({ alert }) => ({
    alert: { body: alert },
    first: { body: opening("first", asking("second")) },
    second: { body: opening("second", asking("alert")) },
  }));
  await open(page, "first");
  await page.locator("#first").getByRole("button", { name: "second" }).click();
  await page.locator("#second").getByRole("button", { name: "alert" }).click();
  await expect(region(page, "#second").locator(TOAST)).toHaveCount(1);
  expect(await isReached(page.locator(TOAST))).toBe(true);
  await page.keyboard.press("Escape");
  await expect(region(page, "#first").locator(TOAST)).toHaveCount(1);
  expect(await isReached(page.locator(TOAST))).toBe(true);
  await expect(page.locator("#first").getByRole("button", { name: "second" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(region(page, "body").locator(TOAST)).toHaveCount(1);
  await expect(button(page, "first")).toBeFocused();
});

for (const [how, close] of [
  ["the reader", (page) => page.keyboard.press("Escape")],
  ["an answer", (page) => page.evaluate(() => document.querySelector("#held").close())],
]) {
  test(`a toast keeps the focus when the dialog is closed by ${how}`, async ({ page }) => {
    await prepare(page, ({ alert }) => ({
      alert: { body: alert },
      held: { body: opening("held", asking("alert")) },
    }));
    await open(page, "held");
    await page.locator("#held").getByRole("button", { name: "alert" }).click();
    const dismiss = page.locator(TOAST).getByRole("button", { name: "Dismiss" });
    await expect(dismiss).toBeVisible();
    await said(page);
    await dismiss.focus();
    await close(page);
    await expect(page.locator("#held")).toHaveCount(0);
    await expect(dismiss).toBeFocused();
    // and gives it to what opened the dialog
    await page.keyboard.press("Enter");
    await expect(page.locator(TOAST)).toHaveCount(0);
    await expect(button(page, "held")).toBeFocused();
  });
}

test("dismissing a toast whose dialog lost what had the focus keeps the focus in the dialog", async ({
  page,
}) => {
  await prepare(page, ({ alert }) => ({
    alert: { body: alert },
    held: { body: opening("held", asking("alert")) },
  }));
  await open(page, "held");
  const ask = page.locator("#held").getByRole("button", { name: "alert" });
  await ask.click();
  await page.locator(TOAST).getByRole("button", { name: "Dismiss" }).focus();
  await ask.evaluate((element) => element.remove());
  await page.keyboard.press("Enter");
  await expect(page.locator(TOAST)).toHaveCount(0);
  await expect(page.locator("#held")).toBeFocused();
});

const swapped = (page, swap, text = "") =>
  page.evaluate(
    ([style, answer]) => {
      const target = document.querySelector("#held");
      return globalThis.htmx.swap({ sourceElement: target, swap: style, target, text: answer });
    },
    [swap, text],
  );

for (const [how, leave] of [
  ["deleted", (page) => swapped(page, "delete")],
  ["deleted after a while", (page) => swapped(page, "delete swap:200ms")],
  ["replaced", (page) => swapped(page, "outerHTML", '<p id="held">Closed</p>')],
  ["removed by a script", (page) => page.evaluate(() => document.querySelector("#held").remove())],
]) {
  test(`a toast outlives its dialog which is ${how}`, async ({ page }) => {
    await prepare(page, ({ status }) => ({
      held: { body: opening("held", asking("status")) },
      status: { body: status },
    }));
    await open(page, "held");
    await page.locator("#held").getByRole("button", { name: "status" }).click();
    const toast = page.locator(TOAST);
    await expect.poll(() => fadeOf(toast)).toBeTruthy();
    await setFade(toast, HELD_MS);
    await said(page);
    await leave(page);
    await expect(page.locator("dialog#held")).toHaveCount(0);
    await expect(region(page, "body").locator(TOAST)).toHaveCount(1);
    if (how !== "removed by a script") {
      await expectFadeGoesOn(toast);
    }
    // and the next one is placed beside it
    await button(page, "status").click();
    await expect(toast).toHaveCount(2);
  });
}

test("a morph of the dialog keeps the toasts in it", async ({ page }) => {
  await prepare(page, ({ status }) => ({
    held: { body: opening("held", asking("status")) },
    status: { body: status },
  }));
  await open(page, "held");
  await page.locator("#held").getByRole("button", { name: "status" }).click();
  await expect(page.locator(TOAST)).toHaveCount(1);
  await swapped(page, "innerMorph", "<p>Morphed</p>");
  await expect(page.getByText("Morphed", { exact: true })).toBeVisible();
  await expect(region(page, "#held").locator(TOAST)).toHaveCount(1);
  expect(await isReached(page.locator(TOAST))).toBe(true);
});

for (const [how, change] of [
  ["deletes the dialog", (page) => swapped(page, "delete")],
  ["morphs the dialog", (page) => swapped(page, "innerMorph", "<p>Morphed</p>")],
  [
    "is cancelled",
    (page) =>
      page.evaluate(() => {
        document.addEventListener("htmx:before:swap", (event) => event.preventDefault());
        const target = document.querySelector("#held");
        return globalThis.htmx.swap({ sourceElement: target, swap: "delete", target, text: "" });
      }),
  ],
]) {
  test(`a toast keeps the focus over a swap which ${how}`, async ({ page }) => {
    await prepare(page, ({ alert }) => ({
      alert: { body: alert },
      held: { body: opening("held", asking("alert")) },
    }));
    await open(page, "held");
    await page.locator("#held").getByRole("button", { name: "alert" }).click();
    const dismiss = page.locator(TOAST).getByRole("button", { name: "Dismiss" });
    await expect(dismiss).toBeVisible();
    await said(page);
    await dismiss.focus();
    await change(page);
    await expect(dismiss).toBeFocused();
  });
}

test("a page without a region does not get the one of the page before", async ({ page }) => {
  await prepare(page, () => ({ held: { body: opening("held") } }));
  await open(page, "held");
  await expect(region(page, "#held")).toHaveCount(1);
  await page.evaluate(() =>
    globalThis.htmx.swap({
      sourceElement: document.body,
      swap: "outerSync",
      target: document.body,
      text: "<body><main>Bare<details>More</details></main></body>",
    }),
  );
  await page.locator("details").evaluate((element) => {
    element.open = true;
  });
  await said(page);
  await expect(page.locator(REGION)).toHaveCount(0);
});

test("a region is taken out of its dialog also where the page holds a second one", async ({
  page,
}) => {
  await prepare(page, () => ({ held: { body: opening("held") } }));
  await page.evaluate((selector) => {
    const second = document.querySelector(selector).cloneNode(true);
    second.id = "second";
    document.body.append(second);
  }, REGION);
  await open(page, "held");
  await expect(page.locator("#held > #toasts")).toHaveCount(1);
  await said(page);
  await expect(page.locator("body > #second")).toHaveCount(1);
  await page.keyboard.press("Escape");
  await expect(page.locator("body > #toasts")).toHaveCount(1);
});

test("a dialog a morph took the open attribute from holds no toasts", async ({ page }) => {
  await prepare(page, () => ({ held: { body: opening("held") } }));
  await open(page, "held");
  await expect(region(page, "#held")).toHaveCount(1);
  await page.locator("#held").evaluate((element) => element.removeAttribute("open"));
  await expect(region(page, "body")).toHaveCount(1);
});

test("a page which takes the place of one with an open dialog has its own region alone", async ({
  page,
}) => {
  await prepare(page, () => ({ held: { body: opening("held") } }));
  await open(page, "held");
  await expect(region(page, "#held")).toHaveCount(1);
  await page.evaluate(() =>
    globalThis.htmx.ajax("GET", "/tasks", { swap: "outerSync", target: "body" }),
  );
  await expect(page.locator("#held")).toHaveCount(0);
  await expect(page.locator(REGION)).toHaveCount(1);
  await expect(region(page, "body")).toHaveCount(1);
});

// a toast is in the bottom corner of the page, but at the top in a sheet, whose form ends in buttons
const MARGIN = 16;
const LAST_ROW = 80;
const placeOf = async (page) => {
  const { height, width, x, y } = await page.locator(TOAST).last().boundingBox();
  const size = page.viewportSize();
  return { bottom: size.height - y - height, left: x, right: size.width - x - width, top: y };
};

for (const [side, viewport, direction] of ["end", "start", "bottom"].flatMap((each) => [
  [each, DESKTOP, "ltr"],
  [each, PHONE, "ltr"],
  [each, DESKTOP, "rtl"],
])) {
  test(`the toasts leave the buttons of a sheet free: ${side}, ${viewport.width}px, ${direction}`, async ({
    page,
  }) => {
    page.tolerate(HTTP.unprocessable);
    await page.setViewportSize(viewport);
    await page.goto("/lab");
    await page.evaluate((dir) => {
      document.documentElement.dir = dir;
    }, direction);
    await button(page, `Preferences, ${side}`).click();
    const sheet = page.getByRole("dialog", { name: "Preferences" });
    const save = sheet.getByRole("button", { name: "Save preferences" });
    // the buttons are at the end of the sheet, where the toasts of a page are
    expect((await save.boundingBox()).y).toBeGreaterThan(viewport.height - LAST_ROW);
    await save.click();
    const refusals = page.locator(TOAST).filter({ hasText: "Enter a signature" });
    await expect(refusals).toHaveCount(1);
    expect(await isReached(refusals)).toBe(true);
    const first = await refusals.boundingBox();
    // the toast stays, and the button is pressed again: another comes under it, which does not move
    await save.click();
    await expect(refusals).toHaveCount(2);
    expect(await refusals.first().boundingBox()).toEqual(first);
    const { bottom, left, right } = await placeOf(page);
    expect(bottom).toBeGreaterThan(viewport.height / 2);
    expect(direction === "rtl" ? left : right).toBeCloseTo(MARGIN, 0);

    // the close button of the header is free as well
    await sheet.getByRole("button", { name: "Close" }).click();
    await expect(sheet).toHaveCount(0);
    await expect(refusals).toHaveCount(2);
    expect((await placeOf(page)).bottom).toBeCloseTo(MARGIN, 0);
  });
}
