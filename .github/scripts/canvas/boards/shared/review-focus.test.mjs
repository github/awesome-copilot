import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { test } from "node:test";
import { startBoardServer as startSharedServer } from "../../../../extensions/open-pr-board/lib/server.mjs";
import { startBoardServer as startExternalServer } from "../../../../extensions/external-plugin-review-board/lib/server.mjs";

const extension = (path) => new URL(`../../../../extensions/${path}`, import.meta.url);
const focusSource = await readFile(extension("shared/review-focus.js"), "utf8");
const markdownSource = await readFile(extension("shared/review-markdown.js"), "utf8");

function fixture() {
    let document;
    class Element {
        constructor(tag) {
            this.tag = tag;
            this.children = [];
            this.attributes = {};
        }
        append(...nodes) {
            for (const node of nodes) {
                node.parent = this;
                this.children.push(node);
            }
        }
        replaceChildren(...nodes) {
            if (this.contains(document.activeElement)) document.activeElement = document.body;
            for (const node of this.children) node.parent = null;
            this.children = [];
            this.append(...nodes);
        }
        set textContent(value) { this.replaceChildren(); this.text = value; }
        get textContent() { return this.text ?? this.children.map((node) => node.textContent).join(""); }
        setAttribute(name, value) { this.attributes[name] = value; }
        getAttribute(name) { return this.attributes[name]; }
        contains(node) { return this === node || this.children.some((child) => child.contains(node)); }
        querySelectorAll(selector) {
            return this.children.flatMap((child) => {
                const matches = selector === ".review-markdown" ? child.className === "review-markdown" : child.tag === selector;
                return [...(matches ? [child] : []), ...child.querySelectorAll(selector)];
            });
        }
        querySelector(selector) { return this.querySelectorAll(selector)[0] ?? null; }
        get innerHTML() {
            return JSON.stringify(this.children.map((node) => [
                node.tag, node.className, node.href, node.textContent, node.innerHTML,
            ]));
        }
        focus(options) { document.activeElement = this; this.focusOptions = options; }
    }
    document = {
        createElement: (tag) => new Element(tag),
        createTextNode: (text) => Object.assign(new Element("#text"), { text }),
    };
    document.body = new Element("body");
    document.activeElement = document.body;
    const panel = new Element("div");
    const context = vm.createContext({ document, URL });
    vm.runInContext(`${markdownSource}\n${focusSource}`, context);
    const text = "[same](https://example.com/one) and [same](https://example.com/two)";
    function render(value = text, key = "item-1") {
        return context.withReviewFocus(panel, key, () => {
            panel.replaceChildren(context.renderReviewMarkdown(value));
        });
    }
    render();
    return { document, panel, context, render, text };
}

test("unchanged review refresh restores the exact focused link without scrolling", () => {
    const { document, panel, render } = fixture();
    const previous = panel.querySelectorAll("a")[1];
    previous.focus();
    render();
    const replacement = panel.querySelectorAll("a")[1];
    assert.notEqual(replacement, previous);
    assert.equal(document.activeElement, replacement);
    assert.equal(replacement.href, "https://example.com/two");
    assert.equal(replacement.focusOptions.preventScroll, true);
});

for (const [name, change] of [
    ["changed review", (text) => `${text}\n\nNew findings.`],
    ["changed destination", (text) => text.replace("/two", "/different")],
    ["removed review", () => ""],
]) {
    test(`${name} does not restore stale evidence focus`, () => {
        const { document, panel, render, text } = fixture();
        panel.querySelectorAll("a")[1].focus();
        render(change(text));
        assert.equal(document.activeElement, document.body);
    });
}

test("switching items with identical evidence does not move focus into the new review", () => {
    const { document, panel, render, text } = fixture();
    panel.querySelectorAll("a")[0].focus();
    render(text, "item-2");
    assert.equal(document.activeElement, document.body);
});

test("refreshing review evidence does not steal focus outside the panel", () => {
    const { document, render } = fixture();
    const search = document.createElement("input");
    search.focus();
    render();
    assert.equal(document.activeElement, search);
});

