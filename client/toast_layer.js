// While a modal dialog is open the browser makes all else inert and draws the backdrop over it, the
// toast region too. So the region is in the topmost modal dialog meanwhile, as its last child, and
// goes to the end of the body once the last one closed: an observer of the "open" attribute moves
// it, before anything is drawn. It is found by its id wherever it is, so an answer places a toast as
// always. Before a swap which takes the dialog out of the page (or morphs it, which would take out a
// child the answer does not hold) the region leaves it.
//
// An element which is moved starts its animations again, loses the focus and may be announced again
// (WebKit has no moveBefore): the time each animation had is kept and set again, the focus is given
// back, and an alert which was announced loses its role, which has done its work. A toast placed
// just before the move (by the answer which closes or opens the dialog too) was not announced yet:
// it is taken out and placed again a moment later, as `announce` does, in a region which is there.
import { ANNOUNCE_DELAY } from "./dom.js";
import { TOAST_HELD } from "./hooks.js";
import { MODAL, NOTICE, REGION, retime } from "./toasts.js";

// the swaps which leave their target, and what it holds, in the page
const KEEPING = new Set(["none", "beforeend", "afterbegin", "beforebegin", "afterend"]);

// the animations of the toasts, the time and whether it was paused of each by its name: read while
// they are drawn, as a closed dialog ends the animations of what it holds
const keepTimes = ({ region, times }) => {
  if (region.checkVisibility()) {
    for (const toast of region.querySelectorAll(NOTICE)) {
      const kept = toast
        .getAnimations()
        .map(({ animationName, currentTime, playState }) => [
          animationName,
          { currentTime, paused: playState === "paused" },
        ]);
      times.set(toast, new Map(kept));
    }
  }
};

// a toast which was held by the pointer stays so: WebKit finds what is under the pointer only once
// it moves, and from then on the style of the toast tells by itself
const HELD = `data-${TOAST_HELD}`;
const hold = (toast) => {
  toast.setAttribute(HELD, "");
  document.addEventListener("pointermove", () => toast.removeAttribute(HELD), { once: true });
};

const resume = (toast, kept) => {
  retime(toast);
  for (const animation of toast.getAnimations()) {
    const held = kept.get(animation.animationName);
    if (held) {
      animation.currentTime = held.currentTime;
      if (held.paused) {
        hold(toast);
      }
    } else {
      // it was over
      animation.finish();
    }
  }
};

// a toast is new until assistive technology could have seen it: a moment after the next frame
const markNew = ({ fresh }, toast) => {
  fresh.add(toast);
  requestAnimationFrame(() => setTimeout(() => fresh.delete(toast), ANNOUNCE_DELAY));
};

const placeAgain = (layer, toast) => {
  const parent = toast.parentElement;
  toast.remove();
  setTimeout(() => {
    markNew(layer, toast);
    parent.append(toast);
  }, ANNOUNCE_DELAY);
};

// the focus a toast had goes back to it when it can take it: it cannot behind a dialog which a swap
// is yet to take out, so it is tried again once the swap is done
const giveBack = (layer) => {
  const { focused } = layer;
  if (document.activeElement === document.body) {
    focused?.focus({ preventScroll: true });
  }
  if (document.activeElement !== document.body) {
    layer.focused = null;
  }
};

const move = (layer, home) => {
  const { region, times } = layer;
  if (region.contains(document.activeElement)) {
    layer.focused = document.activeElement;
  }
  keepTimes(layer);
  for (const toast of region.querySelectorAll(NOTICE)) {
    if (layer.fresh.has(toast)) {
      placeAgain(layer, toast);
    } else {
      toast.removeAttribute("role");
    }
  }
  home.append(region);
  for (const toast of region.querySelectorAll(NOTICE)) {
    if (times.has(toast)) {
      resume(toast, times.get(toast));
    }
  }
  giveBack(layer);
};

// what a script takes out of the page is seen too while the region is in a dialog
const watch = ({ observer }, childList) =>
  observer.observe(document, { attributeFilter: ["open"], childList, subtree: true });

const settle = (layer) => {
  // the region which was moved, also when it left the page in its dialog; else the one of the page,
  // which may have taken the place of another
  const { region: known } = layer;
  if (!(known?.isConnected || known?.closest("dialog"))) {
    layer.region = document.querySelector(REGION);
  }
  const { leaving, open, region } = layer;
  if (!region) {
    return;
  }
  const targets = [...leaving.values()].flat();
  const top = open.findLast(
    (dialog) => dialog.isConnected && !targets.some((target) => target.contains(dialog)),
  );
  if (region.closest("dialog") !== (top ?? null)) {
    move(layer, top ?? document.body);
    watch(layer, top !== undefined);
  }
};

const onRecords = (layer, records) => {
  for (const { target, type } of records) {
    if (type === "attributes" && target instanceof HTMLDialogElement) {
      layer.open = layer.open.filter((dialog) => dialog !== target && dialog.isConnected);
      if (target.open && target.matches(MODAL)) {
        layer.open.push(target);
      }
    }
  }
  settle(layer);
};

const onBeforeSwap = (layer, { defaultPrevented, detail }) => {
  const dialog = layer.region?.closest("dialog");
  const targets = (detail.tasks ?? [])
    .filter(
      ({ swapSpec, target }) =>
        target instanceof Element && target.contains(dialog) && !KEEPING.has(swapSpec?.style),
    )
    .map(({ target }) => target);
  if (dialog && !defaultPrevented && targets.length > 0) {
    layer.leaving.set(detail.ctx, targets);
    settle(layer);
  }
};

const onBeforeSettle = (layer, { detail }) => {
  for (const node of detail.newContent ?? []) {
    if (node instanceof Element && node.matches(NOTICE)) {
      markNew(layer, node);
    }
  }
};

const onBeforeToggle = (layer, { newState, target }) => {
  if (newState === "closed" && layer.region && target.contains(layer.region)) {
    keepTimes(layer);
  }
};

// a dialog which closes gives the focus back, also when a toast had it, which goes on
const onClose = ({ lostFocus, region }) => {
  if (region?.contains(lostFocus) && !region.contains(document.activeElement)) {
    lostFocus.focus({ preventScroll: true });
  }
};

export const install = () => {
  const layer = {
    // what had the focus in the region which was moved, until it has it again
    focused: null,
    // the toasts which were not announced yet
    fresh: new WeakSet(),
    // the targets a running swap takes out of the page, by the context of the swap
    leaving: new Map(),
    // what the focus left last
    lostFocus: null,
    observer: new MutationObserver((records) => onRecords(layer, records)),
    // the open modal dialogs, the topmost last
    open: [],
    region: null,
    times: new WeakMap(),
  };
  watch(layer, false);
  document.addEventListener("htmx:before:swap", (event) => onBeforeSwap(layer, event));
  document.addEventListener("htmx:finally:swap", ({ detail }) => {
    if (layer.leaving.delete(detail.ctx)) {
      settle(layer);
      giveBack(layer);
    }
  });
  document.addEventListener("htmx:before:settle", (event) => onBeforeSettle(layer, event));
  document.addEventListener("focusout", ({ target }) => {
    layer.lostFocus = target;
  });
  // these two do not bubble
  document.addEventListener("beforetoggle", (event) => onBeforeToggle(layer, event), true);
  document.addEventListener("close", () => onClose(layer), true);
};
