import assert from "node:assert/strict";
import { test } from "node:test";
import { once } from "node:events";
import { createServer } from "node:http";
import dns from "node:dns/promises";
import { authorizePreview } from "../lib/http-fetch.mjs";
import { checkAgentReadiness } from "../lib/agent-readiness.mjs";

// Probes read at most 256 KiB, so these responses are all larger than that.
const oversized = 300 * 1024;

test("probe responses over the size cap are still detected, not reported missing", async (t) => {
    t.mock.method(dns, "resolveTxt", async () => {
        throw new Error("ENOTFOUND");
    });
    const robots = "User-agent: GPTBot\nDisallow: /\nSitemap: /sitemap.xml\n".padEnd(oversized, "#");
    const server = createServer((req, res) => {
        const send = (type, body, headers = {}) => {
            res.writeHead(200, { "Content-Type": type, ...headers });
            res.end(body);
        };
        if (req.url === "/robots.txt") return send("text/plain", robots);
        if (req.url === "/llms.txt") return send("text/markdown", "# Example\n> Docs for agents.\n");
        if (req.url === "/llms-full.txt") return send("text/markdown", "# Example\n".padEnd(oversized, "x"));
        if (req.url === "/") {
            if (/markdown/i.test(req.headers.accept || "")) return send("text/markdown", "# Home\n".padEnd(oversized, "x"));
            return send("text/html", "<!doctype html><title>Home</title>".padEnd(oversized, " "), {
                Link: '</.well-known/api-catalog>; rel="api-catalog"',
            });
        }
        res.writeHead(404, { "Content-Type": "text/plain" });
        res.end("Not found");
    });
    server.listen(0, "127.0.0.1");
    await once(server, "listening");
    const url = `http://127.0.0.1:${server.address().port}/`;
    try {
        const report = await checkAgentReadiness(url, await authorizePreview(url, false));
        const checks = Object.fromEntries(report.categories.flatMap((c) => c.checks).map((c) => [c.id, c]));

        assert.equal(checks.robots.status, "pass");
        assert.match(checks.robots.detail, /Found · 256 KB\+ · declares Sitemap/, "a cut-off size is not shown as the full size");
        assert.equal(checks["ai-bots"].status, "pass");
        assert.equal(checks.llms.status, "pass");
        assert.match(checks.llms.detail, /llms-full\.txt too/);
        assert.equal(checks.markdown.status, "pass");
        assert.equal(checks["link-headers"].status, "pass");
        assert.match(checks["link-headers"].detail, /api-catalog/);
    } finally {
        server.closeAllConnections();
        await new Promise((resolve) => server.close(resolve));
    }
});

