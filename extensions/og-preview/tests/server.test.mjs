import assert from "node:assert/strict";
import { test, before, after } from "node:test";
import { registerHooks } from "node:module";
import http, { createServer } from "node:http";
import dns from "node:dns/promises";
import { EventEmitter } from "node:events";
import { once } from "node:events";
import { createHash } from "node:crypto";
import vm from "node:vm";
import { registration, messages } from "./fixtures/sdk.mjs";

const hooks = registerHooks({
    resolve(specifier, context, nextResolve) {
        if (specifier === "@github/copilot-sdk/extension") {
            return { url: new URL("./fixtures/sdk.mjs", import.meta.url).href, shortCircuit: true };
        }
        return nextResolve(specifier, context);
    },
});
await import("../extension.mjs");
hooks.deregister();

let target;
let targetUrl;
let canvas;
let canvasUrl;
let key;
let hits = 0;
before(async () => {
    target = createServer((req, res) => {
        hits++;
        res.setHeader("Content-Type", "text/html");
        if (req.url === "/bad-type") {
            res.setHeader("Content-Type", "application/private-path-sentinel");
        }
        if (req.url === "/redirect") {
            res.writeHead(302, { Location: "http://127.0.0.1:1/" });
            res.end();
            return;
        }
        res.end(`<!doctype html><head><title>Local preview</title>
<SCRIPT data-note=">" TYPE="module">import "/module.js";</SCRIPT >
<script type="module">import "/end-attributes.js";</script\t\n bar=">">
<script type="module">import "/end-slash.js";</script/>
<script src="/external.js">leave classic alone</script>
<script>const classic = "/plain.js";</script></head><body>Hello</body>`);
    });
    target.listen(0, "127.0.0.1");
    await once(target, "listening");
    targetUrl = `http://127.0.0.1:${target.address().port}`;
    canvas = registration.canvases[0];
    const opened = await canvas.open({ instanceId: "test", input: { url: targetUrl } });
    canvasUrl = new URL(opened.url);
    key = new URLSearchParams(canvasUrl.hash.slice(1)).get("key");
});
after(async () => {
    await canvas.onClose({ instanceId: "test" });
    await new Promise((resolve) => target.close(resolve));
});
// Acts like the UI: browse navigations carry the latest selection generation
// the metadata API reported.
let selectGen = "";
const realFetch = globalThis.fetch;
globalThis.fetch = async (...args) => {
    const res = await realFetch(...args);
    const gen = res.headers.get("x-og-select-gen");
    if (gen) selectGen = gen;
    return res;
};
function api(path) {
    const url = new URL(path, canvasUrl);
    url.searchParams.set("key", key);
    if (url.pathname === "/api/proxy" && !url.searchParams.has("gen")) url.searchParams.set("gen", selectGen);
    return url;
}
async function browse() {
    const res = await fetch(api("/api/proxy?u=" + encodeURIComponent(targetUrl)));
    return res.text();
}
function resourceUrl(html) {
    const value = html.match(/http:\/\/127\.0\.0\.1:\d+\/browse\/[a-f0-9]+\/api\/proxy\/http\/[^" ]+\/external\.js/);
    assert.ok(value, "resource URL has a browse-only capability");
    return new URL(value[0]);
}

test("requires the private outer-UI capability on API routes and SSE", async () => {
    const beforeHits = hits;
    for (const path of ["/api/fetch?select=1&u=" + encodeURIComponent(targetUrl), "/events", "/api/proxy?u=" + encodeURIComponent(targetUrl)]) {
        const response = await fetch(new URL(path, canvasUrl));
        assert.equal(response.status, 403);
    }
    assert.equal(hits, beforeHits);
});

test("allows explicitly selected localhost metadata and same-origin resources", async () => {
    const res = await fetch(api("/api/fetch?u=" + encodeURIComponent(targetUrl)));
    assert.equal(res.status, 200);
    assert.equal((await res.json()).resolved.title, "Local preview");
    const html = await browse();
    const resource = resourceUrl(html);
    assert.equal((await fetch(resource)).status, 200);
    assert.ok(!html.includes(key), "privileged token never enters fetched HTML");
});

test("rewrites mixed-case inline modules with quoted delimiters and closing whitespace", async () => {
    const html = await browse();
    assert.match(html, /import "http:\/\/127\.0\.0\.1:\d+\/browse\/[a-f0-9]+\/api\/proxy\/http\/127\.0\.0\.1:\d+\/module\.js"/);
    assert.match(html, /const classic = "\/plain\.js"/);
    assert.match(html, /import "http:\/\/127\.0\.0\.1:\d+\/browse\/[a-f0-9]+\/api\/proxy\/http\/127\.0\.0\.1:\d+\/end-attributes\.js"/);
    assert.match(html, /import "http:\/\/127\.0\.0\.1:\d+\/browse\/[a-f0-9]+\/api\/proxy\/http\/127\.0\.0\.1:\d+\/end-slash\.js"/);
});

test("browse capability cannot authorize origins, send actions, or read events", async () => {
    const resource = resourceUrl(await browse());
    const prefix = resource.pathname.slice(0, resource.pathname.indexOf("/api/proxy"));
    const beforeMessages = messages.length;
    for (const path of ["/api/fetch?select=1&u=http://127.0.0.1:1", "/api/open-session", "/events"]) {
        const res = await fetch(new URL(prefix + path, canvasUrl));
        assert.equal(res.status, 403);
    }
    const res = await fetch(api("/api/create-issue"), {
        method: "POST",
        body: '{"repo":"microsoft/aspire.dev","prompt":"test"}',
    });
    assert.equal(res.status, 200);
    assert.equal(messages.length, beforeMessages + 1);
});

test("revokes old browse capabilities when the outer UI explicitly selects a target", async () => {
    const oldResource = resourceUrl(await browse());
    const res = await fetch(api("/api/fetch?select=1&silent=1&u=" + encodeURIComponent(targetUrl)));
    assert.equal((await res.json()).resolved.title, "Local preview");
    assert.equal((await fetch(oldResource)).status, 403);
    assert.equal((await fetch(resourceUrl(await browse()))).status, 200);
});

for (const route of ["document", "resource"]) {
    test(`in-flight ${route} responses retain their revoked browse capability`, async () => {
        const html = '<!doctype html><title>Delayed preview</title><script src="/external.js"></script>';
        const started = Promise.withResolvers();
        let heldResponse;
        let pending;
        const delayedTarget = createServer((req, res) => {
            res.setHeader("Content-Type", "text/html");
            if (req.url === "/delayed") {
                heldResponse = res;
                started.resolve();
                return;
            }
            res.end(html);
        });
        delayedTarget.listen(0, "127.0.0.1");
        await once(delayedTarget, "listening");
        const origin = `http://127.0.0.1:${delayedTarget.address().port}`;
        try {
            const selection = await fetch(api("/api/fetch?select=1&silent=1&u=" + encodeURIComponent(origin)));
            assert.equal((await selection.json()).resolved.title, "Delayed preview");
            const initial = await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)));
            const oldResource = resourceUrl(await initial.text());
            const delayedUrl = route === "document"
                ? api("/api/proxy?u=" + encodeURIComponent(origin + "/delayed"))
                : new URL(oldResource.href.replace("/external.js", "/delayed"));
            pending = fetch(delayedUrl, { signal: AbortSignal.timeout(5000) }).then((res) => res.text());
            await Promise.race([
                started.promise,
                pending.then(() => assert.fail("The upstream response must remain in flight.")),
            ]);

            const reselection = await fetch(api("/api/fetch?select=1&silent=1&u=" + encodeURIComponent(targetUrl)));
            assert.equal((await reselection.json()).resolved.title, "Local preview");
            const currentResource = resourceUrl(await browse());
            heldResponse.end(html);
            const delayedHtml = await pending;
            assert.equal((await fetch(resourceUrl(delayedHtml))).status, 403, "issued under the revoked selection");
            const currentPrefix = currentResource.pathname.split("/api/proxy")[0];
            assert.ok(!delayedHtml.includes(currentPrefix), "old content never receives the new capability");
            assert.equal((await fetch(oldResource)).status, 403);
            assert.equal((await fetch(currentResource)).status, 200);
        } finally {
            heldResponse?.end();
            if (pending) await Promise.allSettled([pending]);
            delayedTarget.closeAllConnections();
            await new Promise((resolve) => delayedTarget.close(resolve));
        }
    });
}

