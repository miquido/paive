// the button of open_dialog(load=...) (DIALOG_LOAD) opens its dialog at
// once, while the request which fills it is still running: a dialog opened before would show its
// previous content until the answer arrives. So the body of the dialog - the target of the
// request - gets back the content it was written with (a ui.loading(), say) when the request
// starts; busy.js marks it aria-busy until the swap lands, or the request fails. That first
// content is kept when the first request starts, before any answer replaced it.
import { DIALOG_LOAD } from "./hooks.js";

const initial = new WeakMap();

const onBefore = (event) => {
  const { ctx } = event.detail;
  const body = ctx.target;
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

export const install = () => {
  document.addEventListener("htmx:before:request", onBefore);
};
