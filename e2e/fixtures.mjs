import AxeBuilder from "@axe-core/playwright";
import { test as base, expect } from "@playwright/test";

// The failed response of a request is logged by the browser as a console error. A spec which
// expects such a response (a refused form is a 422) names its status in `tolerate`; one which expects
// a violation of the content security policy names its effective directive in
// `tolerateCspViolation`.
const FAILED_RESOURCE =
  /^Failed to load resource: the server responded with a status of (?<status>\d{3})/u;

// the statuses a spec names
const HTTP = {
  badRequest: 400,
  conflict: 409,
  notFound: 404,
  ok: 200,
  serverError: 500,
  tooLarge: 413,
  unprocessable: 422,
};
// a request which got no response at all (aborted by a spec), or an event stream cut off as the page
// is left, is logged by the browser, and by htmx: Chromium names the error (`net::ERR_`), WebKit
// says it in the words of the system, a lost connection on macOS and an error of the socket on Linux
const NETWORK_FAILURE =
  /^(?:Failed to load resource: (?:net::ERR_|The network connection was lost|Connection terminated unexpectedly|Error (?:sending|receiving) data: )|htmx: htmx:(?:sse:)?error: (?:Load failed|Failed to fetch))/u;
// the refusal of the policy as the browsers log it: it names the directive (Chromium: `directive:
// "media-src 'self'"`, WebKit: `appear in the media-src directive`)
const CSP_REFUSAL =
  /(?:Content Security Policy directive: "|does not appear in the )(?<directive>[a-z-]+)/u;
const BASE36 = 36;

const REPORT_CSP = "__pvReportCspViolation";

const watchCspViolations = async (page, problems, tolerated) => {
  await page.exposeFunction(REPORT_CSP, (directive, blocked) => {
    if (!tolerated.has(directive)) {
      problems.push(`securitypolicyviolation: ${directive} blocked ${blocked}`);
    }
  });
  // runs in every document before its own scripts, and is not subject to the page policy
  await page.addInitScript((name) => {
    document.addEventListener("securitypolicyviolation", (event) => {
      globalThis[name](event.effectiveDirective, event.blockedURI);
    });
  }, REPORT_CSP);
};

/**
 * Watches a page: it reports an uncaught exception of the page, any console message of type error
 * and any content security policy violation. Returns the check to call at the end of the test,
 * which fails it when the page reported anything. `test` guards its `page` this way; a page a test
 * opens itself (in a context of its own) is guarded by calling this on it.
 */
const guard = async (page) => {
  const problems = [];
  const tolerated = new Set();
  const toleratedDirectives = new Set();
  const toleratedErrors = [];
  await watchCspViolations(page, problems, toleratedDirectives);
  page.on("pageerror", (error) => {
    problems.push(`pageerror: ${error.message}`);
  });
  page.on("console", (message) => {
    if (message.type() !== "error") {
      return;
    }
    if (toleratedErrors.some((pattern) => pattern.test(message.text()))) {
      return;
    }
    const refused = CSP_REFUSAL.exec(message.text());
    if (refused && toleratedDirectives.has(refused.groups.directive)) {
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
  // ignores the violations of exactly this effective directive (`media-src`): any other still fails
  page.tolerateCspViolation = (directive) => {
    toleratedDirectives.add(directive);
  };
  // ignores the console errors a pattern matches: one narrow enough for the spec which expects it
  page.tolerateError = (pattern) => {
    toleratedErrors.push(pattern);
  };
  page.tolerateNetworkFailure = () => page.tolerateError(NETWORK_FAILURE);
  return () => {
    expect(problems, "errors reported by the page").toEqual([]);
  };
};

/** `test` with a global guard on its `page`, see `guard`. */
const test = base.extend({
  page: async ({ page }, use) => {
    const verify = await guard(page);
    await use(page);
    verify();
  },
});

const TAGS = ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"];
const BEST_PRACTICE_TAGS = [...TAGS, "best-practice"];

/**
 * The accessibility violations axe finds on the page (or within `scope`, a selector), as `help`,
 * `id` and the targets of the nodes; a spec expects it to equal `[]`. The rules are those of
 * `tags`, WCAG 2.2 AA by default.
 */
const scan = async (page, { scope, tags = TAGS } = {}) => {
  const builder = new AxeBuilder({ page }).withTags(tags);
  const { violations } = await (scope === undefined ? builder : builder.include(scope)).analyze();
  return violations.map(({ help, id, nodes }) => ({
    help,
    id,
    targets: nodes.map((node) => node.target.join(" ")),
  }));
};

// what the specs share: viewports, an address which is no task, and the patterns of the showcase
const PHONE = { height: 812, width: 375 };
const DESKTOP = { height: 800, width: 1280 };
const MISSING = "/tasks/999999";
const PER_PAGE = 8;
const TITLE = /^Title/u;
const TASK_PAGE = /\/tasks\/\d+$/u;
const LOAD_MORE = /load more/iu;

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
  { h1: "Flow", path: "/flow" },
  { h1: "Chat", path: "/chat" },
  { h1: "Authorization", path: "/authorization" },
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

/** Holds the requests of an address with a method back until the returned function is called. */
const hold = async (page, address, method) => {
  const { promise, resolve } = Promise.withResolvers();
  await page.route(address, async (route) => {
    if (route.request().method() === method) {
      await promise;
    }
    await route.fallback();
  });
  return resolve;
};

// what a colour gives to the contrast of WCAG 2.2: its relative luminance
const luminance = (color) => {
  const [red, green, blue] = color
    .match(/[\d.]+/gu)
    .map((channel) => channel / 255)
    .map((share) => (share <= 0.040_45 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4));
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
};

/** The contrast of WCAG 2.2 between two colours, as CSS writes them in numbers. */
const contrast = (one, other) => {
  const [darker, lighter] = [one, other].map(luminance).toSorted((first, second) => first - second);
  return (lighter + 0.05) / (darker + 0.05);
};

export {
  BEST_PRACTICE_TAGS,
  contrast,
  createTask,
  createTasks,
  DESKTOP,
  guard,
  HTTP,
  hold,
  LOAD_MORE,
  MISSING,
  PAGES,
  PER_PAGE,
  PHONE,
  scan,
  TASK_PAGE,
  TITLE,
  test,
  uniqueTitle,
};