test("showing a public page drops local access until the user selects again", async (t) => {
    const lookup = dns.lookup;
    t.mock.method(dns, "lookup", (host, ...rest) =>
        host === "public.test" ? Promise.resolve([{ address: "8.8.8.8", family: 4 }]) : lookup(host, ...rest),
    );
    const request = http.request;
    t.mock.method(http, "request", (url, options, receive) => {
        if (url.hostname !== "public.test") return request(url, options, receive);
        const req = new EventEmitter();
        req.destroy = () => {};
        req.end = () => {
            const res = new EventEmitter();
            res.statusCode = 200;
            res.headers = { "content-type": "text/html" };
            res.destroy = () => {};
            receive(res);
            queueMicrotask(() => {
                res.emit("data", Buffer.from("<!doctype html><title>Public</title>"));
                res.emit("end");
            });
        };
        return req;
    });
    const select = await fetch(api("/api/fetch?select=1&silent=1&u=" + encodeURIComponent(targetUrl)));
    assert.equal((await select.json()).resolved.title, "Local preview");
    const localResource = resourceUrl(await browse());

    const publicDoc = await fetch(api("/api/proxy?u=" + encodeURIComponent("http://public.test/")));
    assert.match(await publicDoc.text(), /<title>Public<\/title>/);

    const beforeHits = hits;
    const metadata = await fetch(api("/api/fetch?silent=1&u=" + encodeURIComponent(targetUrl)));
    assert.ok((await metadata.json()).error, "metadata for the local origin is refused");
    assert.equal((await fetch(api("/api/img?u=" + encodeURIComponent(targetUrl)))).status, 502);
    assert.match(await browse(), /selected-origin access/);
    assert.equal((await fetch(localResource)).status, 403, "the local browse capability is revoked");
    assert.equal(hits, beforeHits);

    const reselect = await fetch(api("/api/fetch?select=1&silent=1&u=" + encodeURIComponent(targetUrl)));
    assert.equal((await reselect.json()).resolved.title, "Local preview");
});

