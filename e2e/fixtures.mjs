import { test as base, expect } from "@playwright/test";

// The failed response of a request is logged by the browser as a console error. A spec which
// expects such a response (a refused form is a 422) names its status in `tolerate`.
const FAILED_RESOURCE =
  /^Failed to load resource: the server responded with a status of (?<status>\d{3})/u;

// the statuses a spec names
const HTTP = {
  badRequest: 400,
  notFound: 404,
  ok: 200,
  serverError: 500,
  tooLarge: 413,
  unprocessable: 422,
};
// a request which got no response at all (aborted by a spec) is logged by the browser, and by htmx
const NETWORK_FAILURE =
  /^(?:Failed to load resource: net::ERR_|htmx: htmx:error: (?:Load failed|Failed to fetch))/u;
const BASE36 = 36;

const REPORT_CSP = "__pvReportCspViolation";

const watchCspViolations = async (page, problems) => {
  await page.exposeFunction(REPORT_CSP, (directive, blocked) => {
    problems.push(`securitypolicyviolation: ${directive} blocked ${blocked}`);
  });
  // runs in every document before its own scripts, and is not subject to the page policy
  await page.addInitScript((name) => {
    document.addEventListener("securitypolicyviolation", (event) => {
      globalThis[name](event.violatedDirective, event.blockedURI);
    });
  }, REPORT_CSP);
};

/**
 * `test` with a global guard: a test fails on an uncaught exception of the page, on any console
 * message of type error and on any content security policy violation.
 */
const test = base.extend({
  page: async ({ page }, use) => {
    const problems = [];
    const tolerated = new Set();
    let toleratesNetworkFailure = false;
    await watchCspViolations(page, problems);
    page.on("pageerror", (error) => {
      problems.push(`pageerror: ${error.message}`);
    });
    page.on("console", (message) => {
      if (message.type() !== "error") {
        return;
      }
      if (toleratesNetworkFailure && NETWORK_FAILURE.test(message.text())) {
        return;
      }
      const failed = FAILED_RESOURCE.exec(message.text());
      if (failed && tolerated.has(Number(failed.groups.status))) {
        return;
      }
      problems.push(`console.error: ${message.text()}`);
    });
    page.tolerate = (...statuses) => {
      for (const status of statuses) {
        tolerated.add(status);
      }
    };
    page.tolerateNetworkFailure = () => {
      toleratesNetworkFailure = true;
    };
    await use(page);
    expect(problems, "errors reported by the page").toEqual([]);
  },
});

let counter = 0;

/** A title which no other test uses (the tasks are kept in memory for the whole run). */
const uniqueTitle = (prefix) => {
  counter += 1;
  return `${prefix} ${Date.now().toString(BASE36)}-${counter}`;
};

/** Every page of the showcase which needs no data of its own. */
const PAGES = [
  { h1: "Dashboard", path: "/" },
  { h1: "Tasks", path: "/tasks" },
  { h1: "New task", path: "/tasks/new" },
  { h1: "Activity", path: "/activity" },
  { h1: "Chat", path: "/chat" },
  { h1: "Components", path: "/lab" },
  { h1: "A guarded page", path: "/guarded" },
  { h1: "Edit Write the release notes #1", path: "/tasks/1/edit" },
  { h1: "Write the release notes #1", path: "/tasks/1" },
];

/**
 * Creates a task the way the form does and returns the path of its page.
 * Specs which change a task make their own, never the sample ones.
 */
const createTask = async (page, title) => {
  const response = await page.request.post("/tasks", {
    multipart: {
      assignee: "Ada Lovelace",
      description: "Made by a browser test.",
      estimate: "2",
      metadata: "{}",
      priority: "low",
      status: "open",
      title,
    },
  });
  expect(response.ok()).toBe(true);
  return response.headers()["hx-redirect"];
};

const PAD = 2;

/**
 * Creates `count` tasks which share a unique title and differ by a number, and returns the common
 * part and the titles in the order of the list sorted by title.
 */
const createTasks = async (page, prefix, count) => {
  const common = uniqueTitle(prefix);
  const titles = [];
  for (let number = 1; number <= count; number += 1) {
    titles.push(`${common} #${String(number).padStart(PAD, "0")}`);
  }
  for (const title of titles) {
    await createTask(page, title);
  }
  return { common, titles };
};

export { createTask, createTasks, HTTP, PAGES, test, uniqueTitle };
