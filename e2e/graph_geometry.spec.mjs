// The routes of the arrows of a graph (client/graph_geometry.js), which is pure: run here, without
// a page, on boxes laid out as the board of the design lays out its graph - nodes 176 by 96 in
// ranks 64 apart. graph.spec.mjs checks the same in the browser, on the measured nodes of the
// showcase.
import { expect, test } from "@playwright/test";
import { DOWN_AXIS, LEFT_AXIS, placeLabels, RIGHT_AXIS, routes } from "../client/graph_geometry.js";

const NODE_WIDTH = 176;
const NODE_HEIGHT = 96;
const RANK_PITCH = 160;
const TOP = 24;
const WIDTH = 720;
const HEIGHT = 820;
const WAYPOINT = 12;
const RADIUS = 8;
const HEAD = 8;
const PORT_SPACING = 40;
const TRACK = 8;
const SPREAD = 0.6;
const LABEL = { height: 16, width: 40 };
const CLOSE = 0.01;
// a line which rises less than this runs across
const STEEP = 0.5;
// a command of path data, between the numbers
const COMMAND = /^[LMQZ]$/u;

const box = (x, y, width = NODE_WIDTH, height = NODE_HEIGHT) => ({
  x0: x,
  x1: x + width,
  y0: y,
  y1: y + height,
});
const rowOf = (rank) => TOP + rank * RANK_PITCH;
const BOUNDS = { x0: 0, x1: WIDTH, y0: 0, y1: HEIGHT };

// a graph: nodes by key at [x, rank, width]; links as [from, to, ...the places across of their
// waypoints in the ranks after the start (before it for a link back)]
const graphOf = (nodes, links) => {
  const slots = new Map(
    Object.entries(nodes).map(([key, [x, rank, width]]) => [
      key,
      { box: box(x, rowOf(rank), width), rank },
    ]),
  );
  const waypoints = [];
  const built = links.map(([from, to, ...via]) => {
    const [start, end] = [slots.get(from), slots.get(to)];
    const way = Math.sign(end.rank - start.rank);
    const between = via.map((x, step) => {
      const rank = start.rank + (step + 1) * way;
      const middle = rowOf(rank) + (NODE_HEIGHT - WAYPOINT) / 2;
      return { box: box(x - WAYPOINT / 2, middle, WAYPOINT, WAYPOINT), rank };
    });
    waypoints.push(...between);
    return { between, end, from, start, to };
  });
  const count = Math.max(...Object.values(nodes).map(([, rank]) => rank)) + 1;
  const ranks = Array.from({ length: count }, (_, rank) => box(0, rowOf(rank), WIDTH));
  return {
    drawing: { axis: DOWN_AXIS, bounds: BOUNDS, ranks, slots: [...slots.values(), ...waypoints] },
    links: built,
    nodes: [...slots.values()].map((slot) => slot.box),
  };
};

// the board: a router which fans out to two, which join in the writer, then a reviewer which may
// send the draft back to the writer, and a publish step
const BOARD = graphOf(
  {
    publish: [272, 4],
    research: [132, 1],
    retrieve: [412, 1],
    reviewer: [272, 3],
    router: [272, 0],
    writer: [272, 2],
  },
  [
    ["router", "research"],
    ["router", "retrieve"],
    ["research", "writer"],
    ["retrieve", "writer"],
    ["writer", "reviewer"],
    ["reviewer", "publish"],
    ["reviewer", "writer"],
  ],
);

// the points of path data in order, the control point of a corner included: the route as straight
// lines from corner to corner, but for the radius
const pointsOf = (data) => {
  const numbers = data
    .split(" ")
    .filter((token) => !COMMAND.test(token))
    .map(Number);
  return Array.from({ length: numbers.length / 2 }, (_, index) => ({
    x: numbers[index * 2],
    y: numbers[index * 2 + 1],
  }));
};

const segmentsOf = (data) => {
  const points = pointsOf(data);
  return points.slice(1).map((point, index) => [points[index], point]);
};

const vertical = ([from, to]) => Math.abs(from.x - to.x) < CLOSE;
const horizontal = ([from, to]) => Math.abs(from.y - to.y) < CLOSE;
const strictlyIn = (value, one, other) =>
  value > Math.min(one, other) + CLOSE && value < Math.max(one, other) - CLOSE;
