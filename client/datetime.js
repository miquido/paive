// a date and a time under one label (DATETIME): the live validation of the group asks the server
// once the reader changed one of the inputs and left both, not on the way from one to the other. The
// browser says "change" of each input alone, so the group is told of the end of the edit by an event
// of its own (DATETIME_LEFT), the trigger of its request. A change while the focus is elsewhere, of
// a script, is an edit which ended.
import { DATETIME, DATETIME_LEFT } from "./hooks.js";

const GROUP = `[data-${DATETIME}]`;

// the group which was changed and is not left yet: the focus is in one at most
let edited = null;
// what a press which still lasts began on. It decides once it is over: the answer would move what is
// pressed from under the pointer, which loses the click of a submit button, and Safari takes the
// focus from the input when a button is pressed and gives it to none, the one of the calendar too
let press = null;

const leave = (group) => {
  edited = null;
  // a swap may have replaced it
  if (group.isConnected) {
    group.dispatchEvent(new CustomEvent(DATETIME_LEFT, { bubbles: true }));
  }
};

const onChange = (event) => {
  const group = event.target.closest?.(GROUP);
  if (!group) {
    return;
  }
  if (group.contains(document.activeElement)) {
    edited = group;
  } else {
    leave(group);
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

// a press inside the group may have left the focus nowhere, and nothing loses it on the way out
const onFocusIn = (event) => {
  if (edited && !press && !edited.contains(event.target)) {
    leave(edited);
  }
};

const onMouseDown = (event) => {
  press = event.target;
};

const onMouseUp = () => {
  const pressed = press;
  press = null;
  if (edited && !edited.contains(pressed) && !edited.contains(document.activeElement)) {
    leave(edited);
  }
};

export const install = () => {
  document.addEventListener("change", onChange);
  document.addEventListener("focusout", onFocusOut);
  document.addEventListener("focusin", onFocusIn);
  document.addEventListener("mousedown", onMouseDown, true);
  document.addEventListener("mouseup", onMouseUp, true);
};