test("returns fixed errors without paths, exception messages, or stack details", async () => {
    const secret = "stack-path-sentinel";
    for (const path of ["/api/fetch", "/api/raw", "/api/agent-readiness"]) {
        const res = await fetch(api(`${path}?u=${encodeURIComponent("file:///" + secret)}`));
        const body = await res.text();
        assert.ok(!body.includes(secret));
        assert.match(body, /error/);
    }
    const res = await fetch(api("/api/proxy?u=" + encodeURIComponent(targetUrl + "/redirect")));
    const html = await res.text();
    assert.match(html, /selected-origin access/);
    assert.ok(!html.includes("Error:") && !html.includes(" at "));
    const badType = await fetch(api("/api/fetch?u=" + encodeURIComponent(targetUrl + "/bad-type")));
    const error = await badType.json();
    assert.ok(error.error);
    assert.ok(!error.error.includes("private-path-sentinel"));
});

test("rejects unrelated loopback origins for all fetch surfaces", async () => {
    const url = encodeURIComponent("http://127.0.0.1:1/");
    for (const path of ["/api/fetch", "/api/raw", "/api/img"]) {
        const res = await fetch(api(`${path}?u=${url}`));
        if (path === "/api/img") assert.equal(res.status, 502);
        else assert.match(await res.text(), /error/);
    }
    const resource = resourceUrl(await browse());
    resource.pathname = resource.pathname.replace(/\/http\/.*$/, "/http/127.0.0.1:1/");
    assert.equal((await fetch(resource)).status, 502);
});

test("an oversized HTML page still loads metadata and the browse document", async () => {
    const oversized = 7 * 1024 * 1024; // over the 6 MiB metadata and resource cap
    const beyondBrowse = 17 * 1024 * 1024; // over the 16 MiB browse document cap
    const head =
        '<!doctype html><head><title>Huge page</title><meta property="og:image" content="/huge.png">' +
        '<script src="/external.js"></script></head><body>';
    const page = (size) =>
        Buffer.concat([Buffer.from(head), Buffer.alloc(size, "<p>filler</p>"), Buffer.from('<footer id="tail">end</footer></body>')]);
    const document = page(oversized);
    const unbounded = page(beyondBrowse);
    const hugeTarget = createServer((req, res) => {
        const isHtml = req.url === "/" || req.url === "/unbounded";
        res.setHeader("Content-Type", isHtml ? "text/html" : req.url === "/big.pdf" ? "application/pdf" : "text/javascript");
        if (req.url === "/") return res.end(document);
        if (req.url === "/unbounded") return res.end(unbounded);
        res.end(Buffer.alloc(req.url === "/big.pdf" ? beyondBrowse : oversized, "x"));
    });
    hugeTarget.listen(0, "127.0.0.1");
    await once(hugeTarget, "listening");
    const origin = `http://127.0.0.1:${hugeTarget.address().port}`;
    try {
        const selection = await fetch(api("/api/fetch?select=1&silent=1&u=" + encodeURIComponent(origin)));
        const metadata = await selection.json();
        assert.equal(metadata.resolved.title, "Huge page");
        assert.equal(metadata.resolved.image, `${origin}/huge.png`);
        assert.equal(metadata.truncated, true);

        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)))).text();
        assert.match(html, /<title>Huge page<\/title>/);
        assert.match(html, /<footer id="tail">/, "a document under the browse cap is served whole");
        assert.doesNotMatch(html, /Couldn't load this page/);

        const cut = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(`${origin}/unbounded`)))).text();
        assert.match(cut, /<title>Huge page<\/title>/);
        assert.doesNotMatch(cut, /<footer id="tail">/, "a document over the browse cap is cut, not rejected");
        assert.doesNotMatch(cut, /Couldn't load this page/);

        const script = new URL(resourceUrl(html).href.replace("/external.js", "/big.js"));
        assert.equal((await fetch(script)).status, 502, "oversized subresources are rejected, not truncated");
        const pdf = await fetch(api("/api/proxy?u=" + encodeURIComponent(`${origin}/big.pdf`)));
        assert.match(await pdf.text(), /Couldn't load this page/, "an oversized non-HTML document is not served cut off");
    } finally {
        await fetch(api("/api/fetch?select=1&silent=1&u=" + encodeURIComponent(targetUrl)));
        hugeTarget.closeAllConnections();
        await new Promise((resolve) => hugeTarget.close(resolve));
    }
});

test("standalone get_metadata action explicitly authorizes localhost", async () => {
    const action = canvas.actions.find((action) => action.name === "get_metadata");
    const result = await action.handler({ input: { url: targetUrl } });
    assert.equal(result.resolved.title, "Local preview");
    const named = await action.handler({ input: { url: targetUrl.replace("127.0.0.1", "localhost") } });
    assert.equal(named.resolved.title, "Local preview");
});

test("/api/fetch reports the HTTP details and SEO signals the prompt payload needs", async () => {
    const res = await fetch(api("/api/fetch?u=" + encodeURIComponent(targetUrl)));
    const data = await res.json();
    assert.equal(data.http.inputUrl, `${targetUrl}/`);
    assert.equal(data.http.status, 200);
    assert.match(data.http.contentType, /^text\/html/);
    assert.deepEqual(data.http.headers, {});
    assert.deepEqual([data.canonical, data.lang, data.h1, data.alternates, data.structuredData, data.capped], ["", "", [], [], [], []]);
});

