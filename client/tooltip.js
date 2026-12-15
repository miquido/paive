// tooltips (TOOLTIP): the tip is a manual popover inside the wrapper, so
// it is in the top layer - no ancestor clips it or covers it. It is shown here, while the pointer
// is over the wrapper (the tip is a part of it, so the pointer can travel to the tip: WCAG 1.4.13)
// or the focus is within it, and hidden shortly after both are gone; the wait lets the pointer cross
// the gap between the trigger and the tip. A manual popover has no implicit anchor, so the tip is
// placed by script (anchor.js), on the side the wrapper names, which is "top" or "bottom".
// Escape hides it without moving the focus, until the pointer and the focus have both left; the
// key is taken only when a tip was open, so a dialog or a popover around the tooltip stays open
// on this Escape, and is not swallowed otherwise.
// An item of a side column (SIDE_ITEM, paive.pages.SideCollapse) is a wrapper too: collapsed, its
// label is hidden, so the one tip of the side (PAGE_SIDE_TIP), outside the item, says it - beside
// the item, the side being narrow. base.css shows that tip only while the side is collapsed. The
// tip is shown for one item at a time, and counts as a part of that item while it is shown for it,
// so the pointer can travel to it as well. A tip whose wrapper left the page (a swap, a script) is
// closed after a swap, on Escape and when another tip is shown.
import { perFrame, place, reset } from "./anchor.js";
import { composing, onContent } from "./dom.js";
import {
  ANCHOR_END,
  PAGE_SIDE,
  PAGE_SIDE_TIP,
  SIDE_ITEM,
  SIDE_LABEL,
  TOOLTIP,
  TOOLTIP_BOTTOM,
  TOOLTIP_TOP,
} from "./hooks.js";

// how long a tip stays after the pointer left, for it to be reached
const GRACE = 300;
// the distance between the trigger and the tip, and between an item of the side and its tip
const GAP = 6;
const SIDE_GAP = 8;

const OWN = `[data-${TOOLTIP}]`;
const SIDE = `[data-${PAGE_SIDE}]`;
const SIDE_TIP = `[data-${PAGE_SIDE_TIP}]`;
const WRAPPER = `${OWN}, ${SIDE} [data-${SIDE_ITEM}]`;

const hovered = new WeakSet();
const dismissed = new WeakSet();
const timers = new WeakMap();
// the open tips, each with the wrapper it is shown for (the tip of a side is shared by its items),
// for them to follow the page when it scrolls
const shown = new Map();

const tipOf = (wrapper) =>
  wrapper.matches(OWN)
    ? wrapper.querySelector(":scope > [role=tooltip]")
    : (wrapper.closest(SIDE)?.querySelector(SIDE_TIP) ?? null);
const isOpen = (tip) => tip?.matches(":popover-open") ?? false;
const shownFor = (wrapper, tip) => isOpen(tip) && shown.get(tip) === wrapper;
const wanted = (wrapper) => hovered.has(wrapper) || wrapper.contains(document.activeElement);
// the tip of a side is outside the item it is shown for
const partOf = (wrapper, node) =>
  wrapper.contains(node) || (tipOf(wrapper)?.contains(node) ?? false);
// what the tip of a side says: the label of the item
const labelOf = (wrapper) =>
  wrapper.querySelector(`[data-${SIDE_LABEL}]`)?.textContent.trim() ?? "";

const position = (wrapper, tip) => {
  if (!wrapper.matches(OWN)) {
    place(tip, wrapper, { gap: SIDE_GAP, side: ANCHOR_END });
    return;
  }
  const side =
    wrapper.getAttribute(`data-${TOOLTIP}`) === TOOLTIP_BOTTOM ? TOOLTIP_BOTTOM : TOOLTIP_TOP;
  place(tip, wrapper, { gap: GAP, side });
};

// a tip goes, through the tip itself: its wrapper may have left the page
const close = (tip) => {
  if (isOpen(tip)) {
    tip.hidePopover();
  }
  reset(tip);
  shown.delete(tip);
};

// a tip whose wrapper a swap or a script removed is closed, not kept until the next scroll
const forget = () => {
  for (const [tip, wrapper] of shown) {
    if (!(wrapper.isConnected && isOpen(tip))) {
      close(tip);
    }
  }
};

const show = (wrapper) => {
  forget();
  clearTimeout(timers.get(wrapper));
  const tip = tipOf(wrapper);
  if (!tip || dismissed.has(wrapper) || shownFor(wrapper, tip)) {
    return;
  }
  const ofSide = !wrapper.matches(OWN);
  const label = ofSide ? labelOf(wrapper) : null;
  if (label === "") {
    return;
  }
  // the tip of a side moves from the item it was shown for to this one
  if (isOpen(tip)) {
    close(tip);
  }
  if (ofSide) {
    tip.textContent = label;
  }
  tip.showPopover();
  // base.css shows the tip of a side only while it is collapsed, from 900px: under it the side is
  // the drawer, whose labels are shown, and a tip left open there would take the Escape which
  // closes the drawer
  if (ofSide && !tip.checkVisibility()) {
    tip.hidePopover();
    return;
  }
  shown.set(tip, wrapper);
  position(wrapper, tip);
};

// the tip shown for the wrapper, if it still is: one shown for another wrapper by now is left to it
const hide = (wrapper) => {
  for (const [tip, owner] of shown) {
    if (owner === wrapper) {
      close(tip);
    }
  }
};

// once neither the pointer nor the focus is on it, or it left the page, the tip goes and may be
// shown again
const settle = (wrapper) => {
  if (wrapper.isConnected && wanted(wrapper)) {
    return;
  }
  hide(wrapper);
  dismissed.delete(wrapper);
};

const later = (wrapper, delay) => {
  clearTimeout(timers.get(wrapper));
  timers.set(
    wrapper,
    setTimeout(() => settle(wrapper), delay),
  );
};

// the wrapper of the target, or the item a tip of a side under the pointer is shown for
const wrapperOf = (event) => {
  const wrapper = event.target.closest?.(WRAPPER);
  if (wrapper) {
    return wrapper;
  }
  const tip = event.target.closest?.(SIDE_TIP);
  return tip ? (shown.get(tip) ?? null) : null;
};

const onPointerOver = (event) => {
  const wrapper = wrapperOf(event);
  if (wrapper) {
    hovered.add(wrapper);
    show(wrapper);
  }
};

const onPointerOut = (event) => {
  const wrapper = wrapperOf(event);
  // from one part of the wrapper to another it has not been left
  if (wrapper && !partOf(wrapper, event.relatedTarget)) {
    hovered.delete(wrapper);
    later(wrapper, GRACE);
  }
};

const onFocusIn = (event) => {
  const wrapper = wrapperOf(event);
  if (wrapper) {
    show(wrapper);
  }
};

// the focus lands only after "focusout", so it is looked at once that has settled
const onFocusOut = (event) => {
  const wrapper = wrapperOf(event);
  if (wrapper) {
    later(wrapper, 0);
  }
};

const onKeyDown = (event) => {
  if (
    event.key !== "Escape" ||
    event.defaultPrevented ||
    composing(event) ||
    event.altKey ||
    event.ctrlKey ||
    event.metaKey ||
    event.shiftKey
  ) {
    return;
  }
  // only a tip which was seen is dismissed and takes the key: not the one of a side which was
  // expanded meanwhile, which base.css does not show, and which is closed all the same
  let seen = false;
  for (const [tip, wrapper] of shown) {
    if (isOpen(tip) && tip.checkVisibility()) {
      dismissed.add(wrapper);
      seen = true;
    }
    close(tip);
  }
  if (seen) {
    event.preventDefault();
    event.stopPropagation();
  }
};

// a tip in the top layer is fixed to the viewport, so it is placed again when the page scrolls
const follow = perFrame(() => {
  forget();
  for (const [tip, wrapper] of shown) {
    position(wrapper, tip);
  }
});

export const install = () => {
  // in the capture phase, ahead of the handlers of a dialog or a popover around the tooltip
  document.addEventListener("keydown", onKeyDown, true);
  document.addEventListener("pointerover", onPointerOver);
  document.addEventListener("pointerout", onPointerOut);
  document.addEventListener("focusin", onFocusIn);
  document.addEventListener("focusout", onFocusOut);
  document.addEventListener("scroll", follow, { capture: true, passive: true });
  onContent(forget);
};
