// the geometry of the arrows of a graph (graph.js), pure: where a link leaves a node and enters
// another, the curve through the waypoints between and its arrowhead. A box is {x0, x1, y0, y1}
// relative to the drawing; a point is a place "along" the ranks (down or right) and "across" them.
// the length of the arrowhead and half its width, in pixels
const HEAD_LENGTH = 9;
const HEAD_HALF_WIDTH = 4.5;
const PRECISION = 100;
const HALF = 0.5;
// how far the control points of a link are pushed sideways for each place it is from the middle of
// the links which share its two nodes
const BOW = 40;
// the part of the edge of a node, in the middle of it, which the links at that edge are spread in
const SPREAD = 0.6;
// where along a stretch of a curve (as the parameter of the Bezier) a label is tried, in order
// the middle first, then each step further to either side
const NUDGE = 0.1;
const NUDGES = 4;
const LABEL_AT = Array.from({ length: NUDGES }, (_, step) =>
  step === 0 ? [HALF] : [HALF - step * NUDGE, HALF + step * NUDGE],
).flat();
// the room kept around a label, in pixels, from the labels and the nodes and from the strokes
const LABEL_MARGIN = 3;
const STROKE_MARGIN = 4;
// what a pixel of overlap with a node or a label costs, against a point of another link's curve in
// the box of a label: any overlap costs more than every point there can be
const OVERLAP_COST = 1000;
// the points of each stretch of a curve which the strokes under a label are looked for at
const SAMPLES = 24;

// the two ways the ranks run, as the names of what is "along" them and "across" them in a box
const DOWN_AXIS = { across: ["x0", "x1"], along: ["y0", "y1"], vertical: true };
const RIGHT_AXIS = { across: ["y0", "y1"], along: ["x0", "x1"], vertical: false };

const round = (number) => Math.round(number * PRECISION) / PRECISION;

const centre = (box, axis) => ({
  across: (box[axis.across[0]] + box[axis.across[1]]) * HALF,
  along: (box[axis.along[0]] + box[axis.along[1]]) * HALF,
});

const placed = (point, axis) =>
  axis.vertical ? { x: point.across, y: point.along } : { x: point.along, y: point.across };

// the edge of a link at each of its ends and the way it arrives: it leaves the edge which faces the
// next point and enters the one which faces the point before; "forward" is whether it arrives going
// the way the ranks run. "other" is the place across of the point at the other side of the edge
const plan = (link, axis) => {
  const from = centre(link.start, axis);
  const to = centre(link.end, axis);
  const next = link.between[0] ?? to;
  const previous = link.between.at(-1) ?? from;
  const forward = to.along >= previous.along;
  return {
    entering: { edge: forward ? 0 : 1, other: previous.across },
    forward,
    leaving: { edge: next.along >= from.along ? 1 : 0, other: next.across },
  };
};

// where each of the links leaves its start and enters its end: on the edge which faces the next
// point. The links at one edge of a node are spread along the middle of it, in the order of the
// places across of the points at their other sides, so no two end in one point. Each link is
// {start, end, between, from, to}: the boxes of its nodes, the centres of its waypoints and the keys
// of its nodes. Gives {forward, points} for each, the points running from start to end
const routes = (links, axis) => {
  const plans = links.map((link) => plan(link, axis));
  const edges = new Map();
  const join = (key, entry) => edges.set(key, [...(edges.get(key) ?? []), entry]);
  for (const [index, link] of links.entries()) {
    join(`${link.from}|${plans[index].leaving.edge}`, {
      box: link.start,
      end: "leaving",
      index,
      other: plans[index].leaving.other,
    });
    join(`${link.to}|${plans[index].entering.edge}`, {
      box: link.end,
      end: "entering",
      index,
      other: plans[index].entering.other,
    });
  }
  const across = links.map(() => ({}));
  for (const entries of edges.values()) {
    const ordered = entries.toSorted(
      (one, other) => one.other - other.other || one.index - other.index,
    );
    const first = centre(ordered[0].box, axis).across;
    const width = ordered[0].box[axis.across[1]] - ordered[0].box[axis.across[0]];
    for (const [slot, entry] of ordered.entries()) {
      across[entry.index][entry.end] =
        first + ((slot + HALF) / ordered.length - HALF) * SPREAD * width;
    }
  }
  return links.map((link, index) => ({
    forward: plans[index].forward,
    points: [
      {
        across: across[index].leaving,
        along: link.start[axis.along[plans[index].leaving.edge]],
      },
      ...link.between,
      {
        across: across[index].entering,
        along: link.end[axis.along[plans[index].entering.edge]],
      },
    ],
  }));
};

