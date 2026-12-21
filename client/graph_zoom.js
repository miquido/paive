// the zoom of a graph with a viewport (GRAPH_STEPS on its root): a step, in percent, written on the
// root as GRAPH_ZOOM, which the root styles - the canvas is zoomed by a rule for each step, so no
// style is written here. A graph is either fitted - the largest step which shows all of it in its
// view, never beyond GRAPH_FULL nor below the one at which every node with an action is a target of
// 24 by 24 pixels - and then fitted again whenever it is drawn, or at a step the user chose. The user changes the step by the buttons of the toolbar, by the keys (+, -, 0) on the view
// itself, and by Ctrl or Cmd with the wheel and, in WebKit, by the pinch of a trackpad; whichever
// way, the point under the pointer (the centre of the view for the buttons and the keys) stays
// where it is: it is measured before and after, so it holds at any size and in either writing
// direction. The wheel and the gestures are listened to on each root with a viewport, once, when
// it is first seen (a morph keeps the element, a swap makes a new one). The state is kept for the
// root and for its id: a graph which is replaced whole, or morphed, is a new root or has lost the
// attribute, and keeps its zoom. Entries of ids which are in no root are dropped when the page is
// scanned.
import { holdLayer, NODE, OWN_CANVAS, OWN_VIEW, owned, ROOT, TITLE } from "./graph_dom.js";
import {
  GRAPH_FIT,
  GRAPH_FULL,
  GRAPH_LEVEL,
  GRAPH_STEPS,
  GRAPH_TOOLS,
  GRAPH_ZOOM,
  GRAPH_ZOOM_IN,
  GRAPH_ZOOM_OUT,
} from "./hooks.js";

const tool = (name) => `:scope > [data-${GRAPH_TOOLS}] [data-${name}]`;
const BUTTONS = [GRAPH_ZOOM_IN, GRAPH_ZOOM_OUT, GRAPH_FIT]
  .map((name) => `[data-${name}]`)
  .join(", ");

const FULL = Number(GRAPH_FULL);
// one step of the zoom for so much of the wheel, in pixels; a wheel which pauses starts again
const WHEEL_STEP = 50;
const WHEEL_PAUSE = 250;
// the pixels of a line of a wheel which counts in lines
const WHEEL_LINE = 16;
// the scale of a pinch which makes a step, and a measure of room for the sizes the browser rounds
const PINCH_STEP = 1.15;
const ROUNDING = 0.01;
const PERCENT = 100;
// the least size of a target of the pointer, in pixels of the page (WCAG 2.5.8): a node with an
// action, which a click anywhere in picks, is never fitted smaller. A node is sized at one step and
// judged at another, where the browser rounds its parts its own way: a pixel of room keeps the
// least size at any step, and the same step chosen whichever step the node was measured at
const TARGET = 24;
const TARGET_ROOM = 1;
// what the keys on the view do: a number of steps, or null for a fit
const KEYS = new Map([
  ["+", 1],
  ["=", 1],
  ["-", -1],
  ["0", null],
]);

const states = new WeakMap();
const statesById = new Map();
const wired = new WeakSet();

// asked to draw a root again and to size its layer, which graph.js owns
let redraw = null;
let sizeLayer = null;

const stepsOf = (root) => root.getAttribute(`data-${GRAPH_STEPS}`)?.split(" ").map(Number) ?? null;

const stateOf = (root) => {
  let state = states.get(root);
  if (!state) {
    state = (root.id && statesById.get(root.id)) || {
      fit: true,
      gesture: false,
      pinch: 1,
      step: FULL,
      wheel: 0,
      wheelAt: 0,
    };
    states.set(root, state);
    if (root.id) {
      statesById.set(root.id, state);
    }
  }
  return state;
};

// the factor of the zoom of the graph itself: 1 where it has no viewport
const zoomOf = (root) => (stepsOf(root) === null ? 1 : stateOf(root).step / FULL);

// the ids of the roots which are gone are forgotten
const prune = () => {
  for (const id of statesById.keys()) {
    if (!document.querySelector(`#${CSS.escape(id)}`)?.matches(ROOT)) {
      statesById.delete(id);
    }
  }
};

// the level, as a percentage in the language of the page
let formatter = null;
const percent = (step) => {
  const language = document.documentElement.lang || undefined;
  if (formatter?.language !== language) {
    formatter = {
      language,
      number: new Intl.NumberFormat(language, { style: "percent" }),
    };
  }
  return formatter.number.format(step / PERCENT);
};

