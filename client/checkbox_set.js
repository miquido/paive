// a set of checkboxes under a head box (CHECKBOX_SET): the head box ("-all") checks or clears every
// option which is not disabled, and shows whether all of them, some (indeterminate) or none are
// checked; the count ("-count", whose value is its template with "{checked}" and "{total}") says
// how many. Both follow the options: after a change in the set, a reset of its form and on new
// content. An option disabled by itself counts in neither; one disabled by its fieldset (the set is
// disabled) counts as written. The server writes the head box hidden - it does nothing without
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

const setOf = ({ target }) => target.closest?.(SET) ?? null;

// the head box checks or clears the options on its "input", which a click fires before its
// "change": every "change" listener - of htmx on the form, of the unsaved status, of the page -
// finds the options in step, whatever the order of the listeners, and no option is sent an event
const onInput = (event) => {
  const set = setOf(event);
  if (set && event.target.matches(ALL)) {
    for (const option of optionsOf(set)) {
      option.checked = event.target.checked;
    }
    refresh(set);
  }
};

const onChange = (event) => {
  const set = setOf(event);
  if (set) {
    refresh(set);
  }
};

const refreshWithin = (root) => {
  for (const set of root.querySelectorAll(SET)) {
    refresh(set);
  }
};

export const install = () => {
  document.addEventListener("input", onInput);
  document.addEventListener("change", onChange);
  afterReset.push(refreshWithin);
  onContent(() => refreshWithin(document));
};
