// the selection of the rows of a table (SELECTION). The checkboxes of the
// rows (data-selection="row"), the one of the head which selects them all ("all"), the inputs
// which keep a key whose row is not shown ("kept") and the bar of the bulk actions - the form
// "form[data-selection]", whose value is the text of the count - belong to one form by the form
// attribute, so what the browser sends with the form is the selection, and this module only keeps
// what is shown in step with it: the count, the buttons which have nothing to act on, the box of
// the head, the range selected with Shift. When the table is replaced (sorted, filtered, paged)
// the keys selected before are put back on the rows which are still there; those with no row are
// kept as hidden inputs of the bar when the scope of the selection is "all", dropped when it is
// "shown" (and only a key restored here is ever dropped: what the server wrote in its answer stays).
// A request of the bar which succeeded leaves the page to the server instead: the bar which the
// answer replaces shows what the server wrote, and a bar which the answer leaves in place - outside
// the swapped table - has its kept inputs removed and its rows unchecked, as the keys were acted on.
import {
  SELECTION,
  SELECTION_ALL,
  SELECTION_CLEAR,
  SELECTION_KEPT,
  SELECTION_RESTORED,
  SELECTION_ROW,
  SELECTION_SCOPE,
} from "./hooks.js";

const ROW = `input[data-${SELECTION}=${SELECTION_ROW}]`;
const KEPT = `input[data-${SELECTION}=${SELECTION_KEPT}]`;
const ALL = `input[data-${SELECTION}=${SELECTION_ALL}]`;
const BAR = `form[data-${SELECTION}]`;

const inputs = (form, selector) =>
  [...document.querySelectorAll(selector)].filter((input) => input.form === form);

const keysOf = (form) =>
  [...inputs(form, ROW).filter((row) => row.checked), ...inputs(form, KEPT)].map(
    (input) => input.value,
  );

// the text of the count: "{count}" is the number, "{{" and "}}" the braces they stand for, as
// they are for the text formatted by the server
const counted = (template, count) =>
  template.replaceAll(/\{\{|\}\}|\{count\}/gu, (match) => (match === "{count}" ? count : match[0]));

// the count, the buttons and the box of the head follow the checkboxes
const refresh = (form) => {
  const rows = inputs(form, ROW);
  // a key is either a row or a kept input, never both: a row which came back has its key checked
  for (const kept of inputs(form, KEPT)) {
    const row = rows.find((item) => item.value === kept.value);
    if (row) {
      row.checked = true;
      kept.remove();
    }
  }
  const checked = rows.filter((row) => row.checked).length;
  for (const all of inputs(form, ALL)) {
    all.checked = rows.length > 0 && checked === rows.length;
    all.indeterminate = checked > 0 && checked < rows.length;
  }
  const count = keysOf(form).length;
  const status = form.querySelector("[role=status]");
  const text = counted(form.getAttribute(`data-${SELECTION}`), count);
  // a live region announces what changes, so it is written when it differs
  if (status && status.textContent !== text) {
    status.textContent = text;
  }
  for (const button of form.querySelectorAll("button")) {
    if (count === 0) {
      button.setAttribute("aria-disabled", "true");
    } else {
      button.removeAttribute("aria-disabled");
    }
  }
};

const refreshAll = () => {
  for (const form of document.querySelectorAll(BAR)) {
    refresh(form);
  }
};

// the row which was toggled last, for the range of a Shift click: its key and form, as the row
// itself may be replaced meanwhile
let anchor = null;
let shifted = false;

const onClick = (event) => {
  const { target } = event;
  if (!(target instanceof Element)) {
    return;
  }
  const idle = target.closest("button[aria-disabled=true]");
  if (idle?.closest(BAR)) {
    // nothing is selected: a request of the bar is dropped before htmx, or its confirmation, sees it
    event.preventDefault();
    event.stopImmediatePropagation();
    return;
  }
  // the click comes before the change, and tells whether Shift was held - by the keyboard too
  shifted = event.shiftKey;
  const clear = target.closest(`button[data-${SELECTION}=${SELECTION_CLEAR}]`);
  const form = clear?.closest(BAR);
  if (form) {
    clearSelection(form);
  }
};

// nothing is selected: the rows are unchecked and the kept keys, which no row shows, are dropped
const clearSelection = (form) => {
  for (const row of inputs(form, ROW)) {
    row.checked = false;
  }
  for (const kept of inputs(form, KEPT)) {
    kept.remove();
  }
  anchor = null;
  refresh(form);
};

const selectRange = (row) => {
  const rows = inputs(row.form, ROW);
  const from = anchor?.form === row.form ? rows.findIndex((item) => item.value === anchor.key) : -1;
  const to = rows.indexOf(row);
  if (from === -1) {
    return;
  }
  for (const item of rows.slice(Math.min(from, to), Math.max(from, to) + 1)) {
    item.checked = row.checked;
  }
};

const onChange = (event) => {
  const { target } = event;
  if (!(target instanceof HTMLInputElement && target.form)) {
    return;
  }
  if (target.matches(ROW)) {
    if (shifted) {
      selectRange(target);
    }
    anchor = { form: target.form, key: target.value };
  } else if (target.matches(ALL)) {
    for (const row of inputs(target.form, ROW)) {
      row.checked = target.checked;
    }
    anchor = null;
  } else {
    return;
  }
  shifted = false;
  if (target.form.matches(BAR)) {
    refresh(target.form);
  }
};

const nameOf = (form) => (inputs(form, ROW)[0] ?? inputs(form, KEPT)[0])?.name;

const onBeforeSwap = (event) => {
  const { ctx, tasks } = event.detail;
  const source = ctx.sourceElement;
  const answered = ctx.response?.raw?.ok === true;
  // the elements the answer is placed in: the target, and the one of each partial of an answer
  // which places its parts by itself (update)
  const targets = [
    ctx.target,
    ...(tasks ?? []).map((task) => (task.type === "partial" ? task.target : null)),
  ].filter((target) => target instanceof Element);
  // what the server answered to the bar is not overridden: the page it sent is the selection. A
  // bar which the swap does not touch - neither it nor its inputs are in a target - is left alone
  const touched = (form) =>
    targets.some(
      (target) =>
        target.contains(form) ||
        [...inputs(form, ROW), ...inputs(form, KEPT), ...inputs(form, ALL)].some((input) =>
          target.contains(input),
        ),
    );
  ctx.pvSelection = [...document.querySelectorAll(BAR)]
    .filter((form) => touched(form))
    .map((form) => ({
      // the keys were acted on: nothing is put back, and a bar which stays is cleared
      acted: answered && source instanceof Element && form.contains(source),
      element: form,
      id: form.id,
      keys: keysOf(form),
      name: nameOf(form),
      scope: form.getAttribute(`data-${SELECTION_SCOPE}`),
    }));
};

const keep = (form, name, key) => {
  const kept = document.createElement("input");
  kept.type = "hidden";
  kept.name = name;
  kept.value = key;
  kept.setAttribute("form", form.id);
  kept.setAttribute(`data-${SELECTION}`, SELECTION_KEPT);
  // restored here, not written by the server: only such an input is ever dropped by this module
  kept.setAttribute(`data-${SELECTION_RESTORED}`, "");
  form.append(kept);
};

// a key with no row: kept as an input of the bar ("all"), or dropped ("shown") - one this module
// restored; what the server wrote stays
const restoreKey = (form, { name, scope }, key) => {
  const held = inputs(form, KEPT).filter((kept) => kept.value === key);
  if (scope === "all") {
    if (name && held.length === 0) {
      keep(form, name, key);
    }
  } else {
    for (const kept of held.filter((item) => item.hasAttribute(`data-${SELECTION_RESTORED}`))) {
      kept.remove();
    }
  }
};

const restore = (form, record) => {
  const rows = new Map(inputs(form, ROW).map((row) => [row.value, row]));
  for (const key of record.keys) {
    const row = rows.get(key);
    if (row) {
      row.checked = true;
    } else {
      restoreKey(form, record, key);
    }
  }
};

const onAfterSwap = (event) => {
  for (const record of event.detail.ctx?.pvSelection ?? []) {
    const form = document.getElementById(record.id);
    if (form?.matches(BAR) && !record.acted) {
      restore(form, record);
    } else if (form?.matches(BAR) && form === record.element) {
      // the bar which sent the request is still the one of the page: the answer did not replace it
      clearSelection(form);
    }
  }
  refreshAll();
};

export const install = () => {
  // before htmx: the bar's click is dropped when nothing is selected
  document.addEventListener("click", onClick, true);
  document.addEventListener("change", onChange);
  document.addEventListener("htmx:before:swap", onBeforeSwap);
  document.addEventListener("htmx:after:swap", onAfterSwap);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", refreshAll);
  } else {
    refreshAll();
  }
};
