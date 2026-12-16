// Agent-readiness probe. Given a page URL, checks a curated set of emerging
// "is this site ready for AI agents" standards — discoverability (robots.txt,
// sitemap, Link headers), content-for-agents (llms.txt, Markdown negotiation),
// bot access control (AI crawler rules, Content Signals), protocol/agent
// discovery (MCP, A2A agent card, Agent Skills, AI plugin, DNS-AID) and auth
// (OAuth Protected Resource / Authorization Server, API Catalog).
//
// Everything is best-effort and read-only: we GET well-known paths and inspect
// response status/headers/bodies. Uncertain or bleeding-edge standards are
// reported as "emerging" (info) rather than a hard failure, so the section
// nudges without nagging. Inspired by the categories on isitagentready.com.

import dns from "node:dns/promises";
import net from "node:net";
import { fetchUrl } from "./http-fetch.mjs";

// Known AI crawler / agent user-agents to look for in robots.txt.
const AI_BOTS = [
    "GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-Web", "Claude-User",
    "anthropic-ai", "PerplexityBot", "Perplexity-User", "Google-Extended", "GoogleOther",
    "Applebot-Extended", "CCBot", "Bytespider", "Amazonbot", "Meta-ExternalAgent",
    "Meta-ExternalFetcher", "FacebookBot", "cohere-ai", "Diffbot", "ImagesiftBot",
    "Omgilibot", "Omgili", "Timpibot", "YouBot", "DuckAssistBot", "PetalBot", "AI2Bot",
    "MistralAI-User", "DeepSeek", "Scrapy", "Kangaroo",
];

async function probe(url, opts = {}) {
    try {
        const r = await fetchUrl(url, {
            timeoutMs: 7000,
            maxRedirects: 4,
            maxBytes: 256 * 1024,
            // Presence, headers, and the leading bytes are what the checks read, so
            // an oversized response is cut short rather than reported as missing.
            onLimit: "truncate",
            ...opts,
        });
        return {
            ok: true,
            status: r.status,
            headers: r.headers || {},
            contentType: r.contentType || "",
            body: r.body,
            bytes: r.body ? r.body.length : 0,
            truncated: Boolean(r.truncated),
            finalUrl: r.url,
        };
    } catch {
        return { ok: false, status: 0, error: "Probe unavailable or outside the authorized preview origin." };
    }
}

function bodyText(r, max = 4096) {
    if (!r || !r.body) return "";
    return r.body.toString("utf8", 0, Math.min(r.body.length, max));
}

function looksLikeHtml(r) {
    if (/text\/html/i.test(r.contentType || "")) return true;
    const head = bodyText(r, 512).trimStart().toLowerCase();
    return head.startsWith("<!doctype html") || head.startsWith("<html") || head.includes("<head");
}

function isJsonish(r) {
    if (r.status !== 200 || !r.bytes) return false;
    if (/json/i.test(r.contentType || "")) return true;
    const head = bodyText(r, 256).trimStart();
    return head.startsWith("{") || head.startsWith("[");
}

// A discovery document counts only when it parses and has the fields its spec
// requires, so a generic 200 JSON error or SPA fallback isn't a detection. A
// response cut at the probe limit can't be parsed, so it only counts where no
// particular fields are required.
function jsonDoc(r, valid) {
    if (!isJsonish(r)) return false;
    if (r.truncated) return valid === DOC_SHAPES.any;
    let doc;
    try {
        doc = JSON.parse(r.body.toString("utf8"));
    } catch {
        return false;
    }
    if (!doc || typeof doc !== "object") return false;
    if (!Array.isArray(doc) && ("error" in doc || Number(doc.status ?? doc.statusCode) >= 400)) return false;
    return valid(doc);
}

