// The transport of a request which sends files: "fetch" tells nothing of how much of a request was
// sent, an XMLHttpRequest does. It is given to one request at a time as the "fetch" htmx sends it
// by (ctx.fetch), in place of the one of the browser, unless the application gave it one, so
// everything of htmx - the abort, the timeout, the headers, the swap, an event stream - works as
// before. The answer is known to an XMLHttpRequest by the first byte of its body, not by its head:
// a stream which has nothing to send yet starts with a comment (_streams.py). The limit of time of
// htmx starts again as the request is sent, so it ends one which stands still and not a long one.

// the options of fetch which an XMLHttpRequest has no way to follow
const FETCH_ONLY = [
  "cache",
  "integrity",
  "keepalive",
  "priority",
  "redirect",
  "referrer",
  "referrerPolicy",
];
const SAME_ORIGIN = "same-origin";
// the reason htmx aborts a request by whose time ran out
const TIMED_OUT = "timeout";
// the statuses of an answer without a body, which a Response is refused with one
const BODILESS = new Set([204, 205, 304]);
// the statuses the constructor of a Response takes, the first of them for any other
const LOWEST = 200;
const HIGHEST = 599;
// splits a line of the headers in its name and its value
const HEADER = /: ?(?<value>.*)/su;

const responseOf = (xhr, body) => {
  const { responseURL: url, status, statusText } = xhr;
  const lines = xhr.getAllResponseHeaders().trim().split("\r\n").filter(Boolean);
  const taken = status >= LOWEST && status <= HIGHEST;
  const response = new Response(BODILESS.has(status) ? null : body, {
    headers: lines.map((line) => line.split(HEADER, 2)),
    status: taken ? status : LOWEST,
    statusText,
  });
  // fetch answers with any status a server sent, 999 too, which the constructor refuses
  const sent = taken ? {} : { ok: { value: false }, status: { value: status } };
  return Object.defineProperties(response, { ...sent, url: { value: url } });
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

// The timer by which htmx aborts a request (ctx.requestTimeout, which htmx and hx-sse clear) is
// started again, by the same limit, whenever more of the request was sent - or less, one sent again
// from its start after a redirect, where the browser tells of it (Chromium does not) - and once all
// of it was. Not where htmx set none, nor once the answer is known or the request ended: progress
// may be told after an early answer
const renewTimeout = (ctx, xhr) => {
  const { request } = ctx;
  const { htmx } = globalThis;
  const limit = htmx.parseInterval(request.timeout ?? htmx.config.defaultTimeout);
  let sent = 0;
  return ({ loaded, type }) => {
    const moved = loaded !== sent || type === "load";
    sent = loaded;
    if (moved && limit && ctx.requestTimeout && xhr.readyState === XMLHttpRequest.OPENED) {
      clearTimeout(ctx.requestTimeout);
      ctx.requestTimeout = setTimeout(() => request.abort(TIMED_OUT), limit);
    }
  };
};

const send = (ctx, action, { body, headers, method, signal }, onProgress) =>
  new Promise((resolve, reject) => {
    signal.throwIfAborted();
    const xhr = new XMLHttpRequest();
    const answer = bodyOf(xhr);
    // ends the request, if it goes on, and of the two the one which is still open: the answer
    // awaited, or its body being read. Only the first failure counts
    const fail = (error) => {
      reject(error);
      answer.fail(error);
      xhr.abort();
    };
    const onAbort = () => fail(signal.reason);
    // the network, or the browser which stops the page (an "abort"), as fetch fails for both
    const onFailure = () => fail(new TypeError("Failed to fetch"));
    xhr.open(method, action);
    for (const [name, value] of Object.entries(headers)) {
      xhr.setRequestHeader(name, value);
    }
    const renew = renewTimeout(ctx, xhr);
    const onUpload = (progress) => {
      renew(progress);
      onProgress(progress);
    };
    xhr.upload.onprogress = onUpload;
    // the end of the request, whatever is known of its length
    xhr.upload.onload = onUpload;
    xhr.onreadystatechange = () => {
      if (xhr.readyState === XMLHttpRequest.HEADERS_RECEIVED) {
        resolve(responseOf(xhr, answer.stream));
      }
    };
    xhr.onprogress = answer.take;
    xhr.onload = answer.close;
    xhr.onerror = onFailure;
    xhr.onabort = onFailure;
    // the last event of every end: answered, failed, aborted
    xhr.onloadend = () => signal.removeEventListener("abort", onAbort);
    signal.addEventListener("abort", onAbort);
    xhr.send(body);
  });

// the fetch of the browser, which every request has unless the application gave it one of its own:
// told from any other by what it is
const browserFetch = (...given) => globalThis.fetch(...given);

// "same-origin", the mode of htmx, has fetch refuse another origin, where an XMLHttpRequest asks it
const ofThisOrigin = (action) =>
  URL.parse(action, document.baseURI)?.origin === globalThis.location.origin;

// has a request which is about to be sent (htmx:before:request) tell its progress: "onProgress"
// gets the ProgressEvents of its upload, the last one a "load". One which asks for what only fetch
// does, or to which the application gave a fetch, is left alone and tells nothing
export const tellProgress = (ctx, onProgress) => {
  const { request } = ctx;
  if (
    ctx.fetch === browserFetch &&
    ofThisOrigin(request.action) &&
    request.credentials === SAME_ORIGIN &&
    !FETCH_ONLY.some((option) => option in request)
  ) {
    ctx.fetch = (action, options) => send(ctx, action, options, onProgress);
  }
};

// how a request which failed (htmx:error) was lost: "notSent" when it got no answer at all,
// "notReceived" when the body of its answer broke off, so nothing of it was placed - the
// connection failed, its time ran out or the browser stopped it. null when it was cancelled or
// replaced, which its signal says: Chromium gives the body of an XMLHttpRequest which was aborted
// the error of a failed network; and when the answer was read whole (its text is known) and
// something else failed
export const lossOf = ({ request, response, text }, notSent, notReceived) => {
  const { aborted, reason } = request.signal;
  if (text !== undefined || (aborted && reason !== TIMED_OUT)) {
    return null;
  }
  return response ? notReceived : notSent;
};

// Gives it after every listener of the event, however late it was added: one added while the event
// goes down to its target is the last to hear it on its way back
const onConfigRequest = ({ detail: { ctx } }) => {
  const give = () => {
    ctx.fetch ||= browserFetch;
  };
  globalThis.addEventListener("htmx:config:request", give, { once: true });
};

export const install = () => {
  globalThis.addEventListener("htmx:config:request", onConfigRequest, true);
};
