// the copy button of a code block (COPY_CODE in components/_data.py) puts the text of the block,
// which is the element before its row, on the clipboard and tells so in the status beside it -
// whose text is cleared first, so a second copy is announced again too. Where the clipboard is
// not reachable (an insecure page, a refusal) the text is selected for the user to copy.
const clearing = new WeakMap();

const select = (block) => {
  const range = document.createRange();
  range.selectNodeContents(block);
  const selection = globalThis.getSelection();
  selection?.removeAllRanges();
  selection?.addRange(range);
};

const announce = (row, button) => {
  const status = row.querySelector("[role=status]");
  if (status) {
    clearTimeout(clearing.get(status));
    status.textContent = "";
    const copied = button.getAttribute("data-copy-code");
    setTimeout(() => {
      status.textContent = copied;
    }, 50);
    clearing.set(
      status,
      setTimeout(() => {
        status.textContent = "";
      }, 3000),
    );
  }
};

const onClick = async (event) => {
  const button = event.target.closest?.("[data-copy-code]");
  const row = button?.parentElement;
  const block = row?.previousElementSibling;
  if (!block) {
    return;
  }
  try {
    await navigator.clipboard.writeText(block.textContent);
  } catch {
    select(block);
    return;
  }
  announce(row, button);
};

export const install = () => {
  document.addEventListener("click", onClick);
};
