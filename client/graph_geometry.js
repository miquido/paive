// the geometry of the arrows of a graph (graph.js), pure: where a link leaves a node and enters
// another, its route of straight runs with rounded corners, its arrowhead and the places its label
// may take. A box is {x0, x1, y0, y1} relative to the drawing; a point is a place "along" the ranks
// (growing the way they run: down, right or left) and "across" them; a slot (a node or a waypoint) is {box, rank}, its rank the
// index of the rank it is in.
//
// A link which goes the way the ranks run leaves the far edge of its node and enters the near edge
// of the next one, running along the ranks, with one step across in each gap between two ranks it
// passes, so its label always has a straight run along the ranks to sit on. A link back to an
// earlier node leaves and enters its nodes from the side, through a lane in the free room of the
// rank beside each of them, and runs round the nodes between through its waypoints, which the
// server put in the ranks it crosses. The steps of the links which pass one gap are put on tracks,
// so no two run on one line and, where it can be helped, no run crosses a step it need not cross.

// the arrowhead, an 8 by 8 triangle, and how far the stroke runs into it, so no seam shows
const HEAD_LENGTH = 8;
const HEAD_HALF_WIDTH = 4;
const HEAD_OVERLAP = 1;
// the radius of a corner
const RADIUS = 8;
const PRECISION = 100;
const HALF = 0.5;
// how far apart the ends of the links at one edge of a node are, at the near and the far edge and
// at a side; at most in the middle part of the edge
const PORT_SPACING = 40;
const SIDE_SPACING = 16;
const SPREAD = 0.6;
// a step across a gap is this far from the rank at its busier end (the one with more links at its
// edge), so a label sits on the longer run at the other end; the steps of a gap are a track apart
const STEP_OFFSET = 20;
const TRACK = 8;
// the least room between a step and the rank before it, and the rank after it (an arrowhead)
const ROOM_BEFORE = RADIUS;
const ROOM_AFTER = RADIUS + HEAD_LENGTH;
// a lane beside a node with room to spare is this far from it, the next one a little further; a
// side with room for it on either side is as good as any other
const LANE_OFFSET = 48;
const LANE_STEP = 8;
const ROOM_ENOUGH = 2 * LANE_OFFSET;
// places across closer than this are one for the tracks; a step shorter than this is no step
const NEAR = 4;
const STRAIGHT = 0.5;
// the labels: how far apart the places on a run are tried, the room kept around a label from the
// labels and the nodes and from the strokes, what a pixel of overlap costs against a point of
// another link's stroke in the box of a label, and how far apart the points of a stroke are
const LABEL_STEP = 6;
const LABEL_MARGIN = 3;
const STROKE_MARGIN = 4;
const OVERLAP_COST = 1000;
const SAMPLE_STEP = 4;

// the two ends of a span, and of an edge: the low one is the top or the left
const LOW = 0;
const HIGH = 1;
// the steps of the depth-first search of the tracks
const UNSEEN = 0;
const OPEN = 1;
const DONE = 2;

// the three ways the ranks run: the names of the edges of a box "across" them, the span of a box
// "along" them and the point of the drawing at a place along and across. Where they run to the left
// (a graph which runs across the line, in a page written right to left) a place along is the
// distance to the left of the left edge of the drawing, a negative number, so it grows the way the
// ranks run as in the other two
const DOWN_AXIS = {
  across: ["x0", "x1"],
  along: (box) => ({ high: box.y1, low: box.y0 }),
  placed: (point) => ({ x: point.across, y: point.along }),
  vertical: true,
};
const RIGHT_AXIS = {
  across: ["y0", "y1"],
  along: (box) => ({ high: box.x1, low: box.x0 }),
  placed: (point) => ({ x: point.along, y: point.across }),
  vertical: false,
};
const LEFT_AXIS = {
  across: ["y0", "y1"],
  along: (box) => ({ high: -box.x0, low: -box.x1 }),
  placed: (point) => ({ x: -point.along, y: point.across }),
  vertical: false,
};

const round = (number) => Math.round(number * PRECISION) / PRECISION;

const spanOf = (box, [low, high]) => ({ high: box[high], low: box[low] });
const middleOf = ({ high, low }) => (low + high) * HALF;

