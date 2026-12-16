// The transitions of view updates: a swap whose spec carries FADE (`outerHTML pvFade:200ms`, as
// update(..., transition=...) and htmx.swap(fade=...) write it; htmx keeps a modifier it does not
// know in the spec it parsed) fades. What it places fades in, as it is placed: nothing waits, the
// content is wired and focused at once, so a click or a key during the fade reaches it. An element
// a "delete" takes out is made inert and fades out, and htmx removes it after the fade - its own
// delay before a swap, which the fade sets, so the answer is done once the element left. Opacity
// only, by Web Animations, which write no style attribute (the policy refuses one); the easings
// are the tokens of EASE_ENTER and EASE_EXIT. Nothing moves and nothing waits under reduced
// motion, for a morph (which changes an element in place) or when the browser refuses to animate.
import { EASE_ENTER, EASE_EXIT, FADE } from "./hooks.js";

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

const easing = (token, fallback) =>
  globalThis.getComputedStyle(document.documentElement).getPropertyValue(token).trim() || fallback;

// the animation, or null where the browser refused it (an easing it cannot read, no animate)
const fade = (element, keyframes, options) => {
  try {
    return element.animate(keyframes, options);
  } catch {
    return null;
  }
};

const onBeforeSwap = (event) => {
  if (event.defaultPrevented) {
    return;
  }
  for (const task of event.detail.tasks ?? []) {
    const { target } = task;
    const duration = task.swapSpec?.style === "delete" ? fadeOf(task) : 0;
    if (duration > 0 && target instanceof Element) {
      // held at its end until htmx removes it, so it cannot show again for a frame
      const animation = fade(target, [{ opacity: 1 }, { opacity: 0 }], {
        duration,
        easing: easing(EASE_EXIT, "ease-in"),
        fill: "forwards",
      });
      if (animation) {
        target.inert = true;
        const delay = globalThis.htmx.parseInterval(task.swapSpec.swap) ?? 0;
        task.swapSpec.swap = Math.max(delay, duration);
      }
    }
  }
};

const onBeforeSettle = (event) => {
  const { task, newContent } = event.detail;
  const duration = fadeOf(task);
  if (duration > 0) {
    const options = { duration, easing: easing(EASE_ENTER, "ease-out") };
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
