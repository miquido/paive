// the calendar of a date field (CALENDAR): a popover beside a real date input, whose days are drawn
// here. The server writes the rest of the panel - its buttons, the heads of the week, the words. The
// browser opens the panel from its button, closes it on Escape and a click outside and gives the
// focus back; popovers.js places it.
// It is there only where the main pointer is fine and the browser lets the button of its own picker
// be hidden: Chromium by its pseudo-element, while WebKit draws none. Both know the parts of a date
// input as pseudo-elements, and Firefox, which always draws its button, knows none ("CSS.supports"
// says so, though it takes any "-webkit-" one in a rule). Elsewhere the button stays hidden and the
// picker of the browser is the only one. Where the calendar is there, the gestures which open that
// picker - a click in the field (WebKit), Space, F4, Alt+Down - are held off, the keys opening the
// calendar. WebKit opens it on the release of Space as well.
// A day is the milliseconds of its midnight in UTC, as "valueAsNumber" of the input gives it. The
// state is the page: the chosen day is the value of the input, the shown month the one of the day
// which can take the focus (tabindex 0). Whether a day can be picked is asked of the browser, by a
// copy of the input which is not in the page, so "min", "max" and "step" count as it counts them.
// A swap brings the button hidden and the days empty. What it took is given back as soon as it placed
// its content, before anything else can run: a calendar which was open then is open, on the same day
// and with the focus where it was, unless the swap was a navigation. One which was closed before - by
// the reader, a day picked, a dialog of the answer - stays closed.
import { invokerOf, invokersOf } from "./anchor.js";
import { filled } from "./dom.js";
import {
  CALENDAR,
  CALENDAR_DAY,
  CALENDAR_FROM_FIELD,
  CALENDAR_HEADING,
  CALENDAR_MONTHS,
  CALENDAR_OUTSIDE,
  CALENDAR_STEP,
  CALENDAR_TODAY,
  CALENDAR_WEEK_START,
  READY,
} from "./hooks.js";

const PANEL = `[data-${CALENDAR}]`;
const DAY = `td[data-${CALENDAR_DAY}]`;
const CURRENT = `${DAY}[tabindex="0"]`;
const STEP = `button[data-${CALENDAR_STEP}]`;

const FINE = "(pointer: fine)";
const PARTS = "selector(::-webkit-datetime-edit)";

const DAY_LENGTH = 86_400_000;
const WEEK = 7;
const YEAR = 12;
// every month fits, so the panel keeps its height
const WEEKS = 6;
// the ends of the calendar a date input knows
const FIRST = Date.parse("0001-01-01");
const LAST = Date.parse("9999-12-31");
const ISO_LENGTH = 10;

const within = (value, first, last) => Math.min(Math.max(value, first), last);
const isoOf = (day) => new Date(day).toISOString().slice(0, ISO_LENGTH);
const monthOf = (day) => {
  const date = new Date(day);
  return date.getUTCFullYear() * YEAR + date.getUTCMonth();
};
const firstOf = (day) => new Date(day).setUTCDate(1);

// the same day of a month further on, or the last one of a shorter month
const shifted = (day, months) => {
  const month = within(monthOf(day) + months, monthOf(FIRST), monthOf(LAST));
  // the day 0 of the month after it
  const last = new Date(0).setUTCFullYear(Math.floor(month / YEAR), (month % YEAR) + 1, 0);
  return new Date(last).setUTCDate(
    Math.min(new Date(day).getUTCDate(), new Date(last).getUTCDate()),
  );
};

const active = () => globalThis.matchMedia(FINE).matches && CSS.supports(PARTS);

const isOpen = (panel) => panel.matches(":popover-open");
const fieldOf = (panel) => document.getElementById(panel.getAttribute(`data-${CALENDAR}`));
const isEditable = (field) => field !== null && !field.readOnly && !field.matches(":disabled");
const currentOf = (panel) => panel.querySelector(CURRENT);
const dayOf = (cell) => Date.parse(cell.getAttribute(`data-${CALENDAR_DAY}`));
const weekStartOf = (panel) => Number(panel.getAttribute(`data-${CALENDAR_WEEK_START}`));
// how far into its week a day is
const weekdayOf = (panel, day) => (new Date(day).getUTCDay() - weekStartOf(panel) + WEEK) % WEEK;

