// menus (MENU): the browser opens the popover from its invoker, closes it
// on Escape and a click outside and, when the focus was inside, puts it back. What it does not
// do is here - "toggle" and "beforetoggle" do not bubble, so they are listened to while they
// travel down. The entries are found by role, disabled ones included: they stay focusable. Where
// the menu is placed by script is shared with popovers (anchor.js).
import { invokerOf, reset, settle } from "./anchor.js";
import { MENU } from "./hooks.js";

const MENU_PANEL = `[data-${MENU}]`;

const entries = (menu) => [...menu.querySelectorAll("[role=menuitem]")];
const firstEntry = (menu) => {
  const all = entries(menu);
  return all.find((entry) => entry.getAttribute("aria-disabled") !== "true") ?? all[0];
};
const lastEntry = (menu) => {
  const all = entries(menu);
  return all.findLast((entry) => entry.getAttribute("aria-disabled") !== "true") ?? all.at(-1);
};

// opening is idempotent: a popover which is open is not toggled shut by the next press.
// ArrowDown focuses the first enabled entry, ArrowUp (the optional part of the pattern) the
// last one. The menu is opened by a click on its invoker, and the focus is given once "toggle"
// arrives: which entry was asked for is noted on the menu by "beforetoggle", which comes
// synchronously from the click, from the "intent" held only while the click runs
let intent = null;
const wantsLast = new WeakSet();

const open = (invoker, last) => {
  const menu = document.getElementById(invoker.getAttribute("commandfor"));
  if (!menu) {
    return;
  }
  if (menu.matches(":popover-open")) {
    (last ? lastEntry(menu) : firstEntry(menu))?.focus();
  } else {
    intent = last ? menu : null;
    invoker.click();
    intent = null;
  }
};

const onBeforeToggle = (event) => {
  const menu = event.target;
  if (!menu.matches?.(MENU_PANEL)) {
    return;
  }
  const invoker = invokerOf(menu);
  // synchronous with the opening, so a key pressed before "toggle" arrives sees it open
  invoker?.setAttribute("aria-expanded", String(event.newState === "open"));
  if (event.newState === "closed") {
    reset(menu);
    // the focus goes first, so it is not lost with the list
    if (menu.contains(document.activeElement)) {
      invoker?.focus();
    }
  } else {
    // a placement of an earlier opening is not the one of this
    reset(menu);
    if (intent === menu) {
      wantsLast.add(menu);
    }
  }
};

const onToggle = (event) => {
  const menu = event.target;
  if (!menu.matches?.(MENU_PANEL)) {
    return;
  }
  const invoker = invokerOf(menu);
  const opened = event.newState === "open";
  invoker?.setAttribute("aria-expanded", String(opened));
  if (opened) {
    if (invoker) {
      settle(menu, invoker, menu.getAttribute(`data-${MENU}`));
    }
    (wantsLast.delete(menu) ? lastEntry(menu) : firstEntry(menu))?.focus();
  }
};

const onClick = (event) => {
  const entry = event.target.closest("[role=menuitem]");
  const menu = entry?.closest(MENU_PANEL);
  if (!menu) {
    return;
  }
  if (entry.getAttribute("aria-disabled") === "true") {
    event.preventDefault();
  } else {
    menu.hidePopover();
  }
};

const target = (event, all) => {
  const index = all.indexOf(document.activeElement);
  if (event.key === "ArrowDown") {
    return all[(index + 1) % all.length];
  }
  if (event.key === "ArrowUp") {
    return all[(index - 1 + all.length) % all.length];
  }
  if (event.key === "Home") {
    return all[0];
  }
  if (event.key === "End") {
    return all.at(-1);
  }
};

const onKeyDown = (event) => {
  if (event.altKey || event.ctrlKey || event.metaKey) {
    return;
  }
  const invoker = event.target.closest?.("[aria-haspopup=menu]");
  if (invoker && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
    event.preventDefault();
    open(invoker, event.key === "ArrowUp");
    return;
  }
  const menu = event.target.closest?.(MENU_PANEL);
  if (!menu) {
    return;
  }
  if (event.key === "Tab") {
    // the focus goes to the invoker and the key moves on from there
    menu.hidePopover();
    return;
  }
  const next = target(event, entries(menu));
  if (next) {
    event.preventDefault();
    next.focus();
  }
};

export const install = () => {
  document.addEventListener("beforetoggle", onBeforeToggle, true);
  document.addEventListener("toggle", onToggle, true);
  document.addEventListener("click", onClick);
  document.addEventListener("keydown", onKeyDown);
};
