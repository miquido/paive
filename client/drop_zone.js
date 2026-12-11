// a drop zone (DROP_ZONE): the wrapper "[data-drop-zone]" holds a real
// file input, which sends the files with the form, and the parts "[data-drop-zone-part]". Files
// dropped on the zone and files chosen in the dialog of the input are checked against what the
// wrapper says (the types it accepts, the size of a file, the number of files); the ones which pass
// are put in the input, the others are told in its error element ("<id>-error") and the input
// is marked invalid until the next choice which is all valid. The files held are listed with their
// sizes, by the steps, words and marks the wrapper carries, and a button which removes each. Files
// the browser puts back in an input (a page restored from the back-forward cache, a form restored
// on reload) are listed and checked like a choice when a zone appears and on "pageshow". Without
// this script the zone is a plain file input. A chat composer with attachments is such a zone too,
// whose files chat.js takes out, puts back and adds to through the functions exported at the end,
// so the files held have this module as their one owner. A zone with a text of files added (the
// composer) says it in its status of the files a drop, a paste or a putting back adds, by their
// names: only those, not the whole list again.
import { announce, part as domPart, filled, onContent } from "./dom.js";
import { afterReset } from "./forms.js";
import {
  DROP_ZONE,
  DROP_ZONE_ACCEPT,
  DROP_ZONE_ADDED,
  DROP_ZONE_BYTES_TEXT,
  DROP_ZONE_DECIMAL_MARK,
  DROP_ZONE_DRAGGING,
  DROP_ZONE_GROUP_MARK,
  DROP_ZONE_ITEM,
  DROP_ZONE_KILOBYTE,
  DROP_ZONE_KILOBYTES_TEXT,
  DROP_ZONE_LIST,
  DROP_ZONE_MAX_FILES,
  DROP_ZONE_MAX_SIZE,
  DROP_ZONE_MEGABYTE,
  DROP_ZONE_MEGABYTES_TEXT,
  DROP_ZONE_NAME,
  DROP_ZONE_PART,
  DROP_ZONE_REMOVE,
  DROP_ZONE_SIZE,
  DROP_ZONE_STATUS,
  DROP_ZONE_TOO_LARGE,
  DROP_ZONE_TOO_MANY,
  DROP_ZONE_WRONG_TYPE,
  ERROR_SUFFIX,
} from "./hooks.js";

const ROOT = `[data-${DROP_ZONE}]`;
const PART = `data-${DROP_ZONE_PART}`;
const TENTHS = 10;
// the places between which the mark of the thousands goes
const THOUSANDS = /\B(?=(?:\d{3})+$)/gu;
const LAST_CHARACTER = -1;
const FIRST = 0;

// the files each input holds, as the script left them: choosing again in the dialog replaces
// "files" of the input, so what was held before is kept here
const held = new WeakMap();
// the zones the files are being dragged over, by the number of elements of them entered
const entered = new WeakMap();
// the inputs a "change" is being dispatched on by this script, which it does not answer
const dispatching = new WeakSet();

const part = (root, name) => domPart(root, PART, name);
const inputOf = (root) => root.querySelector("input[type=file]");
const textOf = (root, name) => root.getAttribute(`data-${name}`);
const numberOf = (root, name) => {
  const value = Number.parseInt(textOf(root, name) ?? "", 10);
  return Number.isFinite(value) ? value : null;
};

const language = () => document.documentElement.lang || undefined;

// a size as the server writes one (size_text of components/_drop_zone.py), by the steps, the
// words and the marks the zone carries: bytes, else kilobytes or megabytes, one decimal at most,
// rounded half up - so a file shows the same size held in a composer and sent in a message
const sized = (root, bytes) => {
  const kilobyte = numberOf(root, DROP_ZONE_KILOBYTE);
  const megabyte = numberOf(root, DROP_ZONE_MEGABYTE);
  const [text, divisor] =
    bytes >= megabyte
      ? [DROP_ZONE_MEGABYTES_TEXT, megabyte]
      : bytes >= kilobyte
        ? [DROP_ZONE_KILOBYTES_TEXT, kilobyte]
        : [DROP_ZONE_BYTES_TEXT, 1];
  // rounded as the server rounds, in whole numbers, for any size below 2**53 / 10 bytes (900 TB):
  // the quotient is rounded once, a half is exact, and no other quotient comes near enough to one
  const tenths = Math.round((bytes * TENTHS) / divisor);
  const rest = tenths % TENTHS;
  const whole = String((tenths - rest) / TENTHS).replace(
    THOUSANDS,
    () => textOf(root, DROP_ZONE_GROUP_MARK) ?? "",
  );
  const size =
    rest === FIRST ? whole : `${whole}${textOf(root, DROP_ZONE_DECIMAL_MARK) ?? ""}${rest}`;
  return filled(textOf(root, text) ?? "", { size });
};

const keyOf = (file) => `${file.name}\u0000${file.size}\u0000${file.lastModified}`;

