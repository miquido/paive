// the chat components (components/_chat.py): the log keeps its end in view, tells of the messages
// which arrive while the reader is scrolled up and loads its earlier messages in place; the
// composer turns Send primary while it holds a message, sends nothing blank, is cleared once its
// request is built and sends on Enter, keeps the files it sends as uploading chips, says when a
// send got no answer or lost it, gives a failed message back whole or not at all, and an answer
// streamed to it can be stopped; its items left pending say how it ended.

// a chat log (CHAT_LOG) shows its end when it first appears and keeps it
// in view while messages are swapped into it - only when it was at the end before the swap, so a
// reader who scrolled up is not pulled down. The geometry is read once, before the swap, and
// only of the logs the swap touches; it travels on the context to the event after. A message the
// reader sends takes the log to its end first. Smooth scrolling is left out for a user who asks
// for less motion. While a pointer is pressed in the log nothing scrolls it: the button under the
// pointer would move away before the release, and get no click (see onPress).
import { composing, filled, focused, focusScripted } from "./dom.js";
import { addFiles, hasFiles, heldFiles, holdFiles } from "./drop_zone.js";
import {
  BUSY,
  CHAT_APPROVAL,
  CHAT_ARRIVING,
  CHAT_COMPOSER,
  CHAT_EARLIER,
  CHAT_EARLIER_FAILED,
  CHAT_END,
  CHAT_FILLED,
  CHAT_INTERRUPTED,
  CHAT_LOG,
  CHAT_NEW,
  CHAT_NEW_COUNT,
  CHAT_NOT_RECEIVED,
  CHAT_NOT_SENT,
  CHAT_OWN,
  CHAT_PENDING,
  CHAT_PENDING_LINE,
  CHAT_RETRY,
  CHAT_STOP,
  CHAT_STOPPED,
  CHAT_STREAM,
  CHAT_STREAMING,
  DROP_ZONE,
  ERROR_SUFFIX,
  SHOW,
  STREAM_END,
} from "./hooks.js";
import { lossOf } from "./transport.js";

const LOG = `[data-${CHAT_LOG}]`;
const COMPOSER = `[data-${CHAT_COMPOSER}]`;
const PENDING = `[data-${CHAT_PENDING}]`;
const OWN = `[data-${CHAT_OWN}]`;
const APPROVAL = `[data-${CHAT_APPROVAL}]`;
const RETRY = `[data-${CHAT_RETRY}]`;
const EARLIER = `[data-${CHAT_EARLIER}]`;
const NEW = `[data-${CHAT_NEW}]`;
const NEW_COUNT = `data-${CHAT_NEW_COUNT}`;
const STOP = `[data-${CHAT_STOP}]`;
const STREAM = `data-${CHAT_STREAM}`;
const FILES = `[data-${DROP_ZONE}]`;
const NEAR_END = 48;
const LINES = /\r\n|\r|\n/u;
const ARRIVING = `data-${CHAT_ARRIVING}`;
// how long after a finger is lifted its click may come (ms): the browser waits for a double tap
const TAP = 400;
const known = new WeakSet();

// a smooth scroll still on its way leaves the log short of its end: until it should be done (the
// moment ARRIVING on the log holds), the log counts as at the end, so a message arriving meanwhile
// is followed too
const arriving = (log) => performance.now() < Number(log.getAttribute(ARRIVING) ?? 0);

// a log held by a press (pvHeld, see onPress) grows below what the reader sees: it counts as at the
// end while the reader is not above where it was followed from
const atEnd = (log) =>
  arriving(log) ||
  log.scrollTop >= log.pvHeld?.from - NEAR_END ||
  log.scrollHeight - log.scrollTop - log.clientHeight <= NEAR_END;

const toEnd = (log, smooth) => {
  const held = log.pvHeld;
  if (held) {
    // owed to the reader until the release; the log is followed from here if it was not yet
    held.owed = true;
    if (!atEnd(log)) {
      held.from = log.scrollTop;
    }
    return;
  }
  const animated = smooth && !globalThis.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (animated) {
    log.setAttribute(ARRIVING, String(performance.now() + 600));
  }
  log.scrollTo({ behavior: animated ? "smooth" : "instant", top: log.scrollHeight });
};

// a log which is not shown (in a hidden panel) has no height to scroll: it waits. The composers
// take the look of what they hold - restored by the browser, or put in by a swap
const settle = () => {
  for (const log of document.querySelectorAll(LOG)) {
    if (!known.has(log) && log.clientHeight > 0) {
      known.add(log);
      toEnd(log, false);
    }
  }
  for (const form of document.querySelectorAll(`form${COMPOSER}`)) {
    mark(form);
  }
};

// The button of a log (CHAT_NEW) which tells of the messages that arrived while the reader was
// scrolled up: their number is CHAT_NEW_COUNT on it, its text the template its CHAT_NEW holds. It
// stands after the items while it shows, as it floats at the bottom of the log (sticky), and
// before them while it is hidden, as the empty state of a log shows while nothing follows it. A
// button which moves keeps the focus it had. It is no live part of the log (aria-live off on it),
// so its showing and its count are not read out as a message.
const newOf = (log) => log.querySelector(`:scope > ${NEW}`);

const moveNew = (log, button, last) => {
  if ((last ? log.lastElementChild : log.firstElementChild) === button) {
    return;
  }
  const focused = document.activeElement === button;
  if (last) {
    log.append(button);
  } else {
    log.prepend(button);
  }
  if (focused) {
    button.focus({ preventScroll: true });
  }
};

const tellNew = (log, arrived) => {
  const button = newOf(log);
  if (!button || arrived === 0) {
    return;
  }
  const count = Number(button.getAttribute(NEW_COUNT) ?? 0) + arrived;
  button.setAttribute(NEW_COUNT, String(count));
  button.lastElementChild.textContent = filled(button.getAttribute(`data-${CHAT_NEW}`) ?? "", {
    count: String(count),
  });
  button.hidden = false;
  moveNew(log, button, true);
};

// the reader reached the end: the button goes, and the focus it held goes to the log
const seenAll = (log) => {
  const button = newOf(log);
  if (!button || button.hidden) {
    return;
  }
  if (document.activeElement === button) {
    log.focus({ preventScroll: true });
  }
  button.removeAttribute(NEW_COUNT);
  button.hidden = true;
  moveNew(log, button, false);
};

// a request of the first item of a log which loads the earlier messages (CHAT_EARLIER): the log is
// what is busy meanwhile (BUSY of the item names it for busy.js), and its earlier messages go in
// above what the reader sees, which stays where it is - read as the distance from the end. They
// are no news: the log is no live region (aria-live off on it) from before they go in until the
// frame after the swap was drawn, by when the accessibility tree took them in, so they are not
// read out, while what arrives later is
const earlierOf = (ctx) =>
  ctx?.sourceElement instanceof Element && ctx.sourceElement.matches(EARLIER)
    ? ctx.sourceElement.closest(LOG)
    : null;

// the log a target is or is in, of those the script keeps: a selector of the page or an element
const logOf = (candidate) => {
  const target = typeof candidate === "string" ? document.querySelector(candidate) : candidate;
  const log = target instanceof Element ? target.closest(LOG) : null;
  return log && known.has(log) ? log : null;
};

// The logs an answer swaps into are followed when they were at their end before the swap. In the
// others, the tasks which add at the end of the log (beforeend) are marked with it (pvUnseen, on
// the task, which ends with the answer): what each places is counted as it is placed (see
// onBeforeSettle), so two answers swapped at once - one waiting for a fade - count each their own
// items, and an item which changes in place is no new one. What comes into a log held by a press is
// counted too, and told at the release only if the log does not go to its end then.
const onBeforeSwap = (event) => {
  const { ctx, tasks } = event.detail;
  const following = new Set();
  const earlier = earlierOf(ctx);
  for (const candidate of [ctx.target, ...(tasks ?? []).map((task) => task.target)]) {
    const log = logOf(candidate);
    if (log && log !== earlier && atEnd(log)) {
      following.add(log);
    }
  }
  for (const task of tasks ?? []) {
    const log = logOf(task.target);
    if (log && log !== earlier && (log.pvHeld || !following.has(log))) {
      task.pvUnseen = log;
    }
  }
  ctx.pvFollowing = following;
  ctx.pvKept = earlier ? [earlier, earlier.scrollHeight - earlier.scrollTop] : null;
  // kept on the request: once the item has swapped itself out, the context names what came in
  ctx.pvQuiet = earlier;
  earlier?.setAttribute("aria-live", "off");
};

