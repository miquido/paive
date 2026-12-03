// a JSON editor (JSON_EDITOR): shortly after the typing stops - not on
// every keystroke, a screen reader would be told each time - the text is parsed. A text which
// does not parse marks the area invalid and writes the message, from the template of the element
// the area names, into that polite live element; a text which parses (or is empty) clears both.
// A server error (the element "<id>-error") is about the text as it was sent: the first edit after
// it takes the message and the mark away, so a corrected text is not told invalid. The server stays
// the authority - the next answer says again.
import { filled } from "./dom.js";
import { afterReset } from "./forms.js";
import { ERROR_SUFFIX, JSON_EDITOR, JSON_FORMAT, JSON_INVALID } from "./hooks.js";

const EDITOR = `[data-${JSON_EDITOR}]`;
const pending = new WeakMap();

const reasonOf = (area) => {
  if (area.value.trim() === "") {
    return null;
  }
  try {
    JSON.parse(area.value);
    return null;
  } catch (error) {
    return error instanceof Error ? error.message : String(error);
  }
};

const check = (area) => {
  const message = document.getElementById(area.getAttribute(`data-${JSON_EDITOR}`));
  const reason = reasonOf(area);
  const text =
    reason === null
      ? ""
      : filled(message?.getAttribute(`data-${JSON_INVALID}`) ?? "{reason}", { reason });
  if (message && message.textContent !== text) {
    message.textContent = text;
  }
  if (reason !== null) {
    area.setAttribute("aria-invalid", "true");
  } else if (!document.getElementById(`${area.id}${ERROR_SUFFIX}`)) {
    area.removeAttribute("aria-invalid");
  }
  return reason === null;
};

// the message of the server is stale once the text is edited: it goes, and the area no longer
// points at it
const dropServerError = (area) => {
  const id = `${area.id}${ERROR_SUFFIX}`;
  const error = document.getElementById(id);
  if (!error) {
    return;
  }
  error.remove();
  const rest = (area.getAttribute("aria-describedby") ?? "")
    .split(/\s+/u)
    .filter((one) => one && one !== id);
  if (rest.length > 0) {
    area.setAttribute("aria-describedby", rest.join(" "));
  } else {
    area.removeAttribute("aria-describedby");
  }
  area.removeAttribute("aria-invalid");
};

const onInput = (event) => {
  const area = event.target;
  if (area.matches?.(EDITOR)) {
    dropServerError(area);
    clearTimeout(pending.get(area));
    pending.set(
      area,
      setTimeout(() => {
        // the area may have left the page while the typing paused
        if (area.isConnected) {
          check(area);
        }
      }, 300),
    );
  }
};

// a reset empties the area (or restores its first text): the message and the mark follow
const onReset = (form) => {
  for (const area of form.querySelectorAll(EDITOR)) {
    clearTimeout(pending.get(area));
    check(area);
  }
};

// the Format button rewrites a valid text with an indent of 2 and gives the focus back to the
// area, with the selection kept as far as the new text reaches; a message of the server stays
const onClick = (event) => {
  const button = event.target.closest?.(`[data-${JSON_FORMAT}]`);
  const area = button && document.getElementById(button.getAttribute(`data-${JSON_FORMAT}`));
  if (!area) {
    return;
  }
  clearTimeout(pending.get(area));
  if (check(area) && area.value.trim() !== "") {
    const { selectionStart, selectionEnd } = area;
    area.value = JSON.stringify(JSON.parse(area.value), null, 2);
    area.setSelectionRange(
      Math.min(selectionStart, area.value.length),
      Math.min(selectionEnd, area.value.length),
    );
    // not an "input" event: that is a user's edit, which takes the message of the server away,
    // and formatting resolves nothing it said
    check(area);
  }
  area.focus();
};

export const install = () => {
  document.addEventListener("input", onInput, { passive: true });
  afterReset.push(onReset);
  document.addEventListener("click", onClick);
};
