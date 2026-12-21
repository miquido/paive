// charts (CHART): the values of a bar or a slice (CHART_MARKS), or of a point of the lines
// (CHART_LINES), in a tip - on hover, and by the keys on the wrapper of the drawing, which is one
// stop of the focus: the arrow keys move between the marks or the points (left and up to the
// previous, right and down to the next), Home and End go to the first and the last, and what is
// shown is said in the polite live region of the wrapper. Escape hides the tip, without moving the
// focus; the pointer shows it again only on another mark or point, or after it left the chart
// (CHART_DISMISSED). The pointer shows the mark under it, or the point of the lines nearest to it
// along the axis, under the crosshair (CHART_CROSS), which the script moves there with a marker of
// each line. Off the mark, the tip waits a moment before it hides (CHART_LEAVING), and stays while
// the pointer is on it, so the pointer can reach it (WCAG 1.4.13). The tip says the row of the data table of the figure which the
// mark stands for: its text content, which a closed "details" keeps (its "innerText" is empty). It
// is a manual popover, in the top layer, so no card clips it, placed by anchor.js. What is shown is
// held by the page alone: CHART_ACTIVE on the mark, or on the crosshair with the index of the point,
// and the wait and the dismissal on the wrapper.
import { perFrame, place, reset } from "./anchor.js";
import { announce, composing, moved, onContent } from "./dom.js";
import {
  ANCHOR_END,
  CHART,
  CHART_ACTIVE,
  CHART_CROSS,
  CHART_DISMISSED,
  CHART_HEAD,
  CHART_LEAVING,
  CHART_LINES,
  CHART_MARK,
  CHART_STATUS,
  CHART_TIP,
  CHART_VALUE,
} from "./hooks.js";

const WRAPPER = `[data-${CHART}]`;
const MARK = `[data-${CHART_MARK}]`;
const ACTIVE = `data-${CHART_ACTIVE}`;
const LEAVING = `data-${CHART_LEAVING}`;
const DISMISSED = `data-${CHART_DISMISSED}`;
const TIP = `[data-${CHART_TIP}]`;
const OPEN_TIP = `${TIP}:popover-open`;
// between a bar or a slice and its tip
const GAP = 6;
// how long a tip stays after the pointer left its mark, for it to be reached
const GRACE = 300;
const KEYS = {
  ArrowDown: "next",
  ArrowLeft: "previous",
  ArrowRight: "next",
  ArrowUp: "previous",
  End: "last",
  Home: "first",
};

const ofLines = (wrapper) => wrapper.getAttribute(`data-${CHART}`) === CHART_LINES;
const tipOf = (wrapper) => wrapper.querySelector(`:scope > ${TIP}`);
const marksOf = (wrapper) => [...wrapper.querySelectorAll(MARK)];
const crossOf = (wrapper) => wrapper.querySelector(`[data-${CHART_CROSS}]`);
// the lines, whose points are the ones of the rows of the table, at the same places along the axis
const linesOf = (wrapper) => [...wrapper.querySelectorAll("svg polyline")];
const countOf = (wrapper) =>
  ofLines(wrapper)
    ? (linesOf(wrapper)[0]?.points.numberOfItems ?? 0)
    : wrapper.querySelectorAll(MARK).length;

// the index of the mark or the point shown, -1 when none is
const shownAt = (wrapper) => {
  if (ofLines(wrapper)) {
    const index = crossOf(wrapper)?.getAttribute(ACTIVE) ?? null;
    return index === null ? -1 : Number(index);
  }
  return marksOf(wrapper).findIndex((mark) => mark.hasAttribute(ACTIVE));
};

// what the tip is placed by: the crosshair, beside which it stands, or the mark, above it
const position = (wrapper) => {
  const tip = tipOf(wrapper);
  if (ofLines(wrapper)) {
    place(tip, crossOf(wrapper).firstElementChild, { gap: GAP, side: ANCHOR_END });
    return;
  }
  const mark = wrapper.querySelector(`${MARK}[${ACTIVE}]`);
  if (mark) {
    place(tip, mark, { gap: GAP, side: "top" });
  }
};

