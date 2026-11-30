// an edit form (EDIT_FORM in components/_editing.py): Escape in it activates its Cancel button
// (EDIT_CANCEL), the same press the user would make, so htmx loads the display again. The button
// takes the focus first, as it would from a keyboard: the focus then follows the swap to the
// display (focus.js moves it only when the source of the request had it), instead of falling to
// the body with the field it was in. Not while
// an input method composes (Escape cancels the composition - Safari reports that with keyCode
// 229) and not when something handled the key already: a native control, such as an open select
// or an autocomplete list, calls preventDefault, which is "defaultPrevented" here. A key with a
// modifier is none of this.
const onKeyDown = (event) => {
  if (
    event.key !== "Escape" ||
    event.defaultPrevented ||
    event.isComposing ||
    event.keyCode === 229 ||
    event.altKey ||
    event.ctrlKey ||
    event.metaKey ||
    event.shiftKey
  ) {
    return;
  }
  const cancel = event.target.closest?.("[data-edit-form]")?.querySelector("[data-edit-cancel]");
  if (cancel) {
    event.preventDefault();
    cancel.focus();
    cancel.click();
  }
};

export const install = () => {
  document.addEventListener("keydown", onKeyDown);
};
