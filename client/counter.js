// the counter of the characters of a text control (COUNTER): its text follows every key, counted as
// the server counts (`Length`): UTF-16 code units, a line break as one - which is what the length
// of the value of a control is. A screen reader is told only as the limit nears and as it is passed,
// once each and after the typing paused, by the status beside the counter.
import { announce, filled, onContent } from "./dom.js";
import { afterReset } from "./forms.js";
import {
  COUNTER,
  COUNTER_LEFT,
  COUNTER_LIMIT,
  COUNTER_MARK,
  COUNTER_OVER,
  COUNTER_PASSED,
  COUNTER_STATUS,
  COUNTER_TEXT,
} from "./hooks.js";

const COUNTED = `[data-${COUNTER}]`;
// the limit is near with the last tenth of it left, and 20 characters at most
const NEAR_SHARE = 10;
const NEAR_MOST = 20;
const PAUSE = 1000;
const THOUSANDS = /\B(?=(?:\d{3})+$)/gu;

const FAR = "far";
const NEAR = "near";
const OVER = "over";

// where each control stood when it was last told of, and the pause its next telling waits for
const told = new WeakMap();
const pauses = new WeakMap();

const textOf = (counter, name) => counter.getAttribute(`data-${name}`) ?? "";
const written = (counter, count) =>
  String(count).replace(THOUSANDS, () => textOf(counter, COUNTER_MARK));

const standing = (left, limit) => {
  if (left < 0) {
    return OVER;
  }
  return left <= Math.min(NEAR_MOST, Math.ceil(limit / NEAR_SHARE)) ? NEAR : FAR;
};

// brings the counter to the text, and gives where the text stands
const sync = (control) => {
  const counter = document.getElementById(control.getAttribute(`data-${COUNTER}`));
  if (!counter) {
    return null;
  }
  const limit = Number(textOf(counter, COUNTER_LIMIT));
  const count = control.value.length;
  const text = filled(textOf(counter, COUNTER_TEXT), {
    count: written(counter, count),
    limit: written(counter, limit),
  });
  if (counter.textContent !== text) {
    counter.textContent = text;
  }
  const left = limit - count;
  counter.toggleAttribute(`data-${COUNTER_PASSED}`, left < 0);
  return { counter, left, now: standing(left, limit) };
};

const statusOf = (counter) => counter.parentElement.querySelector(`[data-${COUNTER_STATUS}]`);

const tell = (control) => {
  pauses.delete(control);
  // an answer may have replaced the control meanwhile, and its counter has the same id
  const at = control.isConnected ? sync(control) : null;
  if (!at || at.now === (told.get(control) ?? FAR)) {
    return;
  }
  told.set(control, at.now);
  const status = statusOf(at.counter);
  if (at.now === FAR) {
    // what was said is no longer so
    status.textContent = "";
    return;
  }
  announce(
    status,
    filled(textOf(at.counter, at.now === OVER ? COUNTER_OVER : COUNTER_LEFT), {
      count: written(at.counter, Math.abs(at.left)),
    }),
    () => told.get(control) === at.now,
  );
};

const onInput = ({ target }) => {
  if (!target.matches?.(COUNTED)) {
    return;
  }
  sync(target);
  clearTimeout(pauses.get(target));
  pauses.set(
    target,
    setTimeout(() => tell(target), PAUSE),
  );
};

// what nobody typed is not told: a new control, one the browser gave its text back, a reset form.
// What was said before of another text is no longer so
const settle = (control) => {
  const at = sync(control);
  if (!at) {
    return;
  }
  if (at.now !== (told.get(control) ?? at.now)) {
    statusOf(at.counter).textContent = "";
  }
  told.set(control, at.now);
};

const onReset = (form) => {
  for (const control of form.querySelectorAll(COUNTED)) {
    clearTimeout(pauses.get(control));
    pauses.delete(control);
    settle(control);
  }
};

const syncAll = () => {
  for (const control of document.querySelectorAll(COUNTED)) {
    // the pause of what was just typed is still to end, and tells of it then
    if (pauses.has(control)) {
      sync(control);
    } else {
      settle(control);
    }
  }
};

export const install = () => {
  document.addEventListener("input", onInput, { passive: true });
  afterReset.push(onReset);
  onContent(syncAll);
  // fired at the window alone
  globalThis.addEventListener("pageshow", syncAll);
};
