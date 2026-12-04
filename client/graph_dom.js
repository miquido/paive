// what the modules of a graph (graph.js, graph_marks.js) share of its markup: the selectors of its
// parts, the elements of a root which are its own, and the nodes a link joins.
import { GRAPH, GRAPH_LINK, GRAPH_NODE, GRAPH_WAYPOINT } from "./hooks.js";

const ROOT = `[data-${GRAPH}]`;
const NODE = `[data-${GRAPH_NODE}]`;
const WAYPOINT = `[data-${GRAPH_WAYPOINT}]`;
const LINK = `[data-${GRAPH_LINK}]`;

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

export { endsOf, LINK, NODE, nodeKey, owned, ROOT, WAYPOINT };
