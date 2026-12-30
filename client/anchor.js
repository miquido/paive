// What the popovers placed next to their invoker share - the lists of menus (menus.js) and the
// panels of popovers (popovers.js). The browser places them by CSS anchor positioning
// ("position-area", in the style of the component); where it cannot, or where its placement did not
// come out, they are placed by script, with CSSOM, which a style-src without 'unsafe-inline' allows.
import { ANCHOR_END } from "./hooks.js";

const MARGIN = 8;

// the button which opens the panel: it names the panel by "commandfor" (a menu) or "popovertarget"
// (a popover)
const invokerOf = (panel) => {
  const id = CSS.escape(panel.id);
  return document.querySelector(`[commandfor="${id}"], [popovertarget="${id}"]`);
};

// where the panel goes vertically: on the preferred side of the anchor, GAP away, and on the other
// where it does not fit there but fits on the other. Where it fits neither, it is on the side with
// more room and limited to it ("limit"), which its own overflow makes scrollable. Without "flip" it
// stays on the preferred side whatever the room
const vertical = (anchor, height, side, { flip, gap }) => {
  const room = {
    bottom: window.innerHeight - anchor.bottom - gap - MARGIN,
    top: anchor.top - gap - MARGIN,
  };
  const other = side === "bottom" ? "top" : "bottom";
  const chosen =
    flip && height > room[side] && (height <= room[other] || room[other] > room[side])
      ? other
      : side;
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
  const byRight = (area === ANCHOR_END) !== rtl;
  const left = byRight ? anchor.right - width : anchor.left;
  const viewWidth = document.documentElement.clientWidth;
  return Math.max(MARGIN, Math.min(left, viewWidth - width - MARGIN));
};

// beside the anchor on its end edge (ANCHOR_END: the right in a left-to-right text), "gap" away and
// at its vertical middle, within MARGIN of the edges of the viewport - for the tip of an item of a
// narrow column (tooltip.js), which has the room beside it and not above or below
const beside = (anchor, panel, gap, invoker) => {
  const { offsetWidth: width, offsetHeight: height } = panel;
  const rtl = globalThis.getComputedStyle(invoker).direction === "rtl";
  const left = rtl ? anchor.left - gap - width : anchor.right + gap;
  const viewWidth = document.documentElement.clientWidth;
  const top = anchor.top + (anchor.height - height) / 2;
  return {
    left: Math.max(MARGIN, Math.min(left, viewWidth - width - MARGIN)),
    limit: null,
    top: Math.max(MARGIN, Math.min(top, window.innerHeight - height - MARGIN)),
  };
};

// The placement is not written to the panel: where the settle delay is above 0 (paive sets it to
// 0, but an application may not, and a control may ask for one with "settle:") htmx copies the
// "style" attribute (and "class", "width", "height") of an element onto the one of the same id
// which replaces it, with
// setAttribute, which a style-src without 'unsafe-inline' refuses, and restores the attributes of
// the server right after, which removes a "style" written in between. So the placement is a rule
// of one constructed stylesheet, "#id { ... }", which no swap touches and which an element of the
// same id picks up. A panel without an id (every panel of paive has one) is placed inline.
let sheet = null;
const rules = new Map();

// made on the first placement, and added to the sheets of the page after the ones it has
const ensureSheet = () => {
  sheet ??= new CSSStyleSheet();
  if (!document.adoptedStyleSheets.includes(sheet)) {
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
  }
};

const dropRule = (rule) => {
  const index = Array.prototype.indexOf.call(sheet.cssRules, rule);
  if (index >= 0) {
    sheet.deleteRule(index);
  }
};

// the rule of a panel; a new one goes last, which an id selector does not need, as it wins on
// specificity over the classes of the components
const ruleOf = (id) => {
  let rule = rules.get(id);
  if (!rule) {
    sheet.insertRule(`#${CSS.escape(id)} {}`, sheet.cssRules.length);
    rule = sheet.cssRules[sheet.cssRules.length - 1];
    rules.set(id, rule);
  }
  return rule;
};

// the rules of panels which are gone or closed
const prune = (except) => {
  for (const [id, rule] of rules) {
    const panel = document.getElementById(id);
    if (id !== except && !panel?.matches(":popover-open")) {
      dropRule(rule);
      rules.delete(id);
    }
  }
};

// one call of "run" at most for each frame, for what follows the scrolling of the page
const perFrame = (run) => {
  let waiting = false;
  return () => {
    if (!waiting) {
      waiting = true;
      requestAnimationFrame(() => {
        waiting = false;
        run();
      });
    }
  };
};

// the panel is placed on the "side" of the invoker ("bottom", "top" or ANCHOR_END), "gap" pixels
// away, and MARGIN away from the edges of the viewport. The placement of an earlier call is dropped
// before the panel is measured, "minWidth" (pixels) staying. The UA style of a popover is
// "inset: 0", so "right" and "bottom" are given up for the panel not to be over-constrained, and
// the fallbacks of the component's anchor positioning ("position-try-fallbacks") are turned off
// with it, so a browser which knows them does not flip the placement made here
const place = (
  panel,
  invoker,
  { area = "start", side = "bottom", flip = true, gap = 0, minWidth = null } = {},
) => {
  const style = panel.id ? (ensureSheet(), prune(panel.id), ruleOf(panel.id).style) : panel.style;
  style.cssText = minWidth === null ? "" : `min-width: ${minWidth}px;`;
  const anchor = invoker.getBoundingClientRect();
  const { left, top, limit } =
    side === ANCHOR_END
      ? beside(anchor, panel, gap, invoker)
      : {
          ...vertical(anchor, panel.offsetHeight, side, { flip, gap }),
          left: horizontal(anchor, panel.offsetWidth, area, invoker),
        };
  style.setProperty("position-area", "none");
  style.setProperty("position-try-fallbacks", "none");
  style.margin = "0";
  style.right = "auto";
  style.bottom = "auto";
  style.left = `${left}px`;
  style.top = `${top}px`;
  if (limit !== null) {
    style.maxHeight = `${limit}px`;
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

// a placement of an earlier opening is not the one of the next, and a closed panel keeps none
const reset = (panel) => {
  const rule = rules.get(panel.id);
  if (rule) {
    dropRule(rule);
    rules.delete(panel.id);
  }
  if (!panel.id) {
    panel.removeAttribute("style");
  }
};

// every button which names the panel, for what is told to all of them
const invokersOf = (panel) => {
  const id = CSS.escape(panel.id);
  return document.querySelectorAll(`[commandfor="${id}"], [popovertarget="${id}"]`);
};

export { invokerOf, invokersOf, perFrame, place, reset, settle };
