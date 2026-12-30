// a combobox and a multi-select (COMBOBOX in _hooks.py): the native control - a
// select, a select multiple or an input with a datalist - owns the value and is what the form
// sends; this module puts a widget in its place once the script is there, the WAI-ARIA combobox
// with a listbox popup: a text input which keeps the focus, a list of options which the arrow
// keys move through by "aria-activedescendant", and, for a multi-select, the chosen values as a
// list of chips. Choosing writes into the native control. A control which is not enhanced - no
// script, a script which failed - stays what it is.
//
// The wrapper "[data-combobox]" holds the kind ("select", "multiple" or "input") and the parts
// are "[data-combobox-part]". The list is made here from the options of the native control, and
// by the endpoint of the suggestions (ui.suggested) once the text is typed, which is the "hx-get"
// of the text input: the text is its query, written in "htmx:config:request".
import { perFrame, place, reset } from "./anchor.js";
import { announce, composing, part as domPart, filled, moved } from "./dom.js";
import { afterReset } from "./forms.js";
import {
  COMBOBOX,
  COMBOBOX_ADDED,
  COMBOBOX_CHIP,
  COMBOBOX_CHIP_TEXT,
  COMBOBOX_CHIPS,
  COMBOBOX_CUSTOM,
  COMBOBOX_EMPTY,
  COMBOBOX_INPUT,
  COMBOBOX_INPUT_KIND,
  COMBOBOX_LABEL,
  COMBOBOX_LIST,
  COMBOBOX_MULTIPLE,
  COMBOBOX_NATIVE,
  COMBOBOX_PART,
  COMBOBOX_REMOVE,
  COMBOBOX_REMOVED,
  COMBOBOX_SELECT,
  COMBOBOX_STATUS,
  COMBOBOX_VALUE,
  COMBOBOX_WIDGET,
  OPTION_ACTIVE,
  OPTION_EMPTY,
  OPTION_VALUE,
  QUERY_PARAM,
} from "./hooks.js";

const ROOT = `[data-${COMBOBOX}]`;
const PART = `data-${COMBOBOX_PART}`;
const VALUE = `data-${OPTION_VALUE}`;
const ACTIVE = `data-${OPTION_ACTIVE}`;
const EMPTY = `data-${OPTION_EMPTY}`;
// marks the item of a group of options, which only this script writes and reads
const GROUP = "data-combobox-group";
const GAP = 2;

const enhanced = new WeakSet();
// what the user did to the text since the list was last built: the text filters the options only
// once it was typed, not while it only shows the value chosen
const typed = new WeakSet();
// the datalist of an input which the script took the "list" from
const datalists = new WeakMap();
let counter = 0;

const part = (root, name) => domPart(root, PART, name);

const partsOf = (root) => ({
  chips: part(root, COMBOBOX_CHIPS),
  input: part(root, COMBOBOX_INPUT),
  kind: root.getAttribute(`data-${COMBOBOX}`),
  list: part(root, COMBOBOX_LIST),
  native: part(root, COMBOBOX_NATIVE),
  status: part(root, COMBOBOX_STATUS),
  template: part(root, COMBOBOX_CHIP),
  value: part(root, COMBOBOX_VALUE),
});

const rootOf = (node) => node?.closest?.(ROOT) ?? null;

const hasSuggestions = (input) => input.hasAttribute("hx-get");

// ---- what the native control holds --------------------------------------------------------

// every option of the native control - the choices, not the empty option of a select - with the
// group it is in; those of a datalist are read the same way
const entriesOf = (root) => {
  const { kind, native, input } = partsOf(root);
  const source = kind === COMBOBOX_INPUT_KIND ? datalists.get(input) : native;
  const entries = [];
  const add = (option, group) => {
    if (option.value !== "") {
      entries.push({
        disabled: option.disabled,
        group,
        label: option.textContent || option.value,
        value: option.value,
      });
    }
  };
  for (const child of source?.children ?? []) {
    if (child.tagName === "OPTGROUP") {
      for (const option of child.children) {
        add(option, child.label);
      }
    } else {
      add(child, null);
    }
  }
  return entries;
};