const centre = (box, axis) => ({
  across: middleOf(spanOf(box, axis.across)),
  along: middleOf(axis.along(box)),
});

// the groups are the caller's own, made for the one pass: an entry is added in place
const groupInto = (groups, key, entry) => {
  const group = groups.get(key);
  if (group) {
    group.push(entry);
  } else {
    groups.set(key, [entry]);
  }
};

// the places of "count" ends spread evenly around the middle of an edge, "spacing" apart, or less
// where the middle part of the edge holds no more
const spread = (edge, count, spacing) => {
  const step = count > 1 ? Math.min(spacing, (SPREAD * (edge.high - edge.low)) / (count - 1)) : 0;
  return Array.from(
    { length: count },
    (_, index) => middleOf(edge) + (index - (count - 1) * HALF) * step,
  );
};

// -- the ends of the links

// the slot next to each end of a link on its way: the first and the last waypoint, or the other
// end. A link goes back when its end is in an earlier rank than its start
const shapeOf = (link) => ({
  afterStart: link.between[0] ?? link.end,
  backward: link.end.rank < link.start.rank,
  beforeEnd: link.between.at(-1) ?? link.start,
});

// where the links which run the way of the ranks leave their start (at its far edge) and enter
// their end (at its near edge), across. The ends at one edge are spread along it in the order of
// the places across of the slots on their way, so they do not cross there; "crowd" is how many
// share the edge, which says where the steps go
const edgePorts = (links, shapes, axis) => {
  const groups = new Map();
  for (const [index, link] of links.entries()) {
    if (!shapes[index].backward) {
      groupInto(groups, `${link.from}|${HIGH}`, {
        box: link.start.box,
        index,
        other: centre(shapes[index].afterStart.box, axis).across,
        role: "start",
      });
      groupInto(groups, `${link.to}|${LOW}`, {
        box: link.end.box,
        index,
        other: centre(shapes[index].beforeEnd.box, axis).across,
        role: "end",
      });
    }
  }
  const ports = links.map(() => ({}));
  for (const entries of groups.values()) {
    const ordered = entries.toSorted(
      (one, other) => one.other - other.other || one.index - other.index,
    );
    const places = spread(spanOf(ordered[0].box, axis.across), ordered.length, PORT_SPACING);
    for (const [place, entry] of ordered.entries()) {
      ports[entry.index][entry.role] = { across: places[place], crowd: ordered.length };
    }
  }
  return ports;
};

// the free stretch of the rank of a slot beside one of its sides: up to the next slot of the rank,
// or to the edge of the drawing ("open")
const besideOf = (slot, side, { axis, bounds, slots }) => {
  const [lowName, highName] = axis.across;
  const others = slots.filter((other) => other.rank === slot.rank && other !== slot);
  if (side === LOW) {
    const near = others
      .filter((other) => other.box[highName] <= slot.box[lowName])
      .map((other) => other.box[highName]);
    return {
      high: slot.box[lowName],
      low: near.length > 0 ? Math.max(...near) : bounds[lowName],
      open: near.length === 0,
    };
  }
  const near = others
    .filter((other) => other.box[lowName] >= slot.box[highName])
    .map((other) => other.box[lowName]);
  return {
    high: near.length > 0 ? Math.min(...near) : bounds[highName],
    low: slot.box[highName],
    open: near.length === 0,
  };
};

// the side a link back leaves or enters a node by: the one with more room, up to enough; between
// two with enough, the one facing the place across ("toward") its route goes on to, and the low
// one (the left, or the top) when that is in line with the node
const sideOf = (slot, toward, drawing) => {
  const [low, high] = [LOW, HIGH].map((side) => {
    const free = besideOf(slot, side, drawing);
    return Math.min(ROOM_ENOUGH, free.high - free.low);
  });
  if (low !== high) {
    return low > high ? LOW : HIGH;
  }
  return toward > centre(slot.box, drawing.axis).across ? HIGH : LOW;
};

