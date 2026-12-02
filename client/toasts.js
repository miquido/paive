// the button of a toast which stays (TOAST_DISMISS in components/_toasts.py) removes it - the focus
// moves first, so it is not lost with the toast: to the next dismiss button, else to the element
// which had it before the toast appeared when that is still in the page, else to the main. That
// element is the last one focused outside the toast region, which a "focusin" listener tracks;
// the region is the container of the toasts (REGION, "data-toast-region"; a status toast sits one
// level deeper, in its polite child), else the parent of the toast. A toast is found by its
// "data-toast" (TOAST), whatever its role; one which stays has a dismiss button.
import { focusMain } from "./dom.js";

const NOTICE = "[data-toast]";
const REGION = "[data-toast-region]";
const DISMISSIBLE = `${NOTICE}:has([data-dismiss-toast])`;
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
  const region = notice?.closest(REGION) ?? notice?.parentElement;
  const others = [...(region?.querySelectorAll("[data-dismiss-toast]") ?? [])];
  const next = others.find((other) => other !== button);
  if (next) {
    next.focus();
  } else if (lastOutside && !notice?.contains(lastOutside)) {
    lastOutside.focus();
  } else {
    focusMain();
  }
};

const onClick = (event) => {
  const button = event.target.closest("[data-dismiss-toast]");
  if (button) {
    const notice = button.closest(NOTICE);
    moveFocus(button, notice);
    notice?.remove();
  }
};

// a status toast fades by CSS (TOAST_FADE in branding.py) and is removed once it has
// gone, so it does not stay invisible in the page; only toasts (TOAST in components/_toasts.py) are
// removed, and only by the end of that animation - another one of the toast (an entrance, a
// transition added by the application) neither removes it nor re-times it
const FADE = "pv-toast-fade";

const onAnimationEnd = (event) => {
  if (event.animationName === FADE && event.target.matches("[data-toast]")) {
    event.target.remove();
  }
};

// the fade lasts 8 seconds by its style; a toast of another duration (the attribute holds the
// milliseconds) is timed here, when the fade begins - by CSSOM, which a style-src without
// 'unsafe-inline' allows, where a style attribute is refused. A duration set on a running
// animation re-times it, so it ends (and the toast is removed) when the duration says.
const onAnimationStart = (event) => {
  const toast = event.target;
  if (event.animationName === FADE && toast instanceof Element && toast.matches("[data-toast]")) {
    const milliseconds = Number(toast.getAttribute("data-toast"));
    if (Number.isFinite(milliseconds) && milliseconds > 0) {
      toast.style.animationDuration = `${milliseconds}ms`;
    }
  }
};

export const install = () => {
  document.addEventListener("focusin", onFocusIn);
  document.addEventListener("click", onClick);
  document.addEventListener("animationend", onAnimationEnd, true);
  document.addEventListener("animationstart", onAnimationStart, true);
};