const isObject = (v) => !!v && typeof v === "object" && !Array.isArray(v);
const nonEmptyString = (v) => typeof v === "string" && v.trim().length > 0;
const DOC_SHAPES = {
    any: (doc) => (Array.isArray(doc) ? doc.length > 0 : Object.keys(doc).length > 0),
    // A2A AgentCard: a name plus an endpoint.
    a2a: (doc) => isObject(doc) && nonEmptyString(doc.name) &&
        (nonEmptyString(doc.url) || Array.isArray(doc.supportedInterfaces) || Array.isArray(doc.additionalInterfaces)),
    aiPlugin: (doc) => isObject(doc) && (nonEmptyString(doc.name_for_model) || nonEmptyString(doc.schema_version)),
    oauthResource: (doc) => isObject(doc) && nonEmptyString(doc.resource), // RFC 9728
    oauthServer: (doc) => isObject(doc) && nonEmptyString(doc.issuer), // RFC 8414
    apiCatalog: (doc) => isObject(doc) && Array.isArray(doc.linkset), // RFC 9727
};

// A probe that failed, timed out, or was refused says nothing about whether the
// file exists, so it is reported as inconclusive rather than missing.
function unavailable(r) {
    return !r || !r.ok || !r.status || r.status >= 500 || r.status === 401 || r.status === 403 || r.status === 429;
}

function fmtBytes(n, truncated = false) {
    if (!n) return "0 B";
    const size = n < 1024 ? `${n} B` : `${(n / 1024).toFixed(n < 10240 ? 1 : 0)} KB`;
    return truncated ? `${size}+` : size;
}

function missDetail(r) {
    if (unavailable(r)) return r && r.ok && r.status ? `Couldn't check (HTTP ${r.status})` : "Couldn't check (request failed)";
    if (r && r.ok && r.status) return `Not found (HTTP ${r.status})`;
    return "Not found";
}

// The TXT lookups have no resolver-level deadline, so the whole discovery is
// bounded and reports "unavailable" rather than holding up the report.
const DNS_AID_DEADLINE_MS = 5000;

function dnsAid(host, deadlineMs = DNS_AID_DEADLINE_MS) {
    // IP literals and reserved localhost names can't carry DNS-AID records.
    const bare = host.replace(/^\[|\]$/g, "");
    if (net.isIP(bare) || /(^|\.)localhost\.?$/i.test(bare)) return Promise.resolve({ ok: false, skipped: true });
    let timer;
    const deadline = new Promise((resolve) => {
        timer = setTimeout(() => resolve({ ok: false, timedOut: true }), deadlineMs);
    });
    return Promise.race([lookupDnsAid(host), deadline]).finally(() => clearTimeout(timer));
}

async function lookupDnsAid(host) {
    const names = [`_agent.${host}`, `_aid.${host}`, `_aid-discovery.${host}`, host];
    for (const name of names) {
        try {
            const recs = await dns.resolveTxt(name);
            const flat = recs
                .map((chunks) => chunks.join(""))
                .find((v) => /(^|;|\s)v=aid/i.test(v) || /\b(agent|endpoint)=/i.test(v));
            if (flat) return { ok: true, name, value: flat.slice(0, 240) };
        } catch {
            /* NXDOMAIN / no TXT — keep trying the next candidate */
        }
    }
    return { ok: false };
}

// Origin-level probes (well-known paths and DNS) do not depend on the page, so
// they are shared across navigations within an origin for a short time.
const ORIGIN_TTL_MS = 5 * 60 * 1000;
const MAX_ORIGIN_CACHE = 32;
const originCache = new Map();

