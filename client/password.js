// the button of a password field (PASSWORD_REVEAL) turns its input, which it names by
// "aria-controls", to text and back; the state is the "aria-pressed" of the button alone. The
// button is written hidden and shown here, so without the script the input is a plain password one.
// The input is a password one again once its form is sent or reset - before the request, and before
// the browser offers to save the password. A request of htmx counts when its source is the form or
// a button of it, so the live validation of a field, whose source is the field, leaves what is
// revealed as it is.
import { onContent } from "./dom.js";
import { PASSWORD_REVEAL } from "./hooks.js";

const BUTTONS = `button[data-${PASSWORD_REVEAL}]`;

const inputOf = (button) => document.getElementById(button.getAttribute("aria-controls"));

const setRevealed = (button, revealed) => {
  inputOf(button).type = revealed ? "text" : "password";
  button.setAttribute("aria-pressed", String(revealed));
  button.title = button.getAttribute(revealed ? `data-${PASSWORD_REVEAL}` : "aria-label");
};

const conceal = (form) => {
  for (const button of document.querySelectorAll(BUTTONS)) {
    if (button.form === form) {
      setRevealed(button, false);
    }
  }
};

// whether a control is the reveal button of the input which has the focus: a click on it leaves the
// focus, and the caret, in the input (focus.js gives the focus to any other control clicked)
export const revealsFocused = (control) =>
  control.matches(BUTTONS) && document.activeElement === inputOf(control);

const onMouseDown = (event) => {
  const button = event.target.closest?.(BUTTONS);
  if (button && revealsFocused(button)) {
    event.preventDefault();
  }
};

const onClick = (event) => {
  const button = event.target.closest?.(BUTTONS);
  if (!button) {
    return;
  }
  const input = inputOf(button);
  const { selectionStart, selectionEnd, selectionDirection } = input;
  setRevealed(button, button.getAttribute("aria-pressed") !== "true");
  // a change of the type may move the caret; set only in the focused input, as setting it
  // elsewhere would move the focus there in Safari
  if (document.activeElement === input) {
    input.setSelectionRange(selectionStart, selectionEnd, selectionDirection);
  }
};

const onSubmit = (event) => conceal(event.target);

const onReset = (event) => conceal(event.target);

// the form a request of htmx sends, when its source is the form or a button of it
const formSentBy = (source) => {
  if (source?.matches?.("form")) {
    return source;
  }
  return source?.matches?.("button") ? source.form : null;
};

const onBefore = (event) => {
  const form = formSentBy(event.detail.ctx.sourceElement);
  if (form) {
    conceal(form);
  }
};

const showButtons = () => {
  for (const button of document.querySelectorAll(BUTTONS)) {
    button.hidden = false;
  }
};

export const install = () => {
  document.addEventListener("mousedown", onMouseDown);
  document.addEventListener("click", onClick);
  // in the capture phase: before the listener of htmx on the form
  document.addEventListener("submit", onSubmit, true);
  document.addEventListener("reset", onReset);
  document.addEventListener("htmx:before:request", onBefore);
  onContent(showButtons);
};