test("multiple Markdown fields restore focus within the original unchanged field", () => {
    const { context, document, panel, text } = fixture();
    const render = (summary) => context.withReviewFocus(panel, "item-1", () => {
        panel.replaceChildren(context.renderReviewMarkdown(summary), context.renderReviewMarkdown(text));
    });
    render("First summary");
    panel.querySelectorAll("a")[1].focus();
    render("Updated summary");
    assert.equal(document.activeElement, panel.querySelectorAll("a")[1]);
});

for (const [board, functionName, contentName, startServer] of [
    ["open-pr-board", "renderDrawerBody", "renderDrawerBodyContent", startSharedServer],
    ["external-plugin-review-board", "renderTab", "renderTabContent", startExternalServer],
    ["external-plugin-rereview-board", "renderLive", "renderLiveContent", startSharedServer],
    ["duplicate-review-board", "refreshReview", "refreshReviewContent", startSharedServer],
    ["resource-staleness-board", "renderDetail", "renderDetailContent", startSharedServer],
]) {
    test(`${board} restores focus through its review render entry point`, async () => {
        const { context, document, panel, text } = fixture();
        const source = await readFile(extension(`${board}/public/app.js`), "utf8");
        const start = source.indexOf(`function ${functionName}(`);
        const end = source.indexOf("\nfunction ", start + 1);
        const item = { id: "one", number: 1 };
        Object.assign(context, {
            el: { drawerBody: panel }, ui: { drawerBody: panel },
            $: () => panel, board: { selected: 10 }, selected: item.id,
            currentItem: () => item, current: () => item,
        });
        context[contentName] = () => panel.replaceChildren(context.renderReviewMarkdown(text));
        vm.runInContext(source.slice(start, end), context);
        context[functionName](item);
        panel.querySelectorAll("a")[1].focus();
        context[functionName](item);
        assert.equal(document.activeElement, panel.querySelectorAll("a")[1]);
        item.id = "two";
        item.number = 2;
        context.selected = item.id;
        context[functionName](item);
        assert.equal(document.activeElement, document.body, "new item cannot inherit evidence focus");
    });

    test(`${board} serves and loads the focus helper before its application`, async (t) => {
        const server = await startServer({
            publicDir: fileURLToPath(extension(`${board}/public/`)),
            api: { snapshot: () => ({}), subscribe: () => () => {}, routes: {} },
        });
        t.after(() => server.close());
        const page = await fetch(server.url);
        const html = await page.text();
        assert.match(page.headers.get("content-security-policy"), /script-src 'self'/);
        assert.ok(html.indexOf('src="/review-focus.js"') >= 0);
        assert.ok(html.indexOf('src="/review-focus.js"') < html.indexOf('src="/app.js"'));
        const helper = await fetch(`${server.url}review-focus.js`);
        assert.equal(helper.status, 200);
        assert.match(helper.headers.get("content-type"), /javascript/);
        assert.equal(await helper.text(), focusSource);
    });
}

test("review link styles prefer board blue then the host theme token", async () => {
    const css = await readFile(extension("shared/review-markdown.css"), "utf8");
    assert.match(css, /\.review-markdown a\s*\{\s*color:\s*var\(--blue,\s*var\(--true-color-blue,\s*#0969da\)\);/);
    for (const board of ["duplicate-review-board", "resource-staleness-board"]) {
        const styles = await readFile(extension(`${board}/public/styles.css`), "utf8");
        assert.match(styles, /--true-color-blue/);
    }
});

test("review quotes fall back to the host muted token", async () => {
    const css = await readFile(extension("shared/review-markdown.css"), "utf8");
    assert.match(css, /\.review-markdown blockquote\s*\{[^}]*color:\s*var\(--muted,\s*var\(--text-color-muted,\s*#57606a\)\);/);
});

test("duplicate review errors keep plain-text line breaks", async () => {
    const html = await readFile(extension("duplicate-review-board/public/index.html"), "utf8");
    assert.match(html, /<div id="review-result" class="prewrap"><\/div>/);
});
