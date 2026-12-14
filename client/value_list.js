// a list of values (VALUE_LIST): the root "[data-value-list]" holds the list of rows, each an input
// which sends its value under the name the rows share and a button which removes the row, then the
// button which adds a row and the template of an empty one. Without this script the form sends the
// rows shown, so both buttons are written hidden and shown once the content is there. A row added
// is a copy of the template, made in the page, and takes the focus; a row removed gives the focus
// to the row which took its place, else the one before it, else the add button. The names of the
// rows ("Tags 2", "Remove Tags 2") are the templates of the input and the button of the template,
// filled with the label (the value of the root) and the place of the row: written again after
// every change, so each row keeps a name of its own. The rows the server wrote are kept in a
// template of the root ("written"), which the script adds when it first sees the root and a reset
// of the form puts back - a swap which writes the root again leaves it out, and it is taken anew.
import { part as domPart, filled, onContent } from "./dom.js";
import { afterReset } from "./forms.js";
import {
  VALUE_LIST,
  VALUE_LIST_ADD,
  VALUE_LIST_PART,
  VALUE_LIST_REMOVE,
  VALUE_LIST_ROW,
  VALUE_LIST_ROWS,
  VALUE_LIST_TEMPLATE,
  VALUE_LIST_WRITTEN,
} from "./hooks.js";

const ROOT = `[data-${VALUE_LIST}]`;
const PART = `data-${VALUE_LIST_PART}`;
const BUTTONS = `[${PART}="${VALUE_LIST_ADD}"], [${PART}="${VALUE_LIST_REMOVE}"]`;
// the attributes which name the remove button; the input is named by its "aria-label" alone
const REMOVE_NAMES = ["aria-label", "title"];

const part = (root, name) => domPart(root, PART, name);
const rowsOf = (root) => [...part(root, VALUE_LIST_ROWS).children];
const inputOf = (row) => row.querySelector("input");
const removeOf = (row) => part(row, VALUE_LIST_REMOVE);
const emptyRow = (root) => part(root, VALUE_LIST_TEMPLATE).content.firstElementChild;

const renumber = (root) => {
  const empty = emptyRow(root);
  const label = root.getAttribute(`data-${VALUE_LIST}`) ?? "";
  for (const [index, row] of rowsOf(root).entries()) {
    const values = { label, number: String(index + 1) };
    const input = inputOf(row);
    input.setAttribute(
      "aria-label",
      filled(inputOf(empty).getAttribute("aria-label") ?? "", values),
    );
    for (const name of REMOVE_NAMES) {
      removeOf(row).setAttribute(name, filled(removeOf(empty).getAttribute(name) ?? "", values));
    }
  }
};

const add = (root) => {
  const row = emptyRow(root).cloneNode(true);
  part(root, VALUE_LIST_ROWS).append(row);
  renumber(root);
  inputOf(row).focus();
};

const remove = (root, row) => {
  const index = rowsOf(root).indexOf(row);
  row.remove();
  renumber(root);
  const rows = rowsOf(root);
  const next = rows[index] ?? rows[index - 1];
  (next ? inputOf(next) : part(root, VALUE_LIST_ADD)).focus();
};

const onClick = (event) => {
  const button = event.target.closest?.(BUTTONS);
  const root = button?.closest(ROOT);
  if (!root) {
    return;
  }
  if (button.getAttribute(PART) === VALUE_LIST_ADD) {
    add(root);
  } else {
    remove(root, button.closest(`[${PART}="${VALUE_LIST_ROW}"]`));
  }
};

// the buttons shown, and the rows as they are now kept for a reset when the root is new
const enhance = () => {
  for (const root of document.querySelectorAll(ROOT)) {
    for (const button of root.querySelectorAll(BUTTONS)) {
      button.hidden = false;
    }
    if (!part(root, VALUE_LIST_WRITTEN)) {
      const written = document.createElement("template");
      written.setAttribute(PART, VALUE_LIST_WRITTEN);
      written.content.append(...rowsOf(root).map((row) => row.cloneNode(true)));
      root.append(written);
    }
  }
};

// the rows the server wrote, with the values it wrote: a copy of an input keeps what was typed in
// it, so each is set back to its own value attribute
const onReset = (form) => {
  for (const root of form.querySelectorAll(ROOT)) {
    const written = part(root, VALUE_LIST_WRITTEN);
    if (written) {
      const rows = [...written.content.children].map((row) => row.cloneNode(true));
      part(root, VALUE_LIST_ROWS).replaceChildren(...rows);
      for (const row of rows) {
        const input = inputOf(row);
        input.value = input.defaultValue;
      }
      renumber(root);
    }
  }
};

export const install = () => {
  document.addEventListener("click", onClick);
  onContent(enhance);
  afterReset.push(onReset);
};
