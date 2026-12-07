// the arrows of a graph (GRAPH). The server writes the nodes in ranks, the waypoints which the long
// links pass (empty spans which take room in a rank) and, in each node, a hidden list of the links
// which leave it - the one source of the drawing. Here an svg layer, empty in the markup and put
// behind the nodes, gets a path from the start node through the waypoints to the end node for each
// link, an arrowhead at its end and its label at its middle.
//
// Everything is drawn and marked through attributes - SVG ones and data- ones - never a style: the
// root styles what is marked (the tone and the line of a path, the near and the far part), as the
// script knows no class name. The drawing follows the layout, so it is made again, once for each
// frame at most, after every swap and when the page is ready, whenever the root or a node changes
// size (a node holds any content), when the zoom changes and once the fonts are loaded. A root which
// left the page is forgotten at the next pass, so graphs which live updates replace again and again
// leave nothing behind. All the boxes are measured first and the whole drawing is built after, then
// put in the layer in one go; the geometry is in graph_geometry.js, what is marked as near in
// graph_marks.js, the zoom of a graph with a viewport in graph_zoom.js.
import { onContent } from "./dom.js";
import { endsOf, holdLayer, LINK, NODE, OWN_LAYER, owned, ROOT, WAYPOINT } from "./graph_dom.js";
import {
  bows,
  centre,
  curve,
  DOWN_AXIS,
  headData,
  placeLabels,
  RIGHT_AXIS,
  round,
  routes,
} from "./graph_geometry.js";
import { installMarks, mark, restore } from "./graph_marks.js";
import { install as installZoom, prune, settle, zoomOf } from "./graph_zoom.js";
import {
  GRAPH,
  GRAPH_FROM,
  GRAPH_HEAD,
  GRAPH_LINE,
  GRAPH_LINK_LABEL,
  GRAPH_NODE,
  GRAPH_PATH,
  GRAPH_RIGHT,
  GRAPH_TEXT,
  GRAPH_TO,
  GRAPH_TONE,
  GRAPH_VIA,
  GRAPH_WAYPOINT,
} from "./hooks.js";

const LABEL = `[data-${GRAPH_LINK_LABEL}]`;
const SVG = "http://www.w3.org/2000/svg";

const watchers = new WeakMap();
// the roots which are watched, to forget the ones a swap removed
const tracked = new Set();

// -- measuring

// where the layer begins, in the coordinates of the page: the drawing is measured against the layer
// itself, so it does not depend on the writing direction or on how far the view is scrolled. What
// is measured is in the pixels of the page, which every zoom of an element around the layer and the
// zoom of the graph itself have scaled: over the factor, it is in the layer's own units, which the
// view box of the layer makes as large
const boxesOf = (root, layer, factor) => {
  const origin = layer.getBoundingClientRect();
  const boxOf = (element) => {
    const box = element.getBoundingClientRect();
    return {
      x0: (box.left - origin.left) / factor,
      x1: (box.right - origin.left) / factor,
      y0: (box.top - origin.top) / factor,
      y1: (box.bottom - origin.top) / factor,
    };
  };
  const keyed = (elements, attribute) =>
    new Map(elements.map((element) => [element.getAttribute(attribute), boxOf(element)]));
  return {
    nodes: keyed(owned(root, NODE), `data-${GRAPH_NODE}`),
    waypoints: keyed(owned(root, WAYPOINT), `data-${GRAPH_WAYPOINT}`),
  };
};

// the links of the hidden lists with what the geometry needs: the boxes of their nodes and the
// centres of their waypoints; one whose node is missing is left out
const linksOf = (root, boxes, axis) =>
  owned(root, LINK)
    .map((item) => {
      const { end, startKey } = endsOf(item);
      const via = (item.getAttribute(`data-${GRAPH_VIA}`) ?? "").split(" ");
      return {
        between: via
          .map((id) => boxes.waypoints.get(id))
          .filter(Boolean)
          .map((box) => centre(box, axis)),
        end: boxes.nodes.get(end),
        from: startKey,
        item,
        start: boxes.nodes.get(startKey),
        to: end,
      };
    })
    .filter((link) => link.start && link.end);

// the layer covers the scroll area of the view; it is held at nothing while that is measured. Its
// view box is the area over the zoom of the graph (the layer is outside the canvas which is zoomed),
// so what is drawn in it - the strokes and the texts too - is as large as the nodes. Returns the
// factor from the pixels of the page to the units of the layer: its zoom and the one of whatever
// is zoomed around it, which the layer shows by its size on the page against its own
const sizeLayer = (root) => {
  const layer = root.querySelector(OWN_LAYER);
  const zoom = zoomOf(root);
  holdLayer(root);
  const { scrollHeight, scrollWidth } = layer.parentElement;
  layer.setAttribute("width", String(scrollWidth));
  layer.setAttribute("height", String(scrollHeight));
  layer.setAttribute("viewBox", `0 0 ${scrollWidth / zoom} ${scrollHeight / zoom}`);
  const around = scrollWidth > 0 ? layer.getBoundingClientRect().width / scrollWidth : 1;
  return around * zoom;
};

// -- building

