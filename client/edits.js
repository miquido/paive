// the end of an edit (EDIT_LEFT) of what the reader changes in parts: a date and a time under one
// label (DATETIME), and the inputs of a date or a time in filters. The browser says "change" of them
// while they are typed, day by day, so what sends a request - the live validation of the two, the
// filters - waits for this event of its own: it comes once the reader changed the value and left it,
// not on the way from the date to the time or to the calendar, and in filters on Enter as well. A
// change while the focus is elsewhere, of a script, is an edit which ended.
import { composing } from "./dom.js";
import { CALENDAR, DATETIME, EDIT_LEFT } from "./hooks.js";

const GROUP = `[data-${DATETIME}]`;
const DATED = "input:is([type=date], [type=time], [type=month], [type=week])";
// the filters which send on the event, those with a trigger given aside
const FILTERS = `form[hx-trigger*="${EDIT_LEFT}"]`;

const filtersOf = (input) => (input?.form?.matches(FILTERS) ? input.form : null);

// what is edited as one: the group of the two, or the input of a filter, with the box around it
// where that holds its calendar
const editOf = (target) => {
  const group = target.closest?.(GROUP);
  if (group) {
    return group;
  }
  if (!(target.matches?.(DATED) && filtersOf(target))) {
    return null;
  }
  const { parentElement } = target;
  return parentElement.querySelector(`:scope > [data-${CALENDAR}]`) ? parentElement : target;
};

const inputsOf = (edit) => (edit.matches("input") ? [edit] : [...edit.querySelectorAll("input")]);

// what filters send of the values: a date without its time is none
const sentOf = (values) => (values.includes("") ? "" : values.join(" "));

// the filters send what differs from what they sent last, at first from what the page was written
// with. A live validation asks after any change: its error may be of a value which is back
const asked = new WeakMap();
const isNews = (edit) => {
  const inputs = inputsOf(edit);
  if (!filtersOf(inputs[0])) {
    return true;
  }
  const sent = sentOf(inputs.map(({ value }) => value));
  const before = asked.get(edit) ?? sentOf(inputs.map(({ defaultValue }) => defaultValue));
  asked.set(edit, sent);
  return sent !== before;
};

// what was changed and is not left yet: the focus is in one at most
let edited = null;
// what a press which still lasts began on. It decides once it is over: the answer may move what is
// pressed from under the pointer, which loses the click of a submit button, and Safari takes the
// focus from the input when a button is pressed and gives it to none, the one of the calendar too
let press = null;

const leave = (edit) => {
  edited = null;
  // a swap may have replaced it
  if (edit.isConnected && isNews(edit)) {
    edit.dispatchEvent(new CustomEvent(EDIT_LEFT, { bubbles: true }));
  }
};

const onChange = (event) => {
  const edit = editOf(event.target);
  if (!edit) {
    return;
  }
  if (edit.contains(document.activeElement)) {
    edited = edit;
  } else {
    leave(edit);
  }
};

const onFocusOut = (event) => {
  // while the window loses the focus the input stays the active element: the reader comes back
  if (
    edited?.contains(event.target) &&
    !press &&
    !edited.contains(event.relatedTarget) &&
    !edited.contains(document.activeElement)
  ) {
    leave(edited);
  }
};

// a press inside may have left the focus nowhere, and nothing loses it on the way out
const onFocusIn = (event) => {
  if (edited && !press && !edited.contains(event.target)) {
    leave(edited);
  }
};

const onMouseDown = (event) => {
  press = event.target;
};

const onPressEnd = () => {
  const pressed = press;
  press = null;
  if (edited && !edited.contains(pressed) && !edited.contains(document.activeElement)) {
    leave(edited);
  }
};

// Enter in a date of filters, which no browser takes for a submit there
const onKeyDown = (event) => {
  const { target } = event;
  if (
    event.key === "Enter" &&
    !(event.defaultPrevented || composing(event)) &&
    target.matches?.(`${DATED}:read-write`) &&
    filtersOf(target)
  ) {
    event.preventDefault();
    if (edited?.contains(target)) {
      leave(edited);
    }
  }
};

export const install = () => {
  document.addEventListener("change", onChange);
  document.addEventListener("focusout", onFocusOut);
  document.addEventListener("focusin", onFocusIn);
  document.addEventListener("keydown", onKeyDown);
  document.addEventListener("mousedown", onMouseDown, true);
  // a drag, of a link or a selected text, ends the press without a "mouseup"
  for (const end of ["mouseup", "dragend", "pointercancel"]) {
    document.addEventListener(end, onPressEnd, true);
  }
};
