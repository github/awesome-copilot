import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import vm from "node:vm";
import { startBoardServer as startExternalServer } from "../../../../extensions/external-plugin-review-board/lib/server.mjs";
import { startBoardServer as startSharedServer } from "../../../../extensions/open-pr-board/lib/server.mjs";

const source = await readFile(new URL("../../../../extensions/shared/review-markdown.js", import.meta.url), "utf8");

class Element {
    constructor(tag) {
        this.tag = tag;
        this.children = [];
        this.text = "";
    }

    set textContent(value) {
        this.text = String(value);
        this.children = [];
    }

    get textContent() {
        return this.text + this.children.map((child) => child.textContent).join("");
    }

    append(...children) {
        this.children.push(...children);
    }
}

function render(text) {
    const document = {
        createElement: (tag) => new Element(tag),
        createTextNode: (text) => Object.assign(new Element("#text"), { textContent: text }),
    };
    const context = vm.createContext({ document, URL });
    vm.runInContext(source, context);
    return context.renderReviewMarkdown(text);
}

function find(node, tag) {
    return [node, ...node.children.flatMap((child) => find(child, tag))].filter((child) => child.tag === tag);
}

test("review Markdown renders headings, lists, emphasis, links, tables and code", () => {
    const node = render([
        "## Findings",
        "- **Useful** [source](https://example.com/a_(b))",
        "- [x] Reviewed",
        "",
        "| Check | Result |",
        "| --- | --- |",
        "| `mcp.json` | *present* |",
        "",
        "```js",
        "<not-html>",
        "```",
        "",
        "> See https://example.com/docs.",
    ].join("\n"));
    for (const tag of ["h2", "ul", "strong", "a", "input", "table", "th", "td", "code", "em", "pre", "blockquote"]) {
        assert.ok(find(node, tag).length, `expected ${tag}`);
    }
    assert.equal(find(node, "a")[0].href, "https://example.com/a_(b)");
    assert.equal(find(node, "a")[0].rel, "noopener noreferrer");
    assert.equal(find(node, "a")[0].target, "_blank");
    assert.equal(find(node, "input")[0].disabled, true);
    assert.equal(find(node, "input")[0].checked, true);
    assert.equal(find(node, "pre")[0].textContent, "<not-html>");
});

test("bare links exclude surrounding punctuation but retain balanced URL parentheses", () => {
    const node = render("See (https://example.com/source), https://example.com/a_(b)), and <https://example.com/a.)>.");
    const links = find(node, "a");
    assert.deepEqual(links.map((link) => link.href), [
        "https://example.com/source",
        "https://example.com/a_(b)",
        "https://example.com/a.)",
    ]);
    assert.equal(node.textContent, "See (https://example.com/source), https://example.com/a_(b)), and https://example.com/a.).");
});

test("untrusted review content cannot inject HTML, unsafe links, images or nested links", () => {
    const node = render([
        '<script>alert(1)</script><img src="https://tracker.test/pixel">',
        "[bad](javascript:alert(1)) ![tracking](https://tracker.test/pixel)",
        "[https://example.com](https://example.org)",
        "[relative](/local)",
    ].join("\n"));
    assert.equal(find(node, "script").length, 0);
    assert.equal(find(node, "img").length, 0);
    assert.match(node.textContent, /<script>alert\(1\)<\/script>/);
    assert.match(node.textContent, /bad tracking/);
    const links = find(node, "a");
    assert.equal(links.length, 1, "only the explicit HTTPS link is active");
    assert.ok(links.every((link) => /^https?:/.test(link.href)));
    assert.ok(links.every((link) => find(link, "a").length === 1), "links do not nest");
});

for (const [board, startServer] of [
    ["external-plugin-review-board", startExternalServer],
    ["open-pr-board", startSharedServer],
    ["external-plugin-rereview-board", startSharedServer],
    ["duplicate-review-board", startSharedServer],
    ["resource-staleness-board", startSharedServer],
]) {
    test(`${board} serves the shared renderer and stylesheet under its own CSP`, async (t) => {
        const publicDir = fileURLToPath(new URL(`../../../../extensions/${board}/public/`, import.meta.url));
        const server = await startServer({
            publicDir,
            api: { snapshot: () => ({}), subscribe: () => () => {}, routes: {} },
        });
        t.after(() => server.close());
        const page = await fetch(server.url);
        const html = await page.text();
        assert.match(page.headers.get("content-security-policy"), /script-src 'self'/);
        assert.ok(html.indexOf('src="/review-markdown.js"') < html.indexOf('src="/app.js"'));
        const script = await fetch(`${server.url}review-markdown.js`);
        assert.equal(script.status, 200);
        assert.match(await script.text(), /function renderReviewMarkdown/);
        const stylesheet = await fetch(`${server.url}review-markdown.css`);
        assert.equal(stylesheet.status, 200);
        assert.match(await stylesheet.text(), /\.review-markdown/);
    });
}
