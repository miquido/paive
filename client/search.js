// a live search (SEARCH) sends its form on "input", after a delay, and
// on Enter. Enter during the delay would send the query twice: the delayed request is issued
// later, with the same query, and with hx-sync "replace" aborts the one before it. A request is
// dropped here, in "htmx:config:request" - before htmx admits it, so nothing running is aborted -
// when its query is the one of a request still running, or when it is the delayed one which
// follows a submit of the same query. The query of a later submit, after the answer came, is sent.
import { SEARCH } from "./hooks.js";

const FORM = `form[data-${SEARCH}]`;
const running = new WeakMap();
const submitted = new WeakMap();

const onConfig = (event) => {
  const { ctx } = event.detail;
  const form = ctx.sourceElement;
  if (!(form instanceof Element && form.matches(FORM))) {
    return;
  }
  const query = new URLSearchParams(ctx.request.body).toString();
  const isSubmit = ctx.sourceEvent?.type === "submit";
  if (running.get(form)?.query === query || (!isSubmit && submitted.get(form) === query)) {
    submitted.delete(form);
    event.preventDefault();
    return;
  }
  running.set(form, { ctx, query });
  ctx.pvSearchForm = form;
  if (isSubmit) {
    submitted.set(form, query);
  } else {
    submitted.delete(form);
  }
};

const onFinally = (event) => {
  // a request replaced by a newer one ends after the newer began: the newer stays recorded
  const { ctx } = event.detail;
  const form = ctx.pvSearchForm;
  if (form && running.get(form)?.ctx === ctx) {
    running.delete(form);
  }
};

export const install = () => {
  document.addEventListener("htmx:config:request", onConfig);
  document.addEventListener("htmx:finally:request", onFinally);
};
