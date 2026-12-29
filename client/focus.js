// htmx puts the focus back after a swap only on an element with the id of the one which had it;
// a swap which replaces the focused control with one of another id leaves the focus on the
// body, which a keyboard user loses their place by. So whether the request came from within
// the focus is recorded, and only then, if the focus fell to the body, it goes to the first
// control of what was swapped in. A request which does not come from an element of its own
// (htmx.ajax without a source, HX-Location and boosted navigation use the body) or which swaps
// the body never moves it, and neither does a poll or a background load, as the focus was not
// in their source. Where there is no swapped element to look into, the focus goes to the main, and
// where what was swapped in has no control, to the source of the request while it is in the page,
// else the swap target (or what replaced it). A control which is hidden is never given the focus.
// Only a focus which was in the source or the target when the swap began is looked after.
// The element which asks for the focus by "autofocus" in swapped-in content is not left to the
// browser and htmx: the browser would focus it when it is inserted, and htmx again once the swap
// settled, either of them taking the focus from what the user (or a script) focused in between. So
// the attribute is taken off the content before it goes in (AUTOFOCUS marks the element instead),
// and the first marked element takes the focus once, when the swap settled - always, as the native
// attribute does, whether or not the focus was in the source of the request. A page which is
// answered whole keeps its native "autofocus".
// This module alone writes that record; the button which loads more (load_more.js) has its own
// rule for the focus, so it is left out here.
// WebKit (Safari) does not focus a control on a mouse click, so the focus would be on the body when
// the request begins, and neither this module nor a closing dialog or popover (which gives the focus
// back to what had it) would find anything to work with. So a click of the user on a control which
// is not focused moves the focus to it by script, as the other browsers do; it shows no ring, as
// :focus-visible stays false after a pointer click. A click by script is left alone.
import { FOCUSABLE, focusMain, focusScripted, isHidden } from "./dom.js";
import { AUTOFOCUS, LOAD_MORE } from "./hooks.js";
import { revealsFocused } from "./password.js";

// registered first by install(): it runs before the capture listener of selection.js, which stops
// the click of a control which is aria-disabled, so install() of this module precedes it in index.js
const onClick = (event) => {
  if (!(event.isTrusted && event.target instanceof Element)) {
    return;
  }
  const control = event.target.closest(FOCUSABLE);
  if (control && !control.contains(document.activeElement) && !revealsFocused(control)) {
    control.focus({ preventScroll: true });
  }
};

const onBefore = (event) => {
  const { ctx } = event.detail;
  const source = ctx.sourceElement;
  // after the swap the source of the request is the target, when the source was swapped away
  ctx.pvSourceId = source instanceof Element ? source.id : "";
  ctx.pvSourceHadFocus =
    source instanceof Element &&
    source !== document.body &&
    !source.matches(`[data-${LOAD_MORE}]`) &&
    source.contains(document.activeElement);
};

// htmx 4 sends "htmx:after:swap" to the source element of the request (to the swapped target
// when the source was swapped away) - never to the new content, which an outerHTML swap of the
// source itself (editable, edit_form) leaves nowhere to be found from there. The content which
// went in is told by "htmx:after:settle" ("newContent", of every task of the swap), so the main
// task's is kept on the context for the event after the swap. The tasks are mapped to their
// context before the swap, as the settle event carries only the task. An answer which places its
// parts by itself (update: one partial for each, no main swap) has the new content of its partials
// treated as the main swap's is: where the focus was, what takes it and the invalid field it goes
// to are the same, whichever way the answer placed the content.
const taskContext = new WeakMap();

const holdsFocus = (element) =>
  element instanceof Element &&
  element !== document.body &&
  element.contains(document.activeElement);

const onBeforeSwap = (event) => {
  const { ctx, tasks } = event.detail;
  // the focus is looked for where the swap begins: a user who moved it away while the request
  // was on its way (to the body, by a click on plain text) does not have it taken back
  ctx.pvFocusHeld =
    holdsFocus(ctx.sourceElement) ||
    holdsFocus(ctx.target) ||
    (tasks ?? []).some((task) => task.type === "partial" && holdsFocus(task.target));
  ctx.pvSwapped = [];
  for (const task of tasks ?? []) {
    for (const element of task.fragment?.querySelectorAll?.("[autofocus]") ?? []) {
      element.removeAttribute("autofocus");
      element.setAttribute(`data-${AUTOFOCUS}`, "");
    }
  }
  // with several partials, the content of the one which held the focus is looked at first
  ctx.pvHeldTask = (tasks ?? []).find((task) => task.type === "partial" && holdsFocus(task.target));
  ctx.pvHeld = [];
  for (const task of tasks ?? []) {
    taskContext.set(task, ctx);
  }
};

