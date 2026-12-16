import { expect } from "@playwright/test";
import { EASE, FADE } from "../client/hooks.js";
import { test, uniqueTitle } from "./fixtures.mjs";

// The transitions of view updates (client/transitions.js): the showcase fades the answers of
// update for 0.33s (its Motion), the reviewers of the lab for 0.5s (their own transition). The
// fades are recorded where htmx places and removes, from listeners added after the ones of the
// page script: an entering element's fade is held halfway, so what happens during it does not
// race its end; nothing waits on the clock.
const DEFAULT_MS = 330;
const REVIEWERS_MS = 500;
const REMOVABLE = /removable/iu;
const NOTES = "#lab-notes";
const NOTE_FORM = "#lab-note-form";
const ADDED = "#lab-added";
const PROBE = "pvProbe";
const PROBE_VALUE = "7ms";
// a fade out long enough for a second answer to arrive during it
const LONG_MS = 1500;
const DIMMED = 0.5;
const PLACED = "pv-probe-placed";
// the id an element which fades out is given
const LEAVING_ID = /^pv-leaving-\d+-\d+$/u;

const record = (page) =>
  page.evaluate(() => {
    const META = new Set(["composite", "computedOffset", "easing", "offset"]);
    const scripted = (element) =>
      element
        .getAnimations()
        .filter(
          (animation) => !(animation instanceof CSSAnimation || animation instanceof CSSTransition),
        );
    const describe = (element) =>
      scripted(element).map((animation) => {
        const frames = animation.effect.getKeyframes();
        return {
          duration: animation.effect.getTiming().duration,
          easing: animation.effect.getTiming().easing,
          fill: animation.effect.getTiming().fill,
          opacity: frames.map((frame) => frame.opacity),
          properties: [...new Set(frames.flatMap((frame) => Object.keys(frame)))].filter(
            (name) => !META.has(name),
          ),
        };
      });
    const [entered, left, leaving] = [[], [], []];
    globalThis.pvTransitions = {
      entered,
      // the fades still running end at once: the held ones of what entered, those of what leaves
      finish: () => {
        for (const element of [...document.querySelectorAll("[id]"), ...leaving]) {
          for (const animation of scripted(element)) {
            animation.finish();
          }
        }
      },
      leaving,
      left,
      scripted,
    };
    document.addEventListener("htmx:after:settle", (event) => {
      const { newContent, task } = event.detail;
      for (const node of newContent ?? []) {
        if (node instanceof Element) {
          for (const animation of scripted(node)) {
            animation.pause();
            animation.currentTime = animation.effect.getTiming().duration / 2;
          }
          entered.push({ animations: describe(node), id: node.id, spec: { ...task.swapSpec } });
        }
      }
    });
    document.addEventListener("htmx:before:swap", (event) => {
      for (const task of event.detail.tasks ?? []) {
        const { target } = task;
        if (task.swapSpec?.style === "delete" && target instanceof Element) {
          leaving.push(target);
          left.push({
            animations: describe(target),
            connected: target.isConnected,
            delay: task.swapSpec.swap ?? null,
            inert: target.inert,
            styled: target.hasAttribute("style"),
          });
        }
      }
    });
  });

// what a swap of the style placed, an element of the id when one is given
const entered = (page, style, id = null) =>
  page.evaluate(
    ([wantedStyle, wantedId]) =>
      globalThis.pvTransitions.entered.filter(
        (entry) => entry.spec.style === wantedStyle && (wantedId === null || entry.id === wantedId),
      ),
    [style, id],
  );
const left = (page) => page.evaluate(() => globalThis.pvTransitions.left);
// the first element which leaves, as it is now: its id is gone as its fade begins
const departing = (page) =>
  page.evaluate(() => {
    const [element] = globalThis.pvTransitions.leaving;
    return {
      animations: globalThis.pvTransitions.scripted(element).length,
      connected: element.isConnected,
      id: element.id,
      inert: element.inert,
      opacity: getComputedStyle(element).opacity,
    };
  });

// an answer of partials only, as update writes it
const partial = (target, swap, body = "") =>
  `<hx-partial hx-target="${target}" hx-swap="${swap}">${body}</hx-partial>`;
const answer = (body) => ({ body, contentType: "text/html", headers: { "HX-Reswap": "none" } });