const chosenOptions = (native) =>
  [...native.options].filter((option) => option.selected && option.value !== "");

const chosenValues = (root) => {
  const { kind, native, value } = partsOf(root);
  return kind === COMBOBOX_INPUT_KIND
    ? new Set([value.value])
    : new Set(chosenOptions(native).map((o) => o.value));
};

const changed = (control) => {
  control.dispatchEvent(new Event("change", { bubbles: true }));
};

// ---- the list -----------------------------------------------------------------------------

const optionOf = (entry) => {
  const item = document.createElement("li");
  item.setAttribute("role", "option");
  item.setAttribute(VALUE, entry.value);
  item.textContent = entry.label;
  if (entry.disabled) {
    item.setAttribute("aria-disabled", "true");
  }
  return item;
};

const groupOf = (list, label, items) => {
  counter += 1;
  const item = document.createElement("li");
  item.setAttribute("role", "presentation");
  item.setAttribute(GROUP, "");
  const name = document.createElement("span");
  name.id = `${list.id}-group-${counter}`;
  name.textContent = label;
  const group = document.createElement("ul");
  group.setAttribute("role", "group");
  group.setAttribute("aria-labelledby", name.id);
  group.append(...items);
  item.append(name, group);
  return item;
};

const optionsOf = (list) => [...list.querySelectorAll(`[role=option]:not([${EMPTY}])`)];

// the options which the keys reach: shown and enabled
const reachable = (list) =>
  optionsOf(list).filter((item) => !item.hidden && item.getAttribute("aria-disabled") !== "true");

const isOpen = (list) => list.matches(":popover-open");

const setActive = (root, item) => {
  const { input, list } = partsOf(root);
  for (const old of list.querySelectorAll(`[${ACTIVE}]`)) {
    old.removeAttribute(ACTIVE);
  }
  if (item) {
    item.setAttribute(ACTIVE, "");
    input.setAttribute("aria-activedescendant", item.id);
    item.scrollIntoView({ block: "nearest" });
  } else {
    input.removeAttribute("aria-activedescendant");
  }
};

// the list from the options of the native control
const build = (root) => {
  const { list } = partsOf(root);
  const nodes = [];
  const groups = new Map();
  for (const entry of entriesOf(root)) {
    if (entry.group === null) {
      nodes.push(optionOf(entry));
    } else {
      if (!groups.has(entry.group)) {
        groups.set(entry.group, []);
        nodes.push(entry.group);
      }
      groups.get(entry.group).push(optionOf(entry));
    }
  }
  list.replaceChildren(
    ...nodes.map((node) =>
      typeof node === "string" ? groupOf(list, node, groups.get(node)) : node,
    ),
  );
};

// the text of an option with what was typed in bold. The option is named by its whole text then: a
// text in pieces may be read in pieces. A text whose lower case is of another length (the dotted
// capital I) is left plain, as a place in the one is not the same place in the other
const mark = (item, query) => {
  const text = item.textContent;
  const lower = text.toLowerCase();
  if (query === "" || lower.length !== text.length || !lower.includes(query)) {
    if (item.firstElementChild) {
      item.textContent = text;
      item.removeAttribute("aria-label");
    }
    return;
  }
  // one box in the flex row of the option, so that the spaces between the pieces stay
  const line = document.createElement("span");
  let end = 0;
  for (let at = lower.indexOf(query); at !== -1; at = lower.indexOf(query, end)) {
    const found = document.createElement("b");
    found.textContent = text.slice(at, at + query.length);
    line.append(text.slice(end, at), found);
    end = at + query.length;
  }
  line.append(text.slice(end));
  item.replaceChildren(line);
  item.setAttribute("aria-label", text);
};

const tell = (root, text) => {
  announce(partsOf(root).status, text);
};

