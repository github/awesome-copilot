const reviewFocusKeys = new WeakMap();

function withReviewFocus(container, key, render) {
    const active = document.activeElement;
    const blocks = [...container.querySelectorAll(".review-markdown")];
    const blockIndex = blocks.findIndex((block) => block.contains(active));
    const block = blocks[blockIndex];
    const linkIndex = block ? [...block.querySelectorAll("a")].indexOf(active) : -1;
    const markup = linkIndex >= 0 ? block.innerHTML : null;
    const sameItem = reviewFocusKeys.get(container) === key;
    reviewFocusKeys.set(container, key);
    const result = render();
    if (sameItem && linkIndex >= 0 && !container.contains(active)) {
        const replacement = container.querySelectorAll(".review-markdown")[blockIndex];
        if (replacement?.innerHTML === markup) {
            replacement.querySelectorAll("a")[linkIndex]?.focus({ preventScroll: true });
        }
    }
    return result;
}
