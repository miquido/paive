// a form marked to be reset (FORM_RESET) is cleared once its own submit
// succeeded; a refused one keeps what was typed next to its error. Only a request whose source
// IS the form counts - a live validation of one field, the preview of an editor or a button with
// a request of its own, all inside the form, never clear it. What the form held when the request
// began is kept on the context as a snapshot of the whole form: when anything in it differs once
// the request succeeded - something was typed meanwhile, in any field - the form is not reset at
// all, so what the user wrote in the meantime is not thrown away with the values sent. A file input
// is told by its name and size, which is all a snapshot needs.
import { FORM_RESET } from "./hooks.js";

const snapshot = (form) =>
  JSON.stringify(
    [...new FormData(form)].map(([name, value]) =>
      typeof value === "string" ? [name, value] : [name, value.name, value.size],
    ),
  );

const resetting = (source) =>
  source instanceof Element && source.matches(`form[data-${FORM_RESET}]`);

// the "reset" event comes before the values are put back: what depends on them is brought up to
// date once it is done - a slider's output (SLIDER_OUTPUT) and a JSON editor's invalid mark
// (JSON_EDITOR), whether the reset came from a successful submit or from a reset button. Those
// modules add their update here.
const afterReset = [];

const onBefore = (event) => {
  const { ctx } = event.detail;
  if (resetting(ctx.sourceElement)) {
    ctx.pvFormSnapshot = snapshot(ctx.sourceElement);
  }
};

// whether the form a request succeeded for is reset: decided once, by the first listener of its
// end which asks - this module, which resets it, or unsaved.js, which settles what was sent when it
// is not - and kept on the request, so neither depends on the order the listeners run in, and the
// reset itself does not change the answer
const resetsOnSuccess = (ctx) => {
  ctx.pvFormResets ??=
    resetting(ctx.sourceElement) &&
    ctx.response.raw.ok &&
    snapshot(ctx.sourceElement) === ctx.pvFormSnapshot;
  return ctx.pvFormResets;
};

const onAfter = (event) => {
  const { ctx } = event.detail;
  if (resetsOnSuccess(ctx)) {
    ctx.sourceElement.reset();
  }
};

const onReset = (event) => {
  const form = event.target;
  setTimeout(() => {
    if (!event.defaultPrevented) {
      for (const update of afterReset) {
        update(form);
      }
    }
  }, 0);
};

const install = () => {
  document.addEventListener("htmx:before:request", onBefore);
  document.addEventListener("htmx:after:request", onAfter);
  document.addEventListener("reset", onReset);
};

export { afterReset, install, resetsOnSuccess };