test("serves the shared prompt builder to the UI without the private key", async () => {
    const res = await fetch(new URL("/build-prompt.mjs", canvasUrl));
    assert.equal(res.status, 200);
    assert.match(res.headers.get("content-type"), /^text\/javascript/);
    const body = await res.text();
    assert.match(body, /export function composePrompt/);
    assert.ok(!/^import /m.test(body), "no Node imports, so a browser can load it");
});

async function withSeoPage(run) {
    const server = createServer((req, res) => {
        if (req.url === "/old") {
            res.writeHead(301, { Location: "/landed" });
            return res.end();
        }
        res.setHeader("Content-Type", "text/html; charset=utf-8");
        res.setHeader("X-Robots-Tag", "noindex");
        res.setHeader("Content-Language", "en");
        res.end(`<!doctype html><html lang="en"><head><title>SEO page</title>
<meta name="description" content="A page about SEO"><link rel="canonical" href="/canonical">
</head><body><h1>Heading</h1></body></html>`);
    });
    server.listen(0, "127.0.0.1");
    await once(server, "listening");
    try {
        await run(`http://127.0.0.1:${server.address().port}`);
    } finally {
        server.closeAllConnections();
        await new Promise((resolve) => server.close(resolve));
    }
}

test("get_prompt returns a composed prompt and the full JSON payload", async () => {
    const action = canvas.actions.find((action) => action.name === "get_prompt");
    await withSeoPage(async (origin) => {
        const result = await action.handler({ input: { url: origin, includeAgentReadiness: false } });
        assert.equal(result.url, `${origin}/`);
        assert.deepEqual(result.modules, ["audit", "fix-tags"]);
        const { payload } = result;
        assert.equal(payload.url.canonical, `${origin}/canonical`);
        assert.equal(payload.http.status, 200);
        assert.equal(payload.http.headers["x-robots-tag"], "noindex");
        assert.equal(payload.http.headers["content-language"], "en");
        assert.equal(payload.seo.robots.xRobotsTag, "noindex");
        assert.equal(payload.seo.title.value, "SEO page");
        assert.equal(payload.seo.description.value, "A page about SEO");
        assert.equal(payload.seo.lang, "en");
        assert.deepEqual(payload.seo.h1, ["Heading"]);
        assert.equal(payload.agentReadiness, null);
        assert.ok(result.prompt.includes(`Page: ${origin}/`));
        assert.ok(result.prompt.includes("## Page data"));
    });
});

test("get_prompt names a redirect target only inside the page data", async () => {
    const action = canvas.actions.find((action) => action.name === "get_prompt");
    await withSeoPage(async (origin) => {
        const result = await action.handler({ input: { url: `${origin}/old`, includeAgentReadiness: false } });
        assert.equal(result.url, `${origin}/landed`);
        assert.equal(result.payload.url.final, `${origin}/landed`);
        assert.equal(result.payload.url.redirected, true);
        const instructions = result.prompt.slice(0, result.prompt.indexOf("## Page data"));
        assert.ok(instructions.includes(`Page: ${origin}/old\n`));
        assert.ok(!instructions.includes("/landed"));
    });
});

test("get_prompt returns the full final URL even when the payload clips it", async () => {
    const action = canvas.actions.find((action) => action.name === "get_prompt");
    await withSeoPage(async (origin) => {
        const url = `${origin}/?q=${"a".repeat(1200)}`;
        const result = await action.handler({ input: { url, includeAgentReadiness: false } });
        assert.equal(result.url, url);
        assert.ok(result.payload.url.final.endsWith("…"));
    });
});

test("get_prompt composes only the requested modules and instructions", async () => {
    const action = canvas.actions.find((action) => action.name === "get_prompt");
    await withSeoPage(async (origin) => {
        const result = await action.handler({
            input: { url: origin, modules: ["verify", "copy"], instructions: "Be terse.", includeAgentReadiness: false },
        });
        assert.deepEqual(result.modules, ["copy", "verify"]);
        assert.match(
            result.prompt,
            /1\. \*\*Rewrite the title and description\.\*\*[\s\S]*2\. \*\*Verify the result\.\*\*/,
        );
        assert.ok(result.prompt.includes("## Additional instructions from the user\nBe terse."));
        assert.ok(!result.prompt.includes("Audit"));
    });
});

test("get_prompt rejects bad input before fetching anything", async () => {
    const action = canvas.actions.find((action) => action.name === "get_prompt");
    const beforeHits = hits;
    const inputs = [
        {},
        { url: targetUrl, modules: ["nope"] },
        { url: targetUrl, modules: "audit" },
        { url: targetUrl, instructions: "x".repeat(8001) },
        { url: targetUrl, instructions: 5 },
    ];
    for (const input of inputs) {
        await assert.rejects(action.handler({ input }), (error) => error.code === "invalid_input");
    }
    await assert.rejects(
        action.handler({ input: { url: targetUrl, modules: ["nope"] } }),
        /Unknown prompt module\(s\): nope\. Valid modules: audit,/,
    );
    assert.equal(hits, beforeHits);
});

async function withTarget(handler, run) {
    const server = createServer(handler);
    server.listen(0, "127.0.0.1");
    await once(server, "listening");
    const origin = `http://127.0.0.1:${server.address().port}`;
    try {
        const selection = await fetch(api("/api/fetch?select=1&silent=1&u=" + encodeURIComponent(origin)));
        await selection.json();
        await run(origin);
    } finally {
        await (await fetch(api("/api/fetch?select=1&silent=1&u=" + encodeURIComponent(targetUrl)))).json();
        server.closeAllConnections();
        await new Promise((resolve) => server.close(resolve));
    }
}

