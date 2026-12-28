// The transport of a request which sends files: "fetch" tells nothing of how much of a request was
// sent, an XMLHttpRequest does. It is given to one request at a time as the "fetch" htmx sends it by
// (ctx.fetch), which htmx sets to the one of the browser unless something else did, so everything
// of htmx - the abort, the timeout, the headers, the swap, an event stream - works as before. The
// answer is known to an XMLHttpRequest by the first byte of its body, not by its head: a stream
// which has nothing to send yet starts with a comment (_streams.py).

// the options of fetch which an XMLHttpRequest has no way to follow
const FETCH_ONLY = ["cache", "keepalive", "priority", "redirect", "referrerPolicy"];
const SAME_ORIGIN = "same-origin";
// the statuses of an answer without a body, which a Response is refused with one
const BODILESS = new Set([204, 205, 304]);
// splits a line of the headers in its name and its value
const HEADER = /: ?(?<value>.*)/su;

const responseOf = (xhr, body) => {
  const { responseURL: url, status, statusText } = xhr;
  const lines = xhr.getAllResponseHeaders().trim().split("\r\n").filter(Boolean);
  const response = new Response(BODILESS.has(status) ? null : body, {
    headers: lines.map((line) => line.split(HEADER, 2)),
    status,
    statusText,
  });
  return Object.defineProperty(response, "url", { value: url });
};

// the body of the answer as it arrives, from the text the browser decoded, so no character is ever
// cut. A reader which cancels it ends the request; nothing comes after an end of either side
const bodyOf = (xhr) => {
  const encoder = new TextEncoder();
  let taken = 0;
  let output = null;
  const stream = new ReadableStream({
    cancel: () => xhr.abort(),
    start: (controller) => {
      output = controller;
    },
  });
  const take = () => {
    const text = xhr.responseText;
    if (text.length > taken) {
      output.enqueue(encoder.encode(text.slice(taken)));
      taken = text.length;
    }
  };
  return {
    close: () => {
      take();
      output.close();
    },
    fail: (error) => output.error(error),
    stream,
    take,
  };
};

const send = (action, { body, headers, method, signal }, onProgress) =>
  new Promise((resolve, reject) => {
    signal.throwIfAborted();
    const xhr = new XMLHttpRequest();
    const answer = bodyOf(xhr);
    const fail = (error) => {
      // of the two the one which is still open: the answer awaited, or its body being read
      reject(error);
      answer.fail(error);
    };
    const onAbort = () => {
      fail(signal.reason);
      xhr.abort();
    };
    xhr.open(method, action);
    for (const [name, value] of Object.entries(headers)) {
      xhr.setRequestHeader(name, value);
    }
    xhr.upload.onprogress = onProgress;
    // the end of the request, whatever is known of its length
    xhr.upload.onload = onProgress;
    xhr.onreadystatechange = () => {
      if (xhr.readyState === XMLHttpRequest.HEADERS_RECEIVED) {
        resolve(responseOf(xhr, answer.stream));
      }
    };
    xhr.onprogress = answer.take;
    xhr.onload = answer.close;
    xhr.onerror = () => fail(new TypeError("Failed to fetch"));
    // the last event of every end: answered, failed, aborted
    xhr.onloadend = () => signal.removeEventListener("abort", onAbort);
    signal.addEventListener("abort", onAbort);
    xhr.send(body);
  });

// has a request which is about to be sent (htmx:before:request) tell its progress: "onProgress" gets
// the ProgressEvents of its upload, the last one a "load". One which asks for what only fetch does,
// or whose fetch is not the one htmx gave it, is left alone and tells nothing
export const tellProgress = (ctx, onProgress) => {
  const { request } = ctx;
  if (
    ctx.fetch === ctx.pvFetch &&
    request.credentials === SAME_ORIGIN &&
    !FETCH_ONLY.some((option) => option in request)
  ) {
    ctx.fetch = (action, options) => send(action, options, onProgress);
  }
};

// The fetch htmx gave a request (pvFetch, on the request) is told from one the application set by
// when it came: htmx gives its own between these two events, to a request which has none. They are
// heard after and before the listeners of the page
const onConfigured = (event) => {
  const { ctx } = event.detail;
  ctx.pvFetchGiven = Boolean(ctx.fetch);
};

const onIssued = (event) => {
  const { ctx } = event.detail;
  ctx.pvFetch = ctx.pvFetchGiven ? null : ctx.fetch;
};

export const install = () => {
  globalThis.addEventListener("htmx:config:request", onConfigured);
  globalThis.addEventListener("htmx:before:request", onIssued, true);
};
