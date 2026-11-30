// a request in flight marks its target busy for assistive technology (WCAG 4.1.3), which would
// otherwise not know the content is about to change. "htmx:finally:request" fires from the
// "finally" of every request - answered, refused, failed, aborted or cancelled by a listener -
// so the mark never stays. The count per target keeps it while another request of the same
// target is still in flight (a request replaced by a newer one finishes after the newer began).
const busy = new WeakMap();

const onBefore = (event) => {
  const { ctx } = event.detail;
  if (ctx.target instanceof Element) {
    ctx.pvBusyTarget = ctx.target;
    busy.set(ctx.target, (busy.get(ctx.target) ?? 0) + 1);
    ctx.target.setAttribute("aria-busy", "true");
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