const shared = ([low, high], [from, to]) =>
  Math.min(high, Math.max(from, to)) - Math.max(low, Math.min(from, to)) > CLOSE;
const spanOf = (one, other) => [Math.min(one, other), Math.max(one, other)];

// two lines of two routes which go through each other
const crossing = ([a, b], [c, d]) => {
  if (vertical([a, b]) && horizontal([c, d])) {
    return strictlyIn(a.x, c.x, d.x) && strictlyIn(c.y, a.y, b.y);
  }
  return (
    horizontal([a, b]) && vertical([c, d]) && strictlyIn(c.x, a.x, b.x) && strictlyIn(a.y, c.y, d.y)
  );
};

// two lines of two routes which run on one line over a stretch
const overlapping = ([a, b], [c, d]) => {
  if (vertical([a, b]) && vertical([c, d])) {
    return Math.abs(a.x - c.x) < CLOSE && shared(spanOf(a.y, b.y), [c.y, d.y]);
  }
  return (
    horizontal([a, b]) &&
    horizontal([c, d]) &&
    Math.abs(a.y - c.y) < CLOSE &&
    shared(spanOf(a.x, b.x), [c.x, d.x])
  );
};

const pairs = (one, other, found) =>
  segmentsOf(one).flatMap((first) => segmentsOf(other).filter((second) => found(first, second)));
const clashes = (one, other) => [...pairs(one, other, crossing), ...pairs(one, other, overlapping)];

// the points of a route, a pixel apart, which are inside a box (its edge left out)
const inside = (data, boxes) =>
  segmentsOf(data).flatMap(([from, to]) => {
    const steps = Math.max(1, Math.ceil(Math.hypot(to.x - from.x, to.y - from.y)));
    return Array.from({ length: steps + 1 }, (_, step) => ({
      x: from.x + ((to.x - from.x) * step) / steps,
      y: from.y + ((to.y - from.y) * step) / steps,
    })).filter((point) =>
      boxes.some(
        (one) =>
          point.x > one.x0 + 1 &&
          point.x < one.x1 - 1 &&
          point.y > one.y0 + 1 &&
          point.y < one.y1 - 1,
      ),
    );
  });

const tipOf = (head) => pointsOf(head)[0];
const levelOf = (data) =>
  segmentsOf(data).find((segment) => horizontal(segment) && !vertical(segment))[0].y;

test("a link leaves the bottom of a node, steps once between the ranks and enters the top of the next", () => {
  const [fanOut] = routes(BOARD.links, BOARD.drawing);
  // as the board draws it: down, a corner of 8, across, a corner of 8 and down to the arrowhead,
  // which is 8 by 8 with its tip on the top edge of the node; the stroke ends inside the head
  expect(fanOut.data).toBe(
    "M 340 120 L 340 132 Q 340 140 332 140 L 228 140 Q 220 140 220 148 L 220 177",
  );
  expect(fanOut.head).toBe("M 220 184 L 216 176 L 224 176 Z");
});

test("two links into one node enter 40px apart, stepping near the node they share", () => {
  const drawn = routes(BOARD.links, BOARD.drawing);
  const tips = [drawn[2], drawn[3]].map(({ head }) => tipOf(head));
  expect(tips.map(({ y }) => y)).toEqual([rowOf(2), rowOf(2)]);
  expect(tips[1].x - tips[0].x).toBe(PORT_SPACING);
  // the step is 20px above the node they enter, so the labels sit on the runs from their starts
  expect([drawn[2], drawn[3]].map(({ data }) => levelOf(data))).toEqual([324, 324]);
  // the two links which leave the router are as far apart
  expect(pointsOf(drawn[1].data)[0].x - pointsOf(drawn[0].data)[0].x).toBe(PORT_SPACING);
});

test("a link back runs round the side and enters the node from its side", () => {
  const back = routes(BOARD.links, BOARD.drawing).at(-1);
  // out of the left side of the reviewer at its middle, 48px out, up, and into the left side of
  // the writer at its middle, the tip of the arrow on that edge
  expect(back.data).toBe(
    "M 272 552 L 232 552 Q 224 552 224 544 L 224 400 Q 224 392 232 392 L 265 392",
  );
  expect(back.head).toBe("M 272 392 L 264 396 L 264 388 Z");
});

