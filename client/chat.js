// the chat components (components/_chat.py): the log keeps its end in view, the composer is
// cleared once its request is built and sends on Enter, and an answer streamed to the composer can
// be stopped; its items left pending say how it ended.

// a chat log (CHAT_LOG) shows its end when it first appears and keeps it
// in view while messages are swapped into it - only when it was at the end before the swap, so a
// reader who scrolled up is not pulled down. The geometry is read once, before the swap, and
// only of the logs the swap touches; it travels on the context to the event after. Smooth
// scrolling is left out for a user who asks for less motion.
import { composing } from "./dom.js";
import { addFiles, heldFiles, holdFiles } from "./drop_zone.js";
import {
  CHAT_APPROVAL,
  CHAT_COMPOSER,
  CHAT_END,
  CHAT_INTERRUPTED,
  CHAT_LOG,
  CHAT_PENDING,
  CHAT_PENDING_LINE,
  CHAT_STOP,
  CHAT_STOPPED,
  CHAT_STREAM,
  CHAT_STREAMING,
  DROP_ZONE,
  ERROR_SUFFIX,
  SHOW,
} from "./hooks.js";

const LOG = `[data-${CHAT_LOG}]`;
const COMPOSER = `[data-${CHAT_COMPOSER}]`;
const PENDING = `[data-${CHAT_PENDING}]`;
const APPROVAL = `[data-${CHAT_APPROVAL}]`;
const STOP = `[data-${CHAT_STOP}]`;
const STREAM = `data-${CHAT_STREAM}`;
const FILES = `[data-${DROP_ZONE}]`;
const NEAR_END = 48;
const LINES = /\r\n|\r|\n/u;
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
const composerForm = (source) =>
  source instanceof Element && source.matches("form") && source.closest(COMPOSER) ? source : null;

const composerArea = (source) => composerForm(source)?.querySelector("textarea") ?? null;

// the files of a composer which takes them (ChatAttachments): a drop zone around the composer,
// whose files are taken and put back with the text
const filesOf = (form) => form?.querySelector(FILES) ?? null;

// the element holding Send and Stop of a composer. CHAT_STREAM on it, from the opening of an event
// stream answering the form to the end of its request, is the one record of that stream -
// "streaming", or "stopped" once Stop was pressed. Its style shows Stop and hides Send by it, so an
// answer which does not stream never shows Stop.
const controlsOf = (form) => form?.querySelector(STOP)?.parentElement ?? null;

const onBeforeRequest = (event) => {
  const { ctx } = event.detail;
  const area = composerArea(ctx.sourceElement);
  if (area) {
    ctx.pvComposerText = area.value;
    area.value = "";
    const files = filesOf(ctx.sourceElement);
    if (files) {
      ctx.pvComposerFiles = heldFiles(files);
      holdFiles(files, []);
    }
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
  const sentFiles = ctx.pvComposerFiles ?? [];
  ctx.pvComposerText = null;
  ctx.pvComposerFiles = null;
  if (!area) {
    return;
  }
  showAnswer(area, ctx.response?.raw?.status ?? 0);
  // a stream which placed no item (it failed or was stopped first) sent nothing of the message:
  // its text is put back as for a refusal. Read before the end of the stream is handled below
  const streamedNothing =
    controlsOf(composerForm(ctx.sourceElement))?.hasAttribute(STREAM) && !ctx.pvChatPlaced?.size;
  const failed = !ctx.response?.raw?.ok || streamedNothing;
  if (text && failed && area.value === "") {
    area.value = text;
    area.setSelectionRange(text.length, text.length);
  }
  // the files likewise, only into a composer which holds none: those chosen meanwhile stay
  const files = filesOf(ctx.sourceElement);
  if (files && sentFiles.length > 0 && failed && heldFiles(files).length === 0) {
    holdFiles(files, sentFiles);
  }
};

// the text area of a chat composer (CHAT_COMPOSER) sends on Enter and
// writes a new line on Shift+Enter. Not while an input method composes a character (its Enter
// commits it - Safari reports that with keyCode 229) and not with another modifier. The form is
// submitted the way a click on its button does it, so htmx and the browser's checks run; a blank
// text is not sent from the keyboard, unless the composer holds files.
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
  // while the answer streams Enter sends nothing: what is typed stays for the next message
  const files = filesOf(area.form);
  const filled = area.value.trim() !== "" || (files !== null && heldFiles(files).length > 0);
  if (filled && !controlsOf(area.form)?.hasAttribute(STREAM)) {
    area.form?.requestSubmit();
  }
};

// the text of a clipboard which holds no words of its own beside its files: none, or only their
// names, one a line - what a file manager writes there (Finder puts the name of a file copied)
const onlyNames = (text, files) => {
  const names = new Set(files.map((file) => file.name.trim()));
  return text
    .split(LINES)
    .map((line) => line.trim())
    .filter(Boolean)
    .every((line) => names.has(line));
};

// files pasted into the text area of a composer which takes them are held as dropped ones. A paste
// with a text of its own is the text's, though it holds files too - cells copied from a spreadsheet
// come with a picture of them - so files are taken only from a paste whose text is none or their
// names
const onPaste = (event) => {
  const area = event.target;
  const clipboard = event.clipboardData;
  const files = [...(clipboard?.files ?? [])];
  const zone =
    area instanceof HTMLTextAreaElement && area.closest(COMPOSER) ? filesOf(area.form) : null;
  if (zone && files.length > 0 && onlyNames(clipboard.getData("text/plain"), files)) {
    event.preventDefault();
    addFiles(zone, files);
  }
};