// the ends of the links back, by the side of a node they are at. The start of a link goes towards
// its first waypoint, or its end; the end comes from its last waypoint or, where there is none,
// from the side the start was left by, so a link between two ranks next to each other keeps to
// one side of them
const sideEnds = (links, shapes, drawing) => {
  const { axis } = drawing;
  const sides = new Map();
  for (const [index, link] of links.entries()) {
    if (shapes[index].backward) {
      const { afterStart, beforeEnd } = shapes[index];
      const first = sideOf(link.start, centre(afterStart.box, axis).across, drawing);
      const from =
        link.between.length > 0
          ? centre(beforeEnd.box, axis).across
          : link.start.box[axis.across[first]];
      const last = sideOf(link.end, from, drawing);
      groupInto(sides, `${link.from}|${first}`, {
        index,
        role: "start",
        side: first,
        slot: link.start,
      });
      groupInto(sides, `${link.to}|${last}`, { index, role: "end", side: last, slot: link.end });
    }
  }
  return sides.values();
};

// the lanes of a free stretch, each node's in order from the nearest to it: evenly between two
// nodes, or a set distance from the one node of an open stretch, as far as its room allows
const placeLanes = (stretch, ports) => {
  const count = stretch[LOW].length + stretch[HIGH].length;
  const evenly = (place) => ((stretch.high - stretch.low) * (place + 1)) / (count + 1);
  const offset = (place) =>
    stretch.open ? Math.min(LANE_OFFSET + place * LANE_STEP, evenly(place)) : evenly(place);
  for (const [place, entry] of stretch[LOW].entries()) {
    ports[entry.index][entry.role].lane = stretch.low + offset(place);
  }
  for (const [place, entry] of stretch[HIGH].entries()) {
    ports[entry.index][entry.role].lane = stretch.high - offset(place);
  }
};

// a lane which is alone in its free stretch is put in line with the run it leads on to - the
// waypoint next to it, or the lane at the other end of a link between two ranks next to each
// other - where that is in the stretch with room for the corners, so the link steps nowhere there
const alignLanes = (links, ports, stretchesOf, axis) => {
  const alignable = (stretch, place) =>
    stretch[LOW].length + stretch[HIGH].length === 1 &&
    place >= stretch.low + 2 * RADIUS &&
    place <= stretch.high - 2 * RADIUS;
  for (const [index, link] of links.entries()) {
    const { end, start } = ports[index];
    const stretches = stretchesOf[index];
    if (start === undefined) {
      continue;
    }
    if (link.between.length > 0) {
      const [first, last] = [link.between[0], link.between.at(-1)].map(
        (slot) => centre(slot.box, axis).across,
      );
      start.lane = alignable(stretches.start, first) ? first : start.lane;
      end.lane = alignable(stretches.end, last) ? last : end.lane;
    } else if (alignable(stretches.end, start.lane)) {
      end.lane = start.lane;
    } else if (alignable(stretches.start, end.lane)) {
      start.lane = end.lane;
    }
  }
};

// the ends of the links back at the sides of their nodes, and the lane beside each. The start of a
// link back leads on to an earlier rank: of those at one side, the nearer its lane is to the node,
// the nearer its end is to the start of the side; the end of one comes from a later rank, and the
// other way round - so no lane crosses the run into the node of another at that side. The lanes of
// the two nodes at the ends of one free stretch share it, each node's nearest to it
const sidePorts = (links, shapes, drawing) => {
  const ports = links.map(() => ({}));
  const stretchesOf = links.map(() => ({}));
  const stretches = new Map();
  for (const entries of sideEnds(links, shapes, drawing)) {
    const starts = entries.filter((entry) => entry.role === "start");
    const ends = entries.filter((entry) => entry.role === "end");
    const order = [...starts, ...ends.toReversed()];
    const { side, slot } = entries[0];
    const places = spread(drawing.axis.along(slot.box), order.length, SIDE_SPACING);
    const free = besideOf(slot, side, drawing);
    const key = `${slot.rank}|${free.low}|${free.high}`;
    const stretch = stretches.get(key) ?? { ...free, [HIGH]: [], [LOW]: [] };
    // the lanes of the node at the low end of the stretch are at its high side, and the other way
    stretch[side === HIGH ? LOW : HIGH] = [...starts, ...ends];
    stretches.set(key, stretch);
    for (const [place, entry] of order.entries()) {
      ports[entry.index][entry.role] = {
        across: slot.box[drawing.axis.across[side]],
        along: places[place],
      };
      stretchesOf[entry.index][entry.role] = stretch;
    }
  }
  for (const stretch of stretches.values()) {
    placeLanes(stretch, ports);
  }
  alignLanes(links, ports, stretchesOf, drawing.axis);
  return ports;
};