// the removable tag removed by an answer which fades it out for LONG_MS; its id
const removeSlowly = async (page) => {
  const remove = page.getByRole("button", { name: REMOVABLE });
  const id = await remove.evaluate((button) => button.parentElement.closest("[id]").id);
  await page.route("**/lab/tag", (route) =>
    route.fulfill(answer(partial(`#${id}`, `delete ${FADE}:${LONG_MS}ms`))),
  );
  await remove.click();
  await expect.poll(() => left(page)).toHaveLength(1);
  return id;
};

// a second answer, placed while the first one's element fades out
const answerAgain = async (page, body) => {
  await page.route("**/probe", (route) => route.fulfill(answer(body)));
  await page.evaluate(() => globalThis.htmx.ajax("GET", "/probe", { swap: "none" }));
};
const finish = (page) => page.evaluate(() => globalThis.pvTransitions.finish());

// the easings are the tokens, read from the root of the page
const token = (page, name) =>
  page.evaluate(
    (wanted) => getComputedStyle(document.documentElement).getPropertyValue(wanted).trim(),
    name,
  );

const fadeIn = (duration, easing) => ({
  duration,
  easing,
  fill: "auto",
  opacity: ["0", "1"],
  properties: ["opacity"],
});

const addReviewer = (page) =>
  Promise.all([
    page.waitForResponse((response) => response.url().includes("/lab/reviewers")),
    page.getByRole("button", { name: "Add at the end" }).click(),
  ]);

const addNote = async (page, title) => {
  const form = page.locator(NOTE_FORM);
  await form.locator(`${NOTE_FORM}-title`).fill(title);
  await form.locator(`${NOTE_FORM}-rating`).fill("4");
  await form.getByRole("button", { name: "Add note" }).click();
};

// the suite runs under reduced motion (playwright.config.mjs): these tests ask for motion
test.use({ contextOptions: { reducedMotion: "no-preference" } });

test("a replaced view fades in, and takes clicks and keys while it does", async ({ page }) => {
  await page.goto("/lab");
  await record(page);
  const title = uniqueTitle("Faded note");
  await addNote(page, title);

  const form = page.locator(NOTE_FORM);
  await expect(page.locator(NOTES).getByText(title, { exact: true })).toHaveCount(1);
  const [placed] = await entered(page, "outerHTML", "lab-note-form");
  const easing = await token(page, EASE);
  expect(easing).toBe("ease-in-out");
  expect(placed.spec[FADE]).toBe(`${DEFAULT_MS}ms`);
  expect(placed.animations).toEqual([fadeIn(DEFAULT_MS, easing)]);
  expect((await entered(page, "outerHTML", "lab-notes"))[0].animations).toEqual([
    fadeIn(DEFAULT_MS, easing),
  ]);
  // the fade is held halfway: the new form is wired and takes a click and typing meanwhile
  const field = form.locator(`${NOTE_FORM}-title`);
  await field.click();
  await expect(field).toBeFocused();
  await field.pressSequentially("typed");
  await expect(field).toHaveValue("typed");
  // the policy refuses a style attribute: the fade writes none
  await expect(form).not.toHaveAttribute("style");
  await expect(
    page.locator(`${NOTES}[style], ${NOTE_FORM}[style], ${NOTE_FORM} [style]`),
  ).toHaveCount(0);
  await finish(page);
  expect(await form.evaluate((element) => element.getAnimations().length)).toBe(0);
});

test("nodes added at an end fade in for the transition of the answer", async ({ page }) => {
  await page.goto("/lab");
  await record(page);
  await addReviewer(page);

  const added = page.locator(`${ADDED} > :last-child`);
  await expect(added).toContainText("Reviewer added at the end");
  const [placed] = await entered(page, "beforeend");
  expect(placed.spec).toMatchObject({ [FADE]: `${REVIEWERS_MS}ms`, style: "beforeend" });
  expect(placed.animations).toEqual([fadeIn(REVIEWERS_MS, await token(page, EASE))]);
  await expect(added).not.toHaveAttribute("style");
  await finish(page);
});

test("a removed element fades out, inert, and leaves after the fade", async ({ page }) => {
  await page.goto("/lab");
  await record(page);
  const tag = page.getByRole("button", { name: REMOVABLE });
  await tag.click();

  await expect.poll(() => left(page)).toHaveLength(1);
  // as the fade begins: still in the page, out of reach, fading, and htmx waits for it
  const [leaving] = await left(page);
  expect(leaving).toEqual({
    animations: [
      {
        duration: DEFAULT_MS,
        easing: await token(page, EASE),
        fill: "forwards",
        // from the opacity it has: no start of its own
        opacity: ["0"],
        properties: ["opacity"],
      },
    ],
    connected: true,
    delay: DEFAULT_MS,
    inert: true,
    styled: false,
  });
  await finish(page);
  await expect(tag).toHaveCount(0);
});

