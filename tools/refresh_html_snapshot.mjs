// Refresh tools/html_snapshot.json from MDN browser-compat-data: HTML elements, their attributes
// and CSS properties.
//
//   dir=$(mktemp -d) && cd "$dir" && npm init -y && npm install @mdn/browser-compat-data
//   node <repository>/tools/refresh_html_snapshot.mjs <repository>/tools/html_snapshot.json
//
// Then run `make markup` and look at what changed: new elements and attributes need a kind in
// tools/html_spec.py, and the generator stops until they have one. CSS properties are curated in
// tools/css_spec.py.
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import process from "node:process";

// resolved from the directory it is run in, where the data is installed - not next to this file
const bcd = createRequire(path.join(process.cwd(), "package.json"))("@mdn/browser-compat-data");

const [, , output] = process.argv;
if (!output) {
  throw new Error("Give the path of the snapshot to write");
}

const { version } = JSON.parse(
  fs.readFileSync("node_modules/@mdn/browser-compat-data/package.json", "utf8"),
);
const flags = (feature) => {
  const { status = {} } = feature?.__compat ?? {};
  return {
    deprecated: Boolean(status.deprecated),
    experimental: Boolean(status.experimental),
    standard: status.standard_track !== false,
  };
};
const snapshot = {
  css_properties: {},
  elements: {},
  global: {},
  source: "@mdn/browser-compat-data",
  version,
};
for (const [name, element] of Object.entries(bcd.html.elements)) {
  const attributes = {};
  for (const [attribute, feature] of Object.entries(element)) {
    if (attribute !== "__compat") {
      attributes[attribute] = flags(feature);
    }
  }
  snapshot.elements[name] = { ...flags(element), attributes };
}
for (const [attribute, feature] of Object.entries(bcd.html.global_attributes)) {
  if (attribute !== "__compat") {
    snapshot.global[attribute] = flags(feature);
  }
}
// what htmx.style accepts as property names
for (const [property, feature] of Object.entries(bcd.css.properties)) {
  if (property !== "__compat") {
    snapshot.css_properties[property] = flags(feature);
  }
}
fs.writeFileSync(output, `${JSON.stringify(snapshot, null, 1)}\n`);
