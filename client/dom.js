// What more than one module of the client script needs.

// htmx puts the focus back after a swap only on an element with the id of the one which had it; a
// swap which replaces the focused control with one of another id leaves it on the body. Where there
// is nothing better to give it to, the focus goes to the main.
const focusMain = () => {
  const main = document.querySelector("main");
  if (main) {
    // focusable by script only: with a tabindex of its own, a click in the page would focus it
    if (!main.hasAttribute("tabindex")) {
      main.tabIndex = -1;
    }
    main.focus();
  }
};

const enabled = (selector) => `${selector}:not([disabled])`;

// what a keyboard user can reach: the first of it takes the focus of new content
const FOCUSABLE = [
  "a[href]",
  enabled("button"),
  `${enabled("input")}:not([type=hidden])`,
  enabled("select"),
  enabled("textarea"),
  "[tabindex]:not([tabindex='-1'])",
].join(", ");

// an element the user cannot see, so cannot take the focus: in or under a "[hidden]" or not
// rendered (the native control which a combobox put its widget in place of)
const isHidden = (element) =>
  element.closest("[hidden]") !== null || element.checkVisibility?.() === false;

export { FOCUSABLE, focusMain, isHidden };
