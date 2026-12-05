import { expect } from "@playwright/test";
import { HTTP, scan, test } from "./fixtures.mjs";

const EDGE = 4;
// the part of an edge, in the middle of it, which the links are spread in (and a little more)
const SPREAD = 0.6;
const SLACK = 2;
// the distance between the points of a path which are looked at for a label on it
const STROKE_STEP = 4;
const BY_THE_WAY = 6;
const APART = 6;
const SAMPLE = 2;
const SETTLE = 10_000;
const STREAM = 20_000;
const AFTER_END = 2500;
// the attributes of the root which make and close the connection
const CONNECTION = ["hx-sse:connect", "hx-sse:close", "hx-swap", "hx-trigger"];
const STATES = ["waiting", "running", "done"];
const NARROW = { height: 700, width: 520 };
const WIDE = { height: 800, width: 1280 };
// the stages of the pipeline which touch the build (and the build itself): what a hover marks
const AROUND_BUILD = ["Build", "Commit", "Deploy", "Lint", "Package", "Unit tests"];
// the links of the pipeline which touch the build
const BUILD_LINKS = 6;

const pipeline = (page) => page.getByRole("region", { exact: true, name: "Release pipeline" });
const live = (page) => page.getByRole("region", { exact: true, name: "Live build" });
const stage = (graph, name) => graph.getByRole("group", { exact: true, name });
// the attributes of a root which make and close its connection, with their values
const connectionOf = (graph) =>
  graph.evaluate(
    (element, names) => names.map((name) => [name, element.getAttribute(name)]),
    CONNECTION,
  );
const STATUS = /^(?:waiting|running|done)$/u;
const status = (node) => node.getByText(STATUS);

/**
 * What is wrong with the drawing of a graph, as a list of texts (empty when it is right): the number
 * of paths against the hidden links, and the two ends of every path against the boxes of its nodes.
 * Runs in the page; the points are measured in the coordinates of the viewport, as the boxes are.
 */
const problemsOf = (root, limits) => {
  const problems = [];
  const owned = (selector) =>
    [...root.querySelectorAll(selector)].filter(
      (element) => element.closest("[data-graph]") === root,
    );
  const paths = owned("path[data-graph-path]");
  const links = owned("li[data-graph-link]");
  if (paths.length === 0 || paths.length !== links.length) {
    problems.push(`${paths.length} paths for ${links.length} links`);
  }
  const nodes = new Map(owned("[data-graph-node]").map((node) => [node.dataset.graphNode, node]));
  const inViewport = (path, at) => {
    const point = path.getPointAtLength(at);
    const mapped = new DOMPoint(point.x, point.y).matrixTransform(path.getScreenCTM());
    return { x: mapped.x, y: mapped.y };
  };
  // a point is on the edge of a box which faces along the ranks (the bottom or the right one when
  // "after", the top or the left one otherwise), within the middle part of it the links are spread in
  const vertical = root.dataset.graph === "down";
  const onEdge = (point, box, after) => {
    const along = vertical ? point.y : point.x;
    const across = vertical ? point.x : point.y;
    const [low, high] = vertical ? [box.top, box.bottom] : [box.left, box.right];
    const [start, end] = vertical ? [box.left, box.right] : [box.top, box.bottom];
    const margin = ((end - start) * (1 - limits.spread)) / 2 - limits.slack;
    return (
      Math.abs(along - (after ? high : low)) <= limits.edge &&
      across >= start + margin &&
      across <= end - margin
    );
  };
  const centreAlong = (box) => (vertical ? box.top + box.bottom : box.left + box.right);
  for (const path of paths) {
    const from = nodes.get(path.dataset.graphFrom)?.getBoundingClientRect();
    const to = nodes.get(path.dataset.graphTo)?.getBoundingClientRect();
    const name = `${path.dataset.graphFrom} to ${path.dataset.graphTo}`;
    if (!(from && to)) {
      problems.push(`${name}: a node is missing`);
      continue;
    }
    const forward = centreAlong(to) >= centreAlong(from);
    if (!onEdge(inViewport(path, 0), from, forward)) {
      problems.push(`${name}: the start is not on the facing edge of its node`);
    } else if (!onEdge(inViewport(path, path.getTotalLength()), to, !forward)) {
      problems.push(`${name}: the end is not on the facing edge of its node`);
    }
  }
  return problems;
};