// the options shown: those the text matches - where the options are the page's own; what an
// endpoint answers is already what the text asks for. The ids the keys need are given here, and the
// list says when it is empty
const refresh = (root) => {
  const { input, list } = partsOf(root);
  const words = typed.has(input) ? input.value.trim().toLowerCase() : "";
  const query = hasSuggestions(input) ? "" : words;
  const chosen = chosenValues(root);
  for (const item of list.querySelectorAll(`[${EMPTY}=client]`)) {
    item.remove();
  }
  for (const item of optionsOf(list)) {
    counter += 1;
    item.id ||= `${list.id}-option-${counter}`;
    item.setAttribute("aria-selected", String(chosen.has(item.getAttribute(VALUE))));
    item.hidden = !item.textContent.toLowerCase().includes(query);
    mark(item, words);
  }
  for (const group of list.querySelectorAll(`[${GROUP}]`)) {
    group.hidden = !group.querySelector("[role=option]:not([hidden])");
  }
  // what the endpoint says for no options is there already; otherwise the list says it. It is an
  // option which is disabled: a list holds nothing else, and the keys skip it
  if (!(list.querySelector(`[${EMPTY}]`) || optionsOf(list).some((item) => !item.hidden))) {
    const empty = document.createElement("li");
    empty.setAttribute("role", "option");
    empty.setAttribute("aria-disabled", "true");
    empty.setAttribute(EMPTY, "client");
    empty.textContent = root.getAttribute(`data-${COMBOBOX_EMPTY}`);
    list.append(empty);
  }
  setActive(root, null);
};

const position = (root) => {
  const { input, kind, list, chips } = partsOf(root);
  const anchor = kind === COMBOBOX_MULTIPLE ? chips.parentElement : input;
  place(list, anchor, { gap: GAP, minWidth: anchor.getBoundingClientRect().width });
};

// the open list of a multi-select next to its box again, whose height its chips changed: on the
// side it is on, as a list which went to the other one would jump
const follow = (root) => {
  const { chips, list } = partsOf(root);
  if (isOpen(list)) {
    const box = chips.parentElement.getBoundingClientRect();
    const side = list.getBoundingClientRect().top < box.top ? "top" : "bottom";
    place(list, chips.parentElement, { flip: false, gap: GAP, minWidth: box.width, side });
  }
};

const open = (root) => {
  const { input, list } = partsOf(root);
  if (input.disabled) {
    return;
  }
  refresh(root);
  if (!isOpen(list)) {
    list.showPopover();
  }
  position(root);
  // the list is fixed in the top layer: it follows the input while the page moves under it
  window.addEventListener("resize", onScroll, { passive: true });
  window.addEventListener("scroll", onScroll, { capture: true, passive: true });
  input.setAttribute("aria-expanded", "true");
  const empty = list.querySelector(`[${EMPTY}]`);
  if (empty && !optionsOf(list).some((item) => !item.hidden)) {
    tell(root, empty.textContent);
  }
};

const close = (root) => {
  const { input, list } = partsOf(root);
  if (isOpen(list)) {
    list.hidePopover();
  }
  reset(list);
  if (!document.querySelector(`[${PART}=${COMBOBOX_LIST}]:popover-open`)) {
    window.removeEventListener("resize", onScroll);
    window.removeEventListener("scroll", onScroll, { capture: true });
  }
  input.setAttribute("aria-expanded", "false");
  setActive(root, null);
};

// ---- the chosen values --------------------------------------------------------------------

const labelOf = (option) => option.textContent || option.value;

const renderChips = (root) => {
  const { chips, native, template } = partsOf(root);
  chips.replaceChildren(
    ...chosenOptions(native).map((option) => {
      const chip = template.content.firstElementChild.cloneNode(true);
      chip.setAttribute(VALUE, option.value);
      part(chip, COMBOBOX_CHIP_TEXT).textContent = labelOf(option);
      const remove = part(chip, COMBOBOX_REMOVE);
      for (const name of ["aria-label", "title"]) {
        remove.setAttribute(name, filled(remove.getAttribute(name), { label: labelOf(option) }));
      }
      remove.disabled = native.disabled;
      return chip;
    }),
  );
};

// what the text input shows once nothing is being typed: the value chosen, none in a multi-select
const showValue = (root) => {
  const { input, kind, native } = partsOf(root);
  typed.delete(input);
  if (kind === COMBOBOX_SELECT) {
    const [chosen] = chosenOptions(native);
    input.value = chosen ? labelOf(chosen) : "";
  } else if (kind === COMBOBOX_MULTIPLE) {
    input.value = "";
  }
};

