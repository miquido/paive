// htmx drops, without a word, a partial of an answer (update) whose target is not in the page: a
// view the page does not hold. It is a mistake of the handler, which shows nowhere, so it is
// warned of here, naming the selector. The tasks of the swap carry no selector, so the answer is
// read once more, only when one of its partials found no element.
const onBeforeSwap = (event) => {
  const { ctx, tasks } = event.detail;
  if (!((tasks ?? []).some((task) => task.type === "partial" && !task.target) && ctx.text)) {
    return;
  }
  const answer = new DOMParser().parseFromString(ctx.text, "text/html");
  for (const partial of answer.querySelectorAll("hx-partial")) {
    const selector = partial.getAttribute("hx-target");
    let found = true;
    try {
      found = !selector || document.querySelector(selector) !== null;
    } catch {
      // a selector which is no selector is htmx's to report
    }
    if (!found) {
      // biome-ignore lint/suspicious/noConsole: a developer warning for a misplaced answer
      console.warn(`paive: the answer has a partial for ${selector}, which the page does not hold`);
    }
  }
};

export const install = () => {
  document.addEventListener("htmx:before:swap", onBeforeSwap);
};
