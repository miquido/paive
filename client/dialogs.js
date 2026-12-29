// the button of open_dialog(load=...) (DIALOG_LOAD) opens its dialog at
// once, while the request which fills it is still running: a dialog opened before would show its
// previous content until the answer arrives. So the body of the dialog - the target of the
// request - gets back the content it was written with (a ui.loading(), say) when the request
// starts; busy.js marks it aria-busy until the swap lands, or the request fails. That first
// content is kept when the first request starts, before any answer replaced it.
//
// A dialog an answer opens (`update(Open(...))`) comes marked (DIALOG_OPENED), as the last element
// of the body. It is shown as soon as it is in the page - before focus.js gives the focus to what
// asks for it, which has to be visible by then - and takes the place of one of its id which was
// there: only now, so a swap which a listener cancelled leaves the old one as it was. It leaves the
// page after the fade of its closing, cleaned as htmx cleans what it swaps out (a poll, a stream or
// a load of the dialog ends). `Close` (DIALOG_CLOSE) closes any dialog of the page.
//
// The browser gives the focus back to what had it when the dialog was shown. It cannot when that is
// gone, or when there was none (the button was disabled while its request ran), so the places to
// give it to are kept for each opened dialog, as the id of an element or, without one, the element:
// what had the focus, what sent the request, the dialog around them, and the places of that dialog
// and of the one replaced. Last comes the main.
//
// A form of a dialog may be sent and the dialog closed by the reader before the answer. One an answer
// opened stays in the page, closed, until the request ends, so its form is there for the answer. When
// the server refused the form (no 2xx) and the answer places something in the dialog, it opens again
// before the swap, above any other, with the focus where it was as the form was sent: from there on it
// is as if it had stayed open. Not after an answer closed it (`Close`) or a navigation, and not for a
// form which only asks (GET) nor where what is around the dialog is hidden by then.
import { focused, focusMain, formSentBy } from "./dom.js";
import { focusUsable, wanted } from "./focus.js";
import { DIALOG_CLOSE, DIALOG_CLOSE_IDS, DIALOG_LOAD, DIALOG_OPENED } from "./hooks.js";

const initial = new WeakMap();

// the modal dialog of a form which is being sent, with the focus it has in it
const formSent = (ctx) => {
  const dialog = formSentBy(ctx.sourceElement)?.closest("dialog:modal");
  if (!dialog || ctx.request.method === "GET") {
    return null;
  }
  return { dialog, focus: dialog.contains(document.activeElement) ? document.activeElement : null };
};

const onBefore = (sending) => (event) => {
  const { ctx } = event.detail;
  const body = ctx.target;
  const sent = formSent(ctx);
  if (sent) {
    sending.set(ctx, sent);
  }
  // where the page was when a dialog of it asked: see onAfterRequest
  ctx.pvMain = ctx.sourceElement?.closest?.(`dialog[data-${DIALOG_OPENED}]`)
    ? document.querySelector("main")
    : null;
  if (!(ctx.sourceElement?.hasAttribute?.(`data-${DIALOG_LOAD}`) && body instanceof Element)) {
    return;
  }
  if (!initial.has(body)) {
    initial.set(
      body,
      Array.from(body.childNodes, (node) => node.cloneNode(true)),
    );
    return;
  }
  body.replaceChildren(...initial.get(body).map((node) => node.cloneNode(true)));
};

const isOpened = (node) =>
  node instanceof HTMLDialogElement && node.hasAttribute(`data-${DIALOG_OPENED}`);

// the delete swap of htmx, which cleans up what it removes; it has no fade, so it is done at once
const remove = (dialog) =>
  globalThis.htmx.swap({ sourceElement: dialog, swap: "delete", target: dialog, text: "" });

// shows a dialog, once the places which get the focus back are kept
const show = (places, dialog, sender, before = []) => {
  const origin = focused() ?? sender;
  const around = origin?.closest?.("dialog");
  places.set(dialog, [
    // an element which left the page and has no id is never found again
    ...new Set(
      [
        ...before,
        ...[origin, sender, around]
          .filter((element) => element instanceof Element && element !== document.body)
          .map((element) => element.id || element),
        ...(places.get(around) ?? []),
      ].filter((place) => typeof place === "string" || place.isConnected),
    ),
  ]);
  dialog.showModal();
};

const open = (places, dialog, sender) => {
  const replaced = [];
  for (const old of document.querySelectorAll(`dialog#${CSS.escape(dialog.id)}`)) {
    if (old !== dialog) {
      if (old.open) {
        // the focus goes back first, so the new dialog finds it where the old one did
        old.close();
        replaced.push(...(places.get(old) ?? []));
      }
      remove(old);
    }
  }
  show(places, dialog, sender, replaced);
  wanted([dialog])?.focus();
};

const styleOf = ({ swapSpec }) =>
  typeof swapSpec === "string" ? swapSpec.split(" ")[0] : swapSpec?.style;

const placesIn = (dialog, task) =>
  task.target instanceof Node && dialog.contains(task.target) && styleOf(task) !== "none";

// whether a dialog in the element would be seen: one the page wrote in what is hidden by now (a tab, a
// popover, another dialog) would not be, and the page would be inert. A closed details is itself seen
const isShown = (around) => around.checkVisibility() && !around.matches("details:not([open])");

