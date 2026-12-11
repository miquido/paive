import { expect } from "@playwright/test";
import { test } from "./fixtures.mjs";

// the sound of the lab, from the own site and from the files origin the showcase lists in its
// `MediaSources` (the same server under the name `localhost`): the policy of the page lets both
// play, and any other origin is blocked
const OWN = "#chime";
const SOUND_PATH = "/lab/chime.wav";
const HAVE_METADATA = 1;
const FILES_HOST = "localhost";
const UNLISTED_HOST = "127.0.0.2";

// adds an audio element for `source`, resolves with its state once it has its metadata or failed
const play = (page, source) =>
  page.evaluate(
    (src) =>
      new Promise((resolve) => {
        const audio = document.createElement("audio");
        const settle = () => {
          resolve({ error: audio.error?.code ?? null, ready: audio.readyState });
        };
        audio.addEventListener("loadedmetadata", settle, { once: true });
        audio.addEventListener("error", settle, { once: true });
        audio.src = src;
        document.body.append(audio);
      }),
    source,
  );

const sourceOn = (base, host) => {
  const { port } = new URL(base);
  return `http://${host}:${port}${SOUND_PATH}`;
};

test("the sound of the own site plays under the policy of the page", async ({ page }) => {
  await page.goto("/lab");
  const state = await page.locator(OWN).evaluate(
    (audio) =>
      new Promise((resolve) => {
        const settle = () => {
          resolve({ error: audio.error?.code ?? null, ready: audio.readyState });
        };
        if (audio.readyState >= 1 || audio.error) {
          settle();
          return;
        }
        audio.addEventListener("loadedmetadata", settle, { once: true });
        audio.addEventListener("error", settle, { once: true });
      }),
  );

  expect(state.error).toBeNull();
  expect(state.ready).toBeGreaterThanOrEqual(HAVE_METADATA);
});

test("the sound of a listed media origin plays under the policy of the page", async ({
  baseURL: base,
  page,
}) => {
  await page.goto("/lab");
  const state = await play(page, sourceOn(base, FILES_HOST));

  expect(state.error).toBeNull();
  expect(state.ready).toBeGreaterThanOrEqual(HAVE_METADATA);
});

// a page of its own, outside the global guard of `test`, which fails on any violation: the one
// violation this test expects is `media-src`
test("the sound of an origin which is not listed is blocked by media-src", async ({
  baseURL: base,
  browser,
}) => {
  const context = await browser.newContext();
  const page = await context.newPage();
  const blocked = sourceOn(base, UNLISTED_HOST);
  await page.goto(new URL("/lab", base).href);

  const violation = await page.evaluate(
    (source) =>
      new Promise((resolve) => {
        document.addEventListener("securitypolicyviolation", (event) => {
          resolve({ blocked: event.blockedURI, directive: event.effectiveDirective });
        });
        const audio = document.createElement("audio");
        audio.src = source;
        document.body.append(audio);
      }),
    blocked,
  );
  await context.close();

  expect(violation).toEqual({ blocked, directive: "media-src" });
});
