import { expect } from "@playwright/test";
import { EASE_ENTER, EASE_EXIT, FADE } from "../client/hooks.js";
import { test, uniqueTitle } from "./fixtures.mjs";

// The transitions of view updates (client/transitions.js): the showcase fades the answers of
// update for 0.2s (its Motion), the reviewers of the lab for 0.3s (their own transition). The
// fades are recorded where htmx places and removes, from listeners added after the ones of the
// page script: an entering element's fade is held halfway, so what happens during it does not
// race its end; nothing waits on the clock.
const DEFAULT_MS = 200;
const REVIEWERS_MS = 300;
const REMOVABLE = /removable/iu;
const NOTES = "#lab-notes";
const NOTE_FORM = "#lab-note-form";
const ADDED = "#lab-added";
const PROBE = "pvProbe";
const PROBE_VALUE = "7ms";
const CUBIC_BEZIER = /^cubic-bezier\(/u;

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
    const entered = [];
    const left = [];
    const leaving = [];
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
      left,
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
  const easing = await token(page, EASE_ENTER);
  expect(easing).toMatch(CUBIC_BEZIER);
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
  expect(placed.animations).toEqual([fadeIn(REVIEWERS_MS, await token(page, EASE_ENTER))]);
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
        easing: await token(page, EASE_EXIT),
        fill: "forwards",
        opacity: ["1", "0"],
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
