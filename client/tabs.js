// tabs (TABS): the tab list is marked and its parts found by their
// roles. A click or an arrow key selects a tab - the selection follows the focus, as the pattern
// allows for panels which are at hand - and the panel it shows is sent "pv:show" (SHOW), which
// a lazy panel loads on. Without this script the selected panel is shown and nothing else.
// A panel is a Tab stop (tabindex="0", as the server renders it) only while it holds nothing
// focusable - then it is the one thing the keyboard can reach in it; with a focusable element in
// it the panel gives the stop up (the pattern's advice), as the first Tab from the tab goes into
// the content. Decided once the page is parsed and after a swap which brings content into a panel.
import { FOCUSABLE } from "./dom.js";
import { SHOW, TABS } from "./hooks.js";

const LIST = `[data-${TABS}]`;

const syncPanel = (panel) => {
  if (panel.querySelector(FOCUSABLE)) {
    panel.removeAttribute("tabindex");
  } else {
    panel.setAttribute("tabindex", "0");
  }
};

// what a swap brought in: into a panel (a lazy one is filled) or holding panels
const onSettle = (event) => {
  for (const node of event.detail.newContent ?? []) {
    if (node instanceof Element) {
      const panel = node.closest("[role=tabpanel]");
      if (panel) {
        syncPanel(panel);
      }
      for (const inner of node.querySelectorAll("[role=tabpanel]")) {
        syncPanel(inner);
      }
    }
  }
};

const syncPanels = () => {
  for (const panel of document.querySelectorAll("[role=tabpanel]")) {
    syncPanel(panel);
  }
};

const selectTab = (tab, focus) => {
  const list = tab.closest(LIST);
  if (!list) {
    return;
  }
  const wasSelected = tab.getAttribute("aria-selected") === "true";
  let shown = null;
  for (const other of list.querySelectorAll("[role=tab]")) {
    const selected = other === tab;
    other.setAttribute("aria-selected", String(selected));
    other.tabIndex = selected ? 0 : -1;
    const panel = document.getElementById(other.getAttribute("aria-controls"));
    if (panel) {
      panel.hidden = !selected;
      if (selected) {
        shown = panel;
      }
    }
  }
  if (focus) {
    tab.focus();
  }
  if (!wasSelected) {
    shown?.dispatchEvent(new CustomEvent(SHOW, { bubbles: true }));
  }
};

const onClick = (event) => {
  const tab = event.target.closest("[role=tab]");
  if (tab?.closest(LIST)) {
    selectTab(tab, false);
  }
};

const neighbour = (event, list, tabs, tab) => {
  const index = tabs.indexOf(tab);
  // the arrow of the direction the text runs in goes to the next tab
  const forward = getComputedStyle(list).direction === "rtl" ? "ArrowLeft" : "ArrowRight";
  const backward = forward === "ArrowRight" ? "ArrowLeft" : "ArrowRight";
  if (event.key === forward) {
    return tabs[(index + 1) % tabs.length];
  }
  if (event.key === backward) {
    return tabs[(index - 1 + tabs.length) % tabs.length];
  }
  if (event.key === "Home") {
    return tabs[0];
  }
  if (event.key === "End") {
    return tabs.at(-1);
  }
};

const onKeyDown = (event) => {
  const tab = event.target.closest?.("[role=tab]");
  const list = tab?.closest(LIST);
  if (!list || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) {
    return;
  }
  const next = neighbour(event, list, [...list.querySelectorAll("[role=tab]")], tab);
  if (next) {
    event.preventDefault();
    selectTab(next, true);
  }
};

const install = () => {
  document.addEventListener("click", onClick);
  document.addEventListener("keydown", onKeyDown);
  document.addEventListener("htmx:after:settle", onSettle);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", syncPanels);
  } else {
    syncPanels();
  }
};

export { install, selectTab };
