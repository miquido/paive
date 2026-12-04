// what a graph marks as near (graph.js): the node which is hovered or has the focus, its neighbours
// and the links which touch it; the rest of the nodes and drawn parts of that graph are marked far.
// The root is marked as focused meanwhile and styles what is marked. The hovered node and the one
// which has the focus are kept apart for each root (the hovered one wins), so the pointer leaving
// one node does not clear the mark of another which has the focus; and they are kept for the root,
// so the drawing made again after a swap marks the same ones. A graph inside a node of another has
// its own: its marks are written on its own parts only.
import { endsOf, LINK, NODE, nodeKey, owned, ROOT } from "./graph_dom.js";
import { GRAPH_FAR, GRAPH_FOCUS, GRAPH_FROM, GRAPH_NEAR, GRAPH_TO } from "./hooks.js";

const DRAWN = `[data-${GRAPH_FROM}]`;
const HOVER = "hover";
const FOCUS = "focus";

const states = new WeakMap();
// where the last pointer event of a mouse or a pen was (null for a touch, which is over nothing once
// it is lifted, and when the pointer left the window). A swap or a resize can leave ":hover" stale,
// as the browser works it out later, so the node under the pointer is asked for at this place
let pointer = null;
const HOVERING = new Set(["mouse", "pen"]);

const follow = (event) => {
  const left = event.type === "pointerout" && event.relatedTarget === null;
  pointer =
    HOVERING.has(event.pointerType) && !left ? { x: event.clientX, y: event.clientY } : null;
};

const stateOf = (root) => {
  if (!states.has(root)) {
    states.set(root, { [FOCUS]: null, [HOVER]: null });
  }
  return states.get(root);
};

const neighboursOf = (root, key) => {
  const near = new Set([key]);
  for (const item of owned(root, LINK)) {
    const { end, startKey } = endsOf(item);
    if (startKey === key) {
      near.add(end);
    }
    if (end === key) {
      near.add(startKey);
    }
  }
  return near;
};

// the keys which name no node of the root any more (a swap or a morph took the node away) are
// dropped, and the focus key too when its node no longer holds the focus: a morph which removes the
// focused control may fire no focusout. Called before the marks are restored and written
const forget = (root, nodes) => {
  const state = stateOf(root);
  const held = new Map(nodes.map((node) => [nodeKey(node), node]));
  for (const slot of [HOVER, FOCUS]) {
    if (!held.has(state[slot])) {
      state[slot] = null;
    }
  }
  if (state[FOCUS] !== null && !held.get(state[FOCUS]).contains(document.activeElement)) {
    state[FOCUS] = null;
  }
};

const current = (root) => {
  const state = stateOf(root);
  return state[HOVER] ?? state[FOCUS];
};

const mark = (root) => {
  const nodes = owned(root, NODE);
  const key = current(root);
  const near = key === null ? new Set() : neighboursOf(root, key);
  const flag = (element, isNear) => {
    element.toggleAttribute(`data-${GRAPH_NEAR}`, key !== null && isNear);
    element.toggleAttribute(`data-${GRAPH_FAR}`, key !== null && !isNear);
  };
  root.toggleAttribute(`data-${GRAPH_FOCUS}`, key !== null);
  for (const node of nodes) {
    flag(node, near.has(nodeKey(node)));
  }
  for (const part of owned(root, DRAWN)) {
    flag(
      part,
      part.getAttribute(`data-${GRAPH_FROM}`) === key ||
        part.getAttribute(`data-${GRAPH_TO}`) === key,
    );
  }
};

// the nodes around the target of an event, the innermost first: one for each graph it is in
const nodesAround = (event) => {
  const found = [];
  let node = event.target instanceof Element ? event.target.closest(NODE) : null;
  while (node) {
    found.push(node);
    node = node.parentElement?.closest(NODE);
  }
  return found;
};

const entering = (slot) => (event) => {
  for (const node of nodesAround(event)) {
    const root = node.closest(ROOT);
    const state = stateOf(root);
    if (root && state[slot] !== nodeKey(node)) {
      state[slot] = nodeKey(node);
      mark(root);
    }
  }
};

// the pointer or the focus left the node, not just one part of it for another
const leaving = (slot) => (event) => {
  for (const node of nodesAround(event)) {
    const root = node.closest(ROOT);
    if (root && !node.contains(event.relatedTarget) && stateOf(root)[slot] === nodeKey(node)) {
      stateOf(root)[slot] = null;
      mark(root);
    }
  }
};

// a node which the pointer (a mouse or a pen) is over, at the place it was last seen, or which holds
// the focus is marked again when the graph was replaced (a swap made a new root, which has none): no
// event tells it, as the pointer did not move. What the layout puts under the pointer wins over a
// key which is older
const restore = (root) => {
  const state = stateOf(root);
  forget(root, owned(root, NODE));
  if (pointer !== null) {
    const under = document.elementFromPoint(pointer.x, pointer.y);
    const node = under && owned(root, NODE).find((one) => one.contains(under));
    state[HOVER] = node ? nodeKey(node) : null;
  }
  if (state[FOCUS] === null) {
    const node = owned(root, NODE).find((one) => one.matches(":focus-within"));
    state[FOCUS] = node ? nodeKey(node) : null;
  }
};

const installMarks = () => {
  for (const type of ["pointermove", "pointerover", "pointerout"]) {
    document.addEventListener(type, follow, { capture: true, passive: true });
  }
  document.addEventListener("pointerover", entering(HOVER));
  document.addEventListener("focusin", entering(FOCUS));
  document.addEventListener("pointerout", leaving(HOVER));
  document.addEventListener("focusout", leaving(FOCUS));
};

export { installMarks, mark, restore };
