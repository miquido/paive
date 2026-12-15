// the collapse of the side column of a page (PAGE_SIDE_TOGGLE, paive.pages.SideCollapse): the
// button at the top of the side collapses and expands it. The choice is kept in the local storage
// of the browser, the one key for every page of the origin, and applied to every side with the
// button when the page loads and when a swap brings one in (a boosted navigation swaps the body).
// A side without the button is never collapsed. A storage which refuses (a private window, storage
// turned off) keeps nothing: the button still works on the page, and the next page is expanded.
// base.css lays the collapsed side out from 900px, and the tip of a collapsed item is tooltip.js's.

import { PAGE_SIDE, PAGE_SIDE_COLLAPSED, PAGE_SIDE_STORED, PAGE_SIDE_TOGGLE } from "./hooks.js";

const SIDE = `[data-${PAGE_SIDE}]`;
const TOGGLE = `[data-${PAGE_SIDE_TOGGLE}]`;
// what the storage holds while the side is collapsed; expanded, the key is removed
const COLLAPSED = "1";

const stored = () => {
  try {
    return localStorage.getItem(PAGE_SIDE_STORED) === COLLAPSED;
  } catch {
    return false;
  }
};

const store = (collapsed) => {
  try {
    if (collapsed) {
      localStorage.setItem(PAGE_SIDE_STORED, COLLAPSED);
    } else {
      localStorage.removeItem(PAGE_SIDE_STORED);
    }
  } catch {
    // without persistence: the side keeps the state on this page only
  }
};

const apply = (toggle, collapsed) => {
  toggle.closest(SIDE)?.toggleAttribute(`data-${PAGE_SIDE_COLLAPSED}`, collapsed);
  toggle.setAttribute("aria-expanded", String(!collapsed));
};

const onClick = (event) => {
  const toggle = event.target.closest?.(TOGGLE);
  if (!toggle) {
    return;
  }
  const collapsed = !toggle.closest(SIDE)?.hasAttribute(`data-${PAGE_SIDE_COLLAPSED}`);
  store(collapsed);
  apply(toggle, collapsed);
};

// the buttons in the page as it loads, and in the content a swap brought in
const sync = (root) => {
  const toggles = [...(root.querySelectorAll?.(TOGGLE) ?? [])];
  if (root.matches?.(TOGGLE)) {
    toggles.push(root);
  }
  if (toggles.length === 0) {
    return;
  }
  const collapsed = stored();
  for (const toggle of toggles) {
    apply(toggle, collapsed);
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
  document.addEventListener("click", onClick);
  document.addEventListener("htmx:after:settle", onSettle);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => sync(document), { once: true });
  } else {
    sync(document);
  }
};