// -- the steps between the ranks

// the runs along the ranks of a link, in order from its start: each at a place across, in a rank,
// with the number of ends at the edge it leaves or enters (1 for a waypoint or a lane)
const runsOf = (link, port, backward, axis) => {
  const between = link.between.map((slot) => ({
    across: centre(slot.box, axis).across,
    crowd: 1,
    rank: slot.rank,
  }));
  if (backward) {
    return [
      { across: port.start.lane, crowd: 1, rank: link.start.rank },
      ...between,
      { across: port.end.lane, crowd: 1, rank: link.end.rank },
    ];
  }
  return [
    { across: port.start.across, crowd: port.start.crowd, rank: link.start.rank },
    ...between,
    { across: port.end.across, crowd: port.end.crowd, rank: link.end.rank },
  ];
};

// the step between two runs, in the gap after the earlier of their ranks, or null where they are
// in line. "first" and "second" are the places across of its runs in the earlier and the later
// rank; it goes near the rank of the busier one, the earlier one when they are as busy
const stepOf = (from, to, link, order) => {
  if (Math.abs(from.across - to.across) <= STRAIGHT) {
    return null;
  }
  const [first, second] = from.rank < to.rank ? [from, to] : [to, from];
  return {
    first: first.across,
    gap: first.rank,
    high: Math.max(from.across, to.across),
    link,
    low: Math.min(from.across, to.across),
    near: first.crowd >= second.crowd ? LOW : HIGH,
    order,
    second: second.across,
  };
};

const within = (place, step) => place >= step.low - NEAR && place <= step.high + NEAR;

// one step has to be before another (nearer the earlier rank) where the run which comes into it
// from the earlier rank is in the stretch of the other, or the run which leaves the other for the
// later rank is in its stretch: else that run crosses the other step
const precedes = (one, other) => within(one.first, other) || within(other.second, one);

// for each step the ones it has to be before, all but those which would close a cycle (a run
// crosses a step there whatever is done), found by a depth-first search; and the steps in an order
// which puts each after all the ones it has to be after. The search keeps its own stack - a step
// and the next one it looks at - so a chain of thousands of steps does not run out of the stack
const orderOf = (steps) => {
  const after = steps.map(() => []);
  const state = steps.map(() => UNSEEN);
  const finished = [];
  for (const first of steps.keys()) {
    if (state[first] !== UNSEEN) {
      continue;
    }
    state[first] = OPEN;
    const stack = [{ index: first, other: 0 }];
    while (stack.length > 0) {
      const frame = stack.at(-1);
      const { index } = frame;
      let entered = false;
      while (!entered && frame.other < steps.length) {
        const other = frame.other;
        frame.other += 1;
        if (other !== index && state[other] !== OPEN && precedes(steps[index], steps[other])) {
          after[index].push(other);
          if (state[other] === UNSEEN) {
            state[other] = OPEN;
            stack.push({ index: other, other: 0 });
            entered = true;
          }
        }
      }
      if (!entered) {
        state[index] = DONE;
        finished.push(index);
        stack.pop();
      }
    }
  }
  return { after, order: finished.toReversed() };
};

// the longest chain of steps from each one, following "next", which closes no cycle: each step
// once all the ones it leads to are known, by a stack of its own as the search above
const depths = (next) => {
  const found = next.map(() => null);
  for (const first of next.keys()) {
    const stack = [first];
    while (stack.length > 0) {
      const index = stack.at(-1);
      const unknown = next[index].filter((other) => found[other] === null);
      if (unknown.length > 0) {
        stack.push(...unknown);
      } else {
        found[index] ??= next[index].reduce(
          (deepest, other) => Math.max(deepest, found[other] + 1),
          0,
        );
        stack.pop();
      }
    }
  }
  return found;
};