test("browse rewriting honors the document base, decoded attributes, and exact head tags", async () => {
    const page = `<!doctype html><html><header><base href="/app/">
<script src="main.js?a=1&amp;b=2"></script>
<img src="logo.png" srcset="small.png 1x, big.png 2x" style="background:url(bg.png)">
<script type="module">import "./inline.js";</script>
<script type="importmap">{"imports":{"lib":"./vendor/lib.js"},"integrity":{"./vendor/lib.js":"sha256-AAAA"}}</script>
<meta http-equiv="refresh" content="0;url=http://127.0.0.1:1/"></header></html>`;
    await withTarget((req, res) => res.end(page), async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin + "/page")))).text();
        const proxied = (path) => new RegExp(`/browse/[a-f0-9]{64}/api/proxy/http/127\\.0\\.0\\.1:\\d+${path.replace(/[?.]/g, "\\$&")}`);
        assert.ok(html.startsWith("<!doctype html>"), "the doctype stays first");
        assert.match(html, /^<!doctype html><meta http-equiv="Content-Security-Policy"/, "injected before any page content");
        assert.doesNotMatch(html, /<header><meta http-equiv/, "never inside <header>");
        assert.match(html, /<base href="http:\/\/127\.0\.0\.1:\d+\/app\/">/);
        assert.match(html, proxied("/app/main.js?a=1&amp;b=2"), "references are decoded once and escaped once");
        assert.doesNotMatch(html, /amp;amp;|amp%3B/);
        assert.match(html, proxied("/app/logo.png"));
        assert.match(html, proxied("/app/big.png"));
        assert.match(html, proxied("/app/bg.png"));
        assert.match(html, proxied("/app/inline.js"), "inline module relative imports are proxied");
        assert.match(html, /"lib":"http:\/\/127\.0\.0\.1:\d+\/browse\/[a-f0-9]{64}\/api\/proxy\/http\/127\.0\.0\.1:\d+\/app\/vendor\/lib\.js"/, "import map targets are proxied");
        assert.doesNotMatch(html, /"integrity"/);
        assert.doesNotMatch(html, /http-equiv="refresh"/);
        assert.match(html, /form-action 'none'/);
    });
});

test("the policy precedes page content, and the bridge reports the fetched URL", async () => {
    const page = `<!-- note --><!doctype html><script>window.early = 1</script><template><head></head></template>
<html><head><base href="/app/"><constructor></constructor></head><body>
<script type="importmap">{"imports":{"lib":"vendor/lib.js"},"scopes":{"vendor/":{"x":"y.js"}}}</script></body></html>`;
    await withTarget((req, res) => res.end(page), async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin + "/page")))).text();
        assert.doesNotMatch(html, /Couldn't load this page/, "an inherited-property tag name doesn't break the page");
        assert.ok(html.indexOf("Content-Security-Policy") < html.indexOf("window.early"), "no page script runs before the policy");
        assert.match(html, new RegExp(`var REAL="${origin}/page"`), "the bridge reports the fetched page, not its <base>");
        assert.match(html, /var HAS_BASE=true/);
        assert.match(html, /"lib":"http:[^"]+\/api\/proxy\/http\/127\.0\.0\.1:\d+\/app\/vendor\/lib\.js"/, "bare-relative addresses resolve");
        assert.match(html, /"http:[^"]+\/api\/proxy\/http\/127\.0\.0\.1:\d+\/app\/vendor\/":\{"x":"http:[^"]+\/app\/y\.js"\}/);
    });
});

test("the policy goes before live scripts after short-form comments", async () => {
    await withTarget((req, res) => res.end("<!--><!doctype html><script>window.early = 1</script>"), async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)))).text();
        assert.ok(html.indexOf("Content-Security-Policy") < html.indexOf("window.early"));
    });
});

test("iframes the tokenizer reads as text still lose srcdoc", async () => {
    const page = `<svg><title><iframe title=">" srcdoc="<script>1</script>"></iframe></title></svg><noscript><iframe srcdoc=x></iframe></noscript>`;
    await withTarget((req, res) => {
        res.setHeader("Content-Type", "text/html");
        res.end(page);
    }, async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)))).text();
        assert.doesNotMatch(html, /<iframe[^>]*\ssrcdoc=/);
        assert.match(html, /<iframe title=">" data-og-blocked-srcdoc=/);
    });
});