const attached = (graph) =>
  expect
    .poll(() => graph.evaluate(problemsOf, { edge: EDGE, slack: SLACK, spread: SPREAD }), {
      timeout: SETTLE,
    })
    .toEqual([]);

// the keys of the nodes which are near, and how many paths are
const nearOf = (graph) =>
  graph.evaluate((root) => {
    const owned = (selector) =>
      [...root.querySelectorAll(selector)].filter(
        (element) => element.closest("[data-graph]") === root,
      );
    return {
      focused: root.hasAttribute("data-graph-focus"),
      nodes: owned("[data-graph-node][data-graph-near]")
        .map((node) => node.getAttribute("aria-label"))
        .toSorted((one, other) => one.localeCompare(other)),
      paths: owned("path[data-graph-path][data-graph-near]").length,
    };
  });

// the marks of a graph with the number of its links which touch the node of a key
const marks = async (graph, key) => {
  const near = await nearOf(graph);
  const touching = await graph.evaluate(
    (root, name) =>
      [...root.querySelectorAll("path[data-graph-path]")].filter(
        (path) => path.dataset.graphFrom === name || path.dataset.graphTo === name,
      ).length,
    key,
  );
  return { ...near, touching };
};

test("every link is drawn from its node to its node", async ({ page }) => {
  await page.goto("/flow");
  const graph = pipeline(page);
  await attached(graph);
  // each link has an arrowhead, and the labels are drawn
  expect(await graph.locator("path[data-graph-head]").count()).toBe(
    await graph.locator("path[data-graph-path]").count(),
  );
  await expect(graph.locator("text[data-graph-text]")).toHaveText([
    "push",
    "test",
    "cached",
    "retry",
    "approve",
    "manual",
    "live",
    "rollback",
  ]);
  await expect(graph.locator("path[data-graph-path][data-graph-line=dashed]")).toHaveCount(2);
  await expect(graph.locator("path[data-graph-tone=success]").first()).toBeVisible();
});

// what is wrong with the labels of a graph, run in the page: two overlapping, one on a stage, one over
// the stroke of another link (the paths sampled every few pixels, the label box shrunk by a pixel)
const clashesOf = (root, limits) => {
  const owned = (selector) =>
    [...root.querySelectorAll(selector)].filter(
      (element) => element.closest("[data-graph]") === root,
    );
  const kindOf = (part) =>
    [
      part.dataset.graphFrom,
      part.dataset.graphTo,
      part.dataset.graphLine,
      part.dataset.graphTone,
    ].join("|");
  const labels = owned("text[data-graph-text]").map((text) => ({
    box: text.getBoundingClientRect(),
    kind: kindOf(text),
    name: text.textContent,
  }));
  const nodes = owned("[data-graph-node]").map((node) => node.getBoundingClientRect());
  const touch = (one, other) =>
    one.left < other.right &&
    one.right > other.left &&
    one.top < other.bottom &&
    one.bottom > other.top;
  const strokes = owned("path[data-graph-path]").map((path) => {
    const matrix = path.getScreenCTM();
    const points = [];
    for (let at = 0; at <= path.getTotalLength(); at += limits.step) {
      const point = path.getPointAtLength(at);
      points.push(new DOMPoint(point.x, point.y).matrixTransform(matrix));
    }
    return { kind: kindOf(path), points };
  });
  const found = [];
  for (const [index, label] of labels.entries()) {
    for (const other of labels.slice(index + 1)) {
      if (touch(label.box, other.box)) {
        found.push(`${label.name} and ${other.name}`);
      }
    }
    if (nodes.some((node) => touch(label.box, node))) {
      found.push(`${label.name} on a stage`);
    }
    const { bottom, left, right, top } = label.box;
    for (const stroke of strokes.filter((one) => one.kind !== label.kind)) {
      if (
        stroke.points.some(
          (point) =>
            point.x > left + 1 && point.x < right - 1 && point.y > top + 1 && point.y < bottom - 1,
        )
      ) {
        found.push(`${label.name} over a link`);
        break;
      }
    }
  }
  return { found, names: labels.map((label) => label.name) };
};