// the panel of the calendar which stands in for the picker of the element, if there is one
const panelOf = (element) =>
  element.matches?.("input[type=date]") && element.id && active()
    ? document.querySelector(`[data-${CALENDAR}="${CSS.escape(element.id)}"]`)
    : null;

// the value of the field; for none, or one typed in part, today within the bounds of the field
const openingDay = (panel, field) => {
  if (!Number.isNaN(field.valueAsNumber)) {
    return within(field.valueAsNumber, FIRST, LAST);
  }
  const [min, max] = [field.min, field.max].map((bound) => Date.parse(bound));
  return within(
    Date.parse(panel.getAttribute(`data-${CALENDAR_TODAY}`)),
    Number.isNaN(min) ? FIRST : min,
    Number.isNaN(max) ? LAST : max,
  );
};

const cellOf = (day, { current, field, probe, today }) => {
  const cell = document.createElement("td");
  if (day < FIRST || day > LAST) {
    return cell;
  }
  probe.value = isoOf(day);
  const { rangeOverflow, rangeUnderflow, stepMismatch } = probe.validity;
  cell.textContent = `${new Date(day).getUTCDate()}`;
  cell.setAttribute(`data-${CALENDAR_DAY}`, probe.value);
  if (monthOf(day) === monthOf(current)) {
    cell.tabIndex = day === current ? 0 : -1;
  } else {
    cell.setAttribute(`data-${CALENDAR_OUTSIDE}`, "");
  }
  if (day === field.valueAsNumber) {
    cell.setAttribute("aria-selected", "true");
  }
  if (probe.value === today) {
    cell.setAttribute("aria-current", "date");
  }
  if (rangeOverflow || rangeUnderflow || stepMismatch) {
    cell.setAttribute("aria-disabled", "true");
  }
  return cell;
};

const drawHead = (panel, current) => {
  const heading = panel.querySelector("[aria-live]");
  const date = new Date(current);
  const text = filled(panel.getAttribute(`data-${CALENDAR_HEADING}`), {
    month: JSON.parse(panel.getAttribute(`data-${CALENDAR_MONTHS}`))[date.getUTCMonth()],
    year: `${date.getUTCFullYear()}`,
  });
  // written only when it changes, so a month is announced once
  if (heading.textContent !== text) {
    heading.textContent = text;
  }
  // not disabled: the button at an end of the calendar keeps the focus
  for (const button of panel.querySelectorAll(STEP)) {
    const months = Number(button.getAttribute(`data-${CALENDAR_STEP}`));
    button.setAttribute("aria-disabled", String(shifted(current, months) === current));
  }
};

// the month of the current day, with the days of the months beside it which fill its weeks
const draw = (panel, current) => {
  const field = fieldOf(panel);
  const context = {
    current,
    field,
    probe: field.cloneNode(false),
    today: panel.getAttribute(`data-${CALENDAR_TODAY}`),
  };
  const first = firstOf(current) - weekdayOf(panel, firstOf(current)) * DAY_LENGTH;
  const rows = Array.from({ length: WEEKS }, (_, week) => {
    const row = document.createElement("tr");
    row.append(
      ...Array.from({ length: WEEK }, (_cell, index) =>
        cellOf(first + (week * WEEK + index) * DAY_LENGTH, context),
      ),
    );
    return row;
  });
  panel.querySelector("tbody").replaceChildren(...rows);
  drawHead(panel, current);
};

const setCurrent = (panel, cell) => {
  currentOf(panel).tabIndex = -1;
  cell.tabIndex = 0;
};

// the focus moves to a day, whose month is drawn when another one is shown
const focusDay = (panel, day) => {
  if (monthOf(day) === monthOf(dayOf(currentOf(panel)))) {
    setCurrent(panel, panel.querySelector(`[data-${CALENDAR_DAY}="${isoOf(day)}"]`));
  } else {
    draw(panel, day);
  }
  currentOf(panel).focus();
};