// the place along of each step of one gap: near the rank it goes near, at least a track after the
// steps it has to be after, then pulled back to a track before the ones it has to be before and
// within the room of the gap; where they do not fit, they are spread evenly over the gap in the
// same order
const levelsOf = (steps, gap) => {
  const { after, order } = orderOf(steps);
  const before = steps.map(() => []);
  for (const [index, others] of after.entries()) {
    for (const other of others) {
      before[other].push(index);
    }
  }
  const levels = steps.map(() => 0);
  for (const index of order) {
    levels[index] = Math.max(
      steps[index].near === LOW ? gap.low + STEP_OFFSET : gap.high - STEP_OFFSET,
      gap.low + ROOM_BEFORE,
      ...before[index].map((other) => levels[other] + TRACK),
    );
  }
  for (const index of order.toReversed()) {
    levels[index] = Math.min(
      levels[index],
      gap.high - ROOM_AFTER,
      ...after[index].map((other) => levels[other] - TRACK),
    );
  }
  if (levels.every((level) => level >= gap.low + ROOM_BEFORE)) {
    return levels;
  }
  const [above, below] = [depths(before), depths(after)];
  return steps.map(
    (_, index) =>
      gap.low + ((gap.high - gap.low) * (above[index] + 1)) / (above[index] + below[index] + 2),
  );
};

// the steps of every link, by gap, and the place along of each, by its link and its place there
const allLevels = (links, ports, shapes, { axis, ranks }) => {
  const gaps = new Map();
  for (const [index, link] of links.entries()) {
    const runs = runsOf(link, ports[index], shapes[index].backward, axis);
    for (const [order, to] of runs.slice(1).entries()) {
      const step = stepOf(runs[order], to, index, order);
      if (step !== null) {
        groupInto(gaps, step.gap, step);
      }
    }
  }
  const levels = new Map();
  for (const [gap, steps] of gaps) {
    const placedLevels = levelsOf(steps, {
      high: axis.along(ranks[gap + 1]).low,
      low: axis.along(ranks[gap]).high,
    });
    for (const [index, step] of steps.entries()) {
      levels.set(`${step.link}|${step.order}`, placedLevels[index]);
    }
  }
  return levels;
};

// -- the route as a line

const sameAs = (one, other) =>
  Math.abs(one.across - other.across) < STRAIGHT && Math.abs(one.along - other.along) < STRAIGHT;

// the corners of a route without the repeated points and the ones in line with both neighbours
const cleaned = (points) => {
  const distinct = points.filter(
    (point, index) => index === 0 || !sameAs(point, points[index - 1]),
  );
  return distinct.filter((point, index) => {
    const [previous, next] = [distinct[index - 1], distinct[index + 1]];
    if (!(previous && next)) {
      return true;
    }
    const inLine = (name) =>
      Math.abs(previous[name] - point[name]) < STRAIGHT &&
      Math.abs(point[name] - next[name]) < STRAIGHT;
    return !(inLine("across") || inLine("along"));
  });
};

// the corners of a link from its first point to the tip of its arrow
const cornersOf = (link, port, backward, { axis, levels }) => {
  const runs = runsOf(link, port, backward, axis);
  const steps = runs.slice(1).flatMap((to, order) => {
    const level = levels.get(`${link.index}|${order}`);
    return level === undefined
      ? []
      : [
          { across: runs[order].across, along: level },
          { across: to.across, along: level },
        ];
  });
  if (backward) {
    return [
      { across: port.start.across, along: port.start.along },
      { across: port.start.lane, along: port.start.along },
      ...steps,
      { across: port.end.lane, along: port.end.along },
      { across: port.end.across, along: port.end.along },
    ];
  }
  return [
    { across: port.start.across, along: axis.along(link.start.box).high },
    ...steps,
    { across: port.end.across, along: axis.along(link.end.box).low },
  ];
};

const distance = (one, other) => Math.hypot(one.x - other.x, one.y - other.y);

// the point "length" from "from" on the line to "to"
const towards = (from, to, length) => {
  const total = distance(from, to) || 1;
  return {
    x: from.x + ((to.x - from.x) * length) / total,
    y: from.y + ((to.y - from.y) * length) / total,
  };
};