test("no label of a graph overlaps another, a stage or the stroke of another link", async ({
  page,
}) => {
  await page.setViewportSize(WIDE);
  await page.goto("/flow");
  await attached(pipeline(page));
  await attached(live(page));
  const seen = {};
  // in the dark the halo and the labels change colour, not the words nor the places
  for (const scheme of ["light", "dark"]) {
    await page.emulateMedia({ colorScheme: scheme });
    for (const [name, graph] of [
      ["pipeline", pipeline(page)],
      ["live", live(page)],
    ]) {
      // the labels are checked against the stages, which move before the drawing follows them, a
      // frame later (a scrollbar which appears narrows the page): until it has, they may touch
      await expect
        .poll(async () => (await graph.evaluate(clashesOf, { step: STROKE_STEP })).found, {
          timeout: SETTLE,
        })
        .toEqual([]);
      const clashes = await graph.evaluate(clashesOf, { step: STROKE_STEP });
      expect(clashes.names.length).toBeGreaterThan(0);
      seen[name] ??= clashes.names;
      expect(clashes.names).toEqual(seen[name]);
    }
  }
});

// how far each waypoint of the graph is from the path of its link, run in the page: how many
// waypoints there are and the farthest of them, in pixels
const missedOf = (graph) =>
  graph.evaluate(
    (root, limits) => {
      const items = [...root.querySelectorAll("li[data-graph-via]")].filter(
        (item) => item.dataset.graphVia,
      );
      const distances = [];
      for (const item of items) {
        const from = item.closest("[data-graph-node]").dataset.graphNode;
        const path = [...root.querySelectorAll("path[data-graph-path]")].find(
          (one) =>
            one.dataset.graphFrom === from &&
            one.dataset.graphTo === item.dataset.graphLink &&
            one.dataset.graphLine === item.dataset.graphLine,
        );
        for (const id of item.dataset.graphVia.split(" ")) {
          const waypoint = root
            .querySelector(`[data-graph-waypoint="${id}"]`)
            .getBoundingClientRect();
          const centre = {
            x: waypoint.left + waypoint.width / 2,
            y: waypoint.top + waypoint.height / 2,
          };
          const matrix = path.getScreenCTM();
          let nearest = Number.POSITIVE_INFINITY;
          for (let at = 0; at <= path.getTotalLength(); at += limits.sample) {
            const point = path.getPointAtLength(at);
            const mapped = new DOMPoint(point.x, point.y).matrixTransform(matrix);
            nearest = Math.min(nearest, Math.hypot(mapped.x - centre.x, mapped.y - centre.y));
          }
          distances.push(nearest);
        }
      }
      return { count: distances.length, farthest: Math.max(...distances) };
    },
    { sample: SAMPLE },
  );

test("a long link passes through its waypoint", async ({ page }) => {
  await page.goto("/flow");
  const graph = pipeline(page);
  await attached(graph);
  // the long link, and the two ranks the link back from the deploy to the build crosses
  expect((await missedOf(graph)).count).toBe(3);
  // the waypoints move with the stages, and the drawing follows them a frame later (a scrollbar
  // which appears narrows the page): until it has, the link may pass beside them
  await expect
    .poll(async () => (await missedOf(graph)).farthest, { timeout: SETTLE })
    .toBeLessThan(BY_THE_WAY);
});

test("links between the same two stages are drawn apart", async ({ page }) => {
  await page.goto("/flow");
  const graph = pipeline(page);
  await attached(graph);
  const groups = await graph.evaluate((root) => {
    const middles = new Map();
    for (const path of root.querySelectorAll("path[data-graph-path]")) {
      const key = [path.dataset.graphFrom, path.dataset.graphTo]
        .toSorted((one, other) => one.localeCompare(other))
        .join("+");
      const point = path.getPointAtLength(path.getTotalLength() / 2);
      const mapped = new DOMPoint(point.x, point.y).matrixTransform(path.getScreenCTM());
      middles.set(key, [...(middles.get(key) ?? []), { x: mapped.x, y: mapped.y }]);
    }
    return [...middles].filter(([, points]) => points.length > 1);
  });
  // the opposite pair (build and unit tests) and the duplicates (package to deploy)
  expect(groups.map(([key]) => key).toSorted((one, other) => one.localeCompare(other))).toEqual([
    "build+unit",
    "deploy+package",
  ]);
  for (const [, [first, second]] of groups) {
    expect(Math.hypot(first.x - second.x, first.y - second.y)).toBeGreaterThan(APART);
  }
});

