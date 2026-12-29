import { DIALOG_CLOSE, DIALOG_CLOSE_IDS, DIALOG_OPENED } from "../client/hooks.js";

// Answers as `update` writes them, for what the showcase has no use for, and the buttons which ask
// for them.
const opening = (id, content = "") =>
  [
    '<hx-partial hx-target="body" hx-swap="beforeend">',
    `<dialog id="${id}" aria-label="${id}" data-${DIALOG_OPENED}="">`,
    `<button type="button" command="close" commandfor="${id}">Close</button>${content}`,
    "</dialog></hx-partial>",
  ].join("");
const replacing = (id, content) =>
  `<hx-partial hx-target="#${id}" hx-swap="outerHTML">${content}</hx-partial>`;
const asking = (name, attributes = "") =>
  `<button type="button" hx-get="/answer/${name}" ${attributes}>${name}</button>`;

// the answers of a page a test writes: the content and the ids of the dialogs it closes, by name
const serve = (page, answers) =>
  page.route("**/answer/*", (route) => {
    const {
      body = "",
      closes = [],
      events = {},
    } = answers[new URL(route.request().url()).pathname.split("/").at(-1)];
    const trigger = { [DIALOG_CLOSE]: { [DIALOG_CLOSE_IDS]: closes }, ...events };
    return route.fulfill({
      body,
      contentType: "text/html",
      headers: { "HX-Reswap": "none", "HX-Trigger": JSON.stringify(trigger) },
    });
  });

// puts content which sends requests at the start of the main, or in the element of a selector
const add = (page, content, selector = "main") =>
  page.evaluate(
    ([html, into]) => {
      const parsed = new DOMParser().parseFromString(html, "text/html");
      const added = [...parsed.body.children];
      document.querySelector(into).prepend(...added);
      for (const element of added) {
        globalThis.htmx.process(element);
      }
    },
    [content, selector],
  );

const button = (page, name) => page.getByRole("button", { exact: true, name });

export { add, asking, button, opening, replacing, serve };
