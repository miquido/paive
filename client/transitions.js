// The transitions of view updates: a swap whose spec carries FADE (`outerHTML pvFade:200ms`, as
// update(..., transition=...) and htmx.swap(fade=...) write it; htmx keeps a modifier it does not
// know in the spec it parsed) fades. What it places fades in, as it is placed: nothing waits, the
// content is wired and focused at once, so a click or a key during the fade reaches it. An element
// a "delete" takes out is made inert and fades out from the opacity it has, and htmx removes it
// after the fade - its own delay before a swap, which the fade sets, so the answer is done once the
// element left. Opacity only, by Web Animations, which write no style attribute (the policy refuses
// one); the easing is the token of EASE, and a page without it (no paive.css) does not fade, as
// the browser refuses an empty easing. Nothing moves and nothing waits
// under reduced motion, for a morph (which changes an element in place) or when the browser refuses
// to animate.
// The page is as if the element had left at once, from the moment its fade begins: htmx swaps the
// other tasks of the answer right after the listeners ran, and an answer whose continuation was
// queued before can be swapped before any microtask of this one. The element is given an id of its
// own (LEAVING and a random part, for the reader: nothing reads it) and the ids of what it holds are
// taken off, so a later task finds none of them - its replacement of the id is dropped and what it
// adds of the id is the one element of it, as after a delete which does not fade. A morph of what
// holds the element does not take it for new content either (htmx matches an element without an id
// to any new one of its tag): it is left out and removed at once, as are what it holds, which a
// morph never reaches through it. A later task whose target is the element or is in it places
// nothing, as its target would be gone without the fade: an answer to the element itself (a lazy
// load still on its way, whose target is the element by reference, not by id) would otherwise
// replace it, and the content would stay once htmx deletes the element it no longer finds in the
// page. Which elements fade is known to these listeners alone (a set install keeps), so no element
// of an application passes for one; a task a later listener adds is not looked at. The mark of
// side.js's inert is taken off too, as the fade owns the inert now. Whether the swap goes on is
// known once every listener of the event ran: one a later listener cancelled leaves the element as
// it was, its fade cancelled and its inert, ids and mark put back before anything else runs.
import { EASE, FADE, LEAVING, PAGE_SIDE_CLIPPED } from "./hooks.js";

const REDUCED = "(prefers-reduced-motion: reduce)";
const CLIPPED = `data-${PAGE_SIDE_CLIPPED}`;
const FINALLY = "htmx:finally:swap";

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

// the element leaves at once but for its fade: no later task finds it by an id it had, a morph
// matches nothing to it, side.js no longer owns its inert, and it is one of the leaving. The random
// part is read in any context (randomUUID is for secure ones only), so that two elements fading at
// once have ids of their own. Returns what puts it back as it was.
const leave = (leaving, target, animation) => {
  const { inert } = target;
  const clipped = target.hasAttribute(CLIPPED);
  const ids = [target, ...target.querySelectorAll("[id]")].map((element) => [
    element,
    element.getAttribute("id"),
  ]);
  for (const [element] of ids) {
    element.removeAttribute("id");
  }
  target.id = `${LEAVING}${crypto.getRandomValues(new Uint32Array(2)).join("-")}`;
  target.removeAttribute(CLIPPED);
  target.inert = true;
  leaving.add(target);
  return () => {
    leaving.delete(target);
    animation.cancel();
    target.inert = inert;
    target.toggleAttribute(CLIPPED, clipped);
    for (const [element, id] of ids) {
      if (id === null) {
        element.removeAttribute("id");
      } else {
        element.setAttribute("id", id);
      }
    }
  };
};

// a target which is gone but for its fade, or is in one: nothing is placed into it or in its place
const isLeaving = (leaving, target) => {
  for (let element = target instanceof Element ? target : null; element; ) {
    if (leaving.has(element)) {
      return true;
    }
    element = element.parentElement;
  }
  return false;
};

// a "delete" which fades its target out: the fade begins and the target leaves; what puts it back,
// or null for any other task
const fadeOut = (leaving, task) => {
  const { target } = task;
  const duration = task.swapSpec?.style === "delete" ? fadeOf(task) : 0;
  if (!(duration > 0 && target instanceof Element)) {
    return null;
  }
  // from the opacity it has (a busy area is dimmed), held at its end until htmx removes it, so it
  // cannot show again for a frame
  const animation = fade(target, [{ opacity: 0 }], {
    duration,
    easing: easing(EASE),
    fill: "forwards",
  });
  if (!animation) {
    return null;
  }
  // htmx reads the delay as the listeners are done
  const delay = globalThis.htmx.parseInterval(task.swapSpec.swap) ?? 0;
  task.swapSpec.swap = Math.max(delay, duration);
  return leave(leaving, target, animation);
};

// htmx swaps the tasks of this array once the listeners ran: in their order, what targets an
// element an earlier task took out is taken out of it, and what fades out leaves
const onBeforeSwap = (leaving) => (event) => {
  if (event.defaultPrevented) {
    return;
  }
  const tasks = event.detail.tasks ?? [];
  const kept = [];
  const undo = [];
  for (const task of tasks) {
    if (!isLeaving(leaving, task.target)) {
      kept.push(task);
      const back = fadeOut(leaving, task);
      if (back) {
        undo.push(back);
      }
    }
  }
  tasks.splice(0, tasks.length, ...kept);
  if (undo.length > 0) {
    // htmx ends a swap a later listener cancelled at once, with htmx:finally:swap, before any other
    // answer runs; a swap which goes on ends after a microtask at the least, by when this is gone
    const { ctx } = event.detail;
    const cancelled = (end) => {
      if (end.detail?.ctx === ctx) {
        document.removeEventListener(FINALLY, cancelled);
        // backwards, so an element two tasks took out gets back what it had before the first
        for (const back of undo.toReversed()) {
          back();
        }
      }
    };
    document.addEventListener(FINALLY, cancelled);
    queueMicrotask(() => document.removeEventListener(FINALLY, cancelled));
  }
};

const onBeforeSettle = (event) => {
  const { task, newContent } = event.detail;
  const duration = fadeOf(task);
  if (duration > 0) {
    const options = { duration, easing: easing(EASE) };
    for (const node of newContent ?? []) {
      if (node instanceof Element) {
        fade(node, [{ opacity: 0 }, { opacity: 1 }], options);
      }
    }
  }
};

export const install = () => {
  // the elements fading out, which have left but for their fade
  const leaving = new WeakSet();
  document.addEventListener("htmx:before:swap", onBeforeSwap(leaving));
  document.addEventListener("htmx:before:settle", onBeforeSettle);
};
