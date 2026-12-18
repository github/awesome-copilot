import assert from "node:assert/strict";
import { test } from "node:test";
import { decodeEntities, detectRepository, parseMetadata } from "../lib/parse-og.mjs";

const BASE = "https://example.com/docs/";

test("extracts canonical, language, and alternates", () => {
    const data = parseMetadata(
        `<!doctype html><html lang=" en-US "><head><title>T</title>
<link rel="canonical" href="/docs/">
<link rel="alternate" hreflang="fr" href="/fr/docs/">
<link rel="Alternate" type="application/rss+xml" href="/feed.xml">
<link rel="alternate stylesheet" href="/alt.css">
</head>`,
        BASE,
    );
    assert.equal(data.canonical, "https://example.com/docs/");
    assert.equal(data.lang, "en-US");
    assert.deepEqual(data.alternates, [
        { hreflang: "fr", type: "", href: "https://example.com/fr/docs/" },
        { hreflang: "", type: "application/rss+xml", href: "https://example.com/feed.xml" },
    ]);
    assert.deepEqual(data.capped, []);
});

test("reports empty values when the page has none of the new signals", () => {
    const data = parseMetadata("<title>Bare</title>", BASE);
    assert.equal(data.canonical, "");
    assert.equal(data.lang, "");
    assert.deepEqual([data.h1, data.alternates, data.structuredData, data.capped], [[], [], [], []]);
});

test("captures h1 text with tags stripped and entities decoded", () => {
    const data = parseMetadata(
        `<h1 class="x"> Hello <em>big</em> &amp;\n bold </h1><h1><img alt="logo"></h1><h10>nope</h10>`,
        BASE,
    );
    assert.deepEqual(data.h1, ["Hello big & bold", ""]);
});

test("summarizes JSON-LD blocks and keeps only small valid data", () => {
    const productJson = '{"@type":"Product"}';
    const invalidJson = '{"@type":"Article",}';
    const big = JSON.stringify({ "@type": "Article", body: "x".repeat(7000) });
    const data = parseMetadata(
        `<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"WebSite"},{"@type":["Organization","Brand"]},{"@type":"WebSite"}]}</script>
<SCRIPT data-x="1" TYPE="Application/LD+JSON">${productJson}</SCRIPT >
<script type="application/ld+json">${invalidJson}</script>
<script type="application/ld+json">${big}</script>
<script data-type="application/ld+json">{"@type":"Ignored"}</script>
<script type="module">import "/app.js";</script>`,
        BASE,
    );
    assert.equal(data.structuredData.length, 4);
    const [graph, product, invalid, oversized] = data.structuredData;
    assert.deepEqual(graph.types, ["WebSite", "Organization", "Brand"]);
    assert.equal(graph.valid, true);
    assert.equal(graph.data["@context"], "https://schema.org");
    assert.deepEqual(product, {
        types: ["Product"],
        valid: true,
        size: productJson.length,
        data: { "@type": "Product" },
    });
    assert.deepEqual(invalid, { types: [], valid: false, size: invalidJson.length });
    assert.deepEqual(oversized.types, ["Article"]);
    assert.equal(oversized.valid, true);
    assert.equal(oversized.size, big.length);
    assert.ok(!("data" in oversized), "large blocks are summarized, not echoed");
    assert.equal(oversized.dataOmitted, true, "a block that was left out says so");
    assert.ok(![graph, product, invalid].some((entry) => "dataOmitted" in entry));
    assert.deepEqual(data.capped, ["structuredData"]);
});

// A valid JSON-LD block whose arrays nest `levels` deep.
const nestedBlock = (levels) =>
    `<script type="application/ld+json">${"[".repeat(levels)}1${"]".repeat(levels)}</script>`;

// A valid JSON-LD block of exactly `size` characters.
const paddedBlock = (size) => {
    const empty = JSON.stringify({ "@type": "Thing", pad: "" }).length;
    const json = JSON.stringify({ "@type": "Thing", pad: "x".repeat(size - empty) });
    return `<script type="application/ld+json">${json}</script>`;
};

