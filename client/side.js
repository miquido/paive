// the collapse of the side column of a page (PAGE_SIDE_TOGGLE, paive.pages.SideCollapse): the
// button at the top of the side collapses and expands it. The choice is kept in the local storage
// of the browser, the one key for every page of the origin, and applied to every side with the
// button as the parser puts it in and when a swap brings one in (a boosted navigation swaps the
// body). Only a press of the button moves the column (PAGE_SIDE_TOGGLED): a page which applies the
// stored state shows the side as it is at once.
// A side without the button is never collapsed. A storage which refuses (a private window, storage
// turned off) keeps nothing: the button still works on the page, and the next page is expanded.
// base.css lays the collapsed side out from 900px, and the tip of a collapsed item is tooltip.js's.
// What the collapsed column clips (anything of the side which is not an item, a group title, the
// button or the tip) is inert while it is collapsed from 900px, so the keyboard does not reach
// what cannot be seen: the side is walked from the top, an element which holds no item and no title
// is inert, one which holds some is walked in turn and is itself never inert, an item and a title
// are left whole. What the walk makes inert is marked PAGE_SIDE_CLIPPED, and each walk first lifts
// the inert of what it marked, so it never lifts an inert of the application and nothing stays
// inert once the side is expanded or the window narrower than 900px. The walk runs as the state is
// applied, as a swap brings content into the side and as the window crosses 900px.

import {
  PAGE_SIDE,
  PAGE_SIDE_CLIPPED,
  PAGE_SIDE_COLLAPSED,
  PAGE_SIDE_STORED,
  PAGE_SIDE_TIP,
  PAGE_SIDE_TOGGLE,
  PAGE_SIDE_TOGGLED,
  SIDE_ITEM,
  SIDE_TITLE,
} from "./hooks.js";

const SIDE = `[data-${PAGE_SIDE}]`;
const TOGGLE = `[data-${PAGE_SIDE_TOGGLE}]`;
// what a collapsed side shows (the button is an item too); the tip is shown over the page
const SHOWN = `[data-${SIDE_ITEM}], [data-${SIDE_TITLE}]`;
const KEPT = `${SHOWN}, [data-${PAGE_SIDE_TIP}]`;
const CLIPPED = `[data-${PAGE_SIDE_CLIPPED}]`;
// where base.css lays the collapsed side out; under it the side is the drawer, shown whole
const COLUMN = "(min-width: 900px)";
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

const clip = (element) => {
  for (const child of element.children) {
    if (child.matches(KEPT)) {
      continue;
    }
    if (child.querySelector(SHOWN) !== null) {
      clip(child);
    } else if (!child.hasAttribute("inert")) {
      child.setAttribute("inert", "");
      child.setAttribute(`data-${PAGE_SIDE_CLIPPED}`, "");
    }
  }
};

const mark = (side) => {
  for (const element of side.querySelectorAll(CLIPPED)) {
    element.removeAttribute("inert");
    element.removeAttribute(`data-${PAGE_SIDE_CLIPPED}`);
  }
  if (side.hasAttribute(`data-${PAGE_SIDE_COLLAPSED}`) && globalThis.matchMedia(COLUMN).matches) {
    clip(side);
  }
};

const apply = (toggle, collapsed) => {
  const side = toggle.closest(SIDE);
  side?.toggleAttribute(`data-${PAGE_SIDE_COLLAPSED}`, collapsed);
  toggle.setAttribute("aria-expanded", String(!collapsed));
  if (side) {
    mark(side);
  }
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
      // content swapped into a side, beside its button
      const side = node.parentElement?.closest(SIDE);
      if (side) {
        mark(side);
      }
    }
  }
};

const onColumnChange = () => {
  for (const side of document.querySelectorAll(SIDE)) {
    mark(side);
  }
};

export const install = () => {
  document.addEventListener("click", onClick);
  document.addEventListener("htmx:after:settle", onSettle);
  globalThis.matchMedia(COLUMN).addEventListener("change", onColumnChange);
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
