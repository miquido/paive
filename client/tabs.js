// tabs (TABS in components/_navigation.py): the tab list is marked and its parts found by their
// roles. A click or an arrow key selects a tab - the selection follows the focus, as the pattern
// allows for panels which are at hand - and the panel it shows is sent "pv:show" (SHOW), which
// a lazy panel loads on. Without this script the selected panel is shown and nothing else.
const selectTab = (tab, focus) => {
  const list = tab.closest("[data-tabs]");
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
    shown?.dispatchEvent(new CustomEvent("pv:show", { bubbles: true }));
  }
};

const onClick = (event) => {
  const tab = event.target.closest("[role=tab]");
  if (tab?.closest("[data-tabs]")) {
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
  const list = tab?.closest("[data-tabs]");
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
};

export { install, selectTab };
