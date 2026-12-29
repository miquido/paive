// popovers (POPOVER): the browser opens the panel from its button,
// closes it on Escape and a click outside and puts the focus back. What is left to do is the
// placement of the panel in a browser which cannot do it (anchor.js), "aria-expanded" on its
// buttons, which Chromium does not derive from "popovertarget", and the focus: a panel is a
// dialog, so on opening the focus moves into it. "toggle" and "beforetoggle" do not bubble, so
// they are listened to while they travel down. Unlike a menu, the panel is not a list of entries
// and has no keys of its own. The side column of a page (paive.pages.page, side=) is a popover
// too and gets the same "aria-expanded" and focus, but no placement: base.css lays it out.

import { invokersOf, reset, settle } from "./anchor.js";
import { FOCUSABLE, focused, focusScripted, isHidden } from "./dom.js";
import { PAGE_SIDE, POPOVER } from "./hooks.js";

const PANEL = `[data-${POPOVER}]`;
const SIDE = `[data-${PAGE_SIDE}]`;
const PANELS = `${PANEL}, ${SIDE}`;
const EXPANDED = ":is([commandfor], [popovertarget])[aria-expanded=true]";

const expanded = (invokers, open) => {
  for (const invoker of invokers) {
    invoker.setAttribute("aria-expanded", String(open));
  }
};

// every button of the page by the panel it names, found in one pass for all the panels of a sync
const invokersById = () => {
  const index = new Map();
  for (const invoker of document.querySelectorAll("[commandfor], [popovertarget]")) {
    for (const id of new Set([
      invoker.getAttribute("commandfor"),
      invoker.getAttribute("popovertarget"),
    ])) {
      if (id !== null) {
        index.set(id, [...(index.get(id) ?? []), invoker]);
      }
    }
  }
  return index;
};

const onBeforeToggle = (event) => {
  const panel = event.target;
  // an opening which another module refused (calendar.js) changes nothing
  if (!panel.matches?.(PANELS) || event.defaultPrevented) {
    return;
  }
  const open = event.newState === "open";
  expanded(invokersOf(panel), open);
  if (panel.matches(SIDE)) {
    return;
  }
  // a placement of an earlier opening is not the one of this, and a closed panel keeps none
  reset(panel);
};

// the first control of the panel the user can see (the drawer of a side does not show the button
// which collapses the column), or the panel itself when it has none, which a script may focus
const focusInto = (panel) => {
  if (panel.contains(document.activeElement)) {
    return;
  }
  const first = [...panel.querySelectorAll(FOCUSABLE)].find((element) => !isHidden(element));
  if (first) {
    first.focus();
    return;
  }
  focusScripted(panel);
};

// a closed panel gives the focus back to its button where the focus was left nowhere (the body)
// or in the panel, as after a dismiss by a click outside it. A focus moved elsewhere (a click on
// another control) is kept
const giveBack = (panel, invoker) => {
  const active = focused();
  if (invoker && (active === null || panel.contains(active))) {
    invoker.focus();
  }
};

// WebKit closes every popover as a modal dialog opens and tells of none, only of the dialog: the
// buttons of those which are closed say so, the ones of menus and calendars too
const onDialogOpen = () => {
  for (const invoker of document.querySelectorAll(EXPANDED)) {
    const id = invoker.getAttribute("popovertarget") ?? invoker.getAttribute("commandfor");
    if (document.getElementById(id)?.matches("[popover]:not(:popover-open)")) {
      expanded([invoker], false);
    }
  }
};

const onToggle = (event) => {
  const panel = event.target;
  if (panel.localName === "dialog" && event.newState === "open") {
    onDialogOpen();
  }
  if (!panel.matches?.(PANELS)) {
    return;
  }
  const open = event.newState === "open";
  const invokers = invokersOf(panel);
  expanded(invokers, open);
  const [invoker] = invokers;
  if (!open) {
    giveBack(panel, invoker);
    return;
  }
  if (invoker && panel.matches(PANEL)) {
    settle(panel, invoker, panel.getAttribute(`data-${POPOVER}`));
  }
  focusInto(panel);
};

// the panels which are in the page before any toggle, and those a swap brings in, are closed
const sync = (root) => {
  const panels = [...(root.querySelectorAll?.(PANELS) ?? [])];
  if (root.matches?.(PANELS)) {
    panels.push(root);
  }
  if (panels.length === 0) {
    return;
  }
  const index = invokersById();
  for (const panel of panels) {
    expanded(index.get(panel.id) ?? [], panel.matches(":popover-open"));
  }
};

const onSettle = (event) => {
  for (const node of event.detail.newContent ?? []) {
    if (node instanceof Element) {
      sync(node);
    }
  }
};

export const install = () => {
  document.addEventListener("beforetoggle", onBeforeToggle, true);
  document.addEventListener("toggle", onToggle, true);
  document.addEventListener("htmx:after:settle", onSettle);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => sync(document), { once: true });
  } else {
    sync(document);
  }
};
