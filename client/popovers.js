// popovers (POPOVER in components/_overlays.py): the browser opens the panel from its button,
// closes it on Escape and a click outside and puts the focus back. What is left to do is the
// placement of the panel in a browser which cannot do it (anchor.js), "aria-expanded" on its
// buttons, which Chromium does not derive from "popovertarget", and the focus: a panel is a
// dialog, so on opening the focus moves into it. "toggle" and "beforetoggle" do not bubble, so
// they are listened to while they travel down. Unlike a menu, the panel is not a list of entries
// and has no keys of its own.

import { invokersOf, reset, settle } from "./anchor.js";
import { FOCUSABLE } from "./dom.js";

const PANEL = "[data-popover]";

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
  if (!panel.matches?.(PANEL)) {
    return;
  }
  const open = event.newState === "open";
  expanded(invokersOf(panel), open);
  // a placement of an earlier opening is not the one of this, and a closed panel keeps none
  reset(panel);
};

// the first control of the panel, or the panel itself when it has none, which a script may focus
const focusInto = (panel) => {
  if (panel.contains(document.activeElement)) {
    return;
  }
  const first = panel.querySelector(FOCUSABLE);
  if (first) {
    first.focus();
    return;
  }
  if (!panel.hasAttribute("tabindex")) {
    panel.tabIndex = -1;
  }
  panel.focus();
};

const onToggle = (event) => {
  const panel = event.target;
  if (!panel.matches?.(PANEL)) {
    return;
  }
  const open = event.newState === "open";
  const invokers = invokersOf(panel);
  expanded(invokers, open);
  if (!open) {
    return;
  }
  const [invoker] = invokers;
  if (invoker) {
    settle(panel, invoker, panel.dataset.popover);
  }
  focusInto(panel);
};

// the panels which are in the page before any toggle, and those a swap brings in, are closed
const sync = (root) => {
  const panels = [...(root.querySelectorAll?.(PANEL) ?? [])];
  if (root.matches?.(PANEL)) {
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