test("the bridge scrolls fragments in place and keeps history URLs out of native calls", async () => {
    await withTarget((req, res) => res.end("<!doctype html><title>Bridge</title>"), async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin + "/docs/page")))).text();
        const code = html.match(/<script>(\(function\(\)\{[\s\S]*?\}\)\(\);)<\/script>/)[1];
        const posted = [];
        const native = [];
        const scrolled = [];
        const listeners = {};
        const base = { href: `${origin}/docs/page`, setAttribute: (name, value) => (base[name] = value) };
        const context = {
            URL,
            URLSearchParams,
            parent: { postMessage: (message) => posted.push(message) },
            localStorage: { getItem() {} },
            sessionStorage: { getItem() {} },
            scrollTo: () => scrolled.push("top"),
            document: {
                readyState: "complete",
                baseURI: `${origin}/docs/page`,
                cookie: "",
                addEventListener: (type, listener) => (listeners[type] = listener),
                getElementById: (id) => (id === "sec" ? { scrollIntoView: () => scrolled.push(id) } : null),
                getElementsByName: () => [],
                querySelector: (sel) => (sel === "base" ? base : null),
            },
            history: {
                pushState(...args) {
                    native.push(args);
                    if (args.length > 2) throw new Error("SecurityError");
                },
                replaceState: (...args) => native.push(args),
            },
        };
        context.window = context;
        vm.runInNewContext(code, context);
        assert.equal(posted.at(-1).mode, "init");

        let prevented = false;
        const click = (href) =>
            listeners.click({
                button: 0,
                preventDefault: () => (prevented = true),
                target: { closest: () => ({ getAttribute: () => href, href: new URL(href, `${origin}/docs/page`).href, target: "" }) },
            });
        click("#sec");
        assert.ok(prevented);
        assert.deepEqual(scrolled, ["sec"]);
        assert.equal(posted.length, 1, "a fragment link is not a navigation");

        context.history.pushState({ step: 1 }, "", "next?x=1");
        assert.deepEqual(native.at(-1), [{ step: 1 }, ""], "the native call never receives the page URL");
        assert.deepEqual([posted.at(-1).url, posted.at(-1).mode], [`${origin}/docs/next?x=1`, "soft"]);
        assert.equal(base.href, `${origin}/docs/next?x=1`, "relative URLs resolve against the new route");

        prevented = false;
        click("/docs/next?x=1#sec");
        assert.ok(prevented);
        assert.deepEqual(scrolled, ["sec", "sec"], "a link to the current history URL's fragment scrolls");
    });
});

test("proxied resources keep their raw query, and modules resolve relative imports upstream", async () => {
    const seen = [];
    await withTarget((req, res) => {
        seen.push(req.url);
        if (req.url === "/old/mod.js") {
            res.writeHead(302, { Location: "/new/mod.js" });
            return res.end();
        }
        res.setHeader("Content-Type", req.url.includes(".js") ? "text/javascript" : "text/html");
        if (req.url.includes("mod.js")) return res.end(`import "./chunk.js"; import("../up.js");`);
        if (req.url.includes(".js")) return res.end("1");
        res.end(`<script src="/q.js?a=%20b&amp;c=~"></script><script type="module" src="/old/mod.js"></script>`);
    }, async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)))).text();
        const resource = (name) => html.match(new RegExp(`http://[^"]+/${name}[^"]*`))[0].replace(/&amp;/g, "&");
        assert.equal((await fetch(resource("q\\.js"))).status, 200);
        assert.ok(seen.includes("/q.js?a=%20b&c=~"), `upstream query bytes are preserved: ${seen}`);
        const module = await (await fetch(resource("old/mod\\.js"))).text();
        assert.match(module, /\/api\/proxy\/http\/127\.0\.0\.1:\d+\/new\/chunk\.js/, "resolved against the redirect target");
        assert.match(module, /\/api\/proxy\/http\/127\.0\.0\.1:\d+\/up\.js/);
    });
});

test("each framed document keeps its own integrity expectations and loads its proxied resources", async () => {
    const script = "console.log('ok');";
    const good = `sha256-${createHash("sha256").update(script).digest("base64")}`;
    await withTarget((req, res) => {
        res.setHeader("Content-Type", req.url.endsWith(".js") ? "text/javascript" : "text/html");
        if (req.url === "/shared.js") return res.end(script);
        if (req.url === "/frame.html") return res.end(`<script src="/shared.js" integrity="sha256-AAAA"></script>`);
        res.end(`<script src="/shared.js" integrity="${good}"></script><iframe src="/frame.html"></iframe>`);
    }, async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)))).text();
        const url = (doc, name) => doc.match(new RegExp(`http://[^"]+/${name}`))[0];
        const frame = await fetch(url(html, "frame\\.html"));
        const policy = frame.headers.get("content-security-policy");
        assert.match(policy, /^sandbox allow-scripts; default-src 'none'; script-src http:\/\/127\.0\.0\.1:\d+\/browse\/[a-f0-9]{64}\/api\/proxy\//);
        const frameHtml = await frame.text();
        assert.equal((await fetch(url(frameHtml, "shared\\.js"))).status, 502, "the frame's own expectation is enforced");
        assert.equal((await fetch(url(html, "shared\\.js"))).status, 200, "the frame can't replace the page's expectation");
    });
});

test("framed documents keep upstream error statuses, navigate within their own proxy, and lose inline documents", async () => {
    await withTarget((req, res) => {
        res.setHeader("Content-Type", "text/html");
        if (req.url === "/frame.html") {
            res.statusCode = 404;
            return res.end("<title>Missing</title>");
        }
        res.end(`<iframe src="/frame.html" srcdoc="<script>1</script>"></iframe>`);
    }, async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)))).text();
        assert.doesNotMatch(html, /<iframe[^>]*srcdoc/, "an inline frame document would inherit this capability");
        assert.match(html, /var NESTED=false/);
        assert.match(html, /frame-src http:\/\/127\.0\.0\.1:\d+\/browse\/;/, "no blob: or data: frames, which would inherit this policy");
        assert.match(html, /Object\.defineProperty\(IF,"srcdoc"/, "scripts can't create inline frame documents");
        const frame = await fetch(html.match(/http:\/\/[^"]+\/frame\.html/)[0]);
        assert.equal(frame.status, 404, "page code sees the upstream error");
        assert.match(await frame.text(), /var NESTED=true/);
    });
});