// what the text of an input which takes any text shows for the value it holds: the label the server
// wrote, which is the value itself where it has none
const showLabel = (input) => {
  input.value = input.getAttribute(`data-${COMBOBOX_LABEL}`) ?? input.defaultValue;
};

// the list, the chips and the text as the native control has them
const sync = (root) => {
  const { kind } = partsOf(root);
  for (const added of root.querySelectorAll(`option[data-${COMBOBOX_ADDED}]`)) {
    if (!added.selected) {
      added.remove();
    }
  }
  showValue(root);
  if (kind === COMBOBOX_MULTIPLE) {
    renderChips(root);
  }
  build(root);
  refresh(root);
};

// the option of the native control with the value, which the user typed or the server suggested
// where there is none
const optionFor = (native, value, label) => {
  let option = [...native.options].find((item) => item.value === value);
  if (!option) {
    option = new Option(label, value, false, false);
    option.setAttribute(`data-${COMBOBOX_ADDED}`, "");
    native.append(option);
  }
  return option;
};

const choose = (root, value, label) => {
  const { input, kind, native, value: sent } = partsOf(root);
  if (kind === COMBOBOX_INPUT_KIND) {
    // the text shows the label; the value is what is sent
    input.value = label;
    sent.value = value;
    typed.delete(input);
    changed(input);
    close(root);
    return;
  }
  const option = optionFor(native, value, label);
  const before = chosenOptions(native)
    .map((item) => item.value)
    .join("\n");
  option.selected = true;
  if (
    before !==
    chosenOptions(native)
      .map((item) => item.value)
      .join("\n")
  ) {
    changed(native);
  }
  if (kind === COMBOBOX_MULTIPLE) {
    tell(root, filled(root.getAttribute(`data-${COMBOBOX_ADDED}`), { label }));
  } else {
    sync(root);
    close(root);
  }
};

// the widget of a multi-select after its choices changed. An open list is the one the user picks
// from - what the text or the endpoint left of it: only its marks are brought up to date
const update = (root) => {
  if (isOpen(partsOf(root).list)) {
    renderChips(root);
    refresh(root);
  } else {
    sync(root);
  }
};

const unchoose = (root, value) => {
  const { native } = partsOf(root);
  const option = [...native.options].find((item) => item.value === value);
  if (!option) {
    return;
  }
  const label = labelOf(option);
  if (option.hasAttribute(`data-${COMBOBOX_ADDED}`)) {
    option.remove();
  } else {
    option.selected = false;
  }
  tell(root, filled(root.getAttribute(`data-${COMBOBOX_REMOVED}`), { label }));
  changed(native);
  update(root);
};

// an option of the list was picked: the choice of a combobox, which closes it. In a multi-select
// the option is chosen, or its choice taken back, and the list stays open with the option reached;
// the text which narrowed it stays too, selected, for the next one typed to replace it
const pick = (root, item) => {
  const { input, kind } = partsOf(root);
  const value = item.getAttribute(VALUE);
  if (kind !== COMBOBOX_MULTIPLE) {
    choose(root, value, item.textContent);
    return;
  }
  if (item.getAttribute("aria-selected") === "true") {
    unchoose(root, value);
  } else {
    choose(root, value, item.textContent);
    update(root);
  }
  setActive(root, item);
  input.select();
};

// the option of a control which takes any text which the text names: by its value or, whatever
// the case, by its label
const knownFor = (root, text) =>
  entriesOf(root).find(
    (entry) => entry.value === text || entry.label.toLowerCase() === text.toLowerCase(),
  );

// Enter in a multi-select which takes any text: the text is a choice of its own when it is none
// of the options
const addTyped = (root) => {
  const { input } = partsOf(root);
  const text = input.value.trim();
  if (text === "") {
    return false;
  }
  const known = knownFor(root, text);
  if (known?.disabled) {
    return true;
  }
  choose(root, known ? known.value : text, known ? known.label : text);
  // the text became a choice, and the list all of the options, that one among them
  sync(root);
  follow(root);
  return true;
};