test("SPA HTML fallbacks are not robots.txt, Link-advertised catalogs count, and origin probes are reused", async (t) => {
    t.mock.method(dns, "resolveTxt", async () => {
        throw new Error("ENOTFOUND");
    });
    const hits = new Map();
    const server = createServer((req, res) => {
        hits.set(req.url, (hits.get(req.url) || 0) + 1);
        const headers = { "Content-Type": "text/html" };
        if (req.url === "/" || req.url === "/other") headers.Link = '</catalog>; rel="api-catalog"';
        if (req.url === "/.well-known/api-catalog") {
            res.writeHead(404, headers);
            return res.end("missing");
        }
        // Every path answers with the same HTML shell, like an SPA host.
        res.writeHead(200, headers);
        res.end("<!doctype html><html><head><title>App</title></head><body>User-agent: GPTBot</body></html>");
    });
    server.listen(0, "127.0.0.1");
    await once(server, "listening");
    const url = `http://127.0.0.1:${server.address().port}/`;
    try {
        const policy = await authorizePreview(url, false);
        const report = await checkAgentReadiness(url, policy);
        const checks = Object.fromEntries(report.categories.flatMap((c) => c.checks).map((c) => [c.id, c]));
        assert.equal(checks.robots.status, "warn");
        assert.equal(checks["ai-bots"].status, "warn");
        assert.equal(checks["api-catalog"].status, "pass");
        assert.match(checks["api-catalog"].detail, /Link/);

        await checkAgentReadiness(`${url}other`, policy);
        assert.equal(hits.get("/robots.txt"), 1, "origin-level probes were repeated");
        assert.equal(hits.get("/other"), 2, "page-level probes run for each page");
    } finally {
        server.closeAllConnections();
        await new Promise((resolve) => server.close(resolve));
    }
});
test("commented robots directives don't count, bot names must match exactly, and fresh re-probes the origin", async (t) => {
    t.mock.method(dns, "resolveTxt", async () => {
        throw new Error("ENOTFOUND");
    });
    let robots = "# User-agent: GPTBot\n# Content-Signal: ai-train=no\nUser-agent: GPTBotX\nDisallow: /private\n";
    const server = createServer((req, res) => {
        res.writeHead(req.url === "/robots.txt" ? 200 : 404, { "Content-Type": "text/plain" });
        res.end(req.url === "/robots.txt" ? robots : "missing");
    });
    server.listen(0, "127.0.0.1");
    await once(server, "listening");
    const url = `http://127.0.0.1:${server.address().port}/`;
    const checksOf = (report) => Object.fromEntries(report.categories.flatMap((c) => c.checks).map((c) => [c.id, c]));
    try {
        const policy = await authorizePreview(url, false);
        let checks = checksOf(await checkAgentReadiness(url, policy));
        assert.equal(checks["ai-bots"].status, "warn");
        assert.notEqual(checks["content-signals"].status, "pass");

        robots = "User-agent: GPTBot\nContent-Signal: ai-train=no\nDisallow: /\n";
        checks = checksOf(await checkAgentReadiness(url, policy));
        assert.equal(checks["ai-bots"].status, "warn", "cached origin probes are reused by default");
        checks = checksOf(await checkAgentReadiness(url, policy, { fresh: true }));
        assert.equal(checks["ai-bots"].status, "pass");
        assert.equal(checks["content-signals"].status, "pass");
    } finally {
        server.closeAllConnections();
        await new Promise((resolve) => server.close(resolve));
    }
});

test("unavailable probes are inconclusive, generic JSON isn't a discovery document, and IP hosts skip DNS", async (t) => {
    const txt = t.mock.method(dns, "resolveTxt", async () => {
        throw new Error("ENOTFOUND");
    });
    const server = createServer((req, res) => {
        if (req.url === "/robots.txt" || req.url === "/llms.txt") {
            res.writeHead(503, { "Content-Type": "text/plain" });
            return res.end("busy");
        }
        if (req.url.startsWith("/.well-known/")) {
            res.writeHead(200, { "Content-Type": "application/json" });
            return res.end('{"error":"not found"}');
        }
        res.writeHead(404, { "Content-Type": "text/plain" });
        res.end("Not found");
    });
    server.listen(0, "127.0.0.1");
    await once(server, "listening");
    const url = `http://127.0.0.1:${server.address().port}/`;
    try {
        const report = await checkAgentReadiness(url, await authorizePreview(url, false), { fresh: true });
        const checks = Object.fromEntries(report.categories.flatMap((c) => c.checks).map((c) => [c.id, c]));
        for (const id of ["robots", "sitemap", "llms", "ai-bots"]) {
            assert.equal(checks[id].status, "info", `${id} is inconclusive, not missing`);
        }
        assert.match(checks.robots.detail, /Couldn't check \(HTTP 503\)/);
        assert.equal(checks.markdown.status, "warn", "a definite answer is still reported missing");
        assert.equal(report.summary.recommendedMissing, 1);
        for (const id of ["mcp", "a2a", "agent-skills", "ai-plugin", "oauth-pr", "oauth-as", "api-catalog"]) {
            assert.notEqual(checks[id].status, "pass", `${id} isn't detected from a JSON error`);
        }
        assert.equal(txt.mock.callCount(), 0);
        assert.match(checks["dns-aid"].detail, /Not applicable/);
    } finally {
        server.closeAllConnections();
        await new Promise((resolve) => server.close(resolve));
    }
});