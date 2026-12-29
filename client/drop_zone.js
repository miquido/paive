// a drop zone (DROP_ZONE): the wrapper "[data-drop-zone]" holds a real file input, which sends the
// files with the form, and the parts "[data-drop-zone-part]". Files dropped on the zone and files
// chosen in the dialog of the input are checked against what the wrapper says (the types it
// accepts, the size of a file, the number of files); the ones which pass are put in the input, the
// others are told in its error element ("<id>-error") and the input is marked invalid until the
// next choice which is all valid or a file held is removed. The files held are listed with their
// sizes, by the steps, words and marks the wrapper carries, and a button which removes each; a zone
// with a list of refused files (DROP_ZONE_REFUSED) lists them too, each with why and a button which
// dismisses it, until the message is cleared. While a request of the form of its input which sends
// its files is in flight the wrapper carries DROP_ZONE_UPLOADING, by which its files show the
// upload - how much of the request was sent (transport.js), the same for each file, then that the
// server has it all - and a button which aborts that request ("htmx:abort" at the form), until its
// answer comes: the upload took effect by then, so the button says it does nothing (aria-disabled)
// until the request ends. Meanwhile a zone with the text of it (DROP_ZONE_BUSY, not the composer,
// which disables its input) takes no file: its input is aria-disabled, not disabled, as another
// request of the form still has to carry the files, and an attempt is told in the error element. A
// request which ends without an answer is told there too (DROP_ZONE_NOT_SENT), and one whose answer
// broke off (DROP_ZONE_NOT_RECEIVED). Files the browser puts back in an input (a page restored from
// the back-forward cache, a form restored on reload) are listed and checked like a choice when a zone
// appears and on "pageshow". Without this script the zone is a plain file input. A chat composer
// with attachments is such a zone too, whose files chat.js takes out, puts back and adds to through
// the functions exported here, so the files held have this module as their one owner. A zone with a text of files added (the composer)
// says it in its status of the files a drop, a paste or a putting back adds, by their names: only
// those, not the whole list again.
import { announce, part as domPart, filled, onContent } from "./dom.js";
import { afterReset } from "./forms.js";
import {
  DROP_ZONE,
  DROP_ZONE_ACCEPT,
  DROP_ZONE_ADDED,
  DROP_ZONE_BUSY,
  DROP_ZONE_BYTES_TEXT,
  DROP_ZONE_CANCEL,
  DROP_ZONE_DECIMAL_MARK,
  DROP_ZONE_DISMISS,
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
  DROP_ZONE_NOT_RECEIVED,
  DROP_ZONE_NOT_SENT,
  DROP_ZONE_NOTICE,
  DROP_ZONE_PART,
  DROP_ZONE_PROCESSING,
  DROP_ZONE_REASON,
  DROP_ZONE_REFUSED,
  DROP_ZONE_REFUSED_ITEM,
  DROP_ZONE_REMOVE,
  DROP_ZONE_SENDING,
  DROP_ZONE_SHARE,
  DROP_ZONE_SIZE,
  DROP_ZONE_STATUS,
  DROP_ZONE_TOO_LARGE,
  DROP_ZONE_TOO_LARGE_WORD,
  DROP_ZONE_TOO_MANY,
  DROP_ZONE_TOO_MANY_WORD,
  DROP_ZONE_UPLOADING,
  DROP_ZONE_WRONG_TYPE,
  DROP_ZONE_WRONG_TYPE_WORD,
  ERROR_SUFFIX,
  HINT_SUFFIX,
} from "./hooks.js";
import { tellProgress } from "./transport.js";

