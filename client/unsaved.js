// the status of the unsaved changes of a form (UNSAVED): how many of its controls differ from what
// the form was given - their default values, checks and selections, which the browser keeps - is
// counted at each "input" and "change" in the form, once a reset of it is done and on new content.
// The status stays in the page, empty while nothing differs, so its first count is read out like
// the others (its look draws nothing while it is empty). Nothing is kept
// between the events: the page is read each time, so a swap which replaces the form or the status
// leaves nothing stale. A checkbox or a radio button which differs gets the mark of the status (in
// its template) after its label - in its name for assistive technology. Once a request of the form
// itself succeeds, what it sent becomes what the form was given, unless the form is cleared on
// success (FORM_RESET) and is reset, which brings back what it was given (a form edited while it
// was sent is not reset: forms.js).
import { filled, onContent } from "./dom.js";
import { afterReset, resetsOnSuccess } from "./forms.js";
import { DATETIME, UNSAVED, UNSAVED_CHANGED, UNSAVED_FORM } from "./hooks.js";

const STATUS = `[data-${UNSAVED}]`;
const MARK = `[data-${UNSAVED_CHANGED}]`;

// the form a status counts: the one of the id it names, else the one it is in
const formOf = (status) => {
  const named = status.getAttribute(`data-${UNSAVED_FORM}`);
  const form = named === null ? status.closest("form") : document.getElementById(named);
  return form?.localName === "form" ? form : null;
};

const statusesOf = (form) =>
  [...document.querySelectorAll(STATUS)].filter((status) => formOf(status) === form);

const isChoice = (control) =>
  control instanceof HTMLInputElement && (control.type === "checkbox" || control.type === "radio");

// what the user changes and the form sends: a named, enabled input (not hidden, not a file - see
// unsaved_status), select or text area; "elements" holds the ones outside the form which name it
const controlsOf = (form) =>
  [...form.elements].filter(
    (control) =>
      ((control instanceof HTMLInputElement &&
        control.type !== "hidden" &&
        control.type !== "file") ||
        control instanceof HTMLSelectElement ||
        control instanceof HTMLTextAreaElement) &&
      control.name !== "" &&
      !control.matches(":disabled"),
  );

// the value a reset gives an input: its default as the browser takes it in - an email without its
// spaces, a range clamped to its bounds and steps - read from a copy which is not in the page
const resetValue = (input) => {
  const probe = input.cloneNode(false);
  probe.value = input.defaultValue;
  return probe.value;
};

const differs = (control) => {
  if (control instanceof HTMLSelectElement) {
    const options = [...control.options];
    // a drop-down list with no option selected by default shows its first enabled option
    if (
      !(control.multiple || control.size > 1 || options.some((option) => option.defaultSelected))
    ) {
      return control.selectedOptions[0] !== options.find((option) => !option.disabled);
    }
    return options.some((option) => option.selected !== option.defaultSelected);
  }
  if (isChoice(control)) {
    return control.checked !== control.defaultChecked;
  }
  return control.value !== control.defaultValue && control.value !== resetValue(control);
};

// the changes: a control which differs counts once, and so do a group of radio buttons and the date
// and the time of a moment, which hold one value
const changesOf = (controls) =>
  new Set(
    controls.map((control) =>
      control.type === "radio" ? control.name : (control.closest(`[data-${DATETIME}]`) ?? control),
    ),
  ).size;

// where the mark of a choice goes: at the end of what names it - the text its "aria-labelledby"
// points at, else the label it is in - so it is read with the name, once
const placeOf = (choice) => {
  const named = choice.getAttribute("aria-labelledby");
  return (named === null ? null : document.getElementById(named)) ?? choice.closest("label");
};

// a radio button marks the one chosen in place of the default, not the default it left
const marked = (choice) => (choice.type === "radio" ? choice.checked : true);

const markIn = (label) => label?.querySelector(`:scope > ${MARK}`);

const refresh = (form) => {
  const statuses = statusesOf(form);
  const changed = statuses.length === 0 ? [] : controlsOf(form).filter(differs);
  const count = changesOf(changed);
  for (const status of statuses) {
    const line = status.querySelector(":scope > span");
    const text =
      count === 0 ? "" : filled(status.getAttribute(`data-${UNSAVED}`), { count: `${count}` });
    // written only when it changes, so a status says a count once
    if (line && line.textContent !== text) {
      line.textContent = text;
    }
  }
  const template = statuses[0]?.querySelector(":scope > template");
  for (const choice of [...form.elements].filter(isChoice)) {
    const label = placeOf(choice);
    const mark = markIn(label);
    const wanted = changed.includes(choice) && marked(choice);
    if (wanted && label && !mark && template) {
      label.append(template.content.cloneNode(true));
    } else if (!wanted && mark) {
      mark.remove();
    }
  }
};

// the form a control belongs to is told by its tag: an event of any target comes here
const onEdit = (event) => {
  const form = event.target?.form;
  if (form?.localName === "form") {
    refresh(form);
  }
};

// what each control of a form sent, for the defaults to be set to once the request succeeded
const sentOf = (form) =>
  controlsOf(form).map((control) => {
    if (control instanceof HTMLSelectElement) {
      return { control, selected: [...control.options].map((option) => option.selected) };
    }
    return isChoice(control)
      ? { checked: control.checked, control }
      : { control, value: control.value };
  });

const settle = ({ control, selected, checked, value }) => {
  if (selected) {
    for (const [index, option] of [...control.options].entries()) {
      option.defaultSelected = selected[index] ?? false;
    }
  } else if (checked === undefined) {
    control.defaultValue = value;
  } else {
    control.defaultChecked = checked;
  }
};

const counted = (source) => source?.localName === "form" && statusesOf(source).length > 0;

const onBefore = (event) => {
  const { ctx } = event.detail;
  if (counted(ctx.sourceElement)) {
    ctx.pvUnsavedSent = sentOf(ctx.sourceElement);
  }
};

// before the answer is swapped: a form it replaces brings defaults of its own
const onAfter = (event) => {
  const { ctx } = event.detail;
  const { response, sourceElement, pvUnsavedSent } = ctx;
  if (pvUnsavedSent && response.raw.ok && !resetsOnSuccess(ctx)) {
    for (const sent of pvUnsavedSent) {
      if (sent.control.form === sourceElement) {
        settle(sent);
      }
    }
    refresh(sourceElement);
  }
};

const refreshAll = () => {
  const forms = new Set();
  for (const status of document.querySelectorAll(STATUS)) {
    forms.add(formOf(status));
  }
  const due = new Set();
  for (const form of forms) {
    if (form) {
      refresh(form);
      for (const choice of [...form.elements].filter(isChoice)) {
        due.add(markIn(placeOf(choice)));
      }
    }
  }
  // a mark which is due stays the same element; one whose status left the page is taken out
  for (const mark of document.querySelectorAll(MARK)) {
    if (!due.has(mark)) {
      mark.remove();
    }
  }
};

export const install = () => {
  document.addEventListener("input", onEdit);
  document.addEventListener("change", onEdit);
  document.addEventListener("htmx:before:request", onBefore);
  document.addEventListener("htmx:after:request", onAfter);
  afterReset.push(refresh);
  onContent(refreshAll);
};