const accepts = (accept, file) => {
  const tokens = accept
    .split(",")
    .map((token) => token.trim().toLowerCase())
    .filter(Boolean);
  if (tokens.length === FIRST) {
    return true;
  }
  const name = file.name.toLowerCase();
  const type = file.type.toLowerCase();
  return tokens.some((token) => {
    if (token.startsWith(".")) {
      return name.endsWith(token);
    }
    // "image/*" is every type which starts with "image/"
    return token.endsWith("/*")
      ? type.startsWith(token.slice(FIRST, LAST_CHARACTER))
      : type === token;
  });
};

const heldBy = (input) => held.get(input) ?? [...input.files];

const setFiles = (input, files) => {
  const transfer = new DataTransfer();
  for (const file of files) {
    transfer.items.add(file);
  }
  input.files = transfer.files;
  held.set(input, files);
};

const sameFiles = (first, second) =>
  first.length === second.length &&
  first.every((file, index) => keyOf(file) === keyOf(second[index]));

const notify = (input) => {
  dispatching.add(input);
  try {
    input.dispatchEvent(new Event("change", { bubbles: true }));
  } finally {
    dispatching.delete(input);
  }
};

// the message of the refused files, or the end of it: the element the input is described by
const say = (input, messages) => {
  const slot = document.getElementById(`${input.id}${ERROR_SUFFIX}`);
  if (slot) {
    slot.textContent = messages.join(" ");
  }
  if (messages.length > FIRST) {
    input.setAttribute("aria-invalid", "true");
  } else {
    input.removeAttribute("aria-invalid");
  }
};

const render = (root) => {
  const input = inputOf(root);
  const list = part(root, DROP_ZONE_LIST);
  const template = part(root, DROP_ZONE_ITEM);
  if (!(input && list && template)) {
    return;
  }
  list.replaceChildren();
  for (const file of heldBy(input)) {
    const item = template.content.firstElementChild.cloneNode(true);
    const name = part(item, DROP_ZONE_NAME);
    name.textContent = file.name;
    // the whole name, where the look cuts a long one short
    name.title = file.name;
    part(item, DROP_ZONE_SIZE).textContent = sized(root, file.size);
    const remove = part(item, DROP_ZONE_REMOVE);
    for (const attribute of ["aria-label", "title"]) {
      remove.setAttribute(
        attribute,
        filled(remove.getAttribute(attribute) ?? "", { name: file.name }),
      );
    }
    list.append(item);
  }
  list.hidden = list.childElementCount === FIRST;
};

// the files of "after" which "before" has not, told in the status of a zone which tells of them
const tell = (root, before, after) => {
  const template = textOf(root, DROP_ZONE_ADDED);
  const status = part(root, DROP_ZONE_STATUS);
  const known = new Set(before.map(keyOf));
  const added = after.filter((file) => !known.has(keyOf(file))).map((file) => file.name);
  if (template !== null && status && added.length > FIRST) {
    announce(status, filled(template, { names: new Intl.ListFormat(language()).format(added) }));
  }
};

// the files given joined to the ones held, the valid ones only; what is refused is told
const take = (root, incoming) => {
  const input = inputOf(root);
  // not what the dialog just put in the input: that is what is being chosen
  const before = held.get(input) ?? [];
  const accept = textOf(root, DROP_ZONE_ACCEPT) ?? "";
  const maxSize = numberOf(root, DROP_ZONE_MAX_SIZE);
  // one is a single-file input, no attribute is no limit
  const maxFiles = numberOf(root, DROP_ZONE_MAX_FILES);
  const single = maxFiles === 1;
  const messages = [];
  const kept = single ? [] : [...before];
  const known = new Set(kept.map(keyOf));
  let tooMany = false;
  for (const file of incoming) {
    if (!accepts(accept, file)) {
      messages.push(filled(textOf(root, DROP_ZONE_WRONG_TYPE) ?? "", { name: file.name }));
    } else if (maxSize !== null && file.size > maxSize) {
      messages.push(
        filled(textOf(root, DROP_ZONE_TOO_LARGE) ?? "", {
          limit: sized(root, maxSize),
          name: file.name,
        }),
      );
    } else if (!known.has(keyOf(file))) {
      if (maxFiles !== null && kept.length >= maxFiles) {
        tooMany = true;
      } else {
        known.add(keyOf(file));
        kept.push(file);
      }
    }
  }
  if (tooMany) {
    messages.push(filled(textOf(root, DROP_ZONE_TOO_MANY) ?? "", { limit: String(maxFiles) }));
  }
  // a choice which gave nothing to hold does not empty a single-file input
  return { kept: single && kept.length === FIRST ? [...before] : kept, messages };
};

// what the user chose or dropped, taken in: put in the input, listed, and the refused ones told
const choose = (root, incoming, { changed }) => {
  const input = inputOf(root);
  const before = [...input.files];
  const { kept, messages } = take(root, incoming);
  setFiles(input, kept);
  say(input, messages);
  render(root);
  // a change of the dialog was already told, with the files it chose; the input, focused, reads
  // them out itself
  if (!(changed && sameFiles(before, kept))) {
    notify(input);
  }
  if (!changed) {
    tell(root, before, kept);
  }
};

