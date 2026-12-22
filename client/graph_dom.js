// what the modules of a graph (graph.js, graph_marks.js, graph_zoom.js) share of its markup: the
// selectors of its parts, the elements of a root which are its own, and the nodes a link joins.
import {
  GRAPH,
  GRAPH_CANVAS,
  GRAPH_LAYER,
  GRAPH_LINK,
  GRAPH_NODE,
  GRAPH_SELECT,
  GRAPH_VIEW,
  GRAPH_WAYPOINT,
} from "./hooks.js";

const ROOT = `[data-${GRAPH}]`;
const NODE = `[data-${GRAPH_NODE}]`;
const WAYPOINT = `[data-${GRAPH_WAYPOINT}]`;
const LINK = `[data-${GRAPH_LINK}]`;
const VIEW = `[data-${GRAPH_VIEW}]`;
// the button of the title of a node with an action, from the node: a click anywhere in the node
// picks it
const TITLE = `:scope > * > [data-${GRAPH_SELECT}]`;
// the view, the layer and the canvas of a root, as its own children; the ranks are the children of
// the canvas
const OWN_VIEW = `:scope > ${VIEW}`;
const OWN_LAYER = `${OWN_VIEW} > [data-${GRAPH_LAYER}]`;
const OWN_CANVAS = `${OWN_VIEW} > [data-${GRAPH_CANVAS}]`;

// the layer is held at nothing while the area of the view is measured, or it would keep that area
// open (scrollbars and all) after the content has shrunk
const holdLayer = (root) => {
  const layer = root.querySelector(OWN_LAYER);
  layer?.setAttribute("width", "0");
  layer?.setAttribute("height", "0");
};

// the elements of the root which are its own, not those of a graph inside a node of it
const owned = (root, selector) =>
  [...root.querySelectorAll(selector)].filter((element) => element.closest(ROOT) === root);

const nodeKey = (node) => node.getAttribute(`data-${GRAPH_NODE}`);

// the nodes a link of the hidden list joins: the one whose list it is in, the start, and the one it
// names, by key
const endsOf = (item) => {
  const start = item.closest(NODE);
  return { end: item.getAttribute(`data-${GRAPH_LINK}`), start, startKey: nodeKey(start) };
};

export {
  endsOf,
  holdLayer,
  LINK,
  NODE,
  nodeKey,
  OWN_CANVAS,
  OWN_LAYER,
  OWN_VIEW,
  owned,
  ROOT,
  TITLE,
  VIEW,
  WAYPOINT,
};