const ROOT = `[data-${DROP_ZONE}]`;
const PART = `data-${DROP_ZONE_PART}`;
const TENTHS = 10;
// the places between which the mark of the thousands goes
const THOUSANDS = /\B(?=(?:\d{3})+$)/gu;
const LAST_CHARACTER = -1;
const FIRST = 0;
const NOT_FOUND = -1;
// the reason htmx aborts a request by whose time ran out
const TIMED_OUT = "timeout";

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
  // rounded as the server rounds, in whole numbers, for any size below 2**53 / 10 bytes (900 TB):
  // the quotient is rounded once, a half is exact, and no other quotient comes near enough to one
  const tenthsOf = (unit) => Math.round((bytes * TENTHS) / unit);
  // a size which rounds to a megabyte is one: 999 950 bytes are not a thousand kilobytes
  const [text, divisor] =
    tenthsOf(kilobyte) * kilobyte >= megabyte * TENTHS
      ? [DROP_ZONE_MEGABYTES_TEXT, megabyte]
      : bytes >= kilobyte
        ? [DROP_ZONE_KILOBYTES_TEXT, kilobyte]
        : [DROP_ZONE_BYTES_TEXT, 1];
  const tenths = tenthsOf(divisor);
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

// an item of a list of files, from its template, with the name of a file: shown, and in the names
// of its buttons and of its bar
const itemOf = (template, name) => {
  const item = template.content.firstElementChild.cloneNode(true);
  const shown = part(item, DROP_ZONE_NAME);
  shown.textContent = name;
  // the whole name, where the look cuts a long one short
  shown.title = name;
  for (const named of item.querySelectorAll("[aria-label]")) {
    for (const attribute of ["aria-label", "title"]) {
      const text = named.getAttribute(attribute);
      if (text !== null) {
        named.setAttribute(attribute, filled(text, { name }));
      }
    }
  }
  return item;
};

// no file refused: what a choice which is all valid, a removal, a reset and a putting back say
const NOTHING_REFUSED = { messages: [], refused: [] };

// an error replaces the hint, as the server writes a field (shown_hint of components/_fields.py):
// while a message shows, the hint is hidden and the input is not described by it, and it comes back
// with the end of the message - in its place before the error in the description
const hintFor = (input, shown) => {
  const hint = document.getElementById(`${input.id}${HINT_SUFFIX}`);
  if (!hint) {
    return;
  }
  hint.hidden = !shown;
  const tokens = (input.getAttribute("aria-describedby") ?? "")
    .split(" ")
    .filter((token) => token !== "" && token !== hint.id);
  if (shown) {
    const error = tokens.indexOf(`${input.id}${ERROR_SUFFIX}`);
    tokens.splice(error === NOT_FOUND ? tokens.length : error, FIRST, hint.id);
  }
  input.setAttribute("aria-describedby", tokens.join(" "));
};

const errorOf = (input) => document.getElementById(`${input.id}${ERROR_SUFFIX}`);

// what else of the input shows whether its error element holds a message
const markTold = (input, told) => {
  hintFor(input, !told);
  if (told) {
    input.setAttribute("aria-invalid", "true");
  } else {
    input.removeAttribute("aria-invalid");
  }
};

// the message of the refused files, or the end of it: the element the input is described by, and
// the list of the files refused with the reason of each, where the zone has one - or the short word
// of its cause, where the zone gives one (the chips of a chat composer), as the message says it all
const say = (root, { messages, refused }) => {
  const input = inputOf(root);
  const slot = errorOf(input);
  // the text of the upload goes with the rest of the element
  root.pvNotice = null;
  if (slot) {
    slot.textContent = messages.join(" ");
  }
  markTold(input, messages.length > FIRST);
  const list = part(root, DROP_ZONE_REFUSED);
  const template = part(root, DROP_ZONE_REFUSED_ITEM);
  if (list && template) {
    list.replaceChildren(
      ...refused.map(({ name, reason, word }) => {
        const item = itemOf(template, name);
        part(item, DROP_ZONE_REASON).textContent = textOf(root, word) ?? reason;
        return item;
      }),
    );
    list.hidden = refused.length === FIRST;
  }
};