// before focus.js looks for the focus in what the swap replaces
const onBeforeSwap = (places, sending) => (event) => {
  const { ctx, tasks } = event.detail;
  const { dialog, focus } = sending.get(ctx) ?? {};
  if (
    dialog?.isConnected &&
    !dialog.open &&
    !event.defaultPrevented &&
    ctx.response?.raw.ok === false &&
    isShown(dialog.parentElement) &&
    (tasks ?? []).some((task) => placesIn(dialog, task))
  ) {
    show(places, dialog, ctx.sourceElement);
    focusUsable([focus]);
  }
};

// the swaps which leave the page as it is but for what they add
const ADDING = new Set(["afterbegin", "beforeend"]);

const onBeforeSettle = (places, sending) => (event) => {
  const { newContent, task } = event.detail;
  if (task.target === document.body && !ADDING.has(styleOf(task))) {
    // a navigation: no form of the page which was left is refused in the next one
    sending.clear();
  }
  for (const node of newContent ?? []) {
    if (isOpened(node)) {
      open(places, node, task.sourceElement);
    }
  }
};

// a focus which is somewhere in the page stays there; while the dialog fades it may still hold it.
// What is in another dialog which was closed (and may still fade) is no place for it
const giveBack = (dialog, places) => {
  const isLost = () => !focused() || dialog.contains(focused());
  if (!isLost()) {
    return;
  }
  focusUsable(
    places
      .map((place) => (typeof place === "string" ? document.getElementById(place) : place))
      .filter((element) => element && !element.closest("dialog:not([open])")),
  );
  if (isLost()) {
    focusMain();
  }
};

// the animations of the dialog itself and of its backdrop which still run, not of what it holds: a
// spinner in it never ends. An animation which holds its end (a fill) is listed also once it is
// done. A dialog which was opened again meanwhile stays, and one whose form is being sent until that
// ends (onFinallyRequest)
const removeFaded = (dialog, sending) => {
  const running = dialog
    .getAnimations({ subtree: true })
    .filter(({ effect, playState }) => effect?.target === dialog && playState !== "finished");
  if (running.length > 0) {
    Promise.allSettled(running.map((animation) => animation.finished)).then(() =>
      removeFaded(dialog, sending),
    );
  } else if (
    dialog.isConnected &&
    !dialog.open &&
    ![...sending.values()].some((sent) => sent.dialog === dialog)
  ) {
    remove(dialog);
  }
};

const onClosed = (places, sending) => (event) => {
  const dialog = event.target;
  if (!(dialog instanceof HTMLDialogElement) || dialog.open) {
    return;
  }
  if (places.has(dialog)) {
    giveBack(dialog, places.get(dialog));
  }
  if (isOpened(dialog)) {
    removeFaded(dialog, sending);
  }
};

const onFinallyRequest = (sending) => (event) => {
  const { ctx } = event.detail;
  const sent = sending.get(ctx);
  sending.delete(ctx);
  if (sent && isOpened(sent.dialog)) {
    removeFaded(sent.dialog, sending);
  }
};

// a dialog the page wrote gives the focus back to its button by itself, but not to the one of its
// id which an answer put in its place
const onCommand = (places) => (event) => {
  const { command, source, target } = event;
  if (command === "show-modal" && source && !target.open) {
    places.set(target, [source.id || source]);
  }
};

const onClose = (sending) => (event) => {
  for (const id of event.detail?.[DIALOG_CLOSE_IDS] ?? []) {
    const dialog = document.getElementById(id);
    if (dialog instanceof HTMLDialogElement) {
      // what its forms are answered from now on opens it no more
      for (const [ctx, sent] of sending) {
        if (sent.dialog === dialog) {
          sending.delete(ctx);
        }
      }
      if (dialog.open) {
        dialog.close();
      } else if (isOpened(dialog)) {
        // it waited for one of them, closed
        removeFaded(dialog, sending);
      }
    }
  }
};

// a dialog which was closed while its request ran (Escape, or the confirm button, which closes it)
// has left the page, and htmx drops an answer whose target did. One which places its parts by itself
// (`update`) has no use for the target, so it goes on, with the main the page had when the dialog
// asked: a navigation took that out as well, and the answer is not one to the page it brought
const onAfterRequest = (event) => {
  const { ctx } = event.detail;
  if (
    ctx.pvMain &&
    isOpened(ctx.target?.getRootNode?.()) &&
    (ctx.hx?.reswap ?? ctx.swap) === "none"
  ) {
    ctx.target = ctx.pvMain;
  }
};

export const install = () => {
  // where the focus goes when each dialog closes
  const places = new WeakMap();
  // the dialog of each form which is being sent, by the context of its request
  const sending = new Map();
  document.addEventListener("htmx:before:request", onBefore(sending));
  document.addEventListener("htmx:after:request", onAfterRequest);
  document.addEventListener("htmx:before:swap", onBeforeSwap(places, sending));
  document.addEventListener("htmx:before:settle", onBeforeSettle(places, sending));
  document.addEventListener("htmx:finally:request", onFinallyRequest(sending));
  document.addEventListener(DIALOG_CLOSE, onClose(sending));
  // neither "close" nor "command" bubbles
  document.addEventListener("close", onClosed(places, sending), true);
  document.addEventListener("command", onCommand(places), true);
};
