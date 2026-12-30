// the answer of a live validation holds the field with what was typed as its value, which the
// browser takes as its default: the unsaved status would no longer count it, and a reset would bring
// it back. What the form was given before is given to the new controls again, and their value stays.
// An answer to what was typed before a reset of the form is dropped, as it would undo the reset.
// The controls are found by their ids once the comboboxes are in place, which change them.
import { DATETIME, FIELD_SUFFIX } from "./hooks.js";

const CONTROLS = "input:not([type=hidden], [type=file]), select, textarea";

// a control, or the group of a date and a time, which asked for the field it is in
const isLive = ({ sourceElement, target }) =>
  sourceElement?.matches?.(`${CONTROLS}, [data-${DATETIME}]`) &&
  target instanceof Element &&
  target.id.endsWith(FIELD_SUFFIX) &&
  target.contains(sourceElement);

const defaultsOf = (control) => {
  if (control instanceof HTMLSelectElement) {
    return {
      selected: [...control.options]
        .filter((option) => option.defaultSelected)
        .map(({ value }) => value),
    };
  }
  return { value: control.defaultValue };
};

const give = (control, { selected, value }) => {
  if (control instanceof HTMLSelectElement && selected) {
    const options = [...control.options];
    const chosen = options.map((option) => option.selected);
    for (const option of options) {
      option.defaultSelected = selected.includes(option.value);
    }
    for (const [index, option] of options.entries()) {
      option.selected = chosen[index];
    }
  } else if (!(control instanceof HTMLSelectElement) && value !== undefined) {
    const shown = control.value;
    control.defaultValue = value;
    control.value = shown;
  }
};

// the live validations which wait for their answers
const waiting = new Set();

const onRequest = (event) => {
  const { ctx } = event.detail;
  if (isLive(ctx)) {
    waiting.add(ctx);
  }
};

const onEnd = (event) => {
  waiting.delete(event.detail.ctx);
};

const onReset = (event) => {
  for (const ctx of waiting) {
    if (ctx.sourceElement.closest("form") === event.target) {
      ctx.pvStale = true;
    }
  }
};

const onBefore = (event) => {
  const { ctx } = event.detail;
  if (ctx.pvStale) {
    event.preventDefault();
  } else if (isLive(ctx)) {
    ctx.pvDefaults = [...ctx.target.querySelectorAll(CONTROLS)]
      .filter(({ id }) => id !== "")
      .map((control) => ({ given: defaultsOf(control), id: control.id }));
  }
};

const onAfter = (event) => {
  for (const { given, id } of event.detail.ctx?.pvDefaults ?? []) {
    const control = document.getElementById(id);
    if (control?.matches(CONTROLS)) {
      give(control, given);
    }
  }
};

export const install = () => {
  document.addEventListener("htmx:before:request", onRequest);
  document.addEventListener("htmx:finally:request", onEnd);
  document.addEventListener("reset", onReset);
  document.addEventListener("htmx:before:swap", onBefore);
  document.addEventListener("htmx:after:swap", onAfter);
};
