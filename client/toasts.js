// the button of a toast which stays (TOAST_DISMISS in _hooks.py) removes it - the focus
// moves first, so it is not lost with the toast: to the next dismiss button, else to the element
// which had it before the toast appeared when that is still in the page, else to the main. That
// element is the last one focused outside the toast region, which a "focusin" listener tracks;
// the region is the container of the toasts (TOAST_REGION; a status toast sits one level deeper, in
// its polite child), else the parent of the toast. A toast is found by its TOAST attribute,
// whatever its role; one which stays has a dismiss button.
import { focusMain, focusScripted, isHidden } from "./dom.js";
import { TOAST, TOAST_DISMISS, TOAST_FADE, TOAST_REGION } from "./hooks.js";

export const NOTICE = `[data-${TOAST}]`;
export const REGION = `[data-${TOAST_REGION}]`;
const DISMISS = `[data-${TOAST_DISMISS}]`;
const DISMISSIBLE = `${NOTICE}:has(${DISMISS})`;
export const MODAL = "dialog:modal";
let lastOutside = null;

const onFocusIn = (event) => {
  const { target } = event;
  if (target instanceof Element && !target.closest(DISMISSIBLE)) {
    lastOutside = target;
  }
};

const hadFocus = (notice) => {
  // on the body the focus is where Safari leaves it after a click on a button
  const active = document.activeElement;
  return (notice?.contains(active) ?? false) || !active || active === document.body;
};

const moveFocus = (button, notice) => {
  // a focus which is somewhere else in the page stays there
  if (!hadFocus(notice)) {
    return;
  }
  if (lastOutside && !lastOutside.isConnected) {
    lastOutside = null;
  }
  // what is behind an open dialog cannot take the focus
  const dialog = notice?.closest(MODAL) ?? null;
  const reachable = !dialog || (dialog.contains(lastOutside) && !isHidden(lastOutside));
  const region = notice?.closest(REGION) ?? notice?.parentElement;
  const others = [...(region?.querySelectorAll(DISMISS) ?? [])];
  const next = others.find((other) => other !== button);
  if (next) {
    next.focus();
  } else if (lastOutside && reachable && !notice?.contains(lastOutside)) {
    lastOutside.focus();
  } else if (dialog) {
    focusScripted(dialog, { temporary: true });
  } else {
    focusMain();
  }
};

const onClick = (event) => {
  const button = event.target.closest(DISMISS);
  if (button) {
    const notice = button.closest(NOTICE);
    moveFocus(button, notice);
    notice?.remove();
  }
};

// a status toast fades by CSS (TOAST_FADE) and is removed once it has gone, so it does not stay
// invisible in the page; only toasts are removed, and only by the end of that animation - another
// one of the toast (an entrance, a transition added by the application) neither removes it nor
// re-times it

const onAnimationEnd = (event) => {
  if (event.animationName === TOAST_FADE && event.target.matches(NOTICE)) {
    event.target.remove();
  }
};

// the fade lasts 8 seconds by its style; a toast of another duration (the attribute holds the
// milliseconds) is timed here, when the fade begins, on the animation of the fade alone: the
// entrance after it in the list keeps its own time, and no style is written (a style-src without
// 'unsafe-inline' refuses a style attribute). A duration set on a running animation re-times it, so
// it ends (and the toast is removed) when the duration says.
export const retime = (toast) => {
  const milliseconds = Number(toast.getAttribute(`data-${TOAST}`));
  if (!(Number.isFinite(milliseconds) && milliseconds > 0)) {
    return;
  }
  for (const animation of toast.getAnimations()) {
    if (animation.animationName === TOAST_FADE) {
      animation.effect?.updateTiming({ duration: milliseconds });
    }
  }
};

const onAnimationStart = ({ animationName, target }) => {
  if (animationName === TOAST_FADE && target instanceof Element && target.matches(NOTICE)) {
    retime(target);
  }
};

export const install = () => {
  document.addEventListener("focusin", onFocusIn);
  document.addEventListener("click", onClick);
  document.addEventListener("animationend", onAnimationEnd, true);
  document.addEventListener("animationstart", onAnimationStart, true);
};