// as the native pickers do, picking the day which is chosen closes the calendar and changes nothing
const pick = (panel, cell) => {
  if (cell.getAttribute("aria-disabled") === "true") {
    return;
  }
  const field = fieldOf(panel);
  if (isEditable(field) && dayOf(cell) !== field.valueAsNumber) {
    field.value = cell.getAttribute(`data-${CALENDAR_DAY}`);
    field.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
    field.dispatchEvent(new Event("change", { bubbles: true }));
  }
  // a listener of the change may have taken the field out of the page
  if (panel.isConnected && isOpen(panel)) {
    panel.hidePopover();
  }
};

// where a key goes from a day, null for a key which is none of the calendar's
const target = (panel, day, { key, shiftKey }) => {
  const rtl = globalThis.getComputedStyle(panel).direction === "rtl";
  const forward = rtl ? -1 : 1;
  switch (key) {
    case "ArrowLeft":
      return day - forward * DAY_LENGTH;
    case "ArrowRight":
      return day + forward * DAY_LENGTH;
    case "ArrowUp":
      return day - WEEK * DAY_LENGTH;
    case "ArrowDown":
      return day + WEEK * DAY_LENGTH;
    case "Home":
      return day - weekdayOf(panel, day) * DAY_LENGTH;
    case "End":
      return day + (WEEK - 1 - weekdayOf(panel, day)) * DAY_LENGTH;
    case "PageUp":
      return shifted(day, shiftKey ? -YEAR : -1);
    case "PageDown":
      return shifted(day, shiftKey ? YEAR : 1);
    default:
      return null;
  }
};

// what Tab goes through: the buttons and the grid, as one stop
const stopsOf = (panel) => [...panel.querySelectorAll(`${STEP}, ${CURRENT}`)];

// Tab stays in the panel. Every stop is reached by script: Safari skips the buttons by default
const onTab = (panel, event) => {
  const stops = stopsOf(panel);
  const index = stops.indexOf(document.activeElement);
  const next = event.shiftKey ? index - 1 : index + 1;
  event.preventDefault();
  stops.at(next % stops.length).focus();
};

const onDayKey = (panel, cell, event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    // the key which opened the calendar may still be held
    if (!event.repeat) {
      pick(panel, cell);
    }
    return;
  }
  const day = target(panel, dayOf(cell), event);
  if (day !== null) {
    event.preventDefault();
    focusDay(panel, within(day, FIRST, LAST));
  }
};

const onPanelKey = (panel, event) => {
  if (event.ctrlKey || event.metaKey) {
    return;
  }
  if (event.key === "Tab") {
    onTab(panel, event);
    return;
  }
  const cell = event.target.closest(DAY);
  if (cell && !event.altKey) {
    onDayKey(panel, cell, event);
  }
};

// the keys which open the picker of a browser; Alt+F4 closes the window
const opens = ({ altKey, key }) =>
  key === " " || (key === "F4" && !altKey) || (key === "ArrowDown" && altKey);

const onKeyDown = (event) => {
  if (event.defaultPrevented || !(event.target instanceof Element)) {
    return;
  }
  const around = event.target.closest(PANEL);
  if (around) {
    onPanelKey(around, event);
    return;
  }
  const panel = panelOf(event.target);
  // the key which picked a day may still be held, and the focus is back on what opened the calendar
  if (event.repeat && (panel ?? event.target.popoverTargetElement)?.matches(PANEL)) {
    if (event.key === "Enter" || opens(event)) {
      event.preventDefault();
    }
    return;
  }
  if (panel && opens(event)) {
    event.preventDefault();
    if (!isOpen(panel)) {
      panel.showPopover({ source: invokerOf(panel) });
    }
  }
};

const onKeyUp = (event) => {
  if (event.key === " " && panelOf(event.target)) {
    event.preventDefault();
  }
};