// what a zone says of its upload, by the name of its text, or the end of it: after the message of
// the refused files in the error element, which stays as it is. A zone which left the page, or has
// no such text, says nothing. The name is kept on the root (pvNotice), for a text which a morph took
// away during the upload to be said again (restore)
const sayUpload = (root, name = null) => {
  const text = name === null ? null : textOf(root, name);
  const said = part(root, DROP_ZONE_NOTICE);
  if (!root.isConnected || (text === null && said === null)) {
    return;
  }
  const input = inputOf(root);
  const slot = errorOf(input);
  root.pvNotice = name;
  said?.remove();
  if (text !== null) {
    const notice = document.createElement("span");
    notice.setAttribute(PART, DROP_ZONE_NOTICE);
    // one line of text with the message before it, in the flex box of an error
    notice.style.display = "contents";
    notice.textContent = ` ${text}`;
    slot.append(notice);
  }
  markTold(input, slot.textContent.trim() !== "");
};

const UPLOADING = `data-${DROP_ZONE_UPLOADING}`;
const CANCEL = `[${PART}="${DROP_ZONE_CANCEL}"]`;

const BAR = "[role=progressbar]";
const VALUE = "aria-valuenow";
const PERCENT = 100;
const STEP = 10; // of the value of a bar, in percent

// the requests in flight which send the files of a zone, the newest last (pvUploads, on its root):
// the one record of its upload, which the marks a swap may take away - DROP_ZONE_UPLOADING, the
// state of the cancel buttons and of the bars - are written from
const uploadsOf = (root) => root.pvUploads ?? [];

// whether a zone takes no file as those it holds are being sent; the composer of a chat, which has
// no text to say of it, disables its input for as long as it takes none
const sends = (root) => textOf(root, DROP_ZONE_BUSY) !== null && uploadsOf(root).length > FIRST;
const takesNone = (root) => sends(root) || inputOf(root).matches(":disabled");

// the share of its request a zone has sent, 0 to 1 - null while it is not known - by what was last
// told of it (pvProgress, on the request: the event). Of two requests at once the newest is shown
const shareOf = (root) => {
  const { lengthComputable, loaded, total, type } = uploadsOf(root).at(-1)?.pvProgress ?? {};
  if (type === "load") {
    return 1;
  }
  return lengthComputable ? loaded / total : null;
};

// The items of a zone, or one made for it. The cancel buttons do nothing once every answer came
// (pvAnswered, on the request) - kept in place, so one which holds the focus keeps it until the end
// of the request gives it on (rest). The bars have a value only while a part of the request is sent,
// in coarse steps, and it is written only when it changes, as it may be read out then
const markItems = (root, scope) => {
  const uploads = uploadsOf(root);
  for (const button of scope.querySelectorAll(CANCEL)) {
    if (uploads.length === FIRST) {
      button.removeAttribute("aria-disabled");
    } else {
      button.setAttribute("aria-disabled", String(uploads.every((ctx) => ctx.pvAnswered)));
    }
  }
  const share = shareOf(root);
  const value =
    share === null || share === 1 ? null : String(Math.floor((share * PERCENT) / STEP) * STEP);
  for (const bar of scope.querySelectorAll(BAR)) {
    if (value === null) {
      bar.removeAttribute(VALUE);
    } else if (bar.getAttribute(VALUE) !== value) {
      bar.setAttribute(VALUE, value);
    }
  }
};

const markUploading = (root) => {
  const share = shareOf(root);
  if (uploadsOf(root).length === FIRST) {
    root.removeAttribute(UPLOADING);
  } else if (share === null) {
    root.setAttribute(UPLOADING, "");
  } else {
    root.setAttribute(UPLOADING, share < 1 ? DROP_ZONE_SENDING : DROP_ZONE_PROCESSING);
  }
  // null takes it away
  root.style.setProperty(DROP_ZONE_SHARE, share);
  const input = inputOf(root);
  if (sends(root)) {
    input?.setAttribute("aria-disabled", "true");
  } else {
    input?.removeAttribute("aria-disabled");
  }
  markItems(root, root);
};

