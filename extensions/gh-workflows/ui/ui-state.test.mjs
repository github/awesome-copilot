import assert from "node:assert/strict";
import test from "node:test";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

const html = await readFile(new URL("./index.html", import.meta.url), "utf8");

function extractFunction(name, nextMarker) {
    const start = html.indexOf(`function ${name}`);
    const end = html.indexOf(nextMarker, start);
    assert.notEqual(start, -1, `missing ${name}`);
    assert.notEqual(end, -1, `missing marker after ${name}`);
    return html.slice(start, end);
}

test("Markdown link parsing remains linear for unmatched opening brackets", () => {
    const source = extractFunction("mdInline", "function renderMarkdown");
    const esc = (value) => String(value);
    const mdInline = vm.runInNewContext(`${source}\nmdInline`, { esc });
    const input = "[".repeat(200_000);
    const started = performance.now();
    assert.equal(mdInline(input), input);
    assert.ok(performance.now() - started < 1_000, "unmatched brackets took too long to render");
});

test("closed drawers are hidden from keyboard navigation and accessibility tools", () => {
    assert.match(html, /id="drawer" aria-hidden="true" inert/);
    assert.match(html, /#drawer/);
    assert.match(html, /\.inert = true/);
    assert.match(html, /setAttribute\("aria-hidden", "true"\)/);
    assert.match(html, /\.inert = false/);
    assert.match(html, /setAttribute\("aria-hidden", "false"\)/);
});

test("form reconciliation resets incompatible choices", () => {
    const source = extractFunction("valueForInput", "function refreshPending");
    const valueForInput = vm.runInNewContext(`${source}\nvalueForInput`);
    const input = { type: "choice", default: "east", options: ["east", "west"] };
    assert.equal(valueForInput(input, "north"), "east");
    assert.equal(valueForInput(input, "west"), "west");
    assert.equal(valueForInput({ ...input, default: "north" }, "north"), "");
});

test("workflow switches render loading immediately and ref input begins schema loading", () => {
    const selectStart = html.indexOf("async function selectWorkflow");
    const selectEnd = html.indexOf("\n}\n\nfunction valueForInput", selectStart);
    const select = html.slice(selectStart, selectEnd);
    assert.ok(select.indexOf('$("#content").innerHTML = skeleton();') < select.indexOf('await api("prefs?workflowId='));
    assert.match(html, /if \(t\.id === "refInput"\)[\s\S]{0,400}refreshWorkflowSchema\(state\.ref\)/);
    assert.match(html, /if \(!await refreshWorkflowSchema\(submittedRef\)/);
    assert.match(html, /const requestedRef = state\.ref;[\s\S]{0,500}if \(generation !== state\.workflowSchemaGeneration \|\| requestedRef !== state\.ref\) return;/);
});

