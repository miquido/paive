// a request in flight marks its target busy for assistive technology (WCAG 4.1.3), which would
// otherwise not know the content is about to change. "htmx:finally:request" fires from the
// "finally" of every request - answered, refused, failed, aborted or cancelled by a listener -
// so the mark never stays. The count per target keeps it while another request of the same
// target is still in flight (a request replaced by a newer one finishes after the newer began).
import { BUSY } from "./hooks.js";

const busy = new WeakMap();

// what the request marks: the element which its source names by data-busy (the "busy" of an
// Action) when the page holds it - an answer which places its parts by itself has no target to
// mark - else the target, which is the source itself when it has none
const markedBy = (ctx) => {
  const { sourceElement } = ctx;
  const hint = sourceElement instanceof Element ? sourceElement.getAttribute(`data-${BUSY}`) : null;
  const hinted = hint ? document.getElementById(hint) : null;
  return hinted ?? (ctx.target instanceof Element ? ctx.target : null);
};

const onBefore = (event) => {
  const { ctx } = event.detail;
  const marked = markedBy(ctx);
  if (marked) {
    ctx.pvBusyTarget = marked;
    busy.set(marked, (busy.get(marked) ?? 0) + 1);
    marked.setAttribute("aria-busy", "true");
  }
};

const onFinally = (event) => {
  const { ctx } = event.detail;
  const target = ctx.pvBusyTarget;
  if (target) {
    ctx.pvBusyTarget = null;
    const count = (busy.get(target) ?? 1) - 1;
    busy.set(target, count);
    if (count <= 0) {
      target.removeAttribute("aria-busy");
    }
  }
};

export const install = () => {
  document.addEventListener("htmx:before:request", onBefore);
  document.addEventListener("htmx:finally:request", onFinally);
};
