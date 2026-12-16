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
// listener of the event ran (a microtask after it), and then the ids of the element and of what it
// holds are taken off, so a later answer finds none of them - its replacement of the id is dropped
// and what it adds of the id is the one element of it, as after a delete which does not fade; the
// mark of side.js's inert is taken off too, as the fade owns the inert now. A swap a later listener
// cancelled leaves the element as it was: the fade is cancelled and its inert put back.
import { EASE_ENTER, EASE_EXIT, FADE, PAGE_SIDE_CLIPPED } from "./hooks.js";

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

// the element leaves for good: no later answer finds it by an id, and side.js no longer owns its inert
const gone = (target) => {
  for (const element of [target, ...target.querySelectorAll("[id]")]) {
    element.removeAttribute("id");
  }
  target.removeAttribute(`data-${PAGE_SIDE_CLIPPED}`);
};

const onBeforeSwap = (event) => {
  if (event.defaultPrevented) {
    return;
  }
  const leaving = [];
  for (const task of event.detail.tasks ?? []) {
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
        leaving.push({ animation, inert: target.inert, target });
        target.inert = true;
        // htmx reads the delay as the listeners are done, before the microtask below
        const delay = globalThis.htmx.parseInterval(task.swapSpec.swap) ?? 0;
        task.swapSpec.swap = Math.max(delay, duration);
      }
    }
  }
  if (leaving.length > 0) {
    queueMicrotask(() => {
      // backwards, so an element two tasks took out gets back the inert it had before the first
      for (const { animation, inert, target } of leaving.toReversed()) {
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
