// the collapse of the side column of a page (PAGE_SIDE_TOGGLE, paive.pages.SideCollapse): the
// button at the top of the side collapses and expands it. The choice is kept in the local storage
// of the browser, the one key for every page of the origin, and applied to every side with the
// button as the parser puts it in and when a swap brings one in (a boosted navigation swaps the
// body). Only a press of the button moves the column (PAGE_SIDE_TOGGLED): a page which applies the
// stored state shows the side as it is at once.
// A side without the button is never collapsed. A storage which refuses (a private window, storage
// turned off) keeps nothing: the button still works on the page, and the next page is expanded.
// base.css lays the collapsed side out from 900px, and the tip of a collapsed item is tooltip.js's.

import {
  PAGE_SIDE,
  PAGE_SIDE_COLLAPSED,
  PAGE_SIDE_STORED,
  PAGE_SIDE_TOGGLE,
  PAGE_SIDE_TOGGLED,
} from "./hooks.js";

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
  const side = toggle.closest(SIDE);
  const collapsed = !side?.hasAttribute(`data-${PAGE_SIDE_COLLAPSED}`);
  store(collapsed);
  side?.setAttribute(`data-${PAGE_SIDE_TOGGLED}`, "");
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
  if (document.readyState !== "loading") {
    sync(document);
    return;
  }
  // the script runs in the head, before the body is parsed: each button is set as the parser puts
  // it in, before the browser draws the side, rather than once the whole page is parsed
  const parsed = new MutationObserver((records) => {
    for (const record of records) {
      for (const node of record.addedNodes) {
        sync(node);
      }
    }
  });
  parsed.observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener(
    "DOMContentLoaded",
    () => {
      parsed.disconnect();
      sync(document);
    },
    { once: true },
  );
};