test("links which enter one stage end at different points of its edge", async ({ page }) => {
  await page.goto("/flow");
  const graph = pipeline(page);
  await attached(graph);
  const ends = await graph.evaluate((root) => {
    const found = new Map();
    for (const path of root.querySelectorAll("path[data-graph-path]")) {
      const point = path.getPointAtLength(path.getTotalLength());
      const mapped = new DOMPoint(point.x, point.y).matrixTransform(path.getScreenCTM());
      const key = path.dataset.graphTo;
      found.set(key, [...(found.get(key) ?? []), { x: mapped.x, y: mapped.y }]);
    }
    return [...found].filter(([, points]) => points.length > 1);
  });
  // the package is entered by the tests and the lint, the build by the commit and the rollback
  expect(ends.length).toBeGreaterThan(0);
  for (const [, points] of ends) {
    for (const [index, first] of points.entries()) {
      for (const second of points.slice(index + 1)) {
        expect(Math.hypot(first.x - second.x, first.y - second.y)).toBeGreaterThan(APART / 2);
      }
    }
  }
});

test("an overflowing graph is a focusable region and has no accessibility violations", async ({
  page,
}) => {
  await page.setViewportSize(NARROW);
  await page.goto("/flow");
  await attached(pipeline(page));
  await attached(live(page));
  for (const graph of [pipeline(page), live(page)]) {
    await expect(graph).toHaveAttribute("tabindex", "0");
  }
  const overflows = await live(page).evaluate((root) => root.scrollWidth > root.clientWidth);
  expect(overflows).toBe(true);
  expect(await scan(page)).toEqual([]);
});

test("a button advances its stage and the graph is drawn again, attached", async ({ page }) => {
  await page.goto("/flow");
  const graph = pipeline(page);
  await attached(graph);
  const build = stage(graph, "Build");
  const before = await status(build).textContent();
  const after = STATES[(STATES.indexOf(before) + 1) % STATES.length];
  await build.getByRole("button", { name: "Advance" }).focus();
  await page.keyboard.press("Enter");
  await expect(status(stage(pipeline(page), "Build"))).toHaveText(after);
  await attached(pipeline(page));
  // the whole graph was replaced: the focus is on the same button of the new one
  await expect(page.locator("#advance-build")).toBeFocused();
  // the pointer is still over the node which the swap replaced: it is marked again
  await expect.poll(async () => (await nearOf(pipeline(page))).nodes).toEqual(AROUND_BUILD);
});

test("hovering a node marks it, its neighbours and the links which touch it", async ({ page }) => {
  await page.goto("/flow");
  const graph = pipeline(page);
  await attached(graph);
  expect((await nearOf(graph)).focused).toBe(false);
  await stage(graph, "Build").hover();
  await expect.poll(async () => (await nearOf(graph)).nodes).toEqual(AROUND_BUILD);
  const hovered = await marks(graph, "build");
  expect(hovered.focused).toBe(true);
  expect(hovered.paths).toBe(BUILD_LINKS);
  expect(hovered.touching).toBe(BUILD_LINKS);
  await page.mouse.move(1, 1);
  await expect.poll(async () => (await nearOf(graph)).focused).toBe(false);
  const away = await nearOf(graph);
  expect(away.nodes).toEqual([]);
  expect(away.paths).toBe(0);
});

test("the focus in a node marks it as the pointer does, and leaving clears it", async ({
  browserName,
  page,
}) => {
  // Safari takes a button into the tab order with Option held
  const tab = browserName === "webkit" ? "Alt+Tab" : "Tab";
  await page.goto("/flow");
  const graph = pipeline(page);
  await attached(graph);
  await stage(graph, "Commit").getByRole("button", { name: "Advance" }).focus();
  await page.keyboard.press(tab);
  await expect(stage(graph, "Build").getByRole("button", { name: "Advance" })).toBeFocused();
  await expect.poll(async () => (await nearOf(graph)).nodes).toEqual(AROUND_BUILD);
  const focused = await marks(graph, "build");
  expect(focused.paths).toBe(BUILD_LINKS);
  expect(focused.touching).toBe(BUILD_LINKS);
  await page.keyboard.press(tab);
  await expect.poll(async () => (await nearOf(graph)).nodes).not.toEqual(AROUND_BUILD);
  await stage(graph, "Unit tests").getByRole("button", { name: "Advance" }).blur();
  await page.locator("body").click({ position: { x: 1, y: 1 } });
  await expect.poll(async () => (await nearOf(graph)).focused).toBe(false);
  expect((await nearOf(graph)).nodes).toEqual([]);
});