test("every run of a route is straight, and every corner rounded by 8 where there is room", () => {
  for (const { data } of routes(BOARD.links, BOARD.drawing)) {
    for (const segment of segmentsOf(data)) {
      expect(vertical(segment) || horizontal(segment)).toBe(true);
    }
    const corners = [...data.matchAll(/L (\S+) (\S+) Q (\S+) (\S+) (\S+) (\S+)/gu)].map((match) =>
      match.slice(1).map(Number),
    );
    for (const [x0, y0, cx, cy, x1, y1] of corners) {
      expect(Math.hypot(cx - x0, cy - y0)).toBeCloseTo(RADIUS);
      expect(Math.hypot(x1 - cx, y1 - cy)).toBeCloseTo(RADIUS);
    }
  }
});

test("no route of the board crosses a node or another route, or runs on one line with it", () => {
  const drawn = routes(BOARD.links, BOARD.drawing);
  for (const [index, { data }] of drawn.entries()) {
    expect(inside(data, BOARD.nodes)).toEqual([]);
    for (const other of drawn.slice(index + 1)) {
      expect(clashes(data, other.data)).toEqual([]);
    }
  }
});

test("the labels sit on the straight runs along the ranks, clear of the nodes and each other", () => {
  const drawn = routes(BOARD.links, BOARD.drawing);
  const points = placeLabels(
    drawn.map(({ straights }, link) => ({ link, size: LABEL, straights })),
    {
      axis: DOWN_AXIS,
      bounds: BOUNDS,
      obstacles: BOARD.nodes,
      paths: drawn.map(({ samples }) => samples),
    },
  );
  const boxes = points.map((point) =>
    box(point.x - LABEL.width / 2, point.y - LABEL.height / 2, LABEL.width, LABEL.height),
  );
  const touch = (one, other) =>
    one.x0 < other.x1 && one.x1 > other.x0 && one.y0 < other.y1 && one.y1 > other.y0;
  for (const [index, point] of points.entries()) {
    const run = segmentsOf(drawn[index].data).find(
      ([from, to]) =>
        vertical([from, to]) &&
        Math.abs(from.x - point.x) < CLOSE &&
        point.y - LABEL.height / 2 >= Math.min(from.y, to.y) &&
        point.y + LABEL.height / 2 <= Math.max(from.y, to.y),
    );
    expect(run).toBeDefined();
    expect(BOARD.nodes.some((node) => touch(boxes[index], node))).toBe(false);
    for (const other of boxes.slice(index + 1)) {
      expect(touch(boxes[index], other)).toBe(false);
    }
  }
  // as the board puts the first: in the middle of the run from the step to the next node
  expect(points[0]).toEqual({ x: 220, y: 162 });
});

// the routes of the board with every box moved by "move", drawn with "axis"
const movedRoutes = (move, axis) => {
  const moved = new Map(
    BOARD.drawing.slots.map((slot) => [slot, { box: move(slot.box), rank: slot.rank }]),
  );
  return routes(
    BOARD.links.map((link) => ({
      ...link,
      between: link.between.map((slot) => moved.get(slot)),
      end: moved.get(link.end),
      start: moved.get(link.start),
    })),
    {
      axis,
      bounds: move(BOUNDS),
      ranks: BOARD.drawing.ranks.map(move),
      slots: [...moved.values()],
    },
  );
};
const turn = ({ x0, x1, y0, y1 }) => ({ x0: y0, x1: y1, y0: x0, y1: x1 });
// the board turned, then mirrored in its width, which was its height
const turnLeft = (original) => {
  const turned = turn(original);
  return { ...turned, x0: HEIGHT - turned.x1, x1: HEIGHT - turned.x0 };
};

test("the graph which runs right is the one which runs down, turned", () => {
  const right = movedRoutes(turn, RIGHT_AXIS);
  const swapped = (data) => pointsOf(data).map(({ x, y }) => ({ x: y, y: x }));
  for (const [index, route] of routes(BOARD.links, BOARD.drawing).entries()) {
    expect(pointsOf(right[index].data)).toEqual(swapped(route.data));
    // the corners of the head go round the other way
    const [tip, ...base] = swapped(route.head);
    expect(pointsOf(right[index].head)).toEqual([tip, ...base.toReversed()]);
  }
});