test("a removed element fades out from the opacity it has", async ({ page }) => {
  await page.goto("/lab");
  const remove = page.getByRole("button", { name: REMOVABLE });
  // dimmed, as a busy area is: the fade, held at its start, shows it as dimmed as it was
  await remove.evaluate((button, dimmed) => {
    const tag = button.parentElement.closest("[id]");
    tag.animate([{ opacity: dimmed }], { duration: 0, fill: "forwards" });
    document.addEventListener("htmx:before:swap", (event) => {
      for (const task of event.detail.tasks ?? []) {
        if (task.target === tag) {
          const fade = tag.getAnimations().at(-1);
          fade.pause();
          fade.currentTime = 0;
          globalThis.pvStart = Number(getComputedStyle(tag).opacity);
        }
      }
    });
  }, DIMMED);
  await remove.click();
  await expect.poll(() => page.evaluate(() => globalThis.pvStart)).toBeCloseTo(DIMMED, 2);
});

test("a view of the id an answer places while it fades out finds none, as after a delete", async ({
  page,
}) => {
  await page.goto("/lab");
  await record(page);
  const id = await removeSlowly(page);
  expect(await departing(page)).toMatchObject({
    connected: true,
    id: expect.stringMatching(LEAVING_ID),
    inert: true,
  });
  await answerAgain(page, partial(`#${id}`, "outerHTML", `<span id="${id}">${PLACED}</span>`));
  // the answer found no element of the id, so nothing of it is placed - and nothing once it left
  await expect(page.getByText(PLACED)).toHaveCount(0);
  await expect(page.locator(`[id="${id}"]`)).toHaveCount(0);
  await expect.poll(async () => (await departing(page)).connected).toBe(false);
  await expect(page.getByText(PLACED)).toHaveCount(0);
  await expect(page.locator(`[id="${id}"]`)).toHaveCount(0);
});

test("an element of the id an answer adds while it fades out is the one of the id", async ({
  page,
}) => {
  await page.goto("/lab");
  await record(page);
  const id = await removeSlowly(page);
  await answerAgain(page, partial("body", "beforeend", `<span id="${id}">${PLACED}</span>`));
  const placed = page.locator(`[id="${id}"]`);
  // at once, while the other one still fades: not waited for, as it leaves after its fade
  expect(
    await placed.evaluateAll((elements) => elements.map((element) => element.textContent)),
  ).toEqual([PLACED]);
  expect(await departing(page)).toMatchObject({
    connected: true,
    id: expect.stringMatching(LEAVING_ID),
  });
  await expect.poll(async () => (await departing(page)).connected).toBe(false);
  await expect(placed).toHaveCount(1);
  await expect(placed).toHaveText(PLACED);
});

// an element of the probe appended to the main of the page, processed by htmx; its id
const probeElement = (page, html) =>
  page.evaluate((markup) => {
    const main = document.querySelector("main");
    main.insertAdjacentHTML("beforeend", markup);
    globalThis.htmx.process(main.lastElementChild);
    return main.lastElementChild.id;
  }, html);

// the element of the id fades out for LONG_MS, removed by an answer of its own
const fadeOut = async (page, id) => {
  await page.route("**/probe-remove", (route) =>
    route.fulfill(answer(partial(`#${id}`, `delete ${FADE}:${LONG_MS}ms`))),
  );
  // from the main, so that the answers of the body are not queued behind it; not waited for, as
  // htmx's request ends once the element left
  await page.evaluate(() => {
    globalThis.htmx.ajax("GET", "/probe-remove", { source: "main", swap: "none" });
  });
  await expect.poll(() => left(page)).toHaveLength(1);
};

