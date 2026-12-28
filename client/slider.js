// a range input marked for it (SLIDER_OUTPUT) shows its value in the
// output whose id the attribute holds, and keeps the place of its thumb in
// --slider-value (the share of the track, 0 to 1), which its style fills the
// track up to, and the side the fill starts from in --slider-to (left on a
// right-to-left page) - Chromium and WebKit have no part of a range for the fill
import { onContent } from "./dom.js";
import { afterReset } from "./forms.js";
import { SLIDER_OUTPUT } from "./hooks.js";

const SLIDERS = `input[data-${SLIDER_OUTPUT}]`;
const VALUE = "--slider-value";

// a slider always writes its bounds; one whose bounds are one value is full
const shareOf = (input) => {
  const low = Number(input.min);
  const high = Number(input.max);
  return String(high > low ? (Number(input.value) - low) / (high - low) : 1);
};

const fill = (input) => {
  input.style.setProperty(VALUE, shareOf(input));
  input.style.setProperty(
    "--slider-to",
    getComputedStyle(input).direction === "rtl" ? "left" : "right",
  );
};

const show = (input) => {
  const output = document.getElementById(input.getAttribute(`data-${SLIDER_OUTPUT}`));
  if (output) {
    output.value = input.value;
  }
  fill(input);
};

const onInput = (event) => {
  if (event.target.matches?.(SLIDERS)) {
    show(event.target);
  }
};

// a reset puts the thumb back, and the output and the fill are brought to it
const onReset = (form) => {
  for (const input of form.querySelectorAll(SLIDERS)) {
    show(input);
  }
};

// the sliders whose fill is not at their thumb: new ones, those a morph wrote as the server does,
// and those whose value the browser put back as it restored the page. The others are left alone, as
// reading the direction of one costs a style recalculation
const showStale = () => {
  for (const input of document.querySelectorAll(SLIDERS)) {
    if (input.style.getPropertyValue(VALUE) !== shareOf(input)) {
      show(input);
    }
  }
};

export const install = () => {
  document.addEventListener("input", onInput, { passive: true });
  afterReset.push(onReset);
  onContent(showStale);
  // fired at the window alone
  globalThis.addEventListener("pageshow", showStale);
};