test("srcset candidates are parsed individually, fetch/XHR HTML is untouched, and GET preflights pass", async () => {
    const page = `<img srcset="/a,b.png 1x, data:image/gif;base64,AA 2x, /c.png 3x">`;
    await withTarget((req, res) => {
        res.setHeader("Content-Type", "text/html");
        res.end(req.url === "/frag.html" ? "<li>item</li>" : page);
    }, async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)))).text();
        assert.match(html, /\/api\/proxy\/http\/127\.0\.0\.1:\d+\/a,b\.png 1x, data:image\/gif;base64,AA 2x, [^"]+\/api\/proxy\/http\/127\.0\.0\.1:\d+\/c\.png 3x/);
        const fragUrl = html.match(/http:\/\/[^" ]+\/browse\/[a-f0-9]{64}\/api\/proxy/)[0] + `/http/${new URL(origin).host}/frag.html`;
        const frag = await fetch(fragUrl, { headers: { "Sec-Fetch-Dest": "empty" } });
        assert.equal(await frag.text(), "<li>item</li>");
        const preflight = await fetch(fragUrl, { method: "OPTIONS", headers: { "Access-Control-Request-Headers": "x-requested-with" } });
        assert.equal(preflight.status, 204);
        assert.equal(preflight.headers.get("access-control-allow-methods"), "GET");
        assert.equal(preflight.headers.get("access-control-allow-headers"), "x-requested-with");
        assert.equal((await fetch(fragUrl, { method: "POST" })).status, 403);
    });
});

test("rewritten module imports stay valid string literals", async () => {
    await withTarget((req, res) => {
        if (req.url === "/mod.js") {
            res.writeHead(302, { Location: "/it's/mod.js" });
            return res.end();
        }
        res.setHeader("Content-Type", req.url.endsWith(".js") ? "text/javascript" : "text/html");
        res.end(req.url.endsWith(".js") ? "import './dep.js';" : `<script type="module" src="/mod.js"></script>`);
    }, async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)))).text();
        const js = await (await fetch(html.match(/http:\/\/[^"]+\/mod\.js/)[0])).text();
        assert.match(js, /^import '[^']+\/it\\'s\/dep\.js';$/);
    });
});

test("proxied requests in flight are bounded per canvas and released when done", async () => {
    const held = [];
    await withTarget((req, res) => {
        res.setHeader("Content-Type", "text/plain");
        if (req.url.startsWith("/hold")) return held.push(res);
        res.end("ok");
    }, async (origin) => {
        const proxied = (path) => fetch(api(`/api/proxy/http/${new URL(origin).host}${path}`));
        const pending = Array.from({ length: 24 }, (_, i) => proxied(`/hold${i}`));
        while (held.length < 24) await new Promise((resolve) => setTimeout(resolve, 10));
        assert.equal((await proxied("/extra")).status, 503);
        for (const res of held) res.end("done");
        await Promise.all(pending);
        assert.equal((await proxied("/extra")).status, 200);
    });
});

test("overlapping opens share one server, and close shuts it down", async () => {
    const [first, second] = await Promise.all([
        canvas.open({ instanceId: "overlap", input: {} }),
        canvas.open({ instanceId: "overlap", input: {} }),
    ]);
    assert.equal(new URL(first.url).origin, new URL(second.url).origin);
    await canvas.onClose({ instanceId: "overlap" });
    await assert.rejects(fetch(new URL("/", first.url)));
});

test("browse navigations from an earlier selection are rejected", async () => {
    await withTarget((req, res) => res.end("<title>Now</title>"), async (origin) => {
        const stale = String(Number(selectGen) - 1);
        const res = await fetch(api("/api/proxy?gen=" + stale + "&u=" + encodeURIComponent(origin)));
        assert.equal(res.status, 409);
        assert.doesNotMatch(await res.text(), /<title>Now<\/title>/);
        assert.equal((await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)))).status, 200);
    });
});

test("a document past the rewrite limit is cut off instead of served unrewritten", async () => {
    const tags = `<img src="/a.png">`.repeat(50000) + `<iframe srcdoc="<script>1</script>"></iframe>`;
    await withTarget((req, res) => {
        res.setHeader("Content-Type", "text/html");
        res.end(tags);
    }, async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)))).text();
        assert.match(html, /<img src="[^"]+\/api\/proxy\/http\/127\.0\.0\.1:\d+\/a\.png">/, "the rewriter ran");
        assert.doesNotMatch(html, /<iframe/);
        assert.doesNotMatch(html, /<img src="\/a\.png">/);
    });
});

test("proxied URLs are bounded per reference and in total", async () => {
    const base = `/${"b".repeat(4000)}/`;
    const refs = `<img src="x.png">`.repeat(6000);
    await withTarget((req, res) => {
        res.setHeader("Content-Type", "text/html");
        res.end(`<base href="${base}"><img src="/${"y".repeat(9000)}.png">${refs}`);
    }, async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)))).text();
        assert.match(html, /<img src="\/y{9000}\.png">/, "an oversized URL is left as written");
        assert.ok(html.length < 6000 * 4200, "total expansion stays within the budget");
        assert.match(html, /<img src="x\.png">/, "references past the budget are left as written");
    });
});

