// a details which the reader opened, inside an element marked for it (KEEP_OPEN), stays open when a
// morph brings it again without "open": a morph makes the attributes those of the new content, and
// a live element is morphed by every message of its stream. Only a details the morph matches by id
// - its own, or an ancestor's below the marked element - keeps it: one without is paired by
// position and the "open" could land on another one. htmx asks its extensions before it takes an
// attribute off (htmx_before_morph_attr - not an event of the document), and an extension which
// answers false keeps it. Every other attribute, and every other morph, is left to htmx.
import { KEEP_OPEN } from "./hooks.js";

const SCOPE = `[data-${KEEP_OPEN}]`;

const matchedById = (details) => {
  const scope = details.closest(SCOPE);
  for (
    let element = details;
    element !== null && element !== scope;
    element = element.parentElement
  ) {
    if (element.id) return true;
  }
  return false;
};

const keepsOpen = (element, { attrName, newValue }) =>
  attrName === "open" &&
  newValue === null &&
  element.localName === "details" &&
  element.closest(SCOPE) !== null &&
  matchedById(element);

export const install = () => {
  htmx.registerExtension("pv-keep-open", {
    htmx_before_morph_attr: (element, detail) => !keepsOpen(element, detail),
  });
};