const clear = (root) => {
  const { input, kind, native, value } = partsOf(root);
  input.value = "";
  if (kind === COMBOBOX_SELECT) {
    const before = native.value;
    native.value = "";
    if (before !== "") {
      changed(native);
    }
  } else if (kind === COMBOBOX_INPUT_KIND) {
    value.value = "";
    changed(input);
  }
  sync(root);
};

// ---- the keys -----------------------------------------------------------------------------

const move = (root, key) => {
  const { input, list } = partsOf(root);
  const items = reachable(list);
  if (items.length === 0) {
    return;
  }
  const index = items.findIndex((item) => item.id === input.getAttribute("aria-activedescendant"));
  setActive(root, moved(items, index, key === "ArrowDown" ? "next" : "previous"));
};

const activeItem = (root) => {
  const { input, list } = partsOf(root);
  const id = input.getAttribute("aria-activedescendant");
  return id ? list.querySelector(`[id="${CSS.escape(id)}"]`) : null;
};

const onArrow = (event, root) => {
  const { list } = partsOf(root);
  event.preventDefault();
  if (isOpen(list)) {
    move(root, event.key);
  } else {
    open(root);
    move(root, event.key);
  }
};

const onEnter = (event, root) => {
  const { kind, list } = partsOf(root);
  const item = isOpen(list) ? activeItem(root) : null;
  if (item) {
    event.preventDefault();
    pick(root, item);
    if (kind === COMBOBOX_MULTIPLE) {
      follow(root);
    }
  } else if (
    kind === COMBOBOX_MULTIPLE &&
    root.hasAttribute(`data-${COMBOBOX_CUSTOM}`) &&
    addTyped(root)
  ) {
    event.preventDefault();
  } else if (isOpen(list)) {
    // an open list with nothing reached: Enter only closes it, it does not send the form
    event.preventDefault();
    close(root);
  }
};

const onEscape = (event, root) => {
  const { input, kind, list } = partsOf(root);
  if (isOpen(list)) {
    event.preventDefault();
    event.stopPropagation();
    close(root);
  } else if (input.value !== "" || (kind === COMBOBOX_SELECT && chosenValues(root).size > 0)) {
    event.preventDefault();
    event.stopPropagation();
    clear(root);
  }
};

const onBackspace = (root) => {
  const { input, kind, native } = partsOf(root);
  if (kind === COMBOBOX_MULTIPLE && input.value === "") {
    const last = chosenOptions(native).at(-1);
    if (last) {
      unchoose(root, last.value);
      follow(root);
    }
  }
};

const onKeyDown = (event) => {
  const input = event.target;
  if (
    !(input instanceof Element && input.matches(`[${PART}=${COMBOBOX_INPUT}]`)) ||
    composing(event)
  ) {
    return;
  }
  const root = rootOf(input);
  if (!root || event.altKey || event.ctrlKey || event.metaKey) {
    return;
  }
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    onArrow(event, root);
  } else if (event.key === "Enter") {
    onEnter(event, root);
  } else if (event.key === "Escape") {
    onEscape(event, root);
  } else if (event.key === "Backspace") {
    onBackspace(root);
  } else if (event.key === "Tab" && partsOf(root).kind === COMBOBOX_MULTIPLE) {
    // the focus may go to the button of a chip, which is a part of the widget
    close(root);
  }
};

// ---- the pointer and the text -------------------------------------------------------------

const onInput = (event) => {
  const input = event.target;
  if (!(input instanceof Element && input.matches(`[${PART}=${COMBOBOX_INPUT}]`))) {
    return;
  }
  const root = rootOf(input);
  if (!root) {
    return;
  }
  typed.add(input);
  const { kind, native, value } = partsOf(root);
  // a typed text is the value, and no option is chosen any more - unless it names an option, which
  // is then the choice, as in a multi-select; a disabled option is none, its text is only a text
  if (kind === COMBOBOX_INPUT_KIND) {
    const text = input.value.trim();
    const known = text === "" ? undefined : knownFor(root, text);
    value.value = known && !known.disabled ? known.value : input.value;
  }
  // a text which is gone is a choice which is gone
  if (kind === COMBOBOX_SELECT && input.value === "" && native.value !== "") {
    native.value = "";
    changed(native);
  }
  // what an endpoint suggests opens the list once it answers
  if (!hasSuggestions(input)) {
    open(root);
  }
};