function originProbes(origin, host, check, fresh) {
    const key = `${origin}|${check.policyKey}`;
    const cached = originCache.get(key);
    if (!fresh && cached && Date.now() - cached.at < ORIGIN_TTL_MS) return cached.promise;
    const W = (p) => origin + p;
    const promise = Promise.all([
        check(W("/robots.txt"), { accept: "text/plain,*/*;q=0.8" }),
        check(W("/sitemap.xml"), { accept: "application/xml,text/xml,*/*;q=0.8" }),
        check(W("/llms.txt"), { accept: "text/markdown,text/plain,*/*;q=0.8" }),
        check(W("/llms-full.txt"), { accept: "text/markdown,text/plain,*/*;q=0.8" }),
        check(W("/.well-known/mcp"), { accept: "application/json,*/*;q=0.8" }),
        check(W("/.well-known/mcp.json"), { accept: "application/json,*/*;q=0.8" }),
        check(W("/.well-known/agent.json"), { accept: "application/json,*/*;q=0.8" }),
        check(W("/.well-known/agent-card.json"), { accept: "application/json,*/*;q=0.8" }),
        check(W("/.well-known/ai-plugin.json"), { accept: "application/json,*/*;q=0.8" }),
        check(W("/.well-known/agent-skills.json"), { accept: "application/json,*/*;q=0.8" }),
        check(W("/.well-known/skills.json"), { accept: "application/json,*/*;q=0.8" }),
        check(W("/.well-known/oauth-protected-resource"), { accept: "application/json,*/*;q=0.8" }),
        check(W("/.well-known/oauth-authorization-server"), { accept: "application/json,*/*;q=0.8" }),
        check(W("/.well-known/api-catalog"), { accept: "application/linkset+json,application/json,*/*;q=0.8" }),
        dnsAid(host),
    ]);
    originCache.delete(key);
    originCache.set(key, { at: Date.now(), promise });
    while (originCache.size > MAX_ORIGIN_CACHE) originCache.delete(originCache.keys().next().value);
    return promise;
}

/** Test hook: forget cached origin-level probe results. */
export function clearAgentReadinessCache() {
    originCache.clear();
}

/**
 * `fresh: true` re-probes the origin instead of reusing a cached result, so edits
 * to robots.txt, llms.txt, or well-known files show up immediately.
 */