// the tip takes the cells of the row: the first is its head, the others its values in their order;
// what it says is returned, for the live region
const fill = (tip, row) => {
  const [head, ...cells] = row.cells;
  tip.querySelector(`[data-${CHART_HEAD}]`).textContent = head.textContent;
  const values = [...tip.querySelectorAll(`[data-${CHART_VALUE}]`)];
  for (const [index, value] of values.entries()) {
    value.textContent = cells[index]?.textContent ?? "";
  }
  const lines = values.map(
    (value) => `${value.previousElementSibling.textContent} ${value.textContent}`,
  );
  return `${head.textContent}: ${lines.join(", ")}`;
};

// the point "index" of the lines: the crosshair and a marker of each line move to it
const showPoint = (wrapper, index) => {
  const crosshair = crossOf(wrapper);
  const [line, ...markers] = crosshair.children;
  for (const [order, polyline] of linesOf(wrapper).entries()) {
    const { x, y } = polyline.points.getItem(index);
    if (order === 0) {
      line.setAttribute("transform", `translate(${x} 0)`);
    }
    markers[order]?.setAttribute("transform", `translate(${x} ${y})`);
  }
  crosshair.setAttribute(ACTIVE, String(index));
  return index;
};

// the mark at "index" is shown, the others fade (the style of the wrapper); the row of the table it
// stands for is its value of CHART_MARK
const showMark = (wrapper, index) => {
  const marks = marksOf(wrapper);
  for (const [order, item] of marks.entries()) {
    item.toggleAttribute(ACTIVE, order === index);
  }
  return Number(marks[index].getAttribute(`data-${CHART_MARK}`));
};

// shows the mark or the point at "index" and returns what the tip says, or null when the figure has
// no row for it
// a wait to hide is ended by the reader only (the pointer, the keys), never by a swap which shows the
// tip again
const show = (wrapper, index) => {
  wrapper.removeAttribute(DISMISSED);
  const tip = tipOf(wrapper);
  const at = ofLines(wrapper) ? showPoint(wrapper, index) : showMark(wrapper, index);
  const row = wrapper.closest("figure")?.querySelectorAll(":scope > details tbody tr")[at];
  if (!(tip && row)) {
    return null;
  }
  const said = fill(tip, row);
  if (!tip.matches(":popover-open")) {
    tip.showPopover();
  }
  position(wrapper);
  return said;
};

const hide = (wrapper) => {
  wrapper.removeAttribute(LEAVING);
  crossOf(wrapper)?.removeAttribute(ACTIVE);
  for (const item of wrapper.querySelectorAll(`${MARK}[${ACTIVE}]`)) {
    item.removeAttribute(ACTIVE);
  }
  const tip = tipOf(wrapper);
  if (tip?.matches(":popover-open")) {
    tip.hidePopover();
  }
  if (tip) {
    reset(tip);
  }
};

// the tip of a wrapper the pointer left hides after the grace, unless the pointer came back to a
// mark or to the tip, or the wait was started again, in the meantime: the wait is the value of
// CHART_LEAVING, and a wait already running keeps its time
const leave = (wrapper) => {
  if (wrapper.hasAttribute(LEAVING) || !tipOf(wrapper)?.matches(":popover-open")) {
    return;
  }
  const wait = String(performance.now());
  wrapper.setAttribute(LEAVING, wait);
  setTimeout(() => {
    if (wrapper.getAttribute(LEAVING) === wait) {
      hide(wrapper);
    }
  }, GRACE);
};

const say = (wrapper, text) => {
  const status = wrapper.querySelector(`[data-${CHART_STATUS}]`);
  if (status && text !== null) {
    announce(status, text);
  }
};

// the point of the lines nearest to the pointer along the axis, in the units of the drawing
const nearest = (wrapper, event) => {
  const [polyline] = linesOf(wrapper);
  const matrix = polyline?.ownerSVGElement.getScreenCTM() ?? null;
  if (!matrix) {
    return -1;
  }
  const { x } = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
  const { points } = polyline;
  let best = -1;
  let distance = Number.POSITIVE_INFINITY;
  for (let index = 0; index < points.numberOfItems; index += 1) {
    const away = Math.abs(points.getItem(index).x - x);
    if (away < distance) {
      best = index;
      distance = away;
    }
  }
  return best;
};

