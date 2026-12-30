// an error summary (ERROR_SUMMARY) is rendered with "autofocus", which the browser honours for a
// page and focus.js for the new content of a swap ("htmx:after:settle"), so a screen reader
// reads it first without a listener here; this script handles only the clicks on its links:
// a link of an error summary focuses the control it points at instead of only scrolling to it,
// and brings its label (the legend of a group) into view. The id of a group is its fieldset,
// which takes its first enabled control; the one of a date and a time (DATETIME) takes the one of the
// two which is invalid. A control in a hidden tab panel is revealed first: its
// tab is selected, as a click on it would.

import { DATETIME, ERROR_SUMMARY } from "./hooks.js";
import { selectTab } from "./tabs.js";

const CONTROLS =
  "input:not([type=hidden]):not([disabled]), select:not([disabled]), textarea:not([disabled]), button:not([disabled])";

// ends when selecting a tab does not show its panel (a tab outside its tab list, ids which are
// not unique): the same panel is then still hidden
const reveal = (control) => {
  let previous = null;
  // no more tries than there are panels, as panels which hide each other would never end
  let budget = document.querySelectorAll("[role=tabpanel]").length;
  for (
    let panel = control.closest("[role=tabpanel][hidden]");
    panel && panel !== previous && budget > 0;
    panel = control.closest("[role=tabpanel][hidden]")
  ) {
    const tab = [...document.querySelectorAll("[role=tab]")].find(
      (candidate) => candidate.getAttribute("aria-controls") === panel.id,
    );
    if (!tab) {
      break;
    }
    previous = panel;
    budget -= 1;
    selectTab(tab, false);
  }
};

// an id with a "%" which is not an escape is not a malformed address but the id itself
const decoded = (value) => {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
};

const onClick = (event) => {
  const link = event.target.closest?.(`[data-${ERROR_SUMMARY}] a[href^='#']`);
  const target = link && document.getElementById(decoded(link.hash.slice(1)));
  const control = target?.matches(CONTROLS)
    ? target
    : (target?.querySelector(`[data-${DATETIME}] [aria-invalid=true]:enabled`) ??
      target?.querySelector(CONTROLS));
  if (control) {
    event.preventDefault();
    reveal(control);
    control.focus();
    const anchor =
      (target === control ? control.labels?.[0] : target.querySelector("legend")) ?? control;
    anchor.scrollIntoView({ block: "center" });
  }
};

export const install = () => {
  document.addEventListener("click", onClick);
};