// the radius of each corner: as large as the two lines at it allow, each shared with the corner at
// its other end, the last one kept straight under the arrowhead
const radiiOf = (points) => {
  const lengths = points.slice(1).map((point, index) => distance(points[index], point));
  const room = lengths.map((length, index) => {
    const corners = (index > 0 ? 1 : 0) + (index < lengths.length - 1 ? 1 : 0);
    const free = index === lengths.length - 1 ? length - HEAD_LENGTH : length;
    return Math.max(0, free) / Math.max(1, corners);
  });
  return points.map((_, index) =>
    index === 0 || index === points.length - 1 ? 0 : Math.min(RADIUS, room[index - 1], room[index]),
  );
};

// the runs of a route along the ranks, as the stretch of each which a label may sit in: between
// its corners and short of the arrowhead (the middle of a run too short for that)
const straightsOf = (corners, radii) =>
  corners.slice(1).flatMap((corner, index) => {
    const from = corners[index];
    if (Math.abs(from.across - corner.across) >= STRAIGHT) {
      return [];
    }
    const sign = Math.sign(corner.along - from.along);
    const head = index === corners.length - 2 ? HEAD_LENGTH : 0;
    const first = from.along + sign * radii[index];
    const last = corner.along - sign * (radii[index + 1] + head);
    const [low, high] = sign * (last - first) >= 0 ? [first, last].toSorted((a, b) => a - b) : [];
    const middle = middleOf({ high: corner.along, low: from.along });
    return [{ across: from.across, high: high ?? middle, low: low ?? middle }];
  });

const text = (point) => `${round(point.x)} ${round(point.y)}`;

// the path data, a quadratic curve at each corner, ending just inside the arrowhead
const dataOf = (points, radii) => {
  const tip = points.at(-1);
  const last = points.at(-2);
  const end = towards(tip, last, Math.min(HEAD_LENGTH - HEAD_OVERLAP, distance(tip, last)));
  const corners = points.slice(1, -1).map((point, index) => {
    const radius = radii[index + 1];
    if (radius === 0) {
      return `L ${text(point)}`;
    }
    const into = towards(point, points[index], radius);
    const out = towards(point, points[index + 2], radius);
    return `L ${text(into)} Q ${text(point)} ${text(out)}`;
  });
  return [`M ${text(points[0])}`, ...corners, `L ${text(end)}`].join(" ");
};

// the arrowhead: a triangle with its tip at the end of the link, pointing the way its last line
// runs
const headOf = (points) => {
  const tip = points.at(-1);
  const base = towards(tip, points.at(-2), HEAD_LENGTH);
  const side = {
    x: (-(tip.y - base.y) / HEAD_LENGTH) * HEAD_HALF_WIDTH,
    y: ((tip.x - base.x) / HEAD_LENGTH) * HEAD_HALF_WIDTH,
  };
  const corners = [
    tip,
    { x: base.x + side.x, y: base.y + side.y },
    { x: base.x - side.x, y: base.y - side.y },
  ];
  return `M ${corners.map(text).join(" L ")} Z`;
};

// the points of a route a few pixels apart: where its stroke is
const samplesOf = (points) =>
  points.slice(1).flatMap((point, index) => {
    const from = points[index];
    const count = Math.max(1, Math.ceil(distance(from, point) / SAMPLE_STEP));
    return Array.from({ length: count + 1 }, (_, step) =>
      towards(from, point, (distance(from, point) * step) / count),
    );
  });

// the route of each link: {data, head, samples, straights} - the path data of its line and of its
// arrowhead, the points of its stroke and the straight runs along the ranks a label may sit on.
// Each link is {start, end, between, from, to}: the slots of its nodes and of its waypoints, and
// the keys of its nodes. The drawing is {axis, bounds, ranks, slots}: the way the ranks run, the
// box of the drawing, the boxes of the ranks in order and every slot
const routes = (links, drawing) => {
  const { axis } = drawing;
  const shapes = links.map(shapeOf);
  const edges = edgePorts(links, shapes, axis);
  const sides = sidePorts(links, shapes, drawing);
  const ports = links.map((_, index) => (shapes[index].backward ? sides[index] : edges[index]));
  const levels = allLevels(links, ports, shapes, drawing);
  return links.map((link, index) => {
    const corners = cleaned(
      cornersOf({ ...link, index }, ports[index], shapes[index].backward, { axis, levels }),
    );
    const points = corners.map(axis.placed);
    const radii = radiiOf(points);
    return {
      data: dataOf(points, radii),
      head: headOf(points),
      samples: samplesOf(points),
      straights: straightsOf(corners, radii),
    };
  });
};

