// tabs (TABS): the tab list is marked and its parts found by their
// roles. A click or an arrow key selects a tab - the selection follows the focus, as the pattern
// allows for panels which are at hand - and the panel it shows is sent "pv:show" (SHOW), which
// a lazy panel loads on. Without this script the selected panel is shown and nothing else.
// A panel is a Tab stop (tabindex="0", as the server renders it) only while it holds nothing
// focusable - then it is the one thing the keyboard can reach in it; with a focusable element in
// it the panel gives the stop up (the pattern's advice), as the first Tab from the tab goes into
// the content. Decided once the page is parsed and after a swap which brings content into a panel.
// A list of tabs, of nav_tabs too, scrolls sideways where they do not fit: its chosen tab is brought
// into view when the list appears and when another one is chosen - only then, so a list the reader
// scrolled stays where it is.
import { FOCUSABLE, moved, onContent } from "./dom.js";
import { SHOW, TABS } from "./hooks.js";

const LIST = `[data-${TABS}]`;
const CHOSEN = "[role=tablist] > [aria-selected=true], nav > button[aria-current=true]";

// the tab each list was last scrolled to
const revealed = new WeakMap();

// the list alone is scrolled: "scrollIntoView" would move the page to a list out of the screen
const reveal = (tab) => {
  const list = tab.parentElement;
  if (revealed.get(list) === tab || list.clientWidth === 0) {
    return;
  }
  revealed.set(list, tab);
  const room = Number.parseFloat(getComputedStyle(list).scrollPaddingInlineStart);
  const shown = list.getBoundingClientRect();
  const { left, right } = tab.getBoundingClientRect();
  if (left < shown.left + room) {
    list.scrollLeft += left - shown.left - room;
  } else if (right > shown.right - room) {
    list.scrollLeft += right - shown.right + room;
  }
};

const revealAll = () => {
  for (const tab of document.querySelectorAll(CHOSEN)) {
    reveal(tab);
  }
};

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
  reveal(tab);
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
  // the arrow of the direction the text runs in goes to the next tab
  const forward = getComputedStyle(list).direction === "rtl" ? "ArrowLeft" : "ArrowRight";
  const backward = forward === "ArrowRight" ? "ArrowLeft" : "ArrowRight";
  const directions = new Map([
    [forward, "next"],
    [backward, "previous"],
    ["Home", "first"],
    ["End", "last"],
  ]);
  const direction = directions.get(event.key);
  return direction && moved(tabs, tabs.indexOf(tab), direction);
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
  onContent(revealAll);
  // a list which was hidden has no size to scroll by: it is shown with its panel or its dialog
  document.addEventListener(SHOW, revealAll);
  document.addEventListener("toggle", revealAll, true);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", syncPanels);
  } else {
    syncPanels();
  }
};

export { install, selectTab };