const onPointerMove = (event) => {
  const wrapper = event.target.closest?.(WRAPPER);
  if (!wrapper) {
    return;
  }
  // the pointer on the tip keeps it, so it can be reached (WCAG 1.4.13)
  if (tipOf(wrapper)?.contains(event.target)) {
    wrapper.removeAttribute(LEAVING);
    return;
  }
  const index = ofLines(wrapper)
    ? nearest(wrapper, event)
    : marksOf(wrapper).indexOf(event.target.closest(MARK));
  const dismissed = wrapper.getAttribute(DISMISSED);
  if (index === -1) {
    leave(wrapper);
  } else if (dismissed !== null && index === Number(dismissed)) {
  } else if (index === shownAt(wrapper)) {
    wrapper.removeAttribute(LEAVING);
  } else {
    wrapper.removeAttribute(LEAVING);
    show(wrapper, index);
  }
};

// a wrapper the pointer left ends the dismissal, and keeps the tip which the keys show in it
const onPointerOut = (event) => {
  const wrapper = event.target.closest?.(WRAPPER);
  if (!wrapper || wrapper.contains(event.relatedTarget)) {
    return;
  }
  wrapper.removeAttribute(DISMISSED);
  if (!wrapper.matches(":focus-visible")) {
    leave(wrapper);
  }
};

// the keyboard reaches the wrapper: the mark shown, or the first, is shown and said
const onFocusIn = (event) => {
  const wrapper = event.target;
  if (wrapper.matches?.(WRAPPER) && wrapper.matches(":focus-visible") && countOf(wrapper) > 0) {
    const at = shownAt(wrapper);
    wrapper.removeAttribute(LEAVING);
    say(wrapper, show(wrapper, at === -1 ? 0 : at));
  }
};

const onFocusOut = (event) => {
  const wrapper = event.target;
  if (wrapper.matches?.(WRAPPER) && !wrapper.matches(":hover")) {
    hide(wrapper);
  }
};

const modified = (event) => event.altKey || event.ctrlKey || event.metaKey || event.shiftKey;

// Escape hides every tip shown, and is taken only when one was: a dialog around the chart stays open
// on it. In the capture phase, ahead of the handlers of a dialog or a popover
const onEscape = (event) => {
  const tips = [...document.querySelectorAll(OPEN_TIP)];
  if (tips.length === 0) {
    return;
  }
  for (const tip of tips) {
    const wrapper = tip.closest(WRAPPER);
    wrapper.setAttribute(DISMISSED, String(shownAt(wrapper)));
    hide(wrapper);
  }
  event.preventDefault();
  event.stopPropagation();
};

const onKeyDown = (event) => {
  if (event.defaultPrevented || composing(event) || modified(event)) {
    return;
  }
  if (event.key === "Escape") {
    onEscape(event);
    return;
  }
  const wrapper = event.target;
  const direction = KEYS[event.key];
  const count = direction && wrapper.matches?.(WRAPPER) ? countOf(wrapper) : 0;
  if (count === 0) {
    return;
  }
  event.preventDefault();
  const positions = Array.from({ length: count }, (_, index) => index);
  wrapper.removeAttribute(LEAVING);
  say(wrapper, show(wrapper, moved(positions, shownAt(wrapper), direction)));
};

// after a swap a tip shows what its wrapper shows now, or goes when that is nothing
const refresh = () => {
  for (const tip of document.querySelectorAll(OPEN_TIP)) {
    const wrapper = tip.closest(WRAPPER);
    const at = shownAt(wrapper);
    if (at === -1 || at >= countOf(wrapper) || show(wrapper, at) === null) {
      hide(wrapper);
    }
  }
};

// a tip in the top layer is fixed to the viewport, so it is placed again when the page scrolls
const follow = perFrame(() => {
  for (const tip of document.querySelectorAll(OPEN_TIP)) {
    position(tip.closest(WRAPPER));
  }
});

export const install = () => {
  document.addEventListener("keydown", onKeyDown, true);
  document.addEventListener("pointermove", onPointerMove);
  document.addEventListener("pointerout", onPointerOut);
  document.addEventListener("focusin", onFocusIn);
  document.addEventListener("focusout", onFocusOut);
  document.addEventListener("scroll", follow, { capture: true, passive: true });
  onContent(refresh);
};