// -- the labels

// the places a label may take on a route, best first: the runs it fits in, the longest first, then
// the others; on each its middle first, then each step further to either side while it fits
const candidatesOf = (straights, size, axis) => {
  const half = (axis.vertical ? size.height : size.width) * HALF + LABEL_MARGIN;
  const ranked = straights
    .map((straight) => ({ ...straight, room: straight.high - straight.low - half - half }))
    .toSorted(
      (one, other) =>
        Number(other.room >= 0) - Number(one.room >= 0) ||
        other.high - other.low - (one.high - one.low),
    );
  return ranked.flatMap((straight) => {
    const middle = middleOf(straight);
    const count = Math.floor(Math.max(0, straight.room * HALF) / LABEL_STEP);
    const places = Array.from({ length: count }, (_, step) => [
      middle - (step + 1) * LABEL_STEP,
      middle + (step + 1) * LABEL_STEP,
    ]).flat();
    return [middle, ...places].map((place) =>
      axis.placed({ across: straight.across, along: place }),
    );
  });
};

const around = (point, size, margin) => ({
  x0: point.x - size.width * HALF - margin,
  x1: point.x + size.width * HALF + margin,
  y0: point.y - size.height * HALF - margin,
  y1: point.y + size.height * HALF + margin,
});

const holds = (box, point) =>
  point.x >= box.x0 && point.x <= box.x1 && point.y >= box.y0 && point.y <= box.y1;

const overlap = (one, other) =>
  Math.max(0, Math.min(one.x1, other.x1) - Math.max(one.x0, other.x0)) *
  Math.max(0, Math.min(one.y1, other.y1) - Math.max(one.y0, other.y0));

const area = (box) => (box.x1 - box.x0) * (box.y1 - box.y0);

// the points of the stroke of a link, as places for its label where it has no straight run along the
// ranks: from the middle of it outwards
const fromTheMiddle = (samples) => {
  const middle = (samples.length - 1) * HALF;
  return samples
    .map((point, index) => ({ away: Math.abs(index - middle), point }))
    .toSorted((one, other) => one.away - other.away)
    .map(({ point }) => point);
};

// the place of each label, in the order given: the candidate of the lowest cost, the earlier one
// when two cost the same. A candidate costs heavily for each pixel of its box which overlaps a
// label placed before or a node (the obstacles) or lies outside the drawing ("bounds"), and a
// little for each sampled point of the stroke of another link in it. A label is {link, size:
// {width, height}, straights}, "link" the index of its link in "paths", the sampled points of
// every link; gives a point for each. A label whose link has no straight run along the ranks to
// sit on (a rare route) is not left out: its candidates are the points of its own stroke
const placeLabels = (labels, { axis, bounds, obstacles, paths }) => {
  const taken = [];
  return labels.map((label) => {
    const strokes = paths.filter((_, index) => index !== label.link).flat();
    const straight = candidatesOf(label.straights, label.size, axis);
    let best = null;
    for (const point of straight.length > 0 ? straight : fromTheMiddle(paths[label.link])) {
      const box = around(point, label.size, LABEL_MARGIN);
      const covered = [...obstacles, ...taken].reduce((sum, other) => sum + overlap(box, other), 0);
      const outside = area(box) - overlap(box, bounds);
      const wide = around(point, label.size, STROKE_MARGIN);
      const cost =
        (covered + outside) * OVERLAP_COST + strokes.filter((stroke) => holds(wide, stroke)).length;
      if (best === null || cost < best.cost) {
        best = { box, cost, point };
      }
      if (cost === 0) {
        break;
      }
    }
    taken.push(best.box);
    return best.point;
  });
};

export { DOWN_AXIS, LEFT_AXIS, placeLabels, RIGHT_AXIS, round, routes };
