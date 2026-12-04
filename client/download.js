// the answer to a request which asks for a file to be saved (DOWNLOAD, from `update` with a
// `Download`): a temporary link with the `download` attribute is clicked, which saves the file
// with the page and its event streams left as they are - a navigation to the file would stop the
// streams in some browsers. The name comes from the server (its Content-Disposition). Only an
// address of this site is followed, the server checked it and so does this.
import { DOWNLOAD, DOWNLOAD_URL } from "./hooks.js";

const onDownload = (event) => {
  const address = event.detail?.[DOWNLOAD_URL];
  if (typeof address !== "string") {
    return;
  }
  let url;
  try {
    url = new URL(address, document.baseURI);
  } catch {
    return;
  }
  if (url.origin !== globalThis.location.origin) {
    return;
  }
  const link = document.createElement("a");
  link.href = url.href;
  link.download = "";
  link.hidden = true;
  document.body.append(link);
  link.click();
  link.remove();
};

export const install = () => {
  document.addEventListener(DOWNLOAD, onDownload);
};