// the sideways push of each of the links, given as the keys of their start and end: a link alone
// between two nodes has none, those which share the same two nodes, in either direction, are
// spread evenly around the straight route, in the order given
const bows = (pairs) => {
  const groups = pairs.map((pair) => pair.toSorted().join("\u0000"));
  const sizes = new Map();
  for (const group of groups) {
    sizes.set(group, (sizes.get(group) ?? 0) + 1);
  }
  const seen = new Map();
  return groups.map((group) => {
    const index = seen.get(group) ?? 0;
    seen.set(group, index + 1);
    return (index - (sizes.get(group) - 1) * HALF) * BOW;
  });
};

const lerp = (from, to, at) => ({
  x: from.x + (to.x - from.x) * at,
  y: from.y + (to.y - from.y) * at,
});

// a point of a cubic Bezier, by repeated interpolation of its control points
const cubic = ([from, first, second, to], at) => {
  const left = lerp(lerp(from, first, at), lerp(first, second, at), at);
  const right = lerp(lerp(first, second, at), lerp(second, to, at), at);
  return lerp(left, right, at);
};

// the places a label of a link may take, best first: the middle stretch of the curve before the
// others, and on each the middle of it before the places towards its ends
const candidatesOf = (curves) => {
  const order = Array.from(curves.keys()).toSorted(
    (one, other) =>
      Math.abs(one - (curves.length - 1) * HALF) - Math.abs(other - (curves.length - 1) * HALF) ||
      one - other,
  );
  return order.flatMap((index) => LABEL_AT.map((at) => cubic(curves[index], at)));
};

// the points of the curves, as drawn: where a stroke is
const samplesOf = (curves) =>
  curves.flatMap((points) =>
    Array.from({ length: SAMPLES + 1 }, (_, step) => cubic(points, step / SAMPLES)),
  );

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

// the place of each label, in the order given: the candidate of the lowest cost, the earlier one
// when two cost the same. A candidate costs heavily for each pixel its box overlaps with a label
// placed before or a node (the obstacles), and a little for each sampled point of the curve of
// another link in it. A label is {candidates, link, size: {width, height}}, "link" the index of its
// link in "paths", the sampled points of every link; gives a point for each
const placeLabels = (labels, obstacles, paths) => {
  const taken = [];
  return labels.map((label) => {
    const strokes = paths.filter((_, index) => index !== label.link).flat();
    let best = null;
    for (const point of label.candidates) {
      const box = around(point, label.size, LABEL_MARGIN);
      const area = [...obstacles, ...taken].reduce((sum, other) => sum + overlap(box, other), 0);
      const wide = around(point, label.size, STROKE_MARGIN);
      const cost = area * OVERLAP_COST + strokes.filter((stroke) => holds(wide, stroke)).length;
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

// a cubic Bezier for each stretch, its tangents along the ranks, the control points pushed
// sideways by "bow". Gives the path data, the last control point (the direction the link arrives
// from) and the places its label may take
const curve = (points, axis, bow = 0) => {
  const curves = points.slice(1).map((to, index) => {
    const from = points[index];
    const middle = (from.along + to.along) * HALF;
    return [
      placed(from, axis),
      placed({ across: from.across + bow, along: middle }, axis),
      placed({ across: to.across + bow, along: middle }, axis),
      placed(to, axis),
    ];
  });
  const text = (point) => `${round(point.x)} ${round(point.y)}`;
  return {
    arriving: curves.at(-1)[2],
    candidates: candidatesOf(curves),
    data: `M ${text(curves[0][0])} ${curves.map(([, first, second, to]) => `C ${text(first)} ${text(second)} ${text(to)}`).join(" ")}`,
    samples: samplesOf(curves),
  };
};

// the arrowhead: a triangle with its tip at the end of the link, pointing the way the link arrives
// (from its last control point)
const headData = (tip, arriving, axis) => {
  const end = placed(tip, axis);
  const length = Math.hypot(end.x - arriving.x, end.y - arriving.y) || 1;
  const direction = { x: (end.x - arriving.x) / length, y: (end.y - arriving.y) / length };
  const base = { x: end.x - direction.x * HEAD_LENGTH, y: end.y - direction.y * HEAD_LENGTH };
  const side = { x: -direction.y * HEAD_HALF_WIDTH, y: direction.x * HEAD_HALF_WIDTH };
  const corners = [
    end,
    { x: base.x + side.x, y: base.y + side.y },
    { x: base.x - side.x, y: base.y - side.y },
  ];
  return `M ${corners.map((corner) => `${round(corner.x)} ${round(corner.y)}`).join(" L ")} Z`;
};

export { bows, centre, curve, DOWN_AXIS, headData, placeLabels, RIGHT_AXIS, round, routes };