test("the links are attached again after the window is resized", async ({ page }) => {
  await page.setViewportSize(WIDE);
  await page.goto("/flow");
  await attached(pipeline(page));
  await attached(live(page));
  await page.setViewportSize(NARROW);
  await attached(pipeline(page));
  await attached(live(page));
  await page.setViewportSize(WIDE);
  await attached(pipeline(page));
  await attached(live(page));
});

test("the live graph keeps its root and its connection through every message", async ({ page }) => {
  const requests = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/flow/events") {
      requests.push(request.url());
    }
  });
  await page.goto("/flow");
  const graph = live(page);
  await attached(graph);
  const root = await graph.elementHandle();
  const connection = await connectionOf(graph);
  await expect(status(stage(graph, "Queue"))).toHaveText("running");
  // a node's own state: text typed into a field of the Build stage
  const note = page.locator("#note-build");
  await note.fill("remember me");
  // every message arrives, not just the first: the build runs, then the tests, then the shipping
  await expect(status(stage(live(page), "Build"))).toHaveText("running", { timeout: STREAM });
  await attached(live(page));
  await expect(status(stage(live(page), "Test"))).toHaveText("running", { timeout: STREAM });
  await expect(status(stage(live(page), "Ship"))).toHaveText("running", { timeout: STREAM });
  await expect(status(stage(live(page), "Queue"))).toHaveText("done");
  await attached(live(page));
  // the root is the element the page had, kept in the page by the morph
  expect(await root.evaluate((element) => element.isConnected)).toBe(true);
  expect(await live(page).evaluate((element, old) => element === old, root)).toBe(true);
  // what was typed into the node survives the messages
  await expect(page.locator("#note-build")).toHaveValue("remember me");
  // the last message changes a link and no stage: the drawing follows it
  const held = live(page).locator("path[data-graph-path][data-graph-tone=warning]");
  await expect(held).toHaveCount(1, { timeout: STREAM });
  await expect(live(page).locator("text[data-graph-text]")).toContainText(["held"]);
  await attached(live(page));
  // the stream has ended: the page stays as it is, and nothing is reported
  await page.waitForTimeout(AFTER_END);
  await expect(status(stage(live(page), "Ship"))).toHaveText("running");
  await attached(live(page));
  // the morph changed no attribute of the root, so the connection was never closed and opened
  // again: one request for the whole stream, none after its end
  expect(await connectionOf(live(page))).toEqual(connection);
  expect(connection.every(([, value]) => value !== null)).toBe(true);
  expect(requests).toHaveLength(1);
});

// -- the services: a graph which the user changes

const SERVICES = '[data-graph][aria-label="Services"]';
const services = (page) => page.locator(SERVICES);
const serviceForm = (page) => page.getByRole("form", { name: "Add a service" });

// how many nodes, link items and drawn paths a graph has, and the keys its paths name
const countsOf = (graph) =>
  graph.evaluate((root) => {
    const owned = (selector) =>
      [...root.querySelectorAll(selector)].filter(
        (element) => element.closest("[data-graph]") === root,
      );
    const paths = owned("path[data-graph-path]");
    return {
      links: owned("li[data-graph-link]").length,
      named: paths.flatMap((path) => [path.dataset.graphFrom, path.dataset.graphTo]),
      nodes: owned("[data-graph-node]").length,
      paths: paths.length,
    };
  });

const keyOf = (graph, label) =>
  graph.getByRole("group", { exact: true, name: label }).getAttribute("data-graph-node");

const addService = async (page, name, dependsOn) => {
  const form = serviceForm(page);
  await form.getByLabel("Name").fill(name);
  if (dependsOn) {
    await form.getByLabel("Depends on").selectOption({ label: dependsOn });
  }
  await form.getByRole("button", { name: "Add service" }).click();
  await expect(services(page).getByRole("group", { exact: true, name })).toBeVisible();
};

test("a service is added, its link is drawn and attached, and the form is emptied", async ({
  page,
}) => {
  await page.goto("/flow");
  await attached(services(page));
  const before = await countsOf(services(page));
  await addService(page, "billing e2e", "orders");
  await attached(services(page));
  const after = await countsOf(services(page));
  expect(after.nodes).toBe(before.nodes + 1);
  expect(after.links).toBe(before.links + 1);
  expect(after.paths).toBe(after.links);
  const key = await keyOf(services(page), "billing e2e");
  expect(after.named.filter((name) => name === key)).toHaveLength(1);
  // the form is made again, with nothing in it and the new service among its choices
  await expect(serviceForm(page).getByLabel("Name")).toHaveValue("");
  await expect(
    serviceForm(page).getByLabel("Depends on").locator("option", { hasText: "billing e2e" }),
  ).toHaveCount(1);
  // clean up what this test made, as the data is kept in memory
  await services(page)
    .getByRole("group", { exact: true, name: "billing e2e" })
    .getByRole("button", { name: "Remove" })
    .click();
  await expect(services(page).getByRole("group", { exact: true, name: "billing e2e" })).toHaveCount(
    0,
  );
});

