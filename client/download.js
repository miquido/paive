// the answer to a request which asks for a file to be saved (DOWNLOAD, from `update` with a
// `Download`), and the link of a `download_button`. A file of this site is saved by a temporary
// link with the `download` attribute, which is clicked: the page and its event streams are left as
// they are - a navigation to the file would stop the streams in some browsers. The name comes
// from the server (its Content-Disposition).
//
// A file of another origin cannot be saved so: a link ignores `download` there and navigates, which
// replaces the page by an error answer and stops the streams of WebKit. It goes through a hidden
// frame instead, `sandbox="allow-downloads"`, which saves an attachment and keeps the page. The
// server decides which origins: the policy of the page (`frame-src`) allows the frame for those it
// listed only, and checked the address, so this keeps no list. A frame never fires "load" for a
// file which is saved; it does for an answer which is not one (a refusal, a missing file, a page),
// and then the frame is removed and the toast of the page (DOWNLOAD_FAILED, a template of the toast
// region) is shown. The frame stays until then, or until the page is left: a frame removed
// earlier cancels the transfer, so a saved file leaves its frame in the page, which is hidden.
// A network failure of WebKit fires nothing, so shows nothing.
import { DOWNLOAD, DOWNLOAD_FAILED, DOWNLOAD_URL, TOAST } from "./hooks.js";

const PRIMARY_BUTTON = 0;
const WEB = new Set(["http:", "https:"]);

const parsed = (address) => {
  try {
    return new URL(address, document.baseURI);
  } catch {
    return null;
  }
};

const isForeign = (url) => WEB.has(url.protocol) && url.origin !== globalThis.location.origin;

const showFailure = () => {
  const template = document.querySelector(`template[data-${DOWNLOAD_FAILED}]`);
  const toast = template?.content.querySelector(`[data-${TOAST}]`);
  if (toast) {
    template.parentElement.append(document.importNode(toast, true));
  }
};

const saveThroughFrame = (url) => {
  const frame = document.createElement("iframe");
  frame.hidden = true;
  frame.setAttribute("sandbox", "allow-downloads");
  frame.referrerPolicy = "no-referrer";
  const release = () => {
    frame.remove();
    globalThis.removeEventListener("pagehide", release);
  };
  frame.addEventListener("load", () => {
    release();
    showFailure();
  });
  globalThis.addEventListener("pagehide", release);
  frame.src = url.href;
  document.body.append(frame);
};

const saveThroughLink = (url) => {
  const link = document.createElement("a");
  link.href = url.href;
  link.download = "";
  link.hidden = true;
  document.body.append(link);
  link.click();
  link.remove();
};

const onDownload = (event) => {
  const address = event.detail?.[DOWNLOAD_URL];
  const url = typeof address === "string" ? parsed(address) : null;
  if (!url) {
    return;
  }
  if (isForeign(url)) {
    saveThroughFrame(url);
  } else if (url.origin === globalThis.location.origin) {
    saveThroughLink(url);
  }
};

// the link of a `download_button` to another origin: without the script it is a plain link
const onClick = (event) => {
  const link = event.target.closest?.("a[download]");
  if (
    !link ||
    event.defaultPrevented ||
    event.button !== PRIMARY_BUTTON ||
    event.metaKey ||
    event.ctrlKey ||
    event.shiftKey ||
    event.altKey
  ) {
    return;
  }
  const url = parsed(link.href);
  if (url && isForeign(url)) {
    event.preventDefault();
    saveThroughFrame(url);
  }
};

export const install = () => {
  document.addEventListener(DOWNLOAD, onDownload);
  document.addEventListener("click", onClick);
};
