// the copy button of a code block (COPY_CODE) puts the text of the block, which is the element
// before its row, on the clipboard; the copy button (COPY) puts a text it carries (COPY_TEXT) or
// the text of the element with an id it names (COPY_FROM). Either tells so in the status beside
// it - whose text is cleared first, so a second copy is announced again too. The element of
// COPY_FROM is copied by its value where it is a form control, else by its text content. Nothing
// to copy - an empty text, an element which is not in the page - writes nothing and announces
// nothing. Where the clipboard is not reachable (an insecure page, a refusal) the text of an
// element is selected for the user to copy, and a text is copied through a temporary field, next
// to the button, by the copy command of the browser.
import { announce } from "./dom.js";
import { COPY, COPY_CODE, COPY_FROM, COPY_TEXT } from "./hooks.js";

const CLEAR_DELAY = 3000;
const clearing = new WeakMap();

const select = (block) => {
  if (typeof block.select === "function") {
    block.select();
    return;
  }
  const range = document.createRange();
  range.selectNodeContents(block);
  const selection = globalThis.getSelection();
  selection?.removeAllRanges();
  selection?.addRange(range);
};

// the copy command works on the selection, so the text goes into a field for the moment
const copyThroughField = (text, button) => {
  const field = document.createElement("textarea");
  field.value = text;
  field.setAttribute("readonly", "");
  field.setAttribute("aria-hidden", "true");
  field.style.position = "fixed";
  field.style.opacity = "0";
  // beside the button, not in the body: a modal dialog makes the rest of the page inert
  button.after(field);
  field.focus();
  field.select();
  let copied = false;
  try {
    copied = document.execCommand("copy");
  } catch {
    copied = false;
  }
  field.remove();
  button.focus();
  return copied;
};

const confirm = (button, text) => {
  const status = button.parentElement.querySelector("[role=status]");
  if (status) {
    clearTimeout(clearing.get(status));
    announce(status, text);
    clearing.set(
      status,
      setTimeout(() => {
        status.textContent = "";
      }, CLEAR_DELAY),
    );
  }
};

// what a button copies: the element of its text (which is selected where the clipboard fails) or
// the text itself; nothing where the element is not there
const sourceOf = (button) => {
  if (button.hasAttribute(`data-${COPY_CODE}`)) {
    const block = button.parentElement.previousElementSibling;
    return block && { element: block, text: block.textContent };
  }
  if (button.hasAttribute(`data-${COPY_FROM}`)) {
    const element = document.querySelector(
      `#${CSS.escape(button.getAttribute(`data-${COPY_FROM}`))}`,
    );
    if (!element) {
      return null;
    }
    const control = element.matches("input, textarea, select");
    return { element, text: control ? element.value : element.textContent };
  }
  return { element: null, text: button.getAttribute(`data-${COPY_TEXT}`) ?? "" };
};

const onClick = async (event) => {
  const button = event.target.closest?.(`[data-${COPY_CODE}], [data-${COPY}]`);
  const source = button && sourceOf(button);
  if (!source?.text) {
    return;
  }
  const announced = button.getAttribute(`data-${COPY_CODE}`) ?? button.getAttribute(`data-${COPY}`);
  try {
    await navigator.clipboard.writeText(source.text);
  } catch {
    if (source.element) {
      select(source.element);
      return;
    }
    if (!copyThroughField(source.text, button)) {
      return;
    }
  }
  confirm(button, announced);
};

export const install = () => {
  document.addEventListener("click", onClick);
};