// a part of a link, marked as the part it is (a path, a head or a text), with the nodes the link
// joins, to mark what is near, and its look
const partOf = (link, { attributes, kind, name }) => {
  const part = document.createElementNS(SVG, name);
  const { item } = link;
  const marks = [
    [kind, ""],
    [GRAPH_FROM, link.from],
    [GRAPH_TO, link.to],
    [GRAPH_TONE, item.getAttribute(`data-${GRAPH_TONE}`)],
    [GRAPH_LINE, item.getAttribute(`data-${GRAPH_LINE}`)],
  ];
  for (const [attribute, value] of Object.entries(attributes)) {
    part.setAttribute(attribute, value);
  }
  for (const [attribute, value] of marks) {
    part.setAttribute(`data-${attribute}`, value);
  }
  return part;
};

// the parts of a link: its path and head, and its label, a text with no place yet, with the places
// the geometry offers it
const partsOf = (link, { points }, bow, axis) => {
  const { arriving, candidates, data, samples } = curve(points, axis, bow);
  const line = partOf(link, { attributes: { d: data }, kind: GRAPH_PATH, name: "path" });
  const head = partOf(link, {
    attributes: { d: headData(points.at(-1), arriving, axis) },
    kind: GRAPH_HEAD,
    name: "path",
  });
  const label = link.item.querySelector(LABEL)?.textContent;
  if (!label) {
    return { candidates, parts: [line, head], samples, text: null };
  }
  const text = partOf(link, {
    attributes: { x: 0, y: 0 },
    kind: GRAPH_TEXT,
    name: "text",
  });
  text.textContent = label;
  return { candidates, parts: [line, head, text], samples, text };
};

// the labels are put where they clash with no other label, no node and, as far as there is room,
// no stroke of another link: the layer is filled, all the
// sizes are read, and then all the places are written - no read comes after a write
const placeTexts = (drawn, boxes) => {
  const labels = drawn.map((one, link) => ({ ...one, link })).filter(({ text }) => text);
  const sizes = labels.map(({ text }) => text.getBBox());
  const points = placeLabels(
    labels.map(({ candidates, link }, index) => ({ candidates, link, size: sizes[index] })),
    [...boxes.nodes.values()],
    drawn.map(({ samples }) => samples),
  );
  for (const [index, { text }] of labels.entries()) {
    text.setAttribute("x", round(points[index].x));
    text.setAttribute("y", round(points[index].y));
  }
};

const draw = (root) => {
  const layer = root.querySelector(OWN_LAYER);
  if (!layer) {
    return;
  }
  settle(root);
  const factor = sizeLayer(root);
  const axis = root.getAttribute(`data-${GRAPH}`) === GRAPH_RIGHT ? RIGHT_AXIS : DOWN_AXIS;
  const boxes = boxesOf(root, layer, factor);
  const links = linksOf(root, boxes, axis);
  const planned = routes(links, axis);
  const offsets = bows(links.map((link) => [link.from, link.to]));
  const drawn = links.map((link, index) => partsOf(link, planned[index], offsets[index], axis));
  const drawing = document.createDocumentFragment();
  // the texts come last, over every stroke, so their halos hide what passes under them
  drawing.append(
    ...drawn.flatMap(({ parts, text }) => parts.filter((part) => part !== text)),
    ...drawn.flatMap(({ text }) => text ?? []),
  );
  layer.replaceChildren(drawing);
  placeTexts(drawn, boxes);
  restore(root);
  mark(root);
};

// -- keeping the drawing right

const release = (root) => {
  const watcher = watchers.get(root);
  if (watcher) {
    watcher.observer.disconnect();
    if (watcher.frame !== null) {
      cancelAnimationFrame(watcher.frame);
    }
  }
  watchers.delete(root);
  tracked.delete(root);
};

// the nodes are watched too: what a node holds can change its size
const watchNodes = (root, watcher) => {
  const nodes = owned(root, NODE);
  for (const node of nodes) {
    if (!watcher.watched.has(node)) {
      watcher.observer.observe(node);
      watcher.watched.add(node);
    }
  }
  for (const node of watcher.watched) {
    if (!nodes.includes(node)) {
      watcher.observer.unobserve(node);
      watcher.watched.delete(node);
    }
  }
};

const refresh = (root, watcher) => {
  watcher.frame = null;
  if (!root.isConnected) {
    release(root);
    return;
  }
  watchNodes(root, watcher);
  draw(root);
};

const watcherOf = (root) => {
  let watcher = watchers.get(root);
  if (!watcher) {
    watcher = { frame: null, observer: null, watched: new Set() };
    watcher.observer = new ResizeObserver(() => schedule(root));
    watcher.observer.observe(root);
    watchers.set(root, watcher);
    tracked.add(root);
  }
  return watcher;
};

// the drawing is made again at the next frame, once however many things asked for it
const schedule = (root) => {
  const watcher = watcherOf(root);
  if (watcher.frame === null) {
    watcher.frame = requestAnimationFrame(() => refresh(root, watcher));
  }
};

// the zoom is put back at once, before the next paint - a root which was replaced or morphed has
// lost it - and the drawing is made at the next frame
const scan = () => {
  for (const root of tracked) {
    if (!root.isConnected) {
      release(root);
    }
  }
  for (const root of document.querySelectorAll(ROOT)) {
    settle(root);
    schedule(root);
  }
  prune();
};

export const install = () => {
  onContent(scan);
  document.fonts?.ready.then(scan);
  installMarks();
  installZoom(schedule, sizeLayer);
};