test("a morph of what holds an element which fades out does not fill it", async ({ page }) => {
  await page.goto("/lab");
  await record(page);
  const box = await probeElement(page, '<div id="pv-probe-box"><p id="pv-probe-old">old</p></div>');
  await fadeOut(page, "pv-probe-old");
  // htmx matches an element without an id to a new one of its tag: the leaving one has an id
  await answerAgain(
    page,
    partial(`#${box}`, "outerMorph", `<div id="${box}"><p>${PLACED}</p></div>`),
  );
  const placed = page.getByText(PLACED);
  await expect(placed).toHaveCount(1);
  // the leaving element was not reused for the new content: it is gone, and the content stays
  expect(await departing(page)).toMatchObject({ connected: false });
  await expect(page.getByText("old", { exact: true })).toHaveCount(0);
  // and once htmx deleted what it took out, after the fade, the new content is still there
  await page.evaluate(() =>
    document.addEventListener("htmx:after:swap", (event) => {
      if (event.detail.ctx.request.action.includes("probe-remove")) {
        globalThis.pvRemoved = true;
      }
    }),
  );
  await finish(page);
  await expect.poll(() => page.evaluate(() => globalThis.pvRemoved ?? false)).toBe(true);
  await expect(placed).toHaveCount(1);
});

test("the late answer of an element which fades out places nothing, as without the fade", async ({
  page,
}) => {
  await page.goto("/lab");
  await record(page);
  // a lazy load (its target the element itself, by reference), its answer held until the fade
  let requested = null;
  const held = new Promise((resolve) => {
    requested = resolve;
  });
  await page.route("**/probe-lazy", (route) => requested(route));
  const id = await probeElement(
    page,
    `<div id="pv-probe-lazy" hx-get="/probe-lazy" hx-trigger="load" hx-swap="outerHTML">loading</div>`,
  );
  const respond = await held;
  await page.evaluate(() =>
    document.addEventListener("htmx:after:swap", (event) => {
      if (event.detail.ctx.request.action.includes("probe-lazy")) {
        globalThis.pvLazySwapped = true;
      }
    }),
  );
  await fadeOut(page, id);
  await respond.fulfill({ body: `<div id="${id}">${PLACED}</div>`, contentType: "text/html" });
  await expect.poll(() => page.evaluate(() => globalThis.pvLazySwapped ?? false)).toBe(true);
  // the answer found its target leaving: nothing of it is placed, and the element still fades
  await expect(page.getByText(PLACED)).toHaveCount(0);
  expect(await departing(page)).toMatchObject({ connected: true, inert: true });
  await finish(page);
  await expect.poll(async () => (await departing(page)).connected).toBe(false);
  await expect(page.getByText(PLACED)).toHaveCount(0);
  await expect(page.locator(`[id="${id}"]`)).toHaveCount(0);
});

// answers swapped by htmx in the page: the first at once, the others from a microtask its event
// queues before the page script's listener does (htmx dispatches it on the body, below the
// document), so they are swapped before the microtask of the fade, as an answer whose continuation
// was queued first is. From a microtask, as htmx's continuations run: WebKit runs the microtasks
// queued as it parses an answer, but not within one. Done once all of them are, the first after its
// fade
const swapAll = (page, first, ...others) =>
  page.evaluate(
    async ([firstText, otherTexts]) => {
      const swap = (text) =>
        globalThis.htmx.swap({ sourceElement: document.body, swap: "none", text });
      const later = new Promise((resolve) => {
        document.body.addEventListener(
          "htmx:before:swap",
          () => queueMicrotask(() => resolve(Promise.all(otherTexts.map(swap)))),
          { once: true },
        );
      });
      await Promise.all([swap(firstText), later]);
    },
    [first, others],
  );
const removal = (id) => partial(`#${id}`, `delete ${FADE}:${LONG_MS}ms`);
const replacement = (id) => partial(`#${id}`, "outerHTML", `<div id="${id}">${PLACED}</div>`);

test("an answer swapped before the fade's microtask finds the element gone", async ({ page }) => {
  await page.goto("/lab");
  const id = await probeElement(page, '<div id="pv-probe-early">old</div>');
  await swapAll(page, removal(id), replacement(id));
  await expect(page.getByText(PLACED)).toHaveCount(0);
  await expect(page.locator(`[id="${id}"]`)).toHaveCount(0);
});

test("a later task of the answer which fades an element out places nothing into it", async ({
  page,
}) => {
  await page.goto("/lab");
  const id = await probeElement(page, '<div id="pv-probe-early">old</div>');
  await swapAll(page, removal(id) + replacement(id));
  await expect(page.getByText(PLACED)).toHaveCount(0);
  await expect(page.locator(`[id="${id}"]`)).toHaveCount(0);
});