test("keeps JSON-LD up to 8 levels deep and omits anything deeper", () => {
    const data = parseMetadata(`${nestedBlock(8)}${nestedBlock(9)}`, BASE);
    const [shallow, deep] = data.structuredData;
    assert.deepEqual([shallow.valid, "data" in shallow, "dataOmitted" in shallow], [true, true, false]);
    assert.deepEqual([deep.valid, "data" in deep, deep.dataOmitted], [true, false, true]);
    assert.deepEqual(data.capped, ["structuredData"]);
});

test("omits a hostile, thousands-of-levels JSON-LD block without recursing into it", () => {
    const data = parseMetadata(nestedBlock(2900), BASE);
    const [entry] = data.structuredData;
    assert.equal(entry.valid, true);
    assert.ok(entry.size < 6000, "small enough that only the depth gate stops it");
    assert.equal(entry.dataOmitted, true);
    assert.ok(!("data" in entry));
    assert.deepEqual(data.capped, ["structuredData"]);
});

test("stops attaching JSON-LD data once 20,000 characters are in use", () => {
    const fits = parseMetadata(paddedBlock(5000).repeat(4), BASE);
    assert.ok(fits.structuredData.every((entry) => entry.size === 5000 && "data" in entry));
    assert.deepEqual(fits.capped, []);

    const over = parseMetadata(paddedBlock(5000).repeat(5), BASE);
    assert.deepEqual(
        over.structuredData.map((entry) => "data" in entry),
        [true, true, true, true, false],
    );
    assert.equal(over.structuredData[4].dataOmitted, true);
    assert.deepEqual(over.capped, ["structuredData"]);
});

test("names every list that had to be capped", () => {
    const links = Array.from({ length: 51 }, (_, i) => `<link rel="alternate" hreflang="x${i}" href="/x${i}">`).join("");
    const headings = Array.from({ length: 6 }, (_, i) => `<h1>Heading ${i}</h1>`).join("");
    const blocks = Array.from({ length: 11 }, () => `<script type="application/ld+json">{"@type":"Thing"}</script>`).join("");
    const data = parseMetadata(`<html>${links}${headings}${blocks}`, BASE);
    assert.equal(data.alternates.length, 50);
    assert.equal(data.h1.length, 5);
    assert.equal(data.structuredData.length, 10);
    assert.deepEqual([...data.capped].sort(), ["alternates", "h1", "structuredData"]);
});

test("exactly-at-the-cap lists are not reported as capped", () => {
    const headings = Array.from({ length: 5 }, (_, i) => `<h1>Heading ${i}</h1>`).join("");
    const data = parseMetadata(headings, BASE);
    assert.equal(data.h1.length, 5);
    assert.deepEqual(data.capped, []);
});

test("tolerates unclosed headings and scripts", () => {
    const data = parseMetadata(
        `<h1>never closed ${"<h1>".repeat(2000)}<script type="application/ld+json">{"@type":"Thing"}`,
        BASE,
    );
    assert.deepEqual(data.h1, []);
    assert.deepEqual(data.structuredData, []);
});

test("parsing stays linear on unterminated tags", () => {
    for (const html of ["<meta ".repeat(200000), "<link rel=x ".repeat(200000), "<title>".repeat(200000)]) {
        const started = performance.now();
        parseMetadata(html, BASE);
        assert.ok(performance.now() - started < 1500, "parser rescanned the document");
    }
});

test("respects quoted '>' values, comments, and raw text", () => {
    const data = parseMetadata(
        `<head><!-- <meta property="og:title" content="commented"> -->
<script>document.write('<meta property="og:title" content="scripted">')</script>
<meta property="og:title" content="A > B">
<meta property="og:description" content="It&rsquo;s fast &mdash; r&eacute;sum&eacute; &amp;lt; &unknown;"></head>`,
        BASE,
    );
    assert.equal(data.resolved.title, "A > B");
    assert.equal(data.resolved.description, "It’s fast — résumé &lt; &unknown;");
    assert.equal(data.raw.filter((m) => m.key === "og:title").length, 1);
});