const rootOf = (event) => event.target.closest?.(ROOT) ?? null;

const hasFiles = (event) => event.dataTransfer?.types?.includes("Files") ?? false;

const onDragEnter = (event) => {
  const root = rootOf(event);
  if (root && hasFiles(event)) {
    event.preventDefault();
    entered.set(root, (entered.get(root) ?? FIRST) + 1);
    if (!inputOf(root).matches(":disabled")) {
      root.setAttribute(`data-${DROP_ZONE_DRAGGING}`, "");
    }
  }
};

const onDragOver = (event) => {
  const root = rootOf(event);
  if (root && hasFiles(event)) {
    // allowed to drop here, unless the input is disabled
    event.preventDefault();
    event.dataTransfer.dropEffect = inputOf(root).matches(":disabled") ? "none" : "copy";
  }
};

const stopDragging = (root) => {
  entered.delete(root);
  root.removeAttribute(`data-${DROP_ZONE_DRAGGING}`);
};

const onDragLeave = (event) => {
  const root = rootOf(event);
  if (root) {
    const count = (entered.get(root) ?? FIRST) - 1;
    if (count > FIRST) {
      entered.set(root, count);
    } else {
      stopDragging(root);
    }
  }
};

const onDrop = (event) => {
  const root = rootOf(event);
  if (!(root && hasFiles(event))) {
    return;
  }
  // the browser would open the file in place of the page
  event.preventDefault();
  stopDragging(root);
  const input = inputOf(root);
  if (!input.matches(":disabled")) {
    choose(root, [...(event.dataTransfer.files ?? [])], { changed: false });
  }
};

const onDragEnd = () => {
  for (const root of document.querySelectorAll(`[data-${DROP_ZONE_DRAGGING}]`)) {
    stopDragging(root);
  }
};

const onChange = (event) => {
  const input = event.target;
  const root = input.closest?.(ROOT);
  if (root && input === inputOf(root) && !dispatching.has(input)) {
    choose(root, [...input.files], { changed: true });
  }
};

const onClick = (event) => {
  const button = event.target.closest?.(`[${PART}="${DROP_ZONE_REMOVE}"]`);
  const root = button?.closest(ROOT);
  if (!root) {
    return;
  }
  const input = inputOf(root);
  const items = [...part(root, DROP_ZONE_LIST).children];
  const index = items.indexOf(button.closest("li"));
  const files = heldBy(input).filter((_, at) => at !== index);
  setFiles(input, files);
  say(input, []);
  render(root);
  const buttons = [...root.querySelectorAll(`[${PART}="${DROP_ZONE_REMOVE}"]`)];
  // the button which took the place of the one removed, else the last one, else the input
  (buttons[Math.min(index, buttons.length - 1)] ?? input).focus();
  notify(input);
};

// a reset empties the input: the list and the message follow
const onReset = (form) => {
  for (const root of form.querySelectorAll(ROOT)) {
    const input = inputOf(root);
    held.delete(input);
    say(input, []);
    render(root);
  }
};

// the files an input holds without a choice of the user - put back by the browser - listed, and
// told if they break a limit; the files already listed are only listed again, so it may run twice
const restore = (root) => {
  const input = inputOf(root);
  if (!input) {
    return;
  }
  const files = [...input.files];
  const before = held.get(input);
  if (before && sameFiles(before, files)) {
    render(root);
  } else if (files.length > FIRST) {
    held.delete(input);
    choose(root, files, { changed: true });
  }
};

const restoreAll = () => {
  for (const root of document.querySelectorAll(ROOT)) {
    restore(root);
  }
};

const onPageShow = (event) => {
  if (event.persisted) {
    restoreAll();
  }
};

// the files the input of a zone holds
export const heldFiles = (root) => heldBy(inputOf(root));

// files put in the input of a zone as they are, already taken once - none to empty it: listed, and
// the message of refused files cleared
export const holdFiles = (root, files) => {
  const input = inputOf(root);
  const before = heldBy(input);
  setFiles(input, files);
  say(input, []);
  render(root);
  tell(root, before, files);
};

// files given to a zone other than by its input or a drop (pasted): taken as a drop is
export const addFiles = (root, files) => choose(root, files, { changed: false });

export const install = () => {
  document.addEventListener("dragenter", onDragEnter);
  document.addEventListener("dragover", onDragOver);
  document.addEventListener("dragleave", onDragLeave);
  document.addEventListener("drop", onDrop);
  document.addEventListener("dragend", onDragEnd);
  document.addEventListener("change", onChange);
  document.addEventListener("click", onClick);
  onContent(restoreAll);
  // the event of a page shown is fired at the document, on its way to the window
  document.addEventListener("pageshow", onPageShow);
  afterReset.push(onReset);
};