// an answer of a chat composer which is an event stream (ui.chat_stream): Stop and the end of its
// items. The focus is in the text area already (see onBeforeRequest); at the end it goes back
// from Stop, hidden in turn, to the text area.
const onStreamOpen = (event) => {
  controlsOf(composerForm(event.target))?.setAttribute(STREAM, CHAT_STREAMING);
};

// Stop aborts the request - the server sees the connection close; nothing else is sent
const onStopClick = (event) => {
  const stop = event.target instanceof Element ? event.target.closest(STOP) : null;
  const form = composerForm(stop?.form ?? null);
  const controls = controlsOf(form);
  if (form && controls?.getAttribute(STREAM) === CHAT_STREAMING) {
    controls.setAttribute(STREAM, CHAT_STOPPED);
    form.dispatchEvent(new CustomEvent("htmx:abort"));
  }
};

// The ids of the items a stream placed, kept on the context of its request (one for all its
// messages): the top-level elements of a message swapped into the target, the targets of the
// partials which morph an item. Only once the stream is open - a plain answer ends nothing.
const onStreamSwap = (event) => {
  const { ctx, tasks } = event.detail;
  if (!controlsOf(composerForm(ctx.sourceElement))?.hasAttribute(STREAM)) {
    return;
  }
  ctx.pvChatPlaced ??= new Set();
  for (const task of tasks ?? []) {
    const main = task.type === "main" ? [...(task.fragment?.children ?? [])] : [];
    // a partial whose id matches nothing has no target
    const placed = task.type === "partial" ? [task.target] : main;
    for (const element of placed) {
      if (element instanceof Element && element.id) {
        ctx.pvChatPlaced.add(element.id);
      }
    }
  }
};

// an item of the stream still pending at its end: the pending line and the busy mark go, and the
// text written hidden with the line for this end is shown. The parts of an item are the ones whose
// closest pending item it is, never those of an item in its content.
const finish = (item, end) => {
  const own = (part) => part.closest(PENDING) === item;
  const lines = [...item.querySelectorAll(`[data-${CHAT_PENDING_LINE}]`)].filter(own);
  const texts = [...item.querySelectorAll(`[data-${CHAT_END}="${end}"]`)].filter(own);
  for (const line of lines) {
    line.remove();
  }
  for (const text of texts) {
    text.hidden = false;
  }
  item.removeAttribute("aria-busy");
  item.removeAttribute(`data-${CHAT_PENDING}`);
};

const onStreamEnd = (event) => {
  const { ctx } = event.detail;
  const form = composerForm(ctx.sourceElement);
  const controls = controlsOf(form);
  const state = controls?.getAttribute(STREAM);
  if (!state) {
    return;
  }
  const end = state === CHAT_STOPPED ? CHAT_STOPPED : CHAT_INTERRUPTED;
  for (const id of ctx.pvChatPlaced ?? []) {
    const item = document.getElementById(id);
    if (item?.matches(PENDING)) {
      finish(item, end);
    }
  }
  ctx.pvChatPlaced = null;
  // read before Stop is hidden, which would leave the focus on the body
  if (document.activeElement === controls.querySelector(STOP)) {
    form.querySelector("textarea")?.focus();
  }
  controls.removeAttribute(STREAM);
};

// A morph puts the "open" of a details back to the HTML of the server. Of the chat items a
// partial morphs in a log, the state the reader left is read before the swap and given back after
// - not of a step waiting for approval (CHAT_APPROVAL), which the server writes open: one is not
// the reader's state before the swap, and one after it is open whatever the reader left.
// The focus on a button of a step waiting for approval is lost when the answer to the choice
// replaces the step. The script of the focus (focus.js) gives it to the first control of what was
// swapped in, else to the new step itself - a summary is no control of its list - so after the
// swap it goes on to the summary of the step of that id, where the reader acts on it, unless the
// answer put it somewhere else. A step without details keeps it.
const focusDecided = (id) => {
  const step = document.getElementById(id);
  const summary = step?.querySelector(":scope > summary");
  const active = document.activeElement;
  const lost = !active || active === document.body || !active.isConnected || active === step;
  if (summary && lost) {
    summary.focus();
  }
};

const onBeforeItemSwap = (event) => {
  const { ctx, tasks } = event.detail;
  const opened = [];
  for (const task of tasks ?? []) {
    const target = task.type === "partial" ? task.target : null;
    if (target instanceof Element && target.closest(LOG)) {
      for (const details of [target, ...target.querySelectorAll("details")]) {
        if (details instanceof HTMLDetailsElement && !details.matches(APPROVAL)) {
          opened.push([details, details.open]);
        }
      }
    }
  }
  ctx.pvOpened = opened;
  // the button which sent the request, or the focus in a step which a stream replaces
  ctx.pvDeciding =
    ctx.sourceElement?.closest?.(APPROVAL)?.id || document.activeElement?.closest?.(APPROVAL)?.id;
};

const onAfterItemSwap = (event) => {
  const { ctx } = event.detail;
  for (const [details, open] of ctx?.pvOpened ?? []) {
    if (details.isConnected && details.open !== open && !details.matches(APPROVAL)) {
      details.open = open;
    }
  }
  if (ctx?.pvDeciding) {
    focusDecided(ctx.pvDeciding);
  }
  if (ctx) {
    ctx.pvOpened = null;
    ctx.pvDeciding = null;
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
  document.addEventListener("paste", onPaste);
  document.addEventListener("htmx:sse:after:connection", onStreamOpen);
  document.addEventListener("click", onStopClick);
  document.addEventListener("htmx:before:swap", onStreamSwap);
  document.addEventListener("htmx:before:swap", onBeforeItemSwap);
  document.addEventListener("htmx:after:swap", onAfterItemSwap);
  document.addEventListener("htmx:finally:request", onStreamEnd);
};
