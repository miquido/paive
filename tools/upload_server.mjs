// A server for the browser tests of uploads, in front of the showcase: page.route of Playwright
// holds a request whole, so nothing of its upload is seen on its way. This one hands each multipart
// request to the test, which reads its body as far as it says and answers it itself; every other
// request goes to the showcase as it is, its Host included, so a page of this server is of one
// origin with what it sends. No connection is used twice: a browser sends a request again by itself
// when one it used before is dropped.
import { once } from "node:events";
import http from "node:http";

const forward = (target, request, response) => {
  const { headers, method, url } = request;
  // a connection of its own: the server closes one which was idle for some seconds, and a request
  // sent on it as it does gets no answer
  const options = { agent: false, headers, method };
  const onward = http.request(new URL(url, target), options, (answer) => {
    response.writeHead(answer.statusCode, { ...answer.headers, connection: "close" });
    answer.pipe(response);
  });
  // either side gone ends the other
  onward.on("error", () => response.destroy());
  response.on("close", () => onward.destroy());
  request.pipe(onward);
};

const uploadOf = (request, response) => {
  const total = Number(request.headers["content-length"]);
  const gone = Promise.withResolvers();
  let received = 0;
  request.on("error", () => undefined);
  response.on("close", () => {
    if (!response.writableFinished) {
      gone.resolve();
    }
  });
  return {
    answer: ({ body = "", headers = {}, status }) => {
      response.writeHead(status, { Connection: "close", "Content-Type": "text/html", ...headers });
      response.end(body);
    },
    // the head of an answer and the start of its body, which goes on
    begin: ({ body, headers = {}, status }) => {
      response.writeHead(status, {
        "Content-Length": 2 * Buffer.byteLength(body),
        "Content-Type": "text/html",
        ...headers,
      });
      response.write(body);
    },
    // the connection is dropped, as a network which failed
    cut: () => request.socket.destroy(),
    // the end of an answer which is an event stream, as the server ends it
    end: () => response.end(),
    // settled once the browser gave the request up. A closed connection is noticed only when what
    // was sent before is read
    gone: () => {
      request.resume();
      return gone.promise;
    },
    // reads the body until this share of it was read, 1 for all of it
    read: async (share) => {
      while (received < total * share) {
        const chunk = request.read();
        if (chunk === null) {
          await once(request, "readable");
        } else {
          received += chunk.length;
        }
      }
    },
    received: () => received,
    // a part of an answer which is an event stream, left open; its head goes with the first
    stream: (part, status = 200) => {
      if (!response.headersSent) {
        response.writeHead(status, { "Content-Type": "text/event-stream; charset=utf-8" });
      }
      response.write(part);
    },
    total,
  };
};

/**
 * Starts the server on a free port in front of `target`, the address of the showcase. `next()` is
 * the next upload, in the order they come, whether it came already or not.
 */
export const startUploadServer = async (target) => {
  const arrived = [];
  const awaited = [];
  const server = http.createServer((request, response) => {
    if (!request.headers["content-type"]?.startsWith("multipart/form-data")) {
      forward(target, request, response);
      return;
    }
    const upload = uploadOf(request, response);
    const waiting = awaited.shift();
    if (waiting) {
      waiting(upload);
    } else {
      arrived.push(upload);
    }
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  return {
    close: () => {
      server.closeAllConnections();
      server.close();
    },
    next: () =>
      arrived.length > 0
        ? Promise.resolve(arrived.shift())
        : new Promise((resolve) => {
            awaited.push(resolve);
          }),
    origin: `http://127.0.0.1:${server.address().port}`,
  };
};
