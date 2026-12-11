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

const PROBE = "#probe";
const VIOLATION_WAIT_MS = 5000;

// resolves with the state of an audio element once it has its metadata or failed
const settled = (audio) =>
  audio.evaluate(
    (element) =>
      new Promise((resolve) => {
        const settle = () => {
          resolve({ error: element.error?.code ?? null, ready: element.readyState });
        };
        if (element.readyState >= 1 || element.error) {
          settle();
          return;
        }
        element.addEventListener("loadedmetadata", settle, { once: true });
        element.addEventListener("error", settle, { once: true });
      }),
  );

// adds an audio element for `source` to the page and settles it
const play = async (page, source) => {
  await page.evaluate((src) => {
    const audio = document.createElement("audio");
    audio.id = "probe";
    audio.src = src;
    document.body.append(audio);
  }, source);
  return settled(page.locator(PROBE));
};

const sourceOn = (base, host) => {
  const { port } = new URL(base);
  return `http://${host}:${port}${SOUND_PATH}`;
};

test("the sound of the own site plays under the policy of the page", async ({ page }) => {
  await page.goto("/lab");
  const state = await settled(page.locator(OWN));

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

// the one violation this test expects is `media-src`: any other still fails it
test("the sound of an origin which is not listed is blocked by media-src", async ({
  baseURL: base,
  page,
}) => {
  page.tolerateCspViolation("media-src");
  const blocked = sourceOn(base, UNLISTED_HOST);
  await page.goto("/lab");

  const violation = await page.evaluate(
    ([source, wait]) =>
      new Promise((resolve) => {
        document.addEventListener("securitypolicyviolation", (event) => {
          resolve({ blocked: event.blockedURI, directive: event.effectiveDirective });
        });
        setTimeout(() => {
          resolve(null);
        }, wait);
        const audio = document.createElement("audio");
        audio.src = source;
        document.body.append(audio);
      }),
    [blocked, VIOLATION_WAIT_MS],
  );

  expect(
    violation,
    `no violation of media-src for ${blocked} within ${VIOLATION_WAIT_MS} ms`,
  ).toEqual({ blocked, directive: "media-src" });
});