const onClick = (event) => {
  const { target } = event;
  if (!(target instanceof Element)) {
    return;
  }
  const item = target.closest("[role=option]");
  const root = rootOf(item ?? target);
  if (!root) {
    return;
  }
  const { input, list } = partsOf(root);
  if (item && list.contains(item)) {
    // the list of a multi-select stays where it is, though the box may have grown: the next option
    // is under the pointer. It goes back to the box once the pointer leaves it (onMouseOut), and
    // at once after a touch, which has no pointer to leave it
    if (item.getAttribute("aria-disabled") !== "true") {
      pick(root, item);
    }
    input.focus({ preventScroll: true });
    if (touched && partsOf(root).kind === COMBOBOX_MULTIPLE) {
      follow(root);
    }
    return;
  }
  const remove = target.closest(`[${PART}=${COMBOBOX_REMOVE}]`);
  if (remove) {
    unchoose(root, remove.closest("li").getAttribute(VALUE));
    follow(root);
    input.focus();
    return;
  }
  // the list opens on a click in the text, and in the box around it in a multi-select
  if (target === input || target === partsOf(root).chips?.parentElement) {
    input.focus();
    open(root);
  }
};

// the list is no place for the focus: pressing on it leaves it in the text, and so does the button
// of a chip, for which an open list would close in WebKit, where a button takes no focus
const NO_FOCUS = `[${PART}=${COMBOBOX_LIST}], [${PART}=${COMBOBOX_REMOVE}]`;
// whether the last press was a touch: not every browser says it of the click which follows
let touched = false;
const onPointerDown = ({ pointerType }) => {
  touched = pointerType === "touch";
};

const onMouseDown = (event) => {
  if (event.target instanceof Element && event.target.closest(NO_FOCUS)) {
    event.preventDefault();
  }
};

const onMouseOut = (event) => {
  const list = event.target.closest?.(`[${PART}=${COMBOBOX_LIST}]`);
  const root = list && !list.contains(event.relatedTarget) ? rootOf(list) : null;
  if (root && partsOf(root).kind === COMBOBOX_MULTIPLE) {
    follow(root);
  }
};

const onFocusOut = (event) => {
  const root = rootOf(event.target);
  if (!(root && event.target.matches?.(`[${PART}=${COMBOBOX_INPUT}]`))) {
    return;
  }
  if (!(event.relatedTarget instanceof Node && root.contains(event.relatedTarget))) {
    close(root);
    const { kind } = partsOf(root);
    if (kind !== COMBOBOX_INPUT_KIND) {
      showValue(root);
    }
    // the text is gone, and what an endpoint suggested for it goes too. The chips stay as they are:
    // the button of one may be what is being pressed
    if (kind === COMBOBOX_MULTIPLE) {
      build(root);
      refresh(root);
    }
  }
};

// the endpoint of the suggestions is asked with the text, as the query
const onConfig = (event) => {
  const source = event.detail.ctx.sourceElement;
  if (!(source instanceof Element && source.matches(`[${PART}=${COMBOBOX_INPUT}]`))) {
    return;
  }
  if (source.hasAttribute("hx-get")) {
    event.detail.ctx.request.body.set(QUERY_PARAM, source.value);
  } else {
    // the value of an input which takes any text is held by its hidden input; a control outside a
    // form does not send that along on its own
    const { value } = partsOf(rootOf(source));
    if (value) {
      event.detail.ctx.request.body.set(value.name, value.value);
    }
  }
};

// an answer of the endpoint is the content of the list: it opens while the user is typing
const onSwap = (event) => {
  const list = event.detail.ctx?.target;
  const root =
    list instanceof Element && list.matches(`[${PART}=${COMBOBOX_LIST}]`) ? rootOf(list) : null;
  if (root) {
    const { input } = partsOf(root);
    refresh(root);
    if (document.activeElement === input && typed.has(input)) {
      open(root);
    }
  }
};

