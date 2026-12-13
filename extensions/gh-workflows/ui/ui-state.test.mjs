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

test("Markdown link parsing consumes repeated incomplete URLs linearly", () => {
    const source = extractFunction("mdInline", "const MAX_BLOCKQUOTE_DEPTH");
    const esc = (value) => String(value);
    const mdInline = vm.runInNewContext(`${source}\nmdInline`, { esc });
    const incomplete = "[x](https://x";
    const input = incomplete.repeat(15_000);
    const started = performance.now();
    const output = mdInline(input);
    assert.equal(output, input);
    assert.ok(input.length < 200_000);
    assert.ok(performance.now() - started < 1_000, "incomplete links took too long to render");
    assert.match(mdInline("[docs](https://example.test)"), /^<a href="https:\/\/example\.test".*>docs<\/a>$/);
});

test("Markdown source NUL characters cannot impersonate inline-code placeholders", () => {
    const source = extractFunction("mdInline", "const MAX_BLOCKQUOTE_DEPTH");
    const esc = (value) => String(value);
    const mdInline = vm.runInNewContext(`${source}\nmdInline`, { esc });
    const code = "x".repeat(10_000);
    const input = `\`${code}\`\n${"\u00000\u0000".repeat(50_000)}`;
    const output = mdInline(input);
    assert.equal(output.includes("\u0000"), false);
    assert.equal((output.match(/<code>/g) || []).length, 1);
    assert.ok(output.length <= input.length + 100);
    assert.match(mdInline("plain résumé \u0000 text"), /^plain résumé � text$/);
});

test("Markdown table separator matching remains linear on whitespace-heavy misses", () => {
    const start = html.indexOf("const MAX_BLOCKQUOTE_DEPTH");
    const end = html.indexOf("const fmtBytes", start);
    const source = html.slice(start, end);
    const mdInline = (value) => value;
    const esc = (value) => String(value);
    const renderMarkdown = vm.runInNewContext(`${source}\nrenderMarkdown`, {
        mdInline,
        esc,
    });
    const input = `| column |\n${" ".repeat(200_000)}x`;
    const started = performance.now();
    const output = renderMarkdown(input);
    assert.ok(output.includes("column"));
    assert.ok(performance.now() - started < 1_000, "table separator took too long to render");
});

test("Markdown blockquote nesting is bounded and rendered as escaped text", () => {
    const start = html.indexOf("const MAX_BLOCKQUOTE_DEPTH");
    const end = html.indexOf("const fmtBytes", start);
    const source = html.slice(start, end);
    const mdInline = (value) => value;
    const esc = (value) => String(value).replaceAll("<", "&lt;");
    const renderMarkdown = vm.runInNewContext(`${source}\nrenderMarkdown`, {
        mdInline,
        esc,
    });
    const input = `${"> ".repeat(5_000)}<img src=x>`;
    const started = performance.now();
    const output = renderMarkdown(input);
    assert.ok(output.includes("&lt;img src=x>"));
    assert.ok((output.match(/<blockquote>/g) || []).length <= 16);
    assert.ok(performance.now() - started < 1_000, "deep blockquotes took too long to render");
});

test("HTML reports are parsed in an inert template instead of DOMParser", () => {
    const sanitizeStart = html.indexOf("function sanitizeHtml");
    const sanitizeEnd = html.indexOf("\nfunction renderSummaryTab", sanitizeStart);
    const sanitize = html.slice(sanitizeStart, sanitizeEnd);
    assert.match(sanitize, /document\.createElement\("template"\)/);
    assert.match(sanitize, /template\.content\.firstElementChild/);
    assert.doesNotMatch(sanitize, /DOMParser/);
});