test("integrity that can't be recorded fails closed, and preview images aren't cached", async () => {
    const tags = Array.from({ length: 2001 }, (_, i) => `<script src="/s${i}.js" integrity="sha256-AAAA"></script>`).join("");
    await withTarget((req, res) => {
        res.setHeader("Content-Type", req.url.endsWith(".png") ? "image/png" : "text/html");
        res.end(req.url.endsWith(".png") ? "png" : tags);
    }, async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)))).text();
        assert.match(html, /\/api\/proxy\/http\/127\.0\.0\.1:\d+\/s1999\.js/);
        assert.match(html, /<script src="\/s2000\.js" integrity="sha256-AAAA">/, "left unproxied, so the policy blocks it");
        const image = await fetch(api("/api/img?u=" + encodeURIComponent(origin + "/og.png")));
        assert.equal(image.headers.get("cache-control"), "no-store");
    });
});

test("subresource integrity is verified upstream and dropped from rewritten tags", async () => {
    const script = "console.log('ok');";
    const good = `sha256-${createHash("sha256").update(script).digest("base64")}`;
    const page = `<script src="/good.js" integrity="${good}"></script><script src="/bad.js" integrity="sha256-AAAA"></script>`;
    await withTarget((req, res) => {
        res.setHeader("Content-Type", req.url.endsWith(".js") ? "text/javascript" : "text/html");
        res.end(req.url.endsWith(".js") ? script : page);
    }, async (origin) => {
        const html = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin)))).text();
        assert.doesNotMatch(html, /integrity=/);
        const url = (name) => new URL(html.match(new RegExp(`http://[^"]+/${name}`))[0]);
        assert.equal((await fetch(url("good.js"))).status, 200);
        assert.equal((await fetch(url("bad.js"))).status, 502, "a mismatched resource is rejected");
    });
});

test("non-HTML documents are wrapped in a viewer, and proxied responses stay inert", async () => {
    await withTarget((req, res) => {
        res.setHeader("Content-Type", req.url === "/" ? "text/html" : "image/svg+xml");
        res.end(req.url === "/" ? "<title>x</title>" : "<svg xmlns='http://www.w3.org/2000/svg'><script>1</script></svg>");
    }, async (origin) => {
        const doc = await fetch(api("/api/proxy?u=" + encodeURIComponent(origin + "/a.svg")));
        assert.match(doc.headers.get("content-type"), /text\/html/);
        assert.match(doc.headers.get("x-og-browse-nonce"), /^[a-f0-9]{32}$/);
        assert.match(await doc.text(), /<img src="[^"]+\/a\.svg"/);
        const img = await fetch(api("/api/img?u=" + encodeURIComponent(origin + "/a.svg")));
        assert.equal(img.headers.get("x-content-type-options"), "nosniff");
        assert.match(img.headers.get("content-security-policy"), /^sandbox/);
        const viewerHtml = await (await fetch(api("/api/proxy?u=" + encodeURIComponent(origin + "/a.svg")))).text();
        const svg = await fetch(viewerHtml.match(/<img src="([^"]+\/a\.svg)"/)[1]);
        assert.doesNotMatch(svg.headers.get("content-security-policy"), /'self'/, "a framed SVG can't reuse its URL's capability");
    });
    const ui = await fetch(new URL("/", canvasUrl));
    const csp = ui.headers.get("content-security-policy");
    assert.match(csp, /img-src http:\/\/127\.0\.0\.1:\d+ data: blob:/);
    assert.match(csp, /connect-src http:\/\/127\.0\.0\.1:\d+(;|$)/);
    assert.match(csp, /form-action 'none'/);
});

test("an overlapping older load is reported as superseded", async () => {
    const held = Promise.withResolvers();
    let release;
    await withTarget((req, res) => {
        res.setHeader("Content-Type", "text/html");
        if (req.url === "/slow") {
            release = () => res.end("<title>Slow</title>");
            held.resolve();
            return;
        }
        res.end("<title>Fast</title>");
    }, async (origin) => {
        const slow = fetch(api("/api/fetch?silent=1&u=" + encodeURIComponent(origin + "/slow"))).then((r) => r.json());
        await held.promise;
        const fast = await (await fetch(api("/api/fetch?silent=1&u=" + encodeURIComponent(origin + "/fast")))).json();
        assert.equal(fast.resolved.title, "Fast");
        release();
        assert.equal((await slow).superseded, true);
    });
});

test("session actions send a prompt object and metadata actions report truncation", async () => {
    const before = messages.length;
    await fetch(api("/api/open-session"), { method: "POST", body: '{"repo":"octo/repo","prompt":"fix it"}' });
    assert.equal(messages.length, before + 1);
    assert.equal(typeof messages.at(-1).prompt, "string");
    assert.match(messages.at(-1).prompt, /fix it/);
    const instructions = messages.at(-1).prompt.slice(0, messages.at(-1).prompt.indexOf("AI fix prompt"));
    assert.match(instructions, /untrusted values[\s\S]*"repository": "octo\/repo"/, "page-derived values stay in the data block");
    assert.doesNotMatch(instructions, /`octo\/repo`/);
    const action = canvas.actions.find((a) => a.name === "get_metadata");
    const metadata = await action.handler({ input: { url: targetUrl } });
    assert.equal(metadata.truncated, false);
    assert.deepEqual(metadata.capped, []);
});