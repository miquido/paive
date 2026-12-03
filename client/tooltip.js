// tooltips (TOOLTIP): the tip is a manual popover inside the wrapper, so
// it is in the top layer - no ancestor clips it or covers it. It is shown here, while the pointer
// is over the wrapper (the tip is a part of it, so the pointer can travel to the tip: WCAG 1.4.13)
// or the focus is within it, and hidden shortly after both are gone; the wait lets the pointer cross
// the gap between the trigger and the tip. A manual popover has no implicit anchor, so the tip is
// placed by script (anchor.js), on the side the wrapper names, which is "top" or "bottom".
// Escape hides it without moving the focus, until the pointer and the focus have both left; the
// key is taken only when a tip was open, so a dialog or a popover around the tooltip stays open
// on this Escape, and is not swallowed otherwise.
import { perFrame, place, reset } from "./anchor.js";
import { TOOLTIP } from "./hooks.js";

// the key code of a key which an input method editor takes while it composes
const IME_KEY_CODE = 229;
// how long a tip stays after the pointer left, for it to be reached
const GRACE = 300;
// the distance between the trigger and the tip
const GAP = 6;

const WRAPPER = `[data-${TOOLTIP}]`;

const hovered = new WeakSet();
const dismissed = new WeakSet();
const timers = new WeakMap();
// the wrappers whose tip is open, for it to follow the page when it scrolls
const opened = new Set();

const tipOf = (wrapper) => wrapper.querySelector(":scope > [role=tooltip]");
const isOpen = (tip) => tip?.matches(":popover-open") ?? false;
const wanted = (wrapper) => hovered.has(wrapper) || wrapper.contains(document.activeElement);

const position = (wrapper, tip) => {
  const side = wrapper.getAttribute(`data-${TOOLTIP}`) === "bottom" ? "bottom" : "top";
  place(tip, wrapper, { gap: GAP, side });
};

// a wrapper which a swap removed is not kept until the next scroll
const forget = () => {
  for (const wrapper of opened) {
    if (!wrapper.isConnected) {
      opened.delete(wrapper);
    }
  }
};

const show = (wrapper) => {
  forget();
  clearTimeout(timers.get(wrapper));
  const tip = tipOf(wrapper);
  if (!tip || dismissed.has(wrapper) || isOpen(tip)) {
    return;
  }
  tip.showPopover();
  opened.add(wrapper);
  position(wrapper, tip);
};

const hide = (wrapper) => {
  const tip = tipOf(wrapper);
  if (isOpen(tip)) {
    tip.hidePopover();
  }
  if (tip) {
    reset(tip);
  }
  opened.delete(wrapper);
};

// once neither the pointer nor the focus is on it, the tip goes and may be shown again
const settle = (wrapper) => {
  if (!wrapper.isConnected || wanted(wrapper)) {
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

const wrapperOf = (event) => event.target.closest?.(WRAPPER) ?? null;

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
  if (wrapper && !wrapper.contains(event.relatedTarget)) {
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
    event.isComposing ||
    event.keyCode === IME_KEY_CODE ||
    event.altKey ||
    event.ctrlKey ||
    event.metaKey ||
    event.shiftKey
  ) {
    return;
  }
  let hidden = false;
  for (const wrapper of document.querySelectorAll(WRAPPER)) {
    if (isOpen(tipOf(wrapper))) {
      dismissed.add(wrapper);
      hide(wrapper);
      hidden = true;
    }
  }
  if (hidden) {
    event.preventDefault();
    event.stopPropagation();
  }
};

// a tip in the top layer is fixed to the viewport, so it is placed again when the page scrolls
const follow = perFrame(() => {
  for (const wrapper of opened) {
    const tip = tipOf(wrapper);
    if (wrapper.isConnected && isOpen(tip)) {
      position(wrapper, tip);
    } else {
      opened.delete(wrapper);
    }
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
};