// the step is written on the root, with the text of the level and the buttons which can go no
// further: they stay in the page and keep the focus, but are marked disabled and do nothing
const show = (root, steps, state) => {
  root.setAttribute(`data-${GRAPH_ZOOM}`, String(state.step));
  const level = root.querySelector(tool(GRAPH_LEVEL));
  const text = percent(state.step);
  if (level && level.textContent !== text) {
    level.textContent = text;
  }
  for (const [name, limit] of [
    [GRAPH_ZOOM_OUT, steps[0]],
    [GRAPH_ZOOM_IN, steps.at(-1)],
  ]) {
    const button = root.querySelector(tool(name));
    if (state.step === limit) {
      button?.setAttribute("aria-disabled", "true");
    } else {
      button?.removeAttribute("aria-disabled");
    }
  }
};

// the least step at which every node of the root with an action is a target of the pointer large
// enough, both ways, on the page: its size there over the zoom of the graph is what one step scales
const floorOf = (root, steps, state) => {
  const sides = owned(root, NODE)
    .filter((node) => node.querySelector(TITLE) !== null)
    .map((node) => {
      const box = node.getBoundingClientRect();
      return (Math.min(box.width, box.height) * FULL) / state.step;
    });
  if (sides.length === 0) {
    return steps[0];
  }
  const least = Math.min(...sides);
  return steps.find((step) => (least * step) / FULL >= TARGET + TARGET_ROOM) ?? FULL;
};

// the largest step at which the canvas is all in the view, but none below the floor of the targets.
// The natural size of the canvas is what it is shown at over the factor which scales it, its own
// zoom and the one of whatever is zoomed around the view, which the view shows by its size on the
// page against its own. The layer is held at nothing, or what it was drawn at would keep the area,
// and its scrollbars, open
const fitted = (root, steps, state) => {
  holdLayer(root);
  const view = root.querySelector(OWN_VIEW);
  const box = root.querySelector(OWN_CANVAS).getBoundingClientRect();
  if (!(box.width > 0 && box.height > 0 && view.offsetWidth > 0 && view.clientWidth > 0)) {
    return state.step;
  }
  const around = view.getBoundingClientRect().width / view.offsetWidth;
  const factor = (around * state.step) / FULL;
  const ratio = Math.min(
    view.clientWidth / (box.width / factor),
    view.clientHeight / (box.height / factor),
  );
  const limit = Math.min(FULL, ratio * FULL + ROUNDING);
  const fit = steps.filter((step) => step <= limit).at(-1) ?? steps[0];
  return Math.max(fit, floorOf(root, steps, state));
};

// the zoom of the root as it is, a fitted one fitted again, with the listeners of a root first
// seen; the factor the canvas is drawn at - 1 for a graph with no viewport
const settle = (root) => {
  const steps = stepsOf(root);
  if (steps === null) {
    return 1;
  }
  wire(root);
  const state = stateOf(root);
  show(root, steps, state);
  if (state.fit) {
    state.step = fitted(root, steps, state);
    show(root, steps, state);
  }
  return state.step / FULL;
};

// the root with a viewport a target belongs to: the innermost one
const ownerOf = (target) => {
  let root = target instanceof Element ? target.closest(ROOT) : null;
  while (root && stepsOf(root) === null) {
    root = root.parentElement?.closest(ROOT) ?? null;
  }
  return root;
};

// to the step "by" steps from the one the root is at, keeping the point of the page (the centre
// of the view when none) where it was: the point of the canvas under it is found before, and the
// view is scrolled after by how far it has gone, which is the same on the left and on the right
const zoomBy = (root, by, point = null) => {
  const steps = stepsOf(root);
  const state = stateOf(root);
  const at = Math.max(
    0,
    steps.findLastIndex((one) => one <= state.step),
  );
  const step = steps[Math.min(steps.length - 1, Math.max(0, at + by))];
  if (step === state.step) {
    return;
  }
  const view = root.querySelector(OWN_VIEW);
  const canvas = root.querySelector(OWN_CANVAS);
  const was = view.getBoundingClientRect();
  const x = point?.x ?? was.left + was.width / 2;
  const y = point?.y ?? was.top + was.height / 2;
  const before = canvas.getBoundingClientRect();
  // where the point is, in pixels of the page at a zoom of 1
  const at1 = {
    x: ((x - before.left) * FULL) / state.step,
    y: ((y - before.top) * FULL) / state.step,
  };
  state.fit = false;
  state.step = step;
  show(root, steps, state);
  // the area of the view follows the canvas only once the layer has the size of it
  sizeLayer(root);
  const after = canvas.getBoundingClientRect();
  view.scrollLeft += after.left + (at1.x * step) / FULL - x;
  view.scrollTop += after.top + (at1.y * step) / FULL - y;
  redraw(root);
};

const fit = (root) => {
  stateOf(root).fit = true;
  settle(root);
  sizeLayer(root);
  redraw(root);
};

const onClick = (event) => {
  const button = event.target instanceof Element ? event.target.closest(BUTTONS) : null;
  const root = button?.closest(ROOT);
  if (!root || stepsOf(root) === null) {
    return;
  }
  if (button.hasAttribute(`data-${GRAPH_FIT}`)) {
    fit(root);
  } else {
    zoomBy(root, button.hasAttribute(`data-${GRAPH_ZOOM_IN}`) ? 1 : -1);
  }
};

// a wheel which turns away from the user zooms out: one step for each part of the distance. A
// wheel which paused or turned back starts again; while a gesture is on, the wheel it may be
// reported as is left out, so a pinch is never counted twice
const wheelOf = (root) => (event) => {
  if (!(event.ctrlKey || event.metaKey) || ownerOf(event.target) !== root) {
    return;
  }
  event.preventDefault();
  const state = stateOf(root);
  if (state.gesture) {
    return;
  }
  const unit = [1, WHEEL_LINE, root.querySelector(OWN_VIEW).clientHeight][event.deltaMode] ?? 1;
  const delta = event.deltaY * unit;
  if (
    event.timeStamp - state.wheelAt > WHEEL_PAUSE ||
    Math.sign(delta) !== Math.sign(state.wheel)
  ) {
    state.wheel = 0;
  }
  state.wheelAt = event.timeStamp;
  state.wheel += delta;
  const steps = Math.trunc(state.wheel / WHEEL_STEP);
  if (steps !== 0) {
    state.wheel -= steps * WHEEL_STEP;
    zoomBy(root, -steps, { x: event.clientX, y: event.clientY });
  }
};

// the pinch of WebKit: a gesture has a scale, and a step is made each time it grows or shrinks by a
// factor since the last one
const gestureOf = (root) => (event) => {
  if (ownerOf(event.target) !== root) {
    return;
  }
  event.preventDefault();
  const state = stateOf(root);
  if (event.type === "gesturestart") {
    state.gesture = true;
    state.pinch = 1;
  } else if (event.type === "gestureend") {
    state.gesture = false;
  } else if (event.scale >= state.pinch * PINCH_STEP) {
    state.pinch = event.scale;
    zoomBy(root, 1, { x: event.clientX, y: event.clientY });
  } else if (event.scale <= state.pinch / PINCH_STEP) {
    state.pinch = event.scale;
    zoomBy(root, -1, { x: event.clientX, y: event.clientY });
  }
};

// the roots with a viewport listen for themselves, the toolbar included
function wire(root) {
  if (wired.has(root)) {
    return;
  }
  wired.add(root);
  root.addEventListener("wheel", wheelOf(root), { passive: false });
  const gesture = gestureOf(root);
  for (const type of ["gesturestart", "gesturechange", "gestureend"]) {
    root.addEventListener(type, gesture);
  }
}

// the keys count on the view itself: in a control of a node they are the control's
const onKeyDown = (event) => {
  if (event.ctrlKey || event.metaKey || event.altKey || !(event.target instanceof Element)) {
    return;
  }
  const root = event.target.parentElement?.closest(ROOT);
  if (
    !(
      root &&
      event.target === root.querySelector(OWN_VIEW) &&
      stepsOf(root) !== null &&
      KEYS.has(event.key)
    )
  ) {
    return;
  }
  const by = KEYS.get(event.key);
  if (by === null) {
    fit(root);
  } else {
    zoomBy(root, by);
  }
  event.preventDefault();
};

const install = (draw, size) => {
  redraw = draw;
  sizeLayer = size;
  document.addEventListener("click", onClick);
  document.addEventListener("keydown", onKeyDown);
};

export { install, prune, settle, zoomOf };