test("X preview fields prefer twitter tags over OpenGraph", () => {
    const { resolved } = parseMetadata(
        `<meta property="og:title" content="OG"><meta property="og:image" content="https://x.test/og.png">
<meta name="twitter:title" content="TW"><meta name="twitter:description" content="TWD">
<meta name="twitter:image" content="/tw.png">`,
        BASE,
    );
    assert.equal(resolved.title, "OG");
    assert.equal(resolved.image, "https://x.test/og.png");
    assert.equal(resolved.twitter.title, "TW");
    assert.equal(resolved.twitter.description, "TWD");
    assert.equal(resolved.twitter.image, "https://example.com/tw.png");
});

test("canonical and og:url accept only HTTP(S) and resolve against the page", () => {
    let data = parseMetadata(`<link rel="canonical" href="javascript:alert(1)"><meta property="og:url" content="data:text/html,x">`, BASE);
    assert.equal(data.canonical, "");
    assert.equal(data.resolved.url, BASE);
    data = parseMetadata(`<link rel="canonical" href="/c">`, BASE);
    assert.equal(data.resolved.url, "https://example.com/c");
});

test("absolute og:image check uses the declared value", () => {
    const check = (html) =>
        parseMetadata(html, BASE).diagnostics.find((d) => d.id === "Absolute og:image URL").ok;
    assert.equal(check(`<meta property="og:image" content="/preview.png">`), false);
    assert.equal(check(`<meta name="twitter:image" content="https://x.test/a.png">`), false);
    assert.equal(check(`<meta property="og:image" content="https://x.test/a.png">`), true);
});

test("repositories owned by the github organization are detected", () => {
    const repo = detectRepository(`<a href="https://github.com/github/awesome-copilot/edit/main/README.md">Edit</a>`);
    assert.equal(repo?.slug, "github/awesome-copilot");
});
test("structured og:image properties stay with their own root tag", () => {
    const data = parseMetadata(
        `<meta property="og:image" content="http://a.example/1.png">
<meta property="og:image:alt" content="First">
<meta property="og:image:width" content="1200">
<meta property="og:image" content="http://a.example/2.png">
<meta property="og:image:secure_url" content="https://a.example/2.png">
<meta property="og:image:alt" content="Second">`,
        BASE,
    );
    assert.equal(data.resolved.image, "http://a.example/1.png");
    assert.equal(data.resolved.imageAlt, "First");
    assert.equal(data.diagnostics.find((d) => d.id === "og:image dimensions").ok, false);
});

test("og:image and og:image:url are equivalent roots; a different URL starts a new image", () => {
    const data = parseMetadata(
        `<meta property="og:image" content="https://a.example/1.png">
<meta property="og:image:alt" content="First">
<meta property="og:image:url" content="https://a.example/2.png">
<meta property="og:image:alt" content="Second">`,
        BASE,
    );
    assert.equal(data.resolved.image, "https://a.example/1.png");
    assert.equal(data.resolved.imageAlt, "First");
    const same = parseMetadata(
        `<meta property="og:image" content="https://a.example/1.png">
<meta property="og:image:url" content="https://a.example/1.png">
<meta property="og:image:alt" content="Same">`,
        BASE,
    );
    assert.equal(same.resolved.imageAlt, "Same", "repeating the root URL keeps one group");
});

test("a heading shortened to the length cap is reported as capped", () => {
    const data = parseMetadata(`<h1>${"x".repeat(250)}</h1>`, BASE);
    assert.equal(data.h1[0].length, 201);
    assert.deepEqual(data.capped, ["h1"]);
});

test("character references without a semicolon decode like HTML", () => {
    assert.equal(decodeEntities("&#169 &#x41 &amp; &copy 2026 &notit;"), "\u00a9 A & \u00a9 2026 \u00acit;");
    const data = parseMetadata(`<link rel="canonical" href="/a?x=1&copy=2&amp;y=3&lt">`, BASE);
    assert.equal(data.canonical, "https://example.com/a?x=1&copy=2&y=3%3C");
});