test("closed drawers are hidden from keyboard navigation and accessibility tools", () => {
    assert.match(html, /id="drawer"[^>]*aria-hidden="true"[^>]*inert/);
    assert.match(html, /#drawer/);
    assert.match(html, /\.inert = true/);
    assert.match(html, /setAttribute\("aria-hidden", "true"\)/);
    assert.match(html, /\.inert = false/);
    assert.match(html, /setAttribute\("aria-hidden", "false"\)/);
    assert.match(html, /role="dialog" aria-modal="true" aria-labelledby="drawerTitle"/);
    assert.match(html, /setBackgroundInert\(true\)/);
    assert.match(html, /restoreOpenerFocus\(drawerOpener\)/);
    assert.match(html, /e\.key === "Tab"/);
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
    assert.match(html, /if \(!await flushRefRefresh\(submittedRef\)/);
    assert.match(html, /const requestedRef = state\.ref;[\s\S]{0,500}if \(generation !== state\.workflowSchemaGeneration \|\| requestedRef !== state\.ref\) return;/);
    assert.match(html, /state\.schemaError = e\.message/);
    assert.match(select, /if \(!await refreshWorkflowSchema\(savedRef\)\)[\s\S]{0,300}state\.showDispatch = true/);
    assert.match(select, /wf && !wf\.dispatchable[\s\S]{0,100}state\.showDispatch = true/);
    assert.match(html, /wf && \(state\.showDispatch \|\| !wf\.dispatchable\) \? renderDispatch/);
    assert.match(html, /Choose a ref for/);
    const loadAll = html.slice(html.indexOf("async function loadAll"), html.indexOf("\nasync function loadLatest", html.indexOf("async function loadAll")));
    assert.match(loadAll, /if \(state\.selected\?\.dispatchable\) state\.form = formForInputs[\s\S]*if \(state\.showDispatch\) renderMain\(\)/);
});

test("ref schema reloads are invalidated immediately and debounced before flushing", () => {
    assert.match(html, /function invalidateWorkflowSchema\(ref\)[\s\S]*?\+\+state\.workflowSchemaGeneration/);
    assert.match(html, /setTimeout\(\(\) => \{[\s\S]{0,300}refreshWorkflowSchema\(ref\)/);
    assert.match(html, /invalidateWorkflowSchema\(state\.ref\);[\s\S]{0,120}scheduleRefRefresh\(state\.ref\)/);
    assert.match(html, /await flushRefRefresh\(submittedRef\)/);
    assert.match(html, /id === "refInput"\) flushRefRefresh\(\)/);
});

test("copied workflow commands use numeric IDs and JSON stdin safely", () => {
    const source = extractFunction("cliCommand", "async function submitDispatch");
    const state = {
        ref: "feature/it's-safe",
        ctx: { nameWithOwner: "owner/repo", hostname: "ghe.example.com", defaultBranch: "main" },
        form: { token: "sensitive-value", dryRun: true, cleared: "" },
    };
    const cliCommand = vm.runInNewContext(`${source}\ncliCommand`, { state });
    const workflow = {
        id: 12345,
        path: ".github/workflows/-dangerous.yml",
        inputs: [{ name: "token" }, { name: "dryRun" }, { name: "cleared" }],
    };
    const command = cliCommand(workflow);
    assert.match(command, /^printf '%s' /);
    assert.match(command, / \| gh workflow run 12345 -R 'ghe\.example\.com\/owner\/repo' --ref 'feature\/it'\\''s-safe' --json$/);
    assert.doesNotMatch(command, /-dangerous\.yml| -f /);
    assert.equal(command.includes("sensitive-value"), true);
    assert.equal(command.includes('"dryRun":"true"'), true);
    assert.equal(command.includes('"dryRun":true'), false);
    assert.equal(command.includes('"cleared":""'), true);
    assert.equal(cliCommand({ ...workflow, id: "-dangerous" }), "");
    assert.equal(cliCommand({ ...workflow, id: null }), "");
});

test("workflow source links encode reserved path segments", () => {
    assert.match(html, /encodePathSegments = \(path\) => String\(path\)\.split/);
    assert.match(html, /encodePathSegments\(wf\.path\)/);
    const start = html.indexOf("const encodePathSegments");
    const end = html.indexOf("\n", start);
    const encodePathSegments = vm.runInNewContext(`${html.slice(start, end)}\nencodePathSegments`);
    assert.equal(
        encodePathSegments(".github/workflows/release #1?.yml"),
        ".github/workflows/release%20%231%3F.yml",
    );
});

test("summary cache retries errors and evicts by entry and byte limits", async () => {
    const start = html.indexOf("const summaryKey");
    const end = html.indexOf("\n// Allowlist sanitizer", start);
    const source = html.slice(start, end);
    const state = { summary: {}, drawerRun: null, drawerData: null };
    let calls = 0;
    const api = async () => {
        calls++;
        if (calls === 1) throw new Error("temporary");
        return { artifacts: [], reports: [{ content: "ok" }] };
    };
    const renderDrawer = () => {};
    const context = vm.createContext({ state, api, renderDrawer, Blob });
    vm.runInContext(source, context);
    const run = { databaseId: 1, attempt: 1 };
    await context.loadSummary(run);
    assert.equal(state.summary["1#1"].error, "temporary");
    await context.loadSummary(run);
    assert.equal(calls, 2);
    assert.equal(state.summary["1#1"].reports[0].content, "ok");

    for (let index = 0; index < 10; index++) {
        state.summary[`old-${index}`] = { _bytes: 600_000, _lastUsed: index, reports: [] };
    }
    context.trimSummaryCache();
    const entries = Object.values(state.summary);
    assert.ok(entries.length <= 8);
    assert.ok(entries.reduce((sum, entry) => sum + (entry._bytes || 0), 0) <= 3 * 1024 * 1024);

    const oversized = { reports: [{ content: "large" }], _bytes: 4 * 1024 * 1024, _lastUsed: 100 };
    state.summary["large"] = oversized;
    state.displayedSummary = { key: "large", entry: oversized };
    context.trimSummaryCache();
    assert.equal(state.summary.large, undefined);
    assert.equal(state.displayedSummary.entry, oversized);
});

test("stale summary success and error cannot replace another drawer", async () => {
    const start = html.indexOf("const summaryKey");
    const end = html.indexOf("\n// Allowlist sanitizer", start);
    const source = html.slice(start, end);
    const requests = [];
    const api = () => new Promise((resolve, reject) => requests.push({ resolve, reject }));
    const state = {
        summary: {},
        drawerRun: 1,
        drawerData: { databaseId: 1, attempt: 1 },
        displayedSummary: null,
    };
    const context = vm.createContext({ state, api, renderDrawer: () => {}, Blob });
    vm.runInContext(source, context);

    const old = { databaseId: 1, attempt: 1 };
    const pendingSuccess = context.loadSummary(old);
    state.drawerRun = 2;
    state.drawerData = { databaseId: 2, attempt: 1 };
    requests.shift().resolve({ artifacts: [], reports: [{ content: "old" }] });
    await pendingSuccess;
    assert.equal(state.displayedSummary, null);

    state.drawerRun = 1;
    state.drawerData = old;
    const pendingError = context.loadSummary({ databaseId: 1, attempt: 2 });
    state.drawerRun = 2;
    state.drawerData = { databaseId: 2, attempt: 1 };
    requests.shift().reject(new Error("old failure"));
    await pendingError;
    assert.equal(state.displayedSummary, null);
});

test("workflow radio groups reference their visible labels", () => {
    assert.match(html, /role="radiogroup" aria-labelledby="label_\$\{esc\(id\)\}"/);
    assert.match(html, /<label id="label_\$\{esc\(id\)\}" for="\$\{esc\(id\)\}"/);
});

test("report copy resolves a displayed summary evicted from cache first", () => {
    const source = extractFunction("summaryForRun", "function renderSummaryTab");
    const displayed = {
        reports: [{ artifact: "report", file: "summary.md", content: "visible content" }],
    };
    const state = {
        summary: { "7#2": { reports: [{ artifact: "report", file: "summary.md", content: "stale cache" }] } },
        displayedSummary: { key: "7#2", entry: displayed },
    };
    const summaryKey = (run) => `${run.databaseId}#${run.attempt}`;
    const summaryForRun = vm.runInNewContext(
        `${source}\nsummaryForRun`,
        { state, summaryKey },
    );
    assert.equal(summaryForRun({ databaseId: 7, attempt: 2 }).reports[0].content, "visible content");
    assert.match(html, /const runSummary = summaryForRun\(state\.drawerData\)/);
});

test("drawer re-renders restore the focused stable control", () => {
    const source = extractFunction("captureDrawerFocus", "async function refreshDrawer");
    const active = { id: "closeDrawer", hasAttribute: () => false };
    const drawer = { contains: (element) => element === active };
    const restored = [];
    const context = vm.createContext({
        document: { activeElement: active },
        $: (selector) => selector === "#drawer"
            ? drawer
            : { focus: () => restored.push(selector) },
        CSS: { escape: (value) => value },
    });
    vm.runInContext(`${source}\nglobalThis.restoreForTest=restoreDrawerFocus;\nglobalThis.captureForTest=captureDrawerFocus;`, context);
    const focus = context.captureForTest();
    assert.deepEqual(JSON.parse(JSON.stringify(focus)), { kind: "id", value: "closeDrawer" });
    context.restoreForTest(focus);
    assert.deepEqual(restored, ["#closeDrawer"]);
});

test("opening another run clears stale drawer detail immediately", () => {
    assert.match(html, /state\.drawerRun = id; state\.drawerData = null;/);
});

test("closing the drawer restores replacement run rows or a focusable fallback", () => {
    const source = extractFunction("restoreOpenerFocus", "function captureDrawerFocus");
    const replacement = { focus: (options) => replacement.options = options };
    const fallback = { focus: () => {} };
    const opened = {
        dataset: { run: "42" },
        isConnected: false,
        focus: () => assert.fail("detached opener should not receive focus"),
    };
    const context = vm.createContext({
        $: (selector) => selector === '[data-run="42"]' ? replacement : fallback,
        CSS: { escape: (value) => value },
    });
    const restore = vm.runInContext(`${source}\nrestoreOpenerFocus`, context);
    restore(opened);
    assert.deepEqual(JSON.parse(JSON.stringify(replacement.options)), { preventScroll: true });

    const disconnected = { dataset: { run: "43" }, isConnected: false };
    const focused = [];
    const fallbackContext = vm.createContext({
        $: (selector) => selector === '[data-run="43"]' ? null : { focus: () => focused.push(selector) },
        CSS: { escape: (value) => value },
    });
    vm.runInContext(source, fallbackContext);
    fallbackContext.restoreOpenerFocus(disconnected);
    assert.deepEqual(focused, [".run[tabindex]"]);
});

test("retained panels do not reload a stale token URL after provider restart", () => {
    assert.doesNotMatch(html, /location\.reload\(\)/);
    assert.match(html, /fetch\("\/reauth", \{ headers: \{ "x-canvas-token": TOKEN/);
    assert.match(html, /location\.replace\(body\.url\)/);
    assert.match(html, /detectProviderReload/);
});