const onClick = (event) => {
  if (!(event.target instanceof Element)) {
    return;
  }
  const panel = event.target.closest(PANEL);
  if (!panel) {
    if (panelOf(event.target)) {
      event.preventDefault();
    }
    return;
  }
  const button = event.target.closest(STEP);
  const cell = event.target.closest(DAY);
  if (button) {
    const months = Number(button.getAttribute(`data-${CALENDAR_STEP}`));
    draw(panel, shifted(dayOf(currentOf(panel)), months));
  } else if (cell) {
    pick(panel, cell);
  }
};

// a press on what takes no focus in the panel leaves the focus where it is
const onMouseDown = (event) => {
  if (event.target.closest?.(PANEL) && !event.target.closest(`${STEP}, ${DAY}[tabindex]`)) {
    event.preventDefault();
  }
};

// a day which took the focus from a press of the pointer is the current one
const onFocusIn = (event) => {
  const cell = event.target.closest?.(`${DAY}[tabindex="-1"]`);
  if (cell) {
    setCurrent(cell.closest(PANEL), cell);
  }
};

const onBeforeToggle = (event) => {
  const panel = event.target;
  if (!(panel.matches?.(PANEL) && event.newState === "open")) {
    return;
  }
  const field = fieldOf(panel);
  if (!(active() && isEditable(field))) {
    event.preventDefault();
    return;
  }
  panel.toggleAttribute(`data-${CALENDAR_FROM_FIELD}`, document.activeElement === field);
  draw(panel, openingDay(panel, field));
  // the browser gives it the focus as it shows the panel
  currentOf(panel).autofocus = true;
};

// closed, a calendar the field opened gives the focus back to the field: the browser does not always
// (WebKit after a day was picked), and popovers.js, which runs next, would give it to the button. A
// focus which the reader moved elsewhere stays there
const onToggle = (event) => {
  const panel = event.target;
  if (
    panel.matches?.(PANEL) &&
    event.newState === "closed" &&
    panel.hasAttribute(`data-${CALENDAR_FROM_FIELD}`)
  ) {
    const focused = document.activeElement;
    if (focused === document.body || focused === invokerOf(panel) || panel.contains(focused)) {
      fieldOf(panel)?.focus();
    }
  }
};

// the calendars of the page. One which fades out as it leaves (transitions.js) has lost its ids, so no
// button names it: it is none of them any more
const panelsNow = () =>
  [...document.querySelectorAll(PANEL)].filter((panel) => panel.id && invokerOf(panel));

// the buttons are shown where the calendars are active, and hidden, with an open calendar closed,
// where they are not any more; the focus of a hidden one goes to its field
const sync = () => {
  const shown = active();
  for (const panel of panelsNow()) {
    const buttons = [...invokersOf(panel)];
    if (!shown && isOpen(panel)) {
      panel.hidePopover();
    }
    if (!shown && buttons.includes(document.activeElement)) {
      fieldOf(panel)?.focus();
    }
    for (const button of buttons) {
      button.hidden = !shown;
    }
  }
};

// what a swap may take away: the open calendar - its day, whether the field opened it, and the stop
// which has the focus - or the focus of the button of a closed one
const heldNow = () => {
  const panels = panelsNow();
  const panel = panels.find((other) => isOpen(other) && currentOf(other));
  if (panel) {
    const open = {
      day: dayOf(currentOf(panel)),
      fromField: panel.hasAttribute(`data-${CALENDAR_FROM_FIELD}`),
      stop: stopsOf(panel).indexOf(document.activeElement),
    };
    return { id: panel.id, open, panel };
  }
  const closed = panels.find((other) => invokerOf(other) === document.activeElement);
  return closed ? { id: closed.id, open: null, panel: closed } : null;
};

