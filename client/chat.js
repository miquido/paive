// the chat components (components/_chat.py): the log keeps its end in view, the composer is
// cleared once its request is built and sends on Enter.

// a chat log (CHAT_LOG) shows its end when it first appears and keeps it
// in view while messages are swapped into it - only when it was at the end before the swap, so a
// reader who scrolled up is not pulled down. The geometry is read once, before the swap, and
// only of the logs the swap touches; it travels on the context to the event after. Smooth
// scrolling is left out for a user who asks for less motion.
import { composing } from "./dom.js";
import { CHAT_COMPOSER, CHAT_LOG, ERROR_SUFFIX, SHOW } from "./hooks.js";

const LOG = `[data-${CHAT_LOG}]`;
const COMPOSER = `[data-${CHAT_COMPOSER}]`;
const NEAR_END = 48;
const known = new WeakSet();
// a smooth scroll still on its way leaves the log short of its end: until it should be done,
// the log counts as at the end, so a message arriving meanwhile is followed too
const arriving = new WeakMap();

const atEnd = (log) =>
  performance.now() < (arriving.get(log) ?? 0) ||
  log.scrollHeight - log.scrollTop - log.clientHeight <= NEAR_END;

const toEnd = (log, smooth) => {
  const animated = smooth && !globalThis.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (animated) {
    arriving.set(log, performance.now() + 600);
  }
  log.scrollTo({ behavior: animated ? "smooth" : "instant", top: log.scrollHeight });
};

// a log which is not shown (in a hidden panel) has no height to scroll: it waits
const settle = () => {
  for (const log of document.querySelectorAll(LOG)) {
    if (!known.has(log) && log.clientHeight > 0) {
      known.add(log);
      toEnd(log, false);
    }
  }
};

const onBeforeSwap = (event) => {
  const { ctx, tasks } = event.detail;
  const following = new Set();
  for (const candidate of [ctx.target, ...(tasks ?? []).map((task) => task.target)]) {
    const target = typeof candidate === "string" ? document.querySelector(candidate) : candidate;
    const log = target instanceof Element ? target.closest(LOG) : null;
    if (log && known.has(log) && atEnd(log)) {
      following.add(log);
    }
  }
  ctx.pvFollowing = following;
};

const onAfterSwap = (event) => {
  for (const log of event.detail.ctx?.pvFollowing ?? []) {
    toEnd(log, true);
  }
  settle();
};

// the form of a chat composer (CHAT_COMPOSER) is not a reset-on-success
// form: its text area is cleared as soon as the request is built. "htmx:before:request" comes
// after htmx collected the body (a FormData of its own, which later edits do not touch) and
// before the fetch, so the text sent is kept on the context and the area is free for the next
// message while the answer is on its way. The focus stays in the area, also when the Send button
// was clicked (or left on the body, as Safari does). "htmx:finally:request" comes from every end of
// a request, after the swap. An answer which is not 2xx (4xx, 5xx) was put into the error element
// of the area (hx-status of the form, "<area id>-error", which the area is described by): the
// area is marked invalid - unless nothing was put there (an answer which swaps nothing and shows a
// toast instead). A 2xx empties that element and removes the mark. When the answer was not 2xx, or the request
// failed (no response at all), the sent text is put back - only into an area which is still
// empty; what was typed meanwhile is left alone - with the caret at its end.
const composerArea = (source) =>
  source instanceof Element && source.matches("form") && source.closest(COMPOSER)
    ? source.querySelector("textarea")
    : null;

const onBeforeRequest = (event) => {
  const { ctx } = event.detail;
  const area = composerArea(ctx.sourceElement);
  if (area) {
    ctx.pvComposerText = area.value;
    area.value = "";
    // on the body is where Safari leaves the focus after a click on a button
    const active = document.activeElement;
    if (!active || active === document.body || ctx.sourceElement.contains(active)) {
      area.focus();
    }
  }
};

const HTTP_OK_MIN = 200;
const HTTP_OK_END = 300;
const HTTP_ERROR_MIN = 400;

const showAnswer = (area, status) => {
  const slot = document.getElementById(`${area.id}${ERROR_SUFFIX}`);
  if (status >= HTTP_ERROR_MIN) {
    // invalid only with a message to tell why: an answer which swapped nothing (a toast of the
    // server, "HX-Reswap: none") leaves the error element empty
    if (slot && slot.textContent.trim() !== "") {
      area.setAttribute("aria-invalid", "true");
    } else {
      area.removeAttribute("aria-invalid");
    }
  } else if (status >= HTTP_OK_MIN && status < HTTP_OK_END) {
    area.removeAttribute("aria-invalid");
    if (slot) {
      slot.textContent = "";
    }
  }
};

const onFinallyRequest = (event) => {
  const { ctx } = event.detail;
  const area = composerArea(ctx.sourceElement);
  const text = ctx.pvComposerText;
  ctx.pvComposerText = null;
  if (!area) {
    return;
  }
  showAnswer(area, ctx.response?.raw?.status ?? 0);
  if (text && !ctx.response?.raw?.ok && area.value === "") {
    area.value = text;
    area.setSelectionRange(text.length, text.length);
  }
};

// the text area of a chat composer (CHAT_COMPOSER) sends on Enter and
// writes a new line on Shift+Enter. Not while an input method composes a character (its Enter
// commits it - Safari reports that with keyCode 229) and not with another modifier. The form is
// submitted the way a click on its button does it, so htmx and the browser's checks run; a blank
// text is not sent from the keyboard.
const onKeyDown = (event) => {
  const area = event.target;
  if (
    event.key !== "Enter" ||
    event.shiftKey ||
    event.altKey ||
    event.ctrlKey ||
    event.metaKey ||
    composing(event) ||
    !(area instanceof HTMLTextAreaElement) ||
    !area.closest(COMPOSER)
  ) {
    return;
  }
  event.preventDefault();
  if (area.value.trim() !== "") {
    area.form?.requestSubmit();
  }
};

export const install = () => {
  document.addEventListener("htmx:before:swap", onBeforeSwap);
  // a log in a hidden panel has no height until the panel is shown (SHOW in _events.py,
  // sent by the tabs): it goes to its end then
  document.addEventListener(SHOW, settle);
  document.addEventListener("htmx:after:swap", onAfterSwap);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", settle, { once: true });
  } else {
    settle();
  }
  document.addEventListener("htmx:before:request", onBeforeRequest);
  document.addEventListener("htmx:finally:request", onFinallyRequest);
  document.addEventListener("keydown", onKeyDown);
};