test("the graph which runs left, in a page written right to left, is the one which runs right, mirrored", () => {
  const right = movedRoutes(turn, RIGHT_AXIS);
  const left = movedRoutes(turnLeft, LEFT_AXIS);
  const mirrored = (points) => points.map(({ x, y }) => ({ x: HEIGHT - x, y }));
  const expectNear = (points, expected) => {
    expect(points).toHaveLength(expected.length);
    for (const [index, point] of points.entries()) {
      expect(point.x).toBeCloseTo(expected[index].x);
      expect(point.y).toBeCloseTo(expected[index].y);
    }
  };
  for (const [index, route] of right.entries()) {
    expectNear(pointsOf(left[index].data), mirrored(pointsOf(route.data)));
    const [tip, ...base] = mirrored(pointsOf(route.head));
    expectNear(pointsOf(left[index].head), [tip, ...base.toReversed()]);
  }
});

test("many links into one node are spread over the middle of its edge, in the order of their starts", () => {
  const starts = [0, 1, 2, 3, 4].map((place) => [`n${place}`, [place * 120, 0]]);
  const graph = graphOf(
    { ...Object.fromEntries(starts), sink: [240, 1] },
    starts.map(([key]) => [key, "sink"]),
  );
  const tips = routes(graph.links, graph.drawing).map(({ head }) => tipOf(head).x);
  const step = (SPREAD * NODE_WIDTH) / (starts.length - 1);
  for (const [index, tip] of tips.entries()) {
    expect(tip).toBeCloseTo(240 + NODE_WIDTH / 2 + (index - 2) * step);
  }
});

test("the steps of one gap are a track apart, ordered so that no run crosses a step it need not", () => {
  // two links which both step right, their stretches overlapping: the one which starts inside the
  // stretch of the other steps first, so neither crosses the other
  const graph = graphOf({ a: [0, 0], b: [200, 0], c: [240, 1], d: [440, 1] }, [
    ["a", "c"],
    ["b", "d"],
  ]);
  const [first, second] = routes(graph.links, graph.drawing).map(({ data }) => data);
  expect(clashes(first, second)).toEqual([]);
  expect(levelOf(first) - levelOf(second)).toBeGreaterThanOrEqual(TRACK);
});

test("steps which do not fit in a gap are spread evenly over it, in order", () => {
  // ten narrow nodes, each linked to one a little further across in the next rank: every step
  // starts inside the stretch of the steps of the nodes before it, so it has to come before them
  const count = 10;
  const nodes = Object.fromEntries(
    Array.from({ length: count }, (_, index) => [
      [`s${index}`, [index * 24, 0, 16]],
      [`e${index}`, [index * 24 + 300, 1, 16]],
    ]).flat(),
  );
  const graph = graphOf(
    nodes,
    Array.from({ length: count }, (_, index) => [`s${index}`, `e${index}`]),
  );
  const drawn = routes(graph.links, graph.drawing).map(({ data }) => data);
  const levels = drawn.map(levelOf);
  for (const level of levels) {
    expect(level).toBeGreaterThan(rowOf(0) + NODE_HEIGHT);
    expect(level).toBeLessThan(rowOf(1));
  }
  expect(levels).toEqual(levels.toSorted((one, other) => other - one));
  expect(new Set(levels).size).toBe(count);
  for (const [index, data] of drawn.entries()) {
    for (const other of drawn.slice(index + 1)) {
      expect(clashes(data, other)).toEqual([]);
    }
  }
});

