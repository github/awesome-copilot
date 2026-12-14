import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import vm from "node:vm";

const source = await readFile(new URL("../../../../extensions/shared/review-checklist.js", import.meta.url), "utf8");

function createChecklist(onChange, onError) {
    class Element {
        constructor(tag) {
            this.tag = tag;
            this.dataset = {};
            this.attributes = {};
            this.children = [];
            this.listeners = {};
        }
        append(...nodes) { this.children.push(...nodes); }
        setAttribute(name, value) { this.attributes[name] = value; }
        addEventListener(name, callback) { this.listeners[name] = callback; }
    }
    const document = { createElement: (tag) => new Element(tag) };
    const context = vm.createContext({
        document,
        renderReviewMarkdown: (text) => Object.assign(new Element("div"), { textContent: text }),
    });
    vm.runInContext(source, context);
    return context.renderReviewChecklist(
        [{ id: "check-1", revision: "revision-1", text: "**Inspect** the source", checked: false }],
        onChange,
        onError,
    );
}

test("checklist renders an accessible Markdown item and sends its exact revision", async () => {
    const calls = [];
    const list = createChecklist((change) => calls.push(change), assert.fail);
    const [input, text] = list.children[0].children;
    assert.equal(input.type, "checkbox");
    assert.equal(input.checked, false);
    assert.equal(input.attributes["aria-labelledby"], text.id);
    assert.equal(text.textContent, "**Inspect** the source");
    input.checked = true;
    await input.listeners.change();
    assert.deepEqual({ ...calls[0] }, { checkId: "check-1", expectedRevision: "revision-1", checked: true });
});

test("a failed checkbox update restores the saved state and surfaces the error", async () => {
    const errors = [];
    const list = createChecklist(() => { throw new Error("Stale checklist item"); }, (error) => errors.push(error.message));
    const input = list.children[0].children[0];
    input.checked = true;
    await input.listeners.change();
    assert.equal(input.checked, false);
    assert.deepEqual(errors, ["Stale checklist item"]);
});
