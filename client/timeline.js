// the day headings of a timeline (TIMELINE) and the announcement of its
// live entries. The server writes a heading - an li holding a heading element, marked
// data-day-heading - before the first entry (data-day) of each day; entries swapped in later (older
// ones paged in at the end, live ones at the top) come without, so after any swap the headings of
// every timeline are put right: one before the first entry of each day, none elsewhere. A list
// which is right is left alone - nothing is rebuilt, so no node loses the focus. The heading made
// here is the one the server writes (it carries no class, the list styles it), at the level the
// list holds as data-heading-level.
//
// An entry which the live stream puts at the top is announced politely: a hidden status beside
// the list (data-timeline-status) gets its title. The list is not an aria-live region, as that
// would read the older entries paged in as well; only a swap which the list itself requested - its
// stream, not the load more button of its end - is announced.
import {
  READY,
  TIMELINE,
  TIMELINE_DAY,
  TIMELINE_DAY_HEADING,
  TIMELINE_DAY_LABEL,
  TIMELINE_HEADING_LEVEL,
  TIMELINE_STATUS,
  TIMELINE_TITLE,
} from "./hooks.js";

const LIST = `[data-${TIMELINE}]`;
const DAY = `[data-${TIMELINE_DAY}]`;
const ENTRY = `:scope > ${DAY}`;
const HEADING = `[data-${TIMELINE_DAY_HEADING}]`;
const TITLE = `[data-${TIMELINE_TITLE}]`;
const STATUS = `[data-${TIMELINE_STATUS}]`;
const DEFAULT_LEVEL = 3;
const MIN_LEVEL = 2;
const MAX_LEVEL = 6;
// the status is emptied first, so a title said twice in a row is announced again
const ANNOUNCE_DELAY = 50;
const announced = new WeakMap();

const dayOf = (entry) => entry.getAttribute(`data-${TIMELINE_DAY}`);

const headingOf = (list, entry) => {
  const level = Math.min(
    Math.max(
      Number(list.getAttribute(`data-${TIMELINE_HEADING_LEVEL}`)) || DEFAULT_LEVEL,
      MIN_LEVEL,
    ),
    MAX_LEVEL,
  );
  const heading = document.createElement(`h${level}`);
  heading.textContent =
    entry.getAttribute(`data-${TIMELINE_DAY_LABEL}`) ?? entry.getAttribute(`data-${TIMELINE_DAY}`);
  const item = document.createElement("li");
  item.setAttribute(`data-${TIMELINE_DAY_HEADING}`, entry.getAttribute(`data-${TIMELINE_DAY}`));
  item.append(heading);
  return item;
};

const normalise = (list) => {
  let day = null;
  // the heading just before, which is kept only if the next entry opens its day
  let pending = null;
  for (const child of [...list.children]) {
    if (child.matches(HEADING)) {
      pending?.remove();
      pending = child;
    } else if (child.matches(DAY)) {
      if (dayOf(child) === day) {
        pending?.remove();
      } else if (pending?.getAttribute(`data-${TIMELINE_DAY_HEADING}`) !== dayOf(child)) {
        pending?.remove();
        child.before(headingOf(list, child));
      }
      day = dayOf(child);
      pending = null;
    } else {
      // the button which loads more, or anything else: no entry follows the heading
      pending?.remove();
      pending = null;
    }
  }
  pending?.remove();
};

const normaliseAll = () => {
  for (const list of document.querySelectorAll(LIST)) {
    normalise(list);
  }
};

const announce = (list) => {
  const status = list.nextElementSibling;
  const newest = list.querySelector(ENTRY);
  if (!(status?.matches(STATUS) && newest) || announced.get(list) === newest) {
    return;
  }
  announced.set(list, newest);
  const title = newest.querySelector(TITLE)?.textContent ?? "";
  status.textContent = "";
  setTimeout(() => {
    status.textContent = title;
  }, ANNOUNCE_DELAY);
};

const onAfterSwap = (event) => {
  normaliseAll();
  const source = event.detail.ctx?.sourceElement;
  if (source instanceof Element && source.matches(LIST)) {
    announce(source);
  }
};

export const install = () => {
  document.addEventListener("htmx:after:swap", onAfterSwap);
  // "pv:ready" does not bubble: caught on its way down to the body
  document.addEventListener(READY, normaliseAll, true);
};
