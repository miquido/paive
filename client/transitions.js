// The transitions of view updates: a swap whose spec carries FADE (`outerHTML pvFade:200ms`, as
// update(..., transition=...) and htmx.swap(fade=...) write it; htmx keeps a modifier it does not
// know in the spec it parsed) fades. What it places fades in, as it is placed: nothing waits, the
// content is wired and focused at once, so a click or a key during the fade reaches it. An element
// a "delete" takes out is made inert and fades out from the opacity it has, and htmx removes it
// after the fade - its own delay before a swap, which the fade sets, so the answer is done once the
// element left. Opacity only, by Web Animations, which write no style attribute (the policy refuses
// one); the easings are the tokens of EASE_ENTER and EASE_EXIT, and a page without them (no
// paive.css) does not fade, as the browser refuses an empty easing. Nothing moves and nothing waits
// under reduced motion, for a morph (which changes an element in place) or when the browser refuses
// to animate.
// The page is as if the element had left at once: whether the swap goes on is known once every
// listener of the event ran (a microtask after it), and then the element is given an id of its own
// (LEAVING and a random part) and the ids of what it holds are taken off, so a later answer finds
// none of them - its replacement of the id is dropped and what it adds of the id is the one element
// of it, as after a delete which does not fade. A morph of what holds the element does not take it
// for new content either (htmx matches an element without an id to any new one of its tag): it is
// left out and removed at once, as are what it holds, which a morph never reaches through it. A
// swap whose target is the element or is in it places nothing, as its target would be gone without
// the fade: an answer to the element itself (a lazy load still on its way, whose target is the
// element by reference, not by id) would otherwise replace it, and the content would stay once htmx
// deletes the element it no longer finds in the page. The mark of side.js's inert is taken off too,
// as the fade owns the inert now. A swap a later listener cancelled leaves the element as it was:
// the fade is cancelled and its inert put back.
import { EASE_ENTER, EASE_EXIT, FADE, LEAVING, PAGE_SIDE_CLIPPED } from "./hooks.js";

const REDUCED = "(prefers-reduced-motion: reduce)";

// the milliseconds a task fades for, read as htmx reads a time; none without a positive one
const fadeOf = (task) => {
  const spec = task?.swapSpec;
  if (
    !(spec && typeof spec === "object" && FADE in spec) ||
    String(spec.style).endsWith("Morph") ||
    globalThis.matchMedia(REDUCED).matches
  ) {
    return 0;
  }
  const milliseconds = globalThis.htmx.parseInterval(String(spec[FADE]));
  return Number.isFinite(milliseconds) && milliseconds > 0 ? milliseconds : 0;
};

const easing = (token) =>
  globalThis.getComputedStyle(document.documentElement).getPropertyValue(token).trim();

// the animation, or null where the browser refused it (an easing it cannot read, no animate)
const fade = (element, keyframes, options) => {
  try {
    return element.animate(keyframes, options);
  } catch {
    return null;
  }
};

// the id of an element which fades out: what is in the page under it is leaving
const LEAVING_SELECTOR = `[id^="${LEAVING}"]`;

// the element leaves for good: no later answer finds it by an id it had, a morph matches nothing to
// it, and side.js no longer owns its inert. The random part is read in any context (randomUUID is
// for secure ones only), so that two elements fading at once have ids of their own.
const gone = (target) => {
  for (const element of target.querySelectorAll("[id]")) {
    element.removeAttribute("id");
  }
  target.id = `${LEAVING}${crypto.getRandomValues(new Uint32Array(2)).join("-")}`;
  target.removeAttribute(`data-${PAGE_SIDE_CLIPPED}`);
};

// a target which is gone but for its fade: nothing is placed into it or in its place
const leaving = (target) => target instanceof Element && target.closest(LEAVING_SELECTOR) !== null;

// htmx swaps the tasks of this array once the listeners ran: what targets a leaving element is
// taken out of it, backwards, so the indices of those still to look at stay
const dropLeaving = (tasks) => {
  for (let index = tasks.length - 1; index >= 0; index -= 1) {
    if (leaving(tasks[index]?.target)) {
      tasks.splice(index, 1);
    }
  }
};

const onBeforeSwap = (event) => {
  if (event.defaultPrevented) {
    return;
  }
  const tasks = event.detail.tasks ?? [];
  dropLeaving(tasks);
  const fading = [];
  for (const task of tasks) {
    const { target } = task;
    const duration = task.swapSpec?.style === "delete" ? fadeOf(task) : 0;
    if (duration > 0 && target instanceof Element) {
      // from the opacity it has (a busy area is dimmed), held at its end until htmx removes it, so
      // it cannot show again for a frame
      const animation = fade(target, [{ opacity: 0 }], {
        duration,
        easing: easing(EASE_EXIT),
        fill: "forwards",
      });
      if (animation) {
        fading.push({ animation, inert: target.inert, target });
        target.inert = true;
        // htmx reads the delay as the listeners are done, before the microtask below
        const delay = globalThis.htmx.parseInterval(task.swapSpec.swap) ?? 0;
        task.swapSpec.swap = Math.max(delay, duration);
      }
    }
  }
  if (fading.length > 0) {
    queueMicrotask(() => {
      // backwards, so an element two tasks took out gets back the inert it had before the first
      for (const { animation, inert, target } of fading.toReversed()) {
        if (event.defaultPrevented) {
          animation.cancel();
          target.inert = inert;
        } else {
          gone(target);
        }
      }
    });
  }
};

const onBeforeSettle = (event) => {
  const { task, newContent } = event.detail;
  const duration = fadeOf(task);
  if (duration > 0) {
    const options = { duration, easing: easing(EASE_ENTER) };
    for (const node of newContent ?? []) {
      if (node instanceof Element) {
        fade(node, [{ opacity: 0 }, { opacity: 1 }], options);
      }
    }
  }
};

export const install = () => {
  document.addEventListener("htmx:before:swap", onBeforeSwap);
  document.addEventListener("htmx:before:settle", onBeforeSettle);
};
