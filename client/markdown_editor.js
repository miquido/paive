// the toolbar of a Markdown editor (MARKDOWN_EDITOR, whose value is the id of the text area): each
// button (MARKDOWN_ACTION, whose value is what it does) edits the selection of the text area - bold,
// italic and code wrap it in their marks (code in a fenced block when it spans lines), link makes it
// the text of a link with the address selected, list puts "- " before each line it touches. With
// nothing selected the marks are written and the caret put between them. The edit goes through
// "insertText", which keeps it one step of the undo of the browser and sends the "input" event of
// a user's edit; where that command does nothing the text is replaced directly and the event sent
// by this script. The focus goes back to the text area. The toolbar is the WAI-ARIA pattern: one
// stop of the tab order, which the arrow keys, Home and End move, and which stays on the button
// used last. Without this script the toolbar does nothing, so the server writes it hidden and this
// script shows it. Nothing is kept between events: the page holds it all.
import { moved, onContent } from "./dom.js";
import {
  MARKDOWN_ACTION,
  MARKDOWN_BOLD,
  MARKDOWN_CODE,
  MARKDOWN_EDITOR,
  MARKDOWN_ITALIC,
  MARKDOWN_LINK,
  MARKDOWN_LIST,
} from "./hooks.js";

const TOOLBAR = `[data-${MARKDOWN_EDITOR}]`;
const BUTTON = `button[data-${MARKDOWN_ACTION}]`;
const FENCE = "```";
// what a new link points at until the user types over it: no word to translate
const ADDRESS = "https://";

// the replacement of `selected` by `mark` before and after it, with the same text selected in it
const wrapped = (selected, mark) => ({
  select: [mark.length, mark.length + selected.length],
  text: `${mark}${selected}${mark}`,
});

// the selection in a fenced block, each fence on a line of its own
const fenced = (value, start, end) => {
  const before = start > 0 && value[start - 1] !== "\n" ? "\n" : "";
  const after = end < value.length && value[end] !== "\n" ? "\n" : "";
  const opening = `${before}${FENCE}\n`;
  const selected = value.slice(start, end);
  return {
    select: [opening.length, opening.length + selected.length],
    text: `${opening}${selected}\n${FENCE}${after}`,
  };
};

// the edit of an action: the range of the value it replaces, the text it puts there and the part of
// that text which is selected afterwards (relative to the start of the range)
const editOf = (action, value, selectionStart, selectionEnd) => {
  const selected = value.slice(selectionStart, selectionEnd);
  const range = { end: selectionEnd, start: selectionStart };
  switch (action) {
    case MARKDOWN_BOLD:
      return { ...range, ...wrapped(selected, "**") };
    case MARKDOWN_ITALIC:
      return { ...range, ...wrapped(selected, "_") };
    case MARKDOWN_CODE: {
      // a line break which ends the selection stays out of the block
      const end = selected.endsWith("\n") ? selectionEnd - 1 : selectionEnd;
      return value.slice(selectionStart, end).includes("\n")
        ? { end, start: selectionStart, ...fenced(value, selectionStart, end) }
        : { ...range, ...wrapped(selected, "`") };
    }
    case MARKDOWN_LINK: {
      const text = `[${selected}](${ADDRESS})`;
      const address = selected.length + "[](".length;
      return {
        ...range,
        select: selected === "" ? [1, 1] : [address, address + ADDRESS.length],
        text,
      };
    }
    case MARKDOWN_LIST: {
      // whole lines, from the one the selection starts on to the one it ends on - not the line
      // after a selection which ends with its break
      const start = selectionStart === 0 ? 0 : value.lastIndexOf("\n", selectionStart - 1) + 1;
      const last = selected.endsWith("\n") ? selectionEnd - 1 : selectionEnd;
      const breakAt = value.indexOf("\n", last);
      const end = breakAt === -1 ? value.length : breakAt;
      const text = value
        .slice(start, end)
        .split("\n")
        .map((line) => `- ${line}`)
        .join("\n");
      const caret = selectionStart - start + "- ".length;
      return { end, select: selected === "" ? [caret, caret] : [0, text.length], start, text };
    }
    default:
      return null;
  }
};

const apply = (area, edit) => {
  area.focus();
  area.setSelectionRange(edit.start, edit.end);
  // deprecated, and still the one way to an edit which the undo of the browser keeps
  if (!document.execCommand("insertText", false, edit.text)) {
    area.setRangeText(edit.text, edit.start, edit.end);
    area.dispatchEvent(new Event("input", { bubbles: true }));
  }
  area.setSelectionRange(edit.start + edit.select[0], edit.start + edit.select[1]);
};

// the button which is the stop of the tab order of its toolbar
const rove = (toolbar, button) => {
  for (const other of toolbar.querySelectorAll(BUTTON)) {
    other.tabIndex = other === button ? 0 : -1;
  }
};

const onClick = (event) => {
  const button = event.target.closest?.(BUTTON);
  const toolbar = button?.closest(TOOLBAR);
  const area = toolbar && document.getElementById(toolbar.getAttribute(`data-${MARKDOWN_EDITOR}`));
  if (!area?.matches("textarea")) {
    return;
  }
  rove(toolbar, button);
  const edit = editOf(
    button.getAttribute(`data-${MARKDOWN_ACTION}`),
    area.value,
    area.selectionStart,
    area.selectionEnd,
  );
  if (edit) {
    apply(area, edit);
  }
};

const onKeyDown = (event) => {
  const button = event.target.closest?.(BUTTON);
  const toolbar = button?.closest(TOOLBAR);
  if (!toolbar || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) {
    return;
  }
  // the arrow of the direction the text runs in goes to the next button
  const forward = getComputedStyle(toolbar).direction === "rtl" ? "ArrowLeft" : "ArrowRight";
  const backward = forward === "ArrowRight" ? "ArrowLeft" : "ArrowRight";
  const direction = new Map([
    [forward, "next"],
    [backward, "previous"],
    ["Home", "first"],
    ["End", "last"],
  ]).get(event.key);
  if (!direction) {
    return;
  }
  const buttons = [...toolbar.querySelectorAll(BUTTON)].filter((one) => !one.disabled);
  const next = moved(buttons, buttons.indexOf(button), direction);
  if (next) {
    event.preventDefault();
    rove(toolbar, next);
    next.focus();
  }
};

const show = () => {
  for (const toolbar of document.querySelectorAll(`${TOOLBAR}[hidden]`)) {
    toolbar.hidden = false;
  }
};

export const install = () => {
  document.addEventListener("click", onClick);
  document.addEventListener("keydown", onKeyDown);
  onContent(show);
};