export async function checkAgentReadiness(rawUrl, policy = {}, { fresh = false } = {}) {
    const u = new URL(rawUrl);
    const origin = u.origin;
    const host = u.hostname;
    const check = (url, opts) => probe(url, { ...policy, ...opts });
    check.policyKey = `${policy.authorizedOrigin || ""}|${policy.allowPrivateNetwork ? 1 : 0}`;

    const [
        [
            robots, sitemapXml, llms, llmsFull,
            mcp1, mcp2, a2a1, a2a2, aiPlugin, skills1, skills2,
            oauthPr, oauthAs, apiCatalog, aid,
        ],
        mdNeg,
        page,
    ] = await Promise.all([
        originProbes(origin, host, check, fresh),
        check(rawUrl, { accept: "text/markdown; q=1.0, text/x-markdown; q=0.9, text/plain; q=0.5" }),
        check(rawUrl, { accept: "text/html,application/xhtml+xml" }),
    ]);

    // --- robots.txt driven signals ---
    // SPA hosts often answer missing paths with their HTML shell and HTTP 200.
    const robotsText =
        robots.ok && robots.status === 200 && !looksLikeHtml(robots) ? robots.body.toString("utf8") : "";
    const hasRobots = robotsText.trim().length > 0;
    // Only uncommented directives count.
    const robotsLines = robotsText.split(/\r?\n/).map((line) => line.replace(/#.*/, "").trim()).filter(Boolean);
    const directive = (name) =>
        robotsLines.filter((line) => line.toLowerCase().startsWith(`${name}:`)).map((line) => line.slice(name.length + 1).trim());
    const sitemapInRobots = directive("sitemap").some(Boolean);
    const sitemapFileOk =
        sitemapXml.status === 200 && !looksLikeHtml(sitemapXml) &&
        /<(urlset|sitemapindex)\b/i.test(bodyText(sitemapXml, 2048));
    const hasSitemap = sitemapInRobots || sitemapFileOk;
    const userAgents = new Set(directive("user-agent").map((value) => value.toLowerCase()));
    const aiBotsFound = AI_BOTS.filter((b) => userAgents.has(b.toLowerCase()));
    const contentSignals = directive("content-signal").length > 0 || directive("content-usage").length > 0;

    // --- content-for-agents ---
    const hasLlms = llms.status === 200 && llms.bytes > 0 && !looksLikeHtml(llms);
    const hasLlmsFull = llmsFull.status === 200 && llmsFull.bytes > 0 && !looksLikeHtml(llmsFull);
    const mdOk = mdNeg.status === 200 && /text\/(x-)?markdown/i.test(mdNeg.contentType || "");

    // --- Link headers (RFC 8288) on the main document ---
    const linkHeader = page.ok ? page.headers.link || page.headers.Link : "";
    const linkRels = linkHeader
        ? Array.from(String(linkHeader).matchAll(/rel="?([^",;]+)"?/gi)).map((m) => m[1].trim())
        : [];
    const hasLink = linkRels.length > 0;
    const apiCatalogLink = linkRels.some((r) => /api-catalog/i.test(r));

    // --- protocol / agent discovery ---
    const hasMcp = jsonDoc(mcp1, DOC_SHAPES.any) || jsonDoc(mcp2, DOC_SHAPES.any);
    const hasA2a = jsonDoc(a2a1, DOC_SHAPES.a2a) || jsonDoc(a2a2, DOC_SHAPES.a2a);
    const hasAiPlugin = jsonDoc(aiPlugin, DOC_SHAPES.aiPlugin);
    const hasSkills = jsonDoc(skills1, DOC_SHAPES.any) || jsonDoc(skills2, DOC_SHAPES.any);
    const hasOauthPr = jsonDoc(oauthPr, DOC_SHAPES.oauthResource);
    const hasOauthAs = jsonDoc(oauthAs, DOC_SHAPES.oauthServer);
    const apiCatalogFile = jsonDoc(apiCatalog, DOC_SHAPES.apiCatalog);
    const hasApiCatalog = apiCatalogFile || apiCatalogLink;

    // Missing is only reported when every probe behind a check answered; an
    // inconclusive recommended check is informational, not a gap to fix.
    const scored = (ok, warnIfMissing, probes = []) =>
        ok ? "pass" : warnIfMissing && !probes.some(unavailable) ? "warn" : "info";
    const robotsDetail = (text) => (unavailable(robots) ? missDetail(robots) : text);

    const categories = [
        {
            id: "discoverability",
            label: "Discoverability",
            checks: [
                {
                    id: "robots",
                    label: "robots.txt",
                    status: scored(hasRobots, true, [robots]),
                    detail: hasRobots
                        ? `Found · ${fmtBytes(robots.bytes, robots.truncated)}${sitemapInRobots ? " · declares Sitemap" : ""}`
                        : missDetail(robots),
                },
                {
                    id: "sitemap",
                    label: "XML sitemap",
                    status: scored(hasSitemap, true, [robots, sitemapXml]),
                    detail: hasSitemap
                        ? sitemapInRobots
                            ? "Declared in robots.txt"
                            : "Found at /sitemap.xml"
                        : unavailable(sitemapXml) ? missDetail(sitemapXml) : robotsDetail(missDetail(sitemapXml)),
                },
                {
                    id: "link-headers",
                    label: "Response Link headers",
                    status: scored(hasLink, false),
                    detail: hasLink ? `Present · rel: ${linkRels.slice(0, 4).join(", ")}` : "No Link response header",
                },
            ],
        },
        {
            id: "content",
            label: "Content for agents",
            checks: [
                {
                    id: "llms",
                    label: "llms.txt",
                    status: scored(hasLlms, true, [llms]),
                    detail: hasLlms
                        ? `Found · ${fmtBytes(llms.bytes, llms.truncated)}${hasLlmsFull ? " · llms-full.txt too" : ""}`
                        : missDetail(llms),
                },
                {
                    id: "markdown",
                    label: "Markdown content negotiation",
                    status: scored(mdOk, true, [mdNeg]),
                    detail: mdOk
                        ? `Serves ${mdNeg.contentType.split(";")[0]} for Accept: text/markdown`
                        : unavailable(mdNeg) ? missDetail(mdNeg) : "No Markdown returned for Accept: text/markdown",
                },
            ],
        },
        {
            id: "bots",
            label: "Bot access control",
            checks: [
                {
                    id: "ai-bots",
                    label: "AI crawler rules",
                    status: scored(aiBotsFound.length > 0, true, [robots]),
                    detail: aiBotsFound.length
                        ? `robots.txt names ${aiBotsFound.length} AI agent(s): ${aiBotsFound.slice(0, 4).join(", ")}${
                              aiBotsFound.length > 4 ? "…" : ""
                          }`
                        : robotsDetail("No AI-specific user-agent rules in robots.txt"),
                },
                {
                    id: "content-signals",
                    label: "Content Signals",
                    status: scored(contentSignals, false, [robots]),
                    detail: contentSignals ? "Content-Signal directives present" : robotsDetail("No Content-Signal policy in robots.txt"),
                },
            ],
        },
        {
            id: "protocols",
            label: "Agent & protocol discovery",
            checks: [
                {
                    id: "mcp",
                    label: "MCP server discovery",
                    status: scored(hasMcp, false),
                    detail: hasMcp ? "Found /.well-known/mcp" : missDetail(mcp2.status ? mcp2 : mcp1),
                },
                {
                    id: "a2a",
                    label: "A2A agent card",
                    status: scored(hasA2a, false),
                    detail: hasA2a ? "Found /.well-known/agent(-card).json" : missDetail(a2a1),
                },
                {
                    id: "agent-skills",
                    label: "Agent Skills manifest",
                    status: scored(hasSkills, false),
                    detail: hasSkills ? "Found a well-known skills manifest" : "No skills manifest",
                },
                {
                    id: "ai-plugin",
                    label: "AI plugin manifest",
                    status: scored(hasAiPlugin, false),
                    detail: hasAiPlugin ? "Found /.well-known/ai-plugin.json" : missDetail(aiPlugin),
                },
                {
                    id: "dns-aid",
                    label: "DNS for AI Discovery",
                    status: scored(aid.ok, false),
                    detail: aid.ok
                        ? `TXT ${aid.name}`
                        : aid.skipped
                          ? "Not applicable to IP or localhost hosts"
                          : aid.timedOut
                            ? "Couldn't check (DNS lookup timed out)"
                            : "No agent-discovery TXT record",
                },
            ],
        },
        {
            id: "auth",
            label: "Auth for agents",
            checks: [
                {
                    id: "oauth-pr",
                    label: "OAuth Protected Resource",
                    status: scored(hasOauthPr, false),
                    detail: hasOauthPr ? "Found (RFC 9728)" : missDetail(oauthPr),
                },
                {
                    id: "oauth-as",
                    label: "OAuth Authorization Server",
                    status: scored(hasOauthAs, false),
                    detail: hasOauthAs ? "Found (RFC 8414)" : missDetail(oauthAs),
                },
                {
                    id: "api-catalog",
                    label: "API Catalog",
                    status: scored(hasApiCatalog, false),
                    detail: apiCatalogFile
                        ? "Found (RFC 9727)"
                        : apiCatalogLink
                          ? "Advertised via Link rel=\"api-catalog\" (RFC 9727)"
                          : missDetail(apiCatalog),
                },
            ],
        },
    ];

    let detected = 0;
    let recommendedMissing = 0;
    let total = 0;
    for (const cat of categories) {
        for (const c of cat.checks) {
            total += 1;
            if (c.status === "pass") detected += 1;
            else if (c.status === "warn") recommendedMissing += 1;
        }
    }

    return {
        url: rawUrl,
        origin,
        summary: { detected, recommendedMissing, total },
        categories,
    };
}
