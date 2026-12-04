// the content of a page loads on "pv:ready" (READY in _events.py) - fired here, exactly once,
// once the document is parsed and, for a guarded page, once it was released. A guarded page is
// one which page(guard=Guard()) renders with the body hidden: its script shows the body and
// dispatches "pv:release" once the page may load its data. Any other page loads at once. The
// two may come in either order - the release may even come before the body exists - and a
// release of a page which is not guarded changes nothing.
import { READY, RELEASE } from "./hooks.js";

let parsed = false;
let released = false;
let announced = false;

const announce = () => {
  if (announced || !parsed || (document.body.hidden && !released)) {
    return;
  }
  announced = true;
  document.body.dispatchEvent(new CustomEvent(READY));
};

const onRelease = () => {
  released = true;
  announce();
};

// a boosted navigation swaps the whole body ("outerSync", the head of the response is dropped),
// so the document is not parsed again and the latch above would keep the new body from loading
// its content: it is announced again for the new body. The new body is hidden when its page is
// guarded, and then waits for a release - which its page script, never run by such a swap,
// cannot send, so a guarded page is not to be reached by boosting (see page_head)
const onSwap = (event) => {
  // the source of a request without an element of its own is the body, whatever it targets
  const target = event.detail.ctx?.target;
  if (
    event.target === document.body &&
    (!(target instanceof Element) || target === document.body)
  ) {
    announced = false;
    released = false;
    announce();
  }
};

const onParsed = () => {
  parsed = true;
  announce();
};

export const install = () => {
  document.addEventListener(RELEASE, onRelease);
  document.addEventListener("htmx:after:swap", onSwap);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", onParsed);
  } else {
    onParsed();
  }
};