// htmx may wait before it places what it brings (a transition), and the reader goes on meanwhile. So
// what is held is kept up to date until the swap is done. The browser tells when a calendar closes,
// at once by "beforetoggle", and says nothing when an open one leaves the page. A dialog which opens
// closes it too, which WebKit does not tell, but both tell of the dialog. The focus of a calendar just
// closed is on its way to the button
const onBeforeSwap = (event) => {
  const { ctx, tasks } = event.detail;
  const swap = { ended: new AbortController(), held: heldNow() };
  const { signal } = swap.ended;
  const update = ({ target: element }) => {
    if (element.closest?.(PANEL)) {
      swap.held = heldNow();
    }
  };
  // the button of a closed calendar loses its focus to what the reader goes on to
  const moveOn = ({ target: element }) => {
    const { held } = swap;
    if (held?.open === null && element.closest?.("button") !== invokerOf(held.panel)) {
      swap.held = null;
    }
  };
  // a navigation of any swap, this one or another, leaves the page the calendar was in
  const forget = ({ detail }) => {
    if (detail.task.target === document.body) {
      swap.held = null;
    }
  };
  const release = ({ newState, target: element }) => {
    const closes =
      newState === "closed" ? element === swap.held?.panel : element instanceof HTMLDialogElement;
    if (swap.held && closes) {
      swap.held = { ...swap.held, open: null };
    }
  };
  // after the listeners of install(), which change the day
  document.addEventListener("click", update, { signal });
  document.addEventListener("focusin", update, { signal });
  document.addEventListener("focusin", moveOn, { signal });
  document.addEventListener("mousedown", moveOn, { signal });
  document.addEventListener("htmx:after:settle", forget, { signal });
  document.addEventListener("toggle", update, { capture: true, signal });
  document.addEventListener("beforetoggle", release, { capture: true, signal });
  ctx.pvCalendar = swap;
  for (const task of tasks ?? []) {
    task.pvCalendar = swap;
  }
};

const reopen = (panel, { day, fromField, stop }) => {
  if (!isOpen(panel)) {
    // where the focus goes back to once the calendar is closed
    (fromField ? fieldOf(panel) : invokerOf(panel))?.focus();
    panel.showPopover({ source: invokerOf(panel) });
  }
  if (!isOpen(panel)) {
    return;
  }
  if (!isEditable(fieldOf(panel))) {
    panel.hidePopover();
    return;
  }
  panel.toggleAttribute(`data-${CALENDAR_FROM_FIELD}`, fromField);
  draw(panel, day);
  stopsOf(panel)[stop]?.focus();
};

const restore = (panel, { open }) => {
  if (!active()) {
    return;
  }
  if (open === null) {
    if (document.activeElement === document.body) {
      invokerOf(panel).focus();
    }
    return;
  }
  // a task elsewhere left the calendar as it is
  if (!(isOpen(panel) && currentOf(panel))) {
    reopen(panel, open);
  }
};

// a navigation gives nothing back. A calendar which a morph of the body left open, without its days,
// is closed as the other swaps close it: put in its place again, with no event and no focus given back
const leave = () => {
  const panel = document.querySelector(`${PANEL}:popover-open`);
  if (panel && !currentOf(panel)) {
    panel.replaceWith(panel);
  }
};

const onAfterSettle = (event) => {
  const { task } = event.detail;
  const swap = task.pvCalendar;
  if (!swap) {
    return;
  }
  sync();
  if (task.target === document.body) {
    leave();
  } else if (swap.held) {
    const panel = document.getElementById(swap.held.id);
    if (!panel?.matches(PANEL)) {
      // another task of the answer may bring it
      return;
    }
    restore(panel, swap.held);
  }
  swap.held = heldNow();
};

const onFinallySwap = (event) => {
  event.detail.ctx.pvCalendar?.ended.abort();
};

export const install = () => {
  document.addEventListener("beforetoggle", onBeforeToggle, true);
  document.addEventListener("toggle", onToggle, true);
  document.addEventListener("click", onClick);
  document.addEventListener("mousedown", onMouseDown);
  document.addEventListener("keydown", onKeyDown);
  document.addEventListener("keyup", onKeyUp);
  document.addEventListener("focusin", onFocusIn);
  document.addEventListener("htmx:before:swap", onBeforeSwap);
  document.addEventListener("htmx:after:settle", onAfterSettle);
  document.addEventListener("htmx:finally:swap", onFinallySwap);
  document.addEventListener(READY, sync, true);
  globalThis.matchMedia(FINE).addEventListener("change", sync);
};
