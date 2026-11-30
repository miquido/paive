// a range input marked for it (SLIDER_OUTPUT in components/_fields.py) shows its value in the
// output whose id the attribute holds
import { afterReset } from "./forms.js";

const onInput = (event) => {
  const outputId = event.target.getAttribute?.("data-slider-output");
  if (outputId) {
    const output = document.getElementById(outputId);
    if (output) {
      output.value = event.target.value;
    }
  }
};

// a reset puts the thumb back, and the output is brought to it
const onReset = (form) => {
  for (const input of form.querySelectorAll("[data-slider-output]")) {
    const output = document.getElementById(input.getAttribute("data-slider-output"));
    if (output) {
      output.value = input.value;
    }
  }
};

export const install = () => {
  document.addEventListener("input", onInput, { passive: true });
  afterReset.push(onReset);
};
