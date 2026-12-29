// What more than one module of the client script needs.
import { READY } from "./hooks.js";

// the element which has the focus, or null while it is nowhere: on the body
const focused = () =>
  document.activeElement === document.body ? null : (document.activeElement ?? null);

// the form a request of htmx sends, when its source is the form or a button of it
const formSentBy = (source) => {
  if (source?.matches?.("form")) {
    return source;
  }
  return source?.matches?.("button") ? source.form : null;
};

const enabled = (selector) => `${selector}:not([disabled])`;

// what a keyboard user can reach: the first of it takes the focus of new content
const FOCUSABLE = [
  "a[href]",
  enabled("button"),
  `${enabled("input")}:not([type=hidden])`,
  enabled("select"),
  enabled("textarea"),
  "[tabindex]:not([tabindex='-1'])",
].join(", ");

// an element the user cannot see, so cannot take the focus: in or under a "[hidden]" or not
// rendered (the native control which a combobox put its widget in place of)
const isHidden = (element) =>
  element.closest("[hidden]") !== null || element.checkVisibility?.() === false;

// Focus by script an element which is not focusable by itself (a main, a panel, a list item): it
// gets a tabindex of -1, which it keeps - or, with "temporary", loses once the focus leaves it,
// so a click in the page does not focus it later. A tabindex it has already is left as it is.
const focusScripted = (element, { temporary = false } = {}) => {
  if (!(element.matches(FOCUSABLE) || element.hasAttribute("tabindex"))) {
    element.tabIndex = -1;
    if (temporary) {
      element.addEventListener("blur", () => element.removeAttribute("tabindex"), { once: true });
    }
  }
  element.focus();
};

// htmx puts the focus back after a swap only on an element with the id of the one which had it; a
// swap which replaces the focused control with one of another id leaves it on the body. Where there
// is nothing better to give it to, the focus goes to the main.
const focusMain = () => {
  const main = document.querySelector("main");
  if (main) {
    focusScripted(main);
  }
};

// a key press which an input method editor took while it composes: Safari reports the key which
// commits or cancels a composition with an "isComposing" of false and a key code of 229
const IME_KEY_CODE = 229;
const composing = (event) => event.isComposing || event.keyCode === IME_KEY_CODE;

// the text goes into a live region after the region was emptied - a text said twice in a row is
// announced again - and a moment later, for assistive technology to see a change; a region which
// left the page meanwhile is left alone, and so is one for which "current" says the text is no
// longer the one to say (a later one replaced it)
const ANNOUNCE_DELAY = 50;
const announce = (status, text, current = () => true) => {
  status.textContent = "";
  setTimeout(() => {
    if (status.isConnected && current()) {
      status.textContent = text;
    }
  }, ANNOUNCE_DELAY);
};

// the element of the root which is the part of the given name, marked by the attribute
const part = (root, attribute, name) => root.querySelector(`[${attribute}="${name}"]`);

// a text with its "{name}" placeholders filled from the values, in one pass: a value which holds a
// placeholder is not filled again, and a placeholder without a value stays as it is
const filled = (template, values) =>
  template.replace(/\{(?<key>\w+)\}/gu, (match, key) =>
    Object.hasOwn(values, key) ? values[key] : match,
  );

// where a key which moves through the items of a list goes - "next" or "previous" from the item at
// the index (-1 when none is reached yet), both wrapping around the ends of the list, or the
// "first" or the "last" one; any other direction is a mistake of the caller
const moved = (items, index, direction) => {
  const last = items.length - 1;
  switch (direction) {
    case "next":
      return items[(index + 1) % items.length];
    case "previous":
      return items[index === -1 ? last : (index - 1 + items.length) % items.length];
    case "first":
      return items[0];
    case "last":
      return items[last];
    default:
      throw new Error(`unknown direction ${direction}`);
  }
};

// registers what runs once the content of the page is there: after every swap, and for the content
// of the page itself when it announces READY (the event does not bubble: caught on its way down to
// the body)
const onContent = (handler) => {
  document.addEventListener("htmx:after:swap", handler);
  document.addEventListener(READY, handler, true);
};

export {
  ANNOUNCE_DELAY,
  announce,
  composing,
  FOCUSABLE,
  filled,
  focused,
  focusMain,
  focusScripted,
  formSentBy,
  isHidden,
  moved,
  onContent,
  part,
};
