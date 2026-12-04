// an edit form (EDIT_FORM): Escape in it activates its Cancel button
// (EDIT_CANCEL), the same press the user would make, so htmx loads the display again. The button
// takes the focus first, as it would from a keyboard: the focus then follows the swap to the
// display (focus.js moves it only when the source of the request had it), instead of falling to
// the body with the field it was in. Not while
// an input method composes (Escape cancels the composition - Safari reports that with keyCode
// 229) and not when something handled the key already: a native control, such as an open select
// or an autocomplete list, calls preventDefault, which is "defaultPrevented" here. A key with a
// modifier is none of this. Nor when the key is pressed in an open layer within the form - a
// popover, a menu panel or a dialog: Escape closes that natively, and cancels nothing.
import { composing } from "./dom.js";
import { EDIT_CANCEL, EDIT_FORM } from "./hooks.js";

const onKeyDown = (event) => {
  if (
    event.key !== "Escape" ||
    event.defaultPrevented ||
    composing(event) ||
    event.altKey ||
    event.ctrlKey ||
    event.metaKey ||
    event.shiftKey
  ) {
    return;
  }
  const form = event.target.closest?.(`[data-${EDIT_FORM}]`);
  const layer = event.target.closest?.(":popover-open, dialog[open]");
  if (layer && form?.contains(layer)) {
    return;
  }
  const cancel = form?.querySelector(`[data-${EDIT_CANCEL}]`);
  if (cancel) {
    event.preventDefault();
    cancel.focus();
    cancel.click();
  }
};

export const install = () => {
  document.addEventListener("keydown", onKeyDown);
};
