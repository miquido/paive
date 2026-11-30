// What the popovers placed next to their invoker share - the lists of menus (menus.js) and the
// panels of popovers (popovers.js). The browser places them by CSS anchor positioning
// ("position-area", in the style of the component); where it cannot, or where its placement did not
// come out, they are placed by script, with CSSOM, which a style-src without 'unsafe-inline' allows.
const MARGIN = 8;

// the button which opens the panel: it names the panel by "commandfor" (a menu) or "popovertarget"
// (a popover)
const invokerOf = (panel) => {
  const id = CSS.escape(panel.id);
  return document.querySelector(`[commandfor="${id}"], [popovertarget="${id}"]`);
};

// where the panel goes vertically: on the preferred side of the anchor, GAP away, and on the other
// where it does not fit there but fits on the other. Where it fits neither, it is on the side with
// more room and limited to it ("limit"), which its own overflow makes scrollable
const vertical = (anchor, height, side, gap) => {
  const room = {
    bottom: window.innerHeight - anchor.bottom - gap - MARGIN,
    top: anchor.top - gap - MARGIN,
  };
  const other = side === "bottom" ? "top" : "bottom";
  const chosen =
    height > room[side] && (height <= room[other] || room[other] > room[side]) ? other : side;
  const limit = Math.max(0, room[chosen]);
  const shown = Math.min(height, limit);
  const top = chosen === "bottom" ? anchor.bottom + gap : anchor.top - gap - shown;
  return { limit: height > limit ? limit : null, top: Math.max(MARGIN, top) };
};

// "end" lines the panel up with the end edge of the invoker, anything else with its start edge;
// what the start and the end are follows the direction of the text, which the style of the
// component ("position-area" is logical) does as well. Within MARGIN of the sides of the viewport
const horizontal = (anchor, width, area, invoker) => {
  const rtl = globalThis.getComputedStyle(invoker).direction === "rtl";
  const byRight = (area === "end") !== rtl;
  const left = byRight ? anchor.right - width : anchor.left;
  const viewWidth = document.documentElement.clientWidth;
  return Math.max(MARGIN, Math.min(left, viewWidth - width - MARGIN));
};

// the panel is placed on the "side" of the invoker ("bottom" or "top"), "gap" pixels away, and
// MARGIN away from the edges of the viewport. Layout is read once. The UA style of a popover
// is "inset: 0", so "right" and "bottom" are given up for the panel not to be over-constrained,
// and the fallbacks of the component's anchor positioning ("position-try-fallbacks") are turned
// off with it, so a browser which knows them does not flip the placement made here
const place = (panel, invoker, { area = "start", side = "bottom", gap = 0 } = {}) => {
  const anchor = invoker.getBoundingClientRect();
  const { top, limit } = vertical(anchor, panel.offsetHeight, side, gap);
  const left = horizontal(anchor, panel.offsetWidth, area, invoker);
  panel.style.setProperty("position-area", "none");
  panel.style.setProperty("position-try-fallbacks", "none");
  panel.style.margin = "0";
  panel.style.right = "auto";
  panel.style.bottom = "auto";
  panel.style.left = `${left}px`;
  panel.style.top = `${top}px`;
  if (limit !== null) {
    panel.style.maxHeight = `${limit}px`;
  }
};

const anchored = () => globalThis.CSS?.supports("position-area", "block-end") ?? true;

// whether the panel the browser placed sits next to its invoker - touching it from below or
// above and overlapping it sideways - and MARGIN away from the sides of the viewport. Firefox
// 144 to 146 know invoker commands but give "commandfor" no implicit anchor, so "position-area"
// has nothing to anchor to and the panel lands at the edge of the page
const fits = (panel, invoker) => {
  const box = panel.getBoundingClientRect();
  const anchor = invoker.getBoundingClientRect();
  const viewWidth = document.documentElement.clientWidth;
  const touching = Math.abs(box.top - anchor.bottom) <= 4 || Math.abs(box.bottom - anchor.top) <= 4;
  const overlapping = box.left < anchor.right && box.right > anchor.left;
  return touching && overlapping && box.left >= MARGIN - 1 && box.right <= viewWidth - MARGIN + 1;
};

// once the panel is open: it is left where the browser put it if that is next to the invoker
const settle = (panel, invoker, area) => {
  if (!(anchored() && fits(panel, invoker))) {
    place(panel, invoker, { area });
  }
};

// a placement of an earlier opening is not the one of the next: the style attribute holds the
// placement only (position, margin, the four edges and the height limit), so it goes as a whole
const reset = (panel) => {
  panel.removeAttribute("style");
};

// every button which names the panel, for what is told to all of them
const invokersOf = (panel) => {
  const id = CSS.escape(panel.id);
  return document.querySelectorAll(`[commandfor="${id}"], [popovertarget="${id}"]`);
};

export { invokerOf, invokersOf, place, reset, settle };