const render = (root) => {
  const input = inputOf(root);
  const list = part(root, DROP_ZONE_LIST);
  const template = part(root, DROP_ZONE_ITEM);
  if (!(input && list && template)) {
    return;
  }
  const items = heldBy(input).map((file) => {
    const item = itemOf(template, file.name);
    part(item, DROP_ZONE_SIZE).textContent = sized(root, file.size);
    markItems(root, item);
    return item;
  });
  // a list which shows these files already keeps its items: listing again after a swap elsewhere
  // (restore) would replace a button between its mousedown and mouseup, and the click be lost
  const listed = [...list.children];
  if (
    items.length !== listed.length ||
    items.some((item, index) => !item.isEqualNode(listed[index]))
  ) {
    list.replaceChildren(...items);
  }
  list.hidden = items.length === FIRST;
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

// the files given joined to the ones held, the valid ones only; what is refused is told, once in the
// message and for each file refused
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
  const refused = [];
  // the files beyond the number the zone takes, which share one message
  const beyond = [];
  const refuse = (files, message, word, values) => {
    const reason = filled(textOf(root, message) ?? "", values);
    messages.push(reason);
    refused.push(...files.map(({ name }) => ({ name, reason, word })));
  };
  const kept = single ? [] : [...before];
  const known = new Set(kept.map(keyOf));
  for (const file of incoming) {
    if (!accepts(accept, file)) {
      refuse([file], DROP_ZONE_WRONG_TYPE, DROP_ZONE_WRONG_TYPE_WORD, { name: file.name });
    } else if (maxSize !== null && file.size > maxSize) {
      refuse([file], DROP_ZONE_TOO_LARGE, DROP_ZONE_TOO_LARGE_WORD, {
        limit: sized(root, maxSize),
        name: file.name,
      });
    } else if (!known.has(keyOf(file))) {
      if (maxFiles !== null && kept.length >= maxFiles) {
        beyond.push(file);
      } else {
        known.add(keyOf(file));
        kept.push(file);
      }
    }
  }
  if (beyond.length > FIRST) {
    refuse(beyond, DROP_ZONE_TOO_MANY, DROP_ZONE_TOO_MANY_WORD, { limit: String(maxFiles) });
  }
  // a choice which gave nothing to hold does not empty a single-file input
  return {
    kept: single && kept.length === FIRST ? [...before] : kept,
    told: { messages, refused },
  };
};

