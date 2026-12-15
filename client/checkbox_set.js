// a set of checkboxes under a head box (CHECKBOX_SET): the head box ("-all") checks or clears every
// option which is not disabled, and shows whether all of them, some (indeterminate) or none are
// checked; the count ("-count", whose value is its template with "{checked}" and "{total}") says
// how many. Both follow the options: after a change in the set, a reset of its form and on new
// content. The options the head box changes get the "input" and "change" of a click. An option
// disabled by itself counts in neither; one disabled by its fieldset (the set is disabled) counts
// as written. The server writes the head box hidden - it does nothing without
// this script - and this script shows it.
import { filled, onContent } from "./dom.js";
import { afterReset } from "./forms.js";
import { CHECKBOX_SET, CHECKBOX_SET_ALL, CHECKBOX_SET_COUNT } from "./hooks.js";

const SET = `[data-${CHECKBOX_SET}]`;
const ALL = `input[data-${CHECKBOX_SET_ALL}]`;
const COUNT = `data-${CHECKBOX_SET_COUNT}`;

// the options which the head box checks and clears: "disabled" is the attribute of the option, not
// the state its fieldset gives it
const optionsOf = (set) =>
  [...set.querySelectorAll(`input[type=checkbox]:not(${ALL})`)].filter(
    (option) => !option.disabled,
  );

const refresh = (set) => {
  const options = optionsOf(set);
  const checked = options.filter((option) => option.checked).length;
  const all = set.querySelector(ALL);
  if (all) {
    all.hidden = false;
    all.checked = options.length > 0 && checked === options.length;
    all.indeterminate = checked > 0 && checked < options.length;
  }
  const count = set.querySelector(`[${COUNT}]`);
  if (count) {
    count.textContent = filled(count.getAttribute(COUNT), {
      checked: String(checked),
      total: String(options.length),
    });
  }
};

const onChange = (event) => {
  const { target } = event;
  const set = target instanceof HTMLInputElement ? target.closest(SET) : null;
  if (!set) {
    return;
  }
  // each option the head box changes is told as a click on it would tell it, so the modules which
  // follow the controls of a form hear of it whatever their order - once all are changed, as the
  // "change" of an option comes back here and brings the head box up to date with the options
  if (target.matches(ALL)) {
    const changed = optionsOf(set).filter((option) => option.checked !== target.checked);
    for (const option of changed) {
      option.checked = target.checked;
    }
    for (const option of changed) {
      option.dispatchEvent(new Event("input", { bubbles: true }));
      option.dispatchEvent(new Event("change", { bubbles: true }));
    }
  }
  refresh(set);
};

const refreshWithin = (root) => {
  for (const set of root.querySelectorAll(SET)) {
    refresh(set);
  }
};

export const install = () => {
  document.addEventListener("change", onChange);
  afterReset.push(refreshWithin);
  onContent(() => refreshWithin(document));
};