test("ten thousand steps in one gap, each to come before the next, are routed in order", () => {
  // as the test above, the other way round across: every step has to come before the next, a chain
  // as long as the links, which a search or a depth by recursion would run out of the stack on
  const count = 10_000;
  const nodes = Object.fromEntries(
    Array.from({ length: count }, (_, index) => [
      [`s${index}`, [(count - 1 - index) * 24, 0, 16]],
      [`e${index}`, [(count - 1 - index) * 24 + 300, 1, 16]],
    ]).flat(),
  );
  const graph = graphOf(
    nodes,
    Array.from({ length: count }, (_, index) => [`s${index}`, `e${index}`]),
  );
  // so many steps hug the edges of the gap, where a run along is too short to be drawn: the step
  // is the longest line of a route which runs across, and where it ends is its place along
  const levels = routes(graph.links, graph.drawing).map(({ data }) => {
    const across = segmentsOf(data).filter(([from, to]) => Math.abs(from.y - to.y) < STEEP);
    const [, end] = across.toSorted(
      ([one, two], [three, four]) => Math.abs(four.x - three.x) - Math.abs(two.x - one.x),
    )[0];
    return end.y;
  });
  expect(levels).toHaveLength(count);
  for (const level of levels) {
    expect(level).toBeGreaterThanOrEqual(rowOf(0) + NODE_HEIGHT);
    expect(level).toBeLessThanOrEqual(rowOf(1));
  }
  expect(levels).toEqual(levels.toSorted((one, other) => one - other));
  expect(levels[0]).toBeLessThan(levels.at(-1));
});

test("a label whose link has no straight run along the ranks is put on its arrow", () => {
  // the points of a stroke 50 apart, with a node over the middle one: the label goes to the
  // nearest point to the middle where it is clear of the node
  const samples = [0, 50, 100, 150, 200].map((x) => ({ x: 100 + x, y: 100 }));
  const place = (obstacles) =>
    placeLabels([{ link: 0, size: LABEL, straights: [] }], {
      axis: DOWN_AXIS,
      bounds: BOUNDS,
      obstacles,
      paths: [samples],
    });
  expect(place([])).toEqual([{ x: 200, y: 100 }]);
  expect(place([box(190, 90, 20, 20)])).toEqual([{ x: 150, y: 100 }]);
});

test("links back over several ranks keep clear of the nodes and get lanes of their own", () => {
  // a chain of four with a node beside two of the ranks, and two links back to the top: one from
  // the end, through two waypoints, and one from the second rank, both beside the first node
  const graph = graphOf(
    { a: [272, 0], b: [272, 1], c: [272, 2], d: [272, 3], x: [32, 1], y: [512, 2] },
    [
      ["a", "b"],
      ["b", "c"],
      ["c", "d"],
      ["x", "c"],
      ["a", "y", 560],
      ["d", "a", 488, 488],
      ["b", "a"],
    ],
  );
  const drawn = routes(graph.links, graph.drawing);
  for (const [index, { data }] of drawn.entries()) {
    expect(inside(data, graph.nodes)).toEqual([]);
    for (const other of drawn.slice(index + 1)) {
      expect(pairs(data, other.data, overlapping)).toEqual([]);
    }
  }
  // the two links back do not cross, and each comes in level to an edge of the first node
  const [long, short] = drawn.slice(-2);
  expect(clashes(long.data, short.data)).toEqual([]);
  for (const { head } of [long, short]) {
    const [tip, ...base] = pointsOf(head);
    expect([272, 272 + NODE_WIDTH]).toContain(tip.x);
    expect(base.map((corner) => Math.abs(corner.x - tip.x))).toEqual([HEAD, HEAD]);
  }
});

test("two links back into one side of a node enter it at places and through lanes of their own", () => {
  // the first node has a neighbour close on its right, so both links back come in on its left
  const graph = graphOf({ a: [272, 0], b: [272, 1], c: [272, 2], z: [488, 0] }, [
    ["a", "b"],
    ["b", "c"],
    ["b", "a"],
    ["c", "a", 100],
  ]);
  const [, , one, other] = routes(graph.links, graph.drawing);
  const tips = [one, other].map(({ head }) => tipOf(head));
  expect(tips.map(({ x }) => x)).toEqual([272, 272]);
  expect(Math.abs(tips[0].y - tips[1].y)).toBe(16);
  const lanes = [one, other].map(({ data }) => segmentsOf(data).find(vertical)[0].x);
  expect(lanes[0]).not.toBe(lanes[1]);
  expect(clashes(one.data, other.data)).toEqual([]);
  for (const { data } of [one, other]) {
    expect(inside(data, graph.nodes)).toEqual([]);
  }
});