const onBeforeSettle = (event) => {
  const { task, newContent } = event.detail;
  const log = task?.pvUnseen;
  if (!log || task.swapSpec?.style !== "beforeend") {
    return;
  }
  const button = newOf(log);
  const arrived = (newContent ?? []).filter(
    (node) => node.parentElement === log && node !== button,
  ).length;
  if (log.pvHeld) {
    log.pvHeld.arrived += arrived;
  } else {
    tellNew(log, arrived);
  }
};

const onAfterSwap = (event) => {
  const { ctx } = event.detail;
  for (const log of ctx?.pvFollowing ?? []) {
    toEnd(log, true);
  }
  if (ctx?.pvKept) {
    const [log, fromEnd] = ctx.pvKept;
    log.scrollTop = log.scrollHeight - fromEnd;
  }
  if (ctx) {
    ctx.pvFollowing = null;
    ctx.pvKept = null;
  }
  settle();
};

// the log of the earlier messages is live again once their swap is over, however it ended (a swap
// another listener cancelled never gets to htmx:after:swap)
const onFinallySwap = (event) => {
  const { ctx } = event.detail;
  const log = ctx?.pvQuiet;
  if (ctx) {
    ctx.pvQuiet = null;
  }
  if (log?.getAttribute("aria-live") === "off") {
    requestAnimationFrame(() => requestAnimationFrame(() => log.removeAttribute("aria-live")));
  }
};

// a log scrolled to its end has nothing new below: the button goes. A held log which went further
// down is followed from there, so a reader who then scrolls up is seen to
const onScroll = (event) => {
  const log = event.target;
  if (!(log instanceof Element && log.matches(LOG))) {
    return;
  }
  if (log.pvHeld) {
    log.pvHeld.from = Math.max(log.pvHeld.from, log.scrollTop);
  }
  if (atEnd(log)) {
    seenAll(log);
  }
};

// A pointer pressed in a log holds it still until its click was delivered. The hold is a record on
// the log (pvHeld): "from", the scroll position the log is followed from (Infinity while it is not
// followed), "owed", whether a scroll to the end was held back, "arrived", the messages which came
// in, and "watch", which ends its listeners. A smooth scroll on its way stops at the press, and is
// owed: Chromium draws it ahead of what the script reads, up to a hundred pixels, and moves the log
// there a frame after it was stopped, so it is put back where it was pressed. At the release the
// log goes to its end if it is owed that and the reader did not scroll up meanwhile. The record is
// on the log and the listeners on the window, as the pressed element may be swapped out.
const hold = (log) => {
  const top = log.scrollTop;
  const held = {
    arrived: 0,
    from: atEnd(log) ? top : Number.POSITIVE_INFINITY,
    owed: arriving(log),
  };
  if (held.owed) {
    log.removeAttribute(ARRIVING);
    log.scrollTo({ behavior: "instant", top });
    requestAnimationFrame(() => {
      if (log.pvHeld === held) {
        held.from = top;
        log.scrollTo({ behavior: "instant", top });
      }
    });
  }
  return held;
};

const release = (log) => {
  const { arrived, owed, watch } = log.pvHeld;
  const followed = atEnd(log);
  watch.abort();
  log.pvHeld = null;
  if (!followed) {
    tellNew(log, arrived);
  } else if (owed) {
    toEnd(log, true);
  }
};

// The click of a mouse comes in the same task as its pointerup, that of a finger or a pen up to TAP
// later. A finger which pans the log gets a pointercancel as it starts: its end is the touchend,
// sent to the element it was put on even when that is gone. A release may be lost: a menu or a drag
// takes the pointer over, the window loses it, or it is seen only by the next move without a button
// or the next press - one in the same log takes the hold over.
const onPress = (event) => {
  const log = event.isPrimary ? logOf(event.target) : null;
  if (!log) {
    return;
  }
  const watch = new AbortController();
  log.pvHeld ??= hold(log);
  log.pvHeld.watch?.abort();
  log.pvHeld.watch = watch;
  const { signal } = watch;
  const options = { capture: true, signal };
  const end = () => {
    if (!signal.aborted) {
      release(log);
    }
  };
  const soon = () => setTimeout(end);
  const onLift = () => {
    setTimeout(end, event.pointerType === "mouse" ? 0 : TAP);
    globalThis.addEventListener("click", soon, options);
  };
  const touch = event.pointerType === "touch";
  const source = touch ? event.target : globalThis;
  for (const type of touch ? ["touchend", "touchcancel"] : ["pointerup", "pointercancel"]) {
    source.addEventListener(type, onLift, options);
  }
  for (const type of ["contextmenu", "dragstart", "pointerdown"]) {
    globalThis.addEventListener(type, soon, options);
  }
  // not captured: the blur of an element is no loss of the window
  globalThis.addEventListener("blur", soon, { signal });
  globalThis.addEventListener(
    "pointermove",
    (move) => {
      if (move.buttons === 0) {
        soon();
      }
    },
    options,
  );
};

