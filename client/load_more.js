// a button which loads more of a list (LOAD_MORE) is replaced by the
// answer, so the focus it held would be lost: it moves to the first item the answer brought.
import { FOCUSABLE, focusMain } from "./dom.js";
import { LOAD_MORE } from "./hooks.js";

const onBefore = (event) => {
  const { ctx } = event.detail;
  const source = ctx.sourceElement;
  if (source instanceof Element && source.matches(`[data-${LOAD_MORE}]`)) {
    // the button sits in a wrapper (div, li or tr - the one the request replaces), and it is the
    // wrapper's place in the list that is kept, the items of the answer come in it
    const wrapper = source.closest("li, tr, div");
    ctx.pvMoreFocus =
      wrapper && source.contains(document.activeElement)
        ? { before: wrapper.previousElementSibling, parent: wrapper.parentElement }
        : null;
  }
};

const onAfterSwap = (event) => {
  const more = event.detail.ctx?.pvMoreFocus;
  const active = document.activeElement;
  if (!more || (active && active !== document.body)) {
    return;
  }
  const first = more.before ? more.before.nextElementSibling : more.parent?.firstElementChild;
  if (!first) {
    focusMain();
    return;
  }
  const control = first.matches(FOCUSABLE) ? first : first.querySelector(FOCUSABLE);
  if (control) {
    control.focus();
  } else {
    first.tabIndex = -1;
    first.focus();
  }
};

export const install = () => {
  document.addEventListener("htmx:before:request", onBefore);
  document.addEventListener("htmx:after:swap", onAfterSwap);
};