// what the user chose or dropped, taken in: put in the input, listed, and the refused ones told
const choose = (root, incoming, { changed }) => {
  const input = inputOf(root);
  const before = [...input.files];
  const { kept, told } = take(root, incoming);
  setFiles(input, kept);
  say(root, told);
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

// files given to a zone other than by the dialog of its input - dropped, or pasted; while those it
// holds are sent it takes none and says so
export const addFiles = (root, files) => {
  if (sends(root)) {
    sayUpload(root, DROP_ZONE_BUSY);
  } else {
    choose(root, files, { changed: false });
  }
};

const rootOf = (event) => event.target.closest?.(ROOT) ?? null;

// whether a drag or a drop carries files
export const hasFiles = (event) => event.dataTransfer?.types?.includes("Files") ?? false;

// written as the files move over the zone too: an upload may begin or end meanwhile
const highlight = (root) => root.toggleAttribute(`data-${DROP_ZONE_DRAGGING}`, !takesNone(root));

const onDragEnter = (event) => {
  const root = rootOf(event);
  if (root && hasFiles(event)) {
    event.preventDefault();
    entered.set(root, (entered.get(root) ?? FIRST) + 1);
    highlight(root);
  }
};

const onDragOver = (event) => {
  const root = rootOf(event);
  if (root && hasFiles(event)) {
    // allowed to drop here, unless the zone takes none
    event.preventDefault();
    event.dataTransfer.dropEffect = takesNone(root) ? "none" : "copy";
    highlight(root);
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
    addFiles(root, [...(event.dataTransfer.files ?? [])]);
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

// a file chosen while the files held are sent, in a dialog open since before: taken back out of the
// input before any other listener reads it, and no change to them
const onLateChoice = (event) => {
  const root = rootOf(event);
  if (root && event.target === inputOf(root) && sends(root)) {
    event.stopImmediatePropagation();
    setFiles(event.target, heldBy(event.target));
    sayUpload(root, DROP_ZONE_BUSY);
  }
};

// after a button of a list took its item away: the same button of the item which took its place,
// else of the last one, else the input
const refocus = (root, name, index) => {
  const buttons = [...root.querySelectorAll(`[${PART}="${name}"]`)];
  (buttons[Math.min(index, buttons.length - 1)] ?? inputOf(root)).focus();
};

const remove = (root, item) => {
  const input = inputOf(root);
  const index = [...part(root, DROP_ZONE_LIST).children].indexOf(item);
  const files = heldBy(input).filter((_, at) => at !== index);
  setFiles(input, files);
  say(root, NOTHING_REFUSED);
  render(root);
  refocus(root, DROP_ZONE_REMOVE, index);
  notify(input);
};

// a refused file dismissed: its item only - the message stays until the next choice which is all
// valid or a removal, as what the input is described by
const dismiss = (root, item) => {
  const list = part(root, DROP_ZONE_REFUSED);
  const index = [...list.children].indexOf(item);
  item.remove();
  list.hidden = list.childElementCount === FIRST;
  refocus(root, DROP_ZONE_DISMISS, index);
};

// the request of the form is aborted, unless its answer came; its end shows the files at rest
// again (onFinallyRequest)
const cancel = (root, item) => {
  if (part(item, DROP_ZONE_CANCEL).getAttribute("aria-disabled") !== "true") {
    inputOf(root).form?.dispatchEvent(new CustomEvent("htmx:abort"));
  }
};

const ACTIONS = [
  [DROP_ZONE_REMOVE, remove],
  [DROP_ZONE_DISMISS, dismiss],
  [DROP_ZONE_CANCEL, cancel],
];

const onClick = (event) => {
  // the input, clicked itself, by its label or by a key: its dialog stays closed
  const zone = rootOf(event);
  if (zone && event.target === inputOf(zone) && sends(zone)) {
    event.preventDefault();
    sayUpload(zone, DROP_ZONE_BUSY);
    return;
  }
  for (const [name, action] of ACTIONS) {
    const button = event.target.closest?.(`[${PART}="${name}"]`);
    const root = button?.closest(ROOT);
    if (root) {
      action(root, button.closest("li"));
      return;
    }
  }
};

// a reset empties the input: the list and the message follow
const onReset = (form) => {
  for (const root of form.querySelectorAll(ROOT)) {
    held.delete(inputOf(root));
    say(root, NOTHING_REFUSED);
    render(root);
  }
};

// the zones whose files a request of a form sends: those of its file inputs which hold a file of
// the body, the very one, as another input may have the same name. Only a multipart body is a
// FormData, the one which carries files: htmx sends any other as a URLSearchParams, and the values
// of a GET or a DELETE in the address, with no body
const zonesOf = (form, body) =>
  body instanceof FormData
    ? [...form.elements]
        .filter((element) => {
          const sent = element.type === "file" ? body.getAll(element.name) : [];
          return sent.some((value) => [...element.files].includes(value));
        })
        .map((element) => element.closest(ROOT))
        .filter((root) => root !== null)
    : [];

// a request of a form is kept on the zones whose files it sends while it is in flight:
// "htmx:finally:request" fires for every request, and one replaced by a newer one ends after the
// newer began. The zones are kept on the request (pvZones), for its end to find the same ones
const onBeforeRequest = (event) => {
  const { ctx } = event.detail;
  if (!(ctx.sourceElement instanceof Element && ctx.sourceElement.matches("form"))) {
    return;
  }
  ctx.pvZones = zonesOf(ctx.sourceElement, ctx.request.body);
  for (const root of ctx.pvZones) {
    if (uploadsOf(root).length === FIRST) {
      // the files of an upload which failed are sent again
      sayUpload(root);
    }
    root.pvUploads = [...uploadsOf(root), ctx];
    markUploading(root);
  }
  if (ctx.pvZones.length > FIRST) {
    tellProgress(ctx, (progress) => {
      ctx.pvProgress = progress;
      // none once the upload is over
      for (const root of ctx.pvZones ?? []) {
        markUploading(root);
      }
    });
  }
};

const onBeforeResponse = (event) => {
  const { ctx } = event.detail;
  ctx.pvAnswered = true;
  for (const root of ctx.pvZones ?? []) {
    markUploading(root);
  }
};

// the files of a zone at rest again; a cancel button which held the focus gives it to the remove
// button of its file - read before the cancel button is hidden, which would leave it on the body
const rest = (root) => {
  const focused = document.activeElement?.closest?.(CANCEL);
  markUploading(root);
  if (focused && root.contains(focused)) {
    part(focused.closest("li"), DROP_ZONE_REMOVE)?.focus();
  }
};

// the upload of a request is over: "told", the name of the text which says how, once no other upload
// of the zone goes on
const uploaded = (ctx, told) => {
  const roots = ctx.pvZones ?? [];
  ctx.pvZones = null;
  for (const root of roots) {
    root.pvUploads = uploadsOf(root).filter((upload) => upload !== ctx);
    if (root.pvUploads.length > FIRST) {
      markUploading(root);
    } else {
      rest(root);
      sayUpload(root, told);
    }
  }
};

// a request which got no answer at all, or one whose body broke off, so nothing of it was placed: the
// connection failed, its time ran out or the browser stopped it. One which was cancelled or replaced
// is not told, which its signal says: Chromium gives the body of an XMLHttpRequest (transport.js) which
// was aborted the error of a failed network. An answer which was read whole (its text is known) failed
// in something else, and a stream ended the upload as it opened
const onError = (event) => {
  const { ctx } = event.detail;
  if (!ctx) {
    return;
  }
  const { aborted, reason } = ctx.request.signal;
  if (ctx.text === undefined && !(aborted && reason !== TIMED_OUT)) {
    uploaded(ctx, ctx.response ? DROP_ZONE_NOT_RECEIVED : DROP_ZONE_NOT_SENT);
  }
};

const onFinallyRequest = (event) => {
  uploaded(event.detail.ctx);
};

// a form answered by an event stream, which goes on after its files were taken: those chosen while
// it is read are not on their way, and Cancel would end the stream
const onStreamOpen = (event) => {
  for (const root of document.querySelectorAll(`[${UPLOADING}]`)) {
    for (const ctx of uploadsOf(root).filter((upload) => upload.sourceElement === event.target)) {
      uploaded(ctx);
    }
  }
};

// the files an input holds without a choice of the user - put back by the browser - listed, and
// told if they break a limit; the files already listed are only listed again, so it may run twice
const restore = (root) => {
  const input = inputOf(root);
  // a morph wrote the zone as the server does, at rest: an upload goes on
  markUploading(root);
  if (!input) {
    return;
  }
  if (sends(root) && root.pvNotice && !part(root, DROP_ZONE_NOTICE)) {
    sayUpload(root, root.pvNotice);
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

// the files the input of a zone holds
export const heldFiles = (root) => heldBy(inputOf(root));

// files put in the input of a zone as they are, already taken once - none to empty it: listed, and
// the message of refused files cleared
export const holdFiles = (root, files) => {
  const input = inputOf(root);
  const before = heldBy(input);
  setFiles(input, files);
  say(root, NOTHING_REFUSED);
  render(root);
  tell(root, before, files);
};

export const install = () => {
  document.addEventListener("dragenter", onDragEnter);
  document.addEventListener("dragover", onDragOver);
  document.addEventListener("dragleave", onDragLeave);
  document.addEventListener("drop", onDrop);
  document.addEventListener("dragend", onDragEnd);
  document.addEventListener("input", onLateChoice, true);
  document.addEventListener("change", onLateChoice, true);
  document.addEventListener("change", onChange);
  document.addEventListener("click", onClick);
  document.addEventListener("htmx:before:request", onBeforeRequest);
  document.addEventListener("htmx:before:response", onBeforeResponse);
  document.addEventListener("htmx:error", onError);
  document.addEventListener("htmx:finally:request", onFinallyRequest);
  document.addEventListener("htmx:sse:after:connection", onStreamOpen);
  onContent(restoreAll);
  // fired at the window alone; a page may be restored without the back-forward cache too
  globalThis.addEventListener("pageshow", restoreAll);
  afterReset.push(onReset);
};