const onNewClick = (event) => {
  const button = event.target instanceof Element ? event.target.closest(NEW) : null;
  const log = button?.closest(LOG);
  if (log) {
    log.focus({ preventScroll: true });
    seenAll(log);
    toEnd(log, true);
  }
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
// toast instead). A 2xx empties that element and removes the mark. When the answer was not 2xx, the
// request failed (no response at all, or one which broke off) or its stream placed nothing, the
// message is given back, its text with the caret at its end and its files - only whole, into a
// composer which holds nothing: once anything was typed or attached meanwhile neither comes back,
// so a file never joins a message it was not chosen for.
const composerForm = (source) =>
  source instanceof Element && source.matches("form") && source.closest(COMPOSER) ? source : null;

const composerArea = (source) => composerForm(source)?.querySelector("textarea") ?? null;

// the files of a composer which takes them (ChatAttachments): a drop zone around the composer,
// whose files are taken and put back with the text
const filesOf = (form) => form?.querySelector(FILES) ?? null;
const fileInputOf = (form) => filesOf(form)?.querySelector("input[type=file]") ?? null;

// the files a composer would send: those it holds while its input takes them - it is disabled
// while a message with files is sent, and a disabled input sends none
const sendable = (form) => {
  const input = fileInputOf(form);
  return input && !input.disabled ? heldFiles(filesOf(form)) : [];
};

// a composer holds a message: a text which is not blank, or files to send. It is marked by
// CHAT_FILLED, by which Send takes the primary look and the keys are told under the field
const holdsMessage = (form) =>
  (form.querySelector("textarea")?.value.trim() ?? "") !== "" || sendable(form).length > 0;

const mark = (form) => {
  form.toggleAttribute(`data-${CHAT_FILLED}`, holdsMessage(form));
};

// what the user types, chooses, drops or removes
const onEdit = (event) => {
  const form = event.target instanceof Element ? composerForm(event.target.form ?? null) : null;
  if (form) {
    mark(form);
  }
};

// a composer which holds no message sends nothing, by Send or by Enter: the request is cancelled
// before it is issued (its body is built, nothing is sent and nothing ends)
const onConfigRequest = (event) => {
  const { ctx } = event.detail;
  const form = composerForm(ctx.sourceElement);
  if (form && !holdsMessage(form)) {
    event.preventDefault();
    return;
  }
  const log = earlierOf(ctx);
  if (log?.id) {
    ctx.sourceElement.setAttribute(`data-${BUSY}`, log.id);
  }
  if (log) {
    // a load begins: the item says it loads again, and is kept to tell how the load ended
    ctx.sourceElement.setAttribute(`data-${CHAT_EARLIER}`, "");
    ctx.pvEarlier = ctx.sourceElement;
  }
};

// a load of the earlier messages which leaves its item in the log - no answer, or one which
// swapped nothing in its place - failed: the item says so (CHAT_EARLIER_FAILED) until the next
// one. The item is the one kept as the load began, as htmx names what came in once it swapped
const onEarlierEnd = (event) => {
  const { ctx } = event.detail;
  const item = ctx?.pvEarlier;
  if (!item) {
    return;
  }
  ctx.pvEarlier = null;
  if (item.isConnected) {
    item.setAttribute(`data-${CHAT_EARLIER}`, CHAT_EARLIER_FAILED);
  }
};

// the element holding Send and Stop of a composer. CHAT_STREAM on it, from the opening of an event
// stream answering the form to the end of its request, is the one record of that stream -
// "streaming", or "stopped" once Stop was pressed. Its style shows Stop and hides Send by it, so an
// answer which does not stream never shows Stop.
const controlsOf = (form) => form?.querySelector(STOP)?.parentElement ?? null;

// The files sent stay in the composer as chips, which drop_zone.js shows uploading, with a button
// which cancels the request (htmx:abort at the form): the input takes no other file meanwhile (it
// is disabled), so they are the files of this message. Once the answer comes the upload is over:
// an answer of 2xx takes them out of the composer. After one of an error, or none (cancelled,
// failed), they stay with the text put back, or go when the message is not given back.
const onBeforeRequest = (event) => {
  const { ctx } = event.detail;
  const area = composerArea(ctx.sourceElement);
  if (area) {
    // what sent it, so a failed message goes back only into the composer it came from - one which
    // was morphed into another meanwhile (of another conversation) is another area, or the same
    // one by another id or address: a snapshot, compared at the end of the request
    ctx.pvComposerFrom = [area, area.id, ctx.sourceElement.getAttribute("hx-post")];
    ctx.pvComposerText = area.value;
    area.value = "";
    const input = fileInputOf(ctx.sourceElement);
    const sent = sendable(ctx.sourceElement);
    if (input && sent.length > 0) {
      ctx.pvComposerFiles = sent;
      input.disabled = true;
    }
    mark(ctx.sourceElement);
    // on the body is where Safari leaves the focus after a click on a button
    const active = focused();
    if (!active || ctx.sourceElement.contains(active)) {
      area.focus();
    }
    // the reader's own message is no news to them: the log goes to its end, so the message and
    // its answer are followed and not counted
    const log = logOf(ctx.target);
    if (log) {
      seenAll(log);
      toEnd(log, true);
    }
  }
};

// takes files out of a composer, all but those to keep: their chips go, and a focus on one of their
// buttons goes to the text area
const keepFiles = (form, kept) => {
  const files = filesOf(form);
  const chips = files.contains(document.activeElement) && document.activeElement.closest("li");
  holdFiles(files, kept);
  mark(form);
  if (chips) {
    form.querySelector("textarea")?.focus();
  }
};

// the files of a composer were sent, and the answer is coming: they leave it - its input is
// disabled while they are sent, and only then
const sentFiles = (form) => {
  const input = fileInputOf(form);
  if (input?.disabled) {
    input.disabled = false;
    keepFiles(form, []);
  }
};

// an answer of 2xx which does not stream (a stream is opened by htmx:sse:after:connection in place
// of this event)
const onBeforeResponse = (event) => {
  const { ctx } = event.detail;
  const form = composerForm(ctx.sourceElement);
  if (form && ctx.response?.raw?.ok) {
    sentFiles(form);
  }
};

// a send which got no answer at all, or one which broke off: the text of the form which says so is
// kept until the end of the request
const onError = ({ detail: { ctx } }) => {
  if (ctx && composerForm(ctx.sourceElement)) {
    ctx.pvLoss = lossOf(ctx, CHAT_NOT_SENT, CHAT_NOT_RECEIVED);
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

// the error of a composer whose send was lost: what the text of the form named by the loss says
const sayLoss = (form, area, loss) => {
  const slot = document.getElementById(`${area.id}${ERROR_SUFFIX}`);
  if (slot) {
    slot.textContent = form.getAttribute(`data-${loss}`) ?? "";
    area.setAttribute("aria-invalid", "true");
  }
};

// a stream which broke off (see onStreamOpen) is told when nothing in the log shows it: a reply
// which was begun is marked interrupted, or is whole, while the reader's own message says nothing
// of one
const streamLoss = (ctx, controls) =>
  controls?.pvStream?.cut && !ctx.pvChatReplied ? CHAT_NOT_RECEIVED : null;

// takes the files of a message which failed out of its composer, where they may still be
const takeOut = (form, sent) => {
  const held = sendable(form);
  const others = held.filter((file) => !sent.includes(file));
  if (others.length < held.length) {
    keepFiles(form, others);
  }
};

// gives a message which failed back to its composer: whole, or not at all when the composer holds
// anything else by now
const giveBack = (form, area, text, sent) => {
  const held = sendable(form);
  if (area.value !== "" || held.some((file) => !sent.includes(file))) {
    takeOut(form, sent);
    return;
  }
  area.value = text;
  area.setSelectionRange(text.length, text.length);
  if (held.length < sent.length) {
    holdFiles(filesOf(form), sent);
  }
};

const onFinallyRequest = (event) => {
  const { ctx } = event.detail;
  const form = composerForm(ctx.sourceElement);
  const area = composerArea(ctx.sourceElement);
  const text = ctx.pvComposerText;
  const sent = ctx.pvComposerFiles ?? [];
  const lost = ctx.pvLoss;
  const [from, id, address] = ctx.pvComposerFrom ?? [];
  ctx.pvComposerText = null;
  ctx.pvComposerFiles = null;
  ctx.pvLoss = null;
  ctx.pvComposerFrom = null;
  if (!area) {
    return;
  }
  // the input takes files again: the upload is over, however it ended
  const input = fileInputOf(form);
  if (input && sent.length > 0) {
    input.disabled = false;
  }
  // a composer which became another one meanwhile is not told of this send, nor given it back
  if (area !== from || area.id !== id || form.getAttribute("hx-post") !== address) {
    takeOut(form, sent);
    mark(form);
    return;
  }
  showAnswer(area, ctx.response?.raw?.status ?? 0);
  // the end of a stream is read before it is handled below
  const controls = controlsOf(form);
  const loss = lost ?? streamLoss(ctx, controls);
  if (loss) {
    sayLoss(form, area, loss);
  }
  // a stream which placed no item (it failed or was stopped first) sent nothing of the message: it
  // is given back as after a refusal
  const streamedNothing = controls?.hasAttribute(STREAM) && !ctx.pvChatPlaced?.size;
  if (lost || !ctx.response?.raw?.ok || streamedNothing) {
    giveBack(form, area, text, sent);
  }
  mark(form);
};

// the text area of a chat composer (CHAT_COMPOSER) sends on Enter and
// writes a new line on Shift+Enter. Not while an input method composes a character (its Enter
// commits it - Safari reports that with keyCode 229) and not with another modifier. The form is
// submitted the way a click on its button does it, so htmx and the browser's checks run; a
// composer which holds no message sends nothing (see onConfigRequest).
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
  if (!controlsOf(area.form)?.hasAttribute(STREAM)) {
    area.form?.requestSubmit();
  }
};

// the text of a clipboard which holds no words of its own beside its files: none, or only their
// names, one a line - what a file manager writes there (Finder puts the name of a file copied).
// The two may write an accented letter each its own way, composed or not: compared composed
const onlyNames = (text, files) => {
  const names = new Set(files.map((file) => file.name.trim().normalize()));
  return text
    .split(LINES)
    .map((line) => line.trim().normalize())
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
  // not while a message with files is sent: the composer takes no other file meanwhile
  const taking = zone !== null && !fileInputOf(area.form)?.disabled;
  if (taking && files.length > 0 && onlyNames(clipboard.getData("text/plain"), files)) {
    event.preventDefault();
    addFiles(zone, files);
  }
};

// files dragged over a log, which takes none, and dropped on it: the browser would open the file in
// place of the page, and the conversation be gone. What something in the log takes (a drop zone, a
// listener of the application, a file input by itself) is left to it
const refusesFiles = (event) =>
  !event.defaultPrevented &&
  hasFiles(event) &&
  Boolean(event.target.closest?.(LOG)) &&
  !event.target.matches("input[type=file]:enabled");

const onDragOver = (event) => {
  if (refusesFiles(event)) {
    event.preventDefault();
    event.dataTransfer.dropEffect = "none";
  }
};

const onDrop = (event) => {
  if (refusesFiles(event)) {
    event.preventDefault();
  }
};

// an answer of a chat composer which is an event stream (ui.chat_stream): Stop and the end of its
// items. The focus is in the text area already (see onBeforeRequest); at the end it goes back
// from Stop, hidden in turn, to the text area. A stream which ends without STREAM_END, by which the
// server ends one it finished or failed, was cut on its way. The extension closes the connection of
// every stream which ended by aborting it: that call is where one which was aborted before - it was
// stopped, cancelled or replaced - is still told from one which was cut.
const onStreamOpen = (event) => {
  const form = composerForm(event.target);
  const controls = controlsOf(form);
  if (controls) {
    controls.setAttribute(STREAM, CHAT_STREAMING);
    const stream = { cut: false, done: false };
    controls.pvStream = stream;
    const { connection } = event.detail;
    const { abort, signal } = connection.abortController;
    const close = () => {
      stream.cut = !(stream.done || signal.aborted);
      abort();
    };
    connection.abortController = { abort: close, signal };
  }
  if (form) {
    sentFiles(form);
  }
};

// the last message of a stream which the server ended itself
const onStreamDone = (event) => {
  const stream = controlsOf(composerForm(event.target))?.pvStream;
  if (stream) {
    stream.done = true;
  }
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
// partials which morph an item. pvChatReplied says that one of them, or one without an id, is an
// item of the log which is not the reader's own message. Only once the stream is open - a plain
// answer ends nothing.
const onStreamSwap = (event) => {
  const { ctx, tasks } = event.detail;
  if (!controlsOf(composerForm(ctx.sourceElement))?.hasAttribute(STREAM)) {
    return;
  }
  ctx.pvChatPlaced ??= new Set();
  for (const { fragment, target, type } of tasks ?? []) {
    const main = type === "main" ? [...(fragment?.children ?? [])] : [];
    // a partial whose id matches nothing has no target
    const partial = type === "partial" && target instanceof Element ? [target] : [];
    for (const { id } of [...main, ...partial].filter((element) => element.id)) {
      ctx.pvChatPlaced.add(id);
    }
    // what a partial places elsewhere, as a toast, is no reply
    const items = [...main, ...partial.filter((element) => element.closest(LOG))];
    ctx.pvChatReplied ||= items.some((element) => !element.matches(OWN));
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
  controls.pvStream = null;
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
  const active = focused();
  const lost = !active?.isConnected || active === step;
  if (summary && lost) {
    summary.focus();
  }
};

// The Retry button of a message (CHAT_RETRY, whose value is the id of the message) goes with the
// message its answer replaces: the focus it had goes to the message of that id after the swap,
// unless the answer put it somewhere else - to its Retry button when it failed again, else to the
// message itself, by script.
const focusRetried = (id) => {
  const message = document.getElementById(id);
  const active = focused();
  const lost = !active?.isConnected;
  if (message && lost) {
    const retry = message.querySelector(RETRY);
    if (retry) {
      retry.focus();
    } else {
      focusScripted(message, { temporary: true });
    }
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
  // the id of the message is the value of its Retry button
  ctx.pvRetried = ctx.sourceElement?.matches?.(RETRY)
    ? ctx.sourceElement.getAttribute(`data-${CHAT_RETRY}`)
    : null;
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
  if (ctx?.pvRetried) {
    focusRetried(ctx.pvRetried);
  }
  if (ctx) {
    ctx.pvOpened = null;
    ctx.pvDeciding = null;
    ctx.pvRetried = null;
  }
};

export const install = () => {
  document.addEventListener("htmx:before:swap", onBeforeSwap);
  // a log in a hidden panel has no height until the panel is shown (SHOW in _events.py,
  // sent by the tabs): it goes to its end then
  document.addEventListener(SHOW, settle);
  document.addEventListener("htmx:before:settle", onBeforeSettle);
  document.addEventListener("htmx:after:swap", onAfterSwap);
  document.addEventListener("htmx:finally:swap", onFinallySwap);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", settle, { once: true });
  } else {
    settle();
  }
  // pages restored by the browser come back with their texts
  globalThis.addEventListener("pageshow", settle);
  // scroll does not bubble: it is caught on its way down
  document.addEventListener("scroll", onScroll, true);
  // caught on its way down, as what is pressed may keep it to itself
  document.addEventListener("pointerdown", onPress, true);
  document.addEventListener("click", onNewClick);
  document.addEventListener("input", onEdit);
  document.addEventListener("change", onEdit);
  document.addEventListener("htmx:config:request", onConfigRequest);
  document.addEventListener("htmx:before:request", onBeforeRequest);
  document.addEventListener("htmx:before:response", onBeforeResponse);
  document.addEventListener("htmx:error", onError);
  document.addEventListener("htmx:finally:request", onFinallyRequest);
  document.addEventListener("htmx:finally:request", onEarlierEnd);
  document.addEventListener("keydown", onKeyDown);
  document.addEventListener("paste", onPaste);
  document.addEventListener("dragover", onDragOver);
  document.addEventListener("drop", onDrop);
  document.addEventListener("htmx:sse:after:connection", onStreamOpen);
  document.addEventListener(STREAM_END, onStreamDone);
  document.addEventListener("click", onStopClick);
  document.addEventListener("htmx:before:swap", onStreamSwap);
  document.addEventListener("htmx:before:swap", onBeforeItemSwap);
  document.addEventListener("htmx:after:swap", onAfterItemSwap);
  document.addEventListener("htmx:finally:request", onStreamEnd);
};