test("a blank name is refused with a message under the field", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  await page.goto("/flow");
  await attached(services(page));
  const before = await countsOf(services(page));
  await serviceForm(page).getByRole("button", { name: "Add service" }).click();
  // the message is in the summary and under the field: the field is described by it
  await expect(
    serviceForm(page).getByRole("textbox", { name: "Name" }),
  ).toHaveAccessibleDescription(/Enter a name/u);
  expect((await countsOf(services(page))).nodes).toBe(before.nodes);
});

test("a removed service takes its node and all its links, and the focus stays in the graph", async ({
  page,
}) => {
  await page.goto("/flow");
  await attached(services(page));
  await addService(page, "gone e2e", "gateway");
  await addService(page, "leaf e2e", "gone e2e");
  await attached(services(page));
  const key = await keyOf(services(page), "gone e2e");
  const before = await countsOf(services(page));
  expect(before.named.filter((name) => name === key)).toHaveLength(2);
  const remove = services(page)
    .getByRole("group", { exact: true, name: "gone e2e" })
    .getByRole("button", { name: "Remove" });
  await remove.focus();
  await page.keyboard.press("Enter");
  await expect(services(page).getByRole("group", { exact: true, name: "gone e2e" })).toHaveCount(0);
  await attached(services(page));
  const after = await countsOf(services(page));
  // the node, its own link and the link which led to it are gone; the paths are the link items
  expect(after.nodes).toBe(before.nodes - 1);
  expect(after.links).toBe(before.links - 2);
  expect(after.paths).toBe(after.links);
  expect(after.named).not.toContain(key);
  // where the focus is: inside the graph, on a control which is not the body
  const landed = await page.evaluate(() => {
    const active = document.activeElement;
    return {
      inGraph: Boolean(active?.closest('[data-graph][aria-label="Services"]')),
      label: active?.getAttribute("aria-label") ?? active?.textContent?.trim().slice(0, 20),
      tag: active?.tagName,
    };
  });
  test.info().annotations.push({ description: JSON.stringify(landed), type: "focus landed" });
  expect(landed.tag).not.toBe("BODY");
  expect(landed.inGraph).toBe(true);
  // clean up
  await services(page)
    .getByRole("group", { exact: true, name: "leaf e2e" })
    .getByRole("button", { name: "Remove" })
    .click();
  await expect(services(page).getByRole("group", { exact: true, name: "leaf e2e" })).toHaveCount(0);
});

test("removing while another service is hovered keeps the highlight of that one", async ({
  page,
}) => {
  await page.goto("/flow");
  await attached(services(page));
  await addService(page, "hover e2e", "orders");
  await addService(page, "other e2e", "orders");
  await attached(services(page));
  const graph = services(page);
  const near = async () => (await nearOf(graph)).nodes;
  await graph.getByRole("group", { exact: true, name: "orders" }).hover();
  await expect
    .poll(near)
    .toEqual(
      ["gateway", "hover e2e", "orders", "other e2e", "db"].toSorted((one, other) =>
        one.localeCompare(other),
      ),
    );
  // the pointer is on orders still; a script removes another service, as a click elsewhere would
  await graph
    .getByRole("group", { exact: true, name: "other e2e" })
    .getByRole("button", { name: "Remove" })
    .evaluate((button) => button.click());
  await expect(graph.getByRole("group", { exact: true, name: "other e2e" })).toHaveCount(0);
  await attached(graph);
  await expect
    .poll(near)
    .toEqual(
      ["gateway", "hover e2e", "orders", "db"].toSorted((one, other) => one.localeCompare(other)),
    );
  await graph
    .getByRole("group", { exact: true, name: "hover e2e" })
    .getByRole("button", { name: "Remove" })
    .evaluate((button) => button.click());
  await expect(graph.getByRole("group", { exact: true, name: "hover e2e" })).toHaveCount(0);
  await attached(graph);
});
