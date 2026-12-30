// the filter buttons (FILTER_BUTTON) of a form of filters: the "select" of each owns the value and
// the styles follow it, so what is left is the text of the option chosen ("-value"), which the
// answer of the filters does not write again as it goes elsewhere, the button which clears one
// ("-clear") and the one of the form which clears them all (FILTERS_CLEAR).
// Of the form itself (FILTERS) a moment filled in by half is sent as none, so that the other filters
// go on working while it is. When a date sends the form: edits.js.
import { onContent } from "./dom.js";
import { afterReset } from "./forms.js";
import {
  DATETIME,
  FILTER_BUTTON,
  FILTER_BUTTON_CLEAR,
  FILTER_BUTTON_VALUE,
  FILTERS,
  FILTERS_CLEAR,
} from "./hooks.js";

const FILTER = `[data-${FILTER_BUTTON}]`;

const refresh = (filter) => {
  const [chosen] = filter.querySelector("select").selectedOptions;
  filter.querySelector(`[data-${FILTER_BUTTON_VALUE}]`).textContent = chosen?.value
    ? chosen.label
    : "";
};

const refreshWithin = (root) => {
  for (const filter of root.querySelectorAll(FILTER)) {
    refresh(filter);
  }
};

// the filters are cleared before the one event which tells of it, that of a choice made by the
// user: the form sends one request, with all of them cleared. The button pressed is gone then, so
// the focus goes to the filter. One which is disabled is not the user's to clear
const clear = (filters) => {
  const applied = filters
    .map((filter) => filter.querySelector("select"))
    .filter((select) => select.value !== "" && !select.matches(":disabled"));
  const [first] = applied;
  if (!first) {
    return;
  }
  for (const select of applied) {
    select.value = "";
    refresh(select.closest(FILTER));
  }
  first.focus();
  for (const type of ["input", "change"]) {
    first.dispatchEvent(new Event(type, { bubbles: true }));
  }
};

const onClick = ({ target }) => {
  if (!(target instanceof Element)) {
    return;
  }
  if (target.closest(`[data-${FILTER_BUTTON_CLEAR}]`)) {
    clear([target.closest(FILTER)]);
    return;
  }
  const all = target.closest(`[data-${FILTERS_CLEAR}]`);
  if (all) {
    clear([...all.form.querySelectorAll(FILTER)]);
  }
};

const onChange = ({ target }) => {
  const filter = target.closest?.(FILTER);
  if (filter) {
    refresh(filter);
  }
};

const onConfig = (event) => {
  const { request, sourceElement } = event.detail.ctx;
  if (!sourceElement.matches?.(`form[data-${FILTERS}]`)) {
    return;
  }
  for (const group of sourceElement.querySelectorAll(`[data-${DATETIME}]`)) {
    const names = [...group.querySelectorAll("input")].map(({ name }) => name);
    if (names.some((name) => request.body.get(name) === "")) {
      for (const name of names) {
        request.body.set(name, "");
      }
    }
  }
};

export const install = () => {
  document.addEventListener("htmx:config:request", onConfig);
  document.addEventListener("change", onChange);
  document.addEventListener("click", onClick);
  afterReset.push(refreshWithin);
  onContent(() => refreshWithin(document));
};