test("a morph in the answer which fades an element out does not reuse it", async ({ page }) => {
  await page.goto("/lab");
  const box = await probeElement(page, '<div id="pv-probe-box"><p id="pv-probe-old">old</p></div>');
  await swapAll(
    page,
    removal("pv-probe-old") +
      partial(`#${box}`, "outerMorph", `<div id="${box}"><p id="pv-probe-old">${PLACED}</p></div>`),
  );
  // the element of the id is the new one, which stays once htmx deleted the one which faded out
  await expect(page.locator("#pv-probe-old")).toHaveText(PLACED);
});

test("an element of the application with an id as a leaving one's is swapped as any", async ({
  page,
}) => {
  await page.goto("/lab");
  const id = await probeElement(
    page,
    '<div id="pv-leaving-1-2"><p id="pv-leaving-in">old</p></div>',
  );
  await swapAll(page, partial("#pv-leaving-in", "innerHTML", PLACED));
  await expect(page.locator(`[id="${id}"]`)).toHaveText(PLACED);
});

test("a removal a later listener cancels leaves the element as it was", async ({ page }) => {
  await page.goto("/lab");
  await record(page);
  const remove = page.getByRole("button", { name: REMOVABLE });
  const id = await remove.evaluate((button) => {
    button.id = "pv-probe-inner";
    return button.parentElement.closest("[id]").id;
  });
  // an application's listener, added after the page script's
  await page.evaluate(() =>
    document.addEventListener("htmx:before:swap", (event) => {
      if ((event.detail.tasks ?? []).some((task) => task.swapSpec?.style === "delete")) {
        event.preventDefault();
      }
    }),
  );
  await remove.click();
  await expect.poll(() => left(page)).toHaveLength(1);
  // the fade had begun when the listener cancelled the swap
  expect((await left(page))[0]).toMatchObject({ inert: true });
  expect(await departing(page)).toEqual({
    animations: 0,
    connected: true,
    id,
    inert: false,
    opacity: "1",
  });
  await expect(remove).toHaveId("pv-probe-inner");
  await expect(remove).toBeEnabled();
});

test("an answer swapped right after a removal a listener cancelled finds the element", async ({
  page,
}) => {
  await page.goto("/lab");
  const id = await probeElement(page, '<div id="pv-probe-kept">old</div>');
  // an application's listener, added after the page script's, cancels the removal
  await page.evaluate(() =>
    document.addEventListener("htmx:before:swap", (event) => {
      if ((event.detail.tasks ?? []).some((task) => task.swapSpec?.style === "delete")) {
        event.preventDefault();
      }
    }),
  );
  await swapAll(page, removal(id), replacement(id));
  await expect(page.locator(`[id="${id}"]`)).toHaveText(PLACED);
});

test.describe("under reduced motion", () => {
  test.use({ contextOptions: { reducedMotion: "reduce" } });

  test("nothing fades and nothing waits", async ({ page }) => {
    await page.goto("/lab");
    await record(page);
    await addReviewer(page);
    await expect(page.locator(`${ADDED} > :last-child`)).toContainText("Reviewer added at the end");
    const [placed] = await entered(page, "beforeend");
    // the answer asked for a fade: the page leaves it out
    expect(placed.spec[FADE]).toBe(`${REVIEWERS_MS}ms`);
    expect(placed.animations).toEqual([]);

    await page.getByRole("button", { name: REMOVABLE }).click();
    await expect(page.getByRole("button", { name: REMOVABLE })).toHaveCount(0);
    expect(await left(page)).toEqual([
      { animations: [], connected: true, delay: null, inert: false, styled: false },
    ]);
  });
});

test("htmx keeps a swap modifier it does not know, which the fade is read from", async ({
  page,
}) => {
  await page.route("**/lab/tag", (route) =>
    route.fulfill({
      body: `<hx-partial hx-target="${NOTES}" hx-swap="outerHTML ${PROBE}:${PROBE_VALUE}"><div id="lab-notes">probed</div></hx-partial>`,
      contentType: "text/html",
      headers: { "HX-Reswap": "none" },
    }),
  );
  await page.goto("/lab");
  await record(page);
  await page.getByRole("button", { name: REMOVABLE }).click();

  await expect(page.locator(NOTES)).toHaveText("probed");
  const [placed] = await entered(page, "outerHTML", "lab-notes");
  expect(placed.spec).toMatchObject({ [PROBE]: PROBE_VALUE, style: "outerHTML" });
});