const onSettle = (event) => {
  const { task, newContent } = event.detail;
  within(
    (newContent ?? []).filter((node) => node instanceof Element),
    `[data-${AUTOFOCUS}]`,
  )?.focus();
  const ctx = taskContext.get(task);
  if (ctx && (task.type === "main" || task.type === "partial")) {
    const swapped = (newContent ?? []).filter((node) => node instanceof Element);
    if (task === ctx.pvHeldTask) {
      ctx.pvHeld = swapped;
    } else {
      // the main swap's first, as it is where the answer was asked to go
      ctx.pvSwapped =
        task.type === "main" ? [...swapped, ...ctx.pvSwapped] : [...ctx.pvSwapped, ...swapped];
    }
  }
};

// the first element of what was swapped in which the selector finds and the user can see: a
// control which is hidden (the native one of a combobox, which the widget replaced) cannot take
// the focus, and the one which stands for it is next in the document
const within = (swapped, selector) => {
  for (const node of swapped) {
    const found = [
      ...(node.matches(selector) ? [node] : []),
      ...node.querySelectorAll(selector),
    ].find((element) => !isHidden(element));
    if (found) {
      return found;
    }
  }
  return null;
};

// what new content gives the focus to by itself: what asks for it first, then a field the answer
// marks invalid
const wanted = (swapped) =>
  within(swapped, `[data-${AUTOFOCUS}]`) ?? within(swapped, "[aria-invalid=true]");

// the first of the elements which can take the focus takes it. By script only: an element which is
// not focusable gets a tabindex until it is left; a disabled one cannot take the focus, so it is not
// given a tabindex either
const focusUsable = (elements) => {
  const element = elements.find(
    (node) =>
      node instanceof Element &&
      node.isConnected &&
      !isHidden(node) &&
      !node.matches(":disabled") &&
      node.getAttribute("aria-disabled") !== "true",
  );
  if (element) {
    focusScripted(element, { temporary: true });
  }
};

// the source of the request, while it is in the page, takes the focus a swap left on the body;
// else the swap target, or, when it was replaced itself, what went in
const focusTarget = (ctx, swapped) => focusUsable([ctx.sourceElement, ctx.target, ...swapped]);

// a control which was replaced by a disabled one of its own id (the Next button on the last page,
// with the focus on it) cannot take the focus back: it goes to the first enabled control beside it
const beside = (ctx) => {
  const same = ctx.pvSourceId ? document.getElementById(ctx.pvSourceId) : null;
  return same?.matches(":disabled")
    ? ([...same.parentElement.querySelectorAll(FOCUSABLE)].find((node) => !isHidden(node)) ?? null)
    : null;
};

const onAfterSwap = (event) => {
  const { ctx } = event.detail;
  const active = document.activeElement;
  if (!(ctx?.pvSourceHadFocus && ctx.pvFocusHeld) || (active && active !== document.body)) {
    return;
  }
  if (ctx.target === document.body) {
    return;
  }
  const swapped = [...(ctx.pvHeld ?? []), ...(ctx.pvSwapped ?? [])];
  if (swapped.length === 0) {
    focusTarget(ctx, swapped);
    if (document.activeElement === document.body || !document.activeElement) {
      focusMain();
    }
    return;
  }
  // what the content wants it for, then what is enabled beside a disabled control which took the
  // place of the source, then the first control
  (wanted(swapped) ?? beside(ctx))?.focus();
  if (document.activeElement === document.body || !document.activeElement) {
    within(swapped, FOCUSABLE)?.focus();
  }
  if (document.activeElement === document.body || !document.activeElement) {
    focusTarget(ctx, swapped);
  }
};

const install = () => {
  document.addEventListener("click", onClick, true);
  document.addEventListener("htmx:before:request", onBefore);
  document.addEventListener("htmx:before:swap", onBeforeSwap);
  document.addEventListener("htmx:after:settle", onSettle);
  document.addEventListener("htmx:after:swap", onAfterSwap);
};

export { focusUsable, install, wanted };