const positionOpen = perFrame(() => {
  for (const list of document.querySelectorAll(`[${PART}=${COMBOBOX_LIST}]:popover-open`)) {
    const root = rootOf(list);
    if (root) {
      position(root);
    }
  }
});

// what scrolls inside a widget - its list, its text - does not move the widget
const onScroll = (event) => {
  if (!rootOf(event.target)) {
    positionOpen();
  }
};

// ---- the enhancement ----------------------------------------------------------------------

const enhance = (root) => {
  if (enhanced.has(root)) {
    return;
  }
  const { input, kind, list, native, widget } = {
    ...partsOf(root),
    widget: part(root, COMBOBOX_WIDGET),
  };
  if (!(input && list)) {
    return;
  }
  enhanced.add(root);
  // on the widget, not on the document as the others: WebKit on Linux sends no click for a touch of
  // what takes no focus, as an option, unless something below the document listens to it
  root.addEventListener("click", onClick);
  if (kind === COMBOBOX_INPUT_KIND) {
    datalists.set(input, document.getElementById(input.getAttribute("list")));
    // the text shows the label of the value, and a hidden input sends the value in its place; it
    // is what a form reads, so the text is not named
    const value = document.createElement("input");
    value.type = "hidden";
    value.setAttribute(PART, COMBOBOX_VALUE);
    value.name = input.name;
    value.value = input.value;
    value.disabled = input.disabled;
    input.removeAttribute("name");
    input.after(value);
    // the hidden input is as disabled as the text is, whenever that changes
    new MutationObserver(() => {
      value.disabled = input.disabled;
    }).observe(input, { attributeFilter: ["disabled"], attributes: true });
    showLabel(input);
    // the browser's own list would be a second one
    input.removeAttribute("list");
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-controls", list.id);
  } else if (native) {
    // the one control which is labelled and found by the error summary is the one the user sees
    const focused = document.activeElement === native;
    const { id } = native;
    native.id = `${id}-native`;
    input.id = id;
    native.hidden = true;
    widget.hidden = false;
    // what the user hears about the field belongs to the control they use, not the hidden one: a
    // refused form must not send the focus to the native control, nor read its error twice
    for (const name of ["aria-invalid", "aria-describedby"]) {
      const value = native.getAttribute(name);
      if (value !== null) {
        input.setAttribute(name, value);
        native.removeAttribute(name);
      }
    }
    if (focused) {
      input.focus();
    }
  }
  sync(root);
};

const enhanceAll = (scope) => {
  const roots = [...(scope.querySelectorAll?.(ROOT) ?? [])];
  if (scope.matches?.(ROOT)) {
    roots.push(scope);
  }
  for (const root of roots) {
    enhance(root);
  }
};

const onSettle = (event) => {
  for (const node of event.detail.newContent ?? []) {
    if (node instanceof Element) {
      enhanceAll(node);
    }
  }
};

// the native control is back at what the server wrote: the widget follows it
const onReset = (form) => {
  for (const root of form.querySelectorAll(ROOT)) {
    if (enhanced.has(root)) {
      close(root);
      const { input, kind, value } = partsOf(root);
      if (kind === COMBOBOX_INPUT_KIND) {
        value.value = input.defaultValue;
        showLabel(input);
      }
      sync(root);
    }
  }
};

export const install = () => {
  document.addEventListener("keydown", onKeyDown);
  document.addEventListener("input", onInput);
  document.addEventListener("pointerdown", onPointerDown);
  document.addEventListener("mousedown", onMouseDown);
  document.addEventListener("mouseout", onMouseOut);
  document.addEventListener("focusout", onFocusOut);
  document.addEventListener("htmx:config:request", onConfig);
  document.addEventListener("htmx:after:swap", onSwap);
  document.addEventListener("htmx:after:settle", onSettle);
  afterReset.push(onReset);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => enhanceAll(document), { once: true });
  } else {
    enhanceAll(document);
  }
};