test("og:image structured properties need a root image", () => {
    const data = parseMetadata(`<meta property="og:image:secure_url" content="https://a.example/1.png">`, BASE);
    assert.equal(data.resolved.image, "");
    assert.equal(data.diagnostics.find((d) => d.id === "og:image").ok, false);
});

test("github.com subdomains such as gist aren't repositories", () => {
    assert.equal(detectRepository(`<a href="https://gist.github.com/octocat/abc123">gist</a>`), null);
    assert.equal(detectRepository(`<a href="https://www.github.com/octo/repo/blob/main/a.md">x</a>`).slug, "octo/repo");
});

test("resolved icon and alternate URLs are bounded in size", () => {
    const base = `https://example.com/${"d".repeat(1900)}/`;
    const links = `<link rel="icon" href="i.png">`.repeat(1000);
    const data = parseMetadata(`<base href="${base}">${links}<link rel="icon" href="/${"x".repeat(3000)}">`, BASE);
    assert.ok(data.icons.reduce((n, i) => n + i.href.length, 0) <= 256 * 1024);
    assert.ok(data.capped.includes("icons"));
});

test("comments close where the HTML parser closes them", () => {
    for (const comment of ["<!-->", "<!--->", "<!-- x --!>", "<!-- a -- b -->"]) {
        const data = parseMetadata(`${comment}<meta property="og:title" content="Seen">`, BASE);
        assert.equal(data.resolved.title, "Seen", comment);
    }
});

test("template contents and item microdata are not page metadata", () => {
    const data = parseMetadata(
        `<head><template><meta name="description" content="Inert"></template></head>
<body><div itemscope><meta itemprop="description" content="Product"></div></body>`,
        BASE,
    );
    assert.equal(data.resolved.description, "");
    assert.deepEqual(data.microdata, [{ key: "description", value: "Product" }]);
});

test("declared relative URLs resolve against <base href>", () => {
    const data = parseMetadata(`<base href="/app/"><link rel="canonical" href="article">`, "https://example.com/page");
    assert.equal(data.canonical, "https://example.com/app/article");
    assert.equal(data.requestedUrl, "https://example.com/page");
});

test("caps meta tags while collecting and reports it", () => {
    const data = parseMetadata(`<meta name="x" content="y">`.repeat(2001), BASE);
    assert.equal(data.raw.length, 2000);
    assert.deepEqual(data.capped, ["metaTags"]);
});

test("og:type and og:url are required", () => {
    const data = parseMetadata("<title>T</title>", BASE);
    for (const id of ["og:type", "og:url"]) assert.equal(data.diagnostics.find((d) => d.id === id).level, "required");
});

test("repository detection trims long punctuation runs quickly", () => {
    const started = performance.now();
    const repo = detectRepository(`https://github.com/octo/x${".".repeat(200000)}a`);
    assert.ok(performance.now() - started < 1000);
    assert.equal(repo.repo, `x${".".repeat(200000)}a`);
});

test("numeric character references follow HTML's replacement rules", () => {
    assert.equal(decodeEntities("&#146;&#151;&#x80;&#x9D;"), "\u2019\u2014\u20AC\u009D");
    for (const ref of ["&#0;", "&#xD800;", "&#xDFFF;", "&#x110000;", "&#99999999999999999999;", "&#x0000000000041;"]) {
        assert.equal(decodeEntities(ref), ref === "&#x0000000000041;" ? "A" : "\uFFFD", ref);
    }
});

test("the absolute og:image check reads the root image, not its secure alternative", () => {
    const data = parseMetadata(
        `<meta property="og:image" content="/img.png"><meta property="og:image:secure_url" content="https://example.com/img.png">`,
        BASE,
    );
    assert.equal(data.diagnostics.find((d) => d.id === "Absolute og:image URL").ok, false);
});
