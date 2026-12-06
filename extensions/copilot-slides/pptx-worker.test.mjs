import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { DOMParser } from "@xmldom/xmldom";
import JSZip from "jszip";
import PptxGenJS from "pptxgenjs";
import { openPptxArchive } from "./pptx-archive.mjs";
import { createXmlQueries, createXmlReader } from "./pptx-xml.mjs";
import { checkedReply, importInWorker } from "./pptx-worker-channel.mjs";
import { startServer } from "./server.mjs";

function fixture(source, limits) {
    let reads = 0, parses = 0;
    const bytes = new TextEncoder().encode(source);
    const archive = { entry: () => ({ size: bytes.length }), read: async () => { reads++; return bytes; } };
    class Parser extends DOMParser {
        parseFromString(...args) { parses++; return super.parseFromString(...args); }
    }
    return { xml: createXmlReader(archive, Parser, limits), counts: () => [reads, parses] };
}

test("XML size is checked before extraction, and structural limits before invoking the DOM parser", async () => {
    const source = '<slide id="1" name="Q > A"><text>A &amp; B</text></slide>';
    for (const [limit, error, reads] of [
        [{ partBytes: 12 }, /size limit/, 0], [{ depth: 1 }, /complexity/, 1],
        [{ attributes: 1 }, /complexity/, 1], [{ partUnits: 5 }, /complexity/, 1],
    ]) {
        const { xml, counts } = fixture(source, limit);
        await assert.rejects(xml("slide.xml"), error);
        assert.deepEqual(counts(), [reads, 0]);
    }
    const { xml } = fixture('<?xml version="1.0"?><!-- slide --><slide id="1" name="Q > A"><text><![CDATA[A < B]]></text></slide>',
        { depth: 2, attributes: 2, partUnits: 7 });
    assert.equal((await xml("slide.xml")).documentElement.textContent, "A < B");
});

test("shared XML is parsed once; cached and distinct parts consume the same cumulative budget", async () => {
    const { xml, counts } = fixture("<layout><title/></layout>", { totalUnits: 6 });
    const [first, again] = await Promise.all([xml("layout.xml"), xml("layout.xml")]);
    assert.equal(first, again);
    assert.notEqual(await xml("other.xml"), first);
    await assert.rejects(xml("layout.xml"), /complexity/);
    assert.deepEqual(counts(), [4, 2]);

    const zip = new JSZip();
    zip.file("part", "<x/>");
    const archive = openPptxArchive(await zip.generateAsync({ type: "uint8array" }), { readBytes: 8 });
    assert.equal(await archive.read("part"), await archive.read("part"));
    await assert.rejects(archive.read("part"), /cumulative/);
});

test("repeated queries and text conversion consume shared work even without another part read", () => {
    const doc = new DOMParser().parseFromString("<p><r><t>Hi</t></r></p>", "application/xml");
    const q = createXmlQueries(2);
    assert.equal(q.first(doc, "p"), q.direct(doc, "p")); // two visits, no eager descendant scan
    assert.throws(() => q.all(doc, "p"), /complexity/);
    const parser = createXmlQueries(50, 3);
    assert.equal(parser.text(doc), "Hi");
    assert.throws(() => parser.text(doc), /complexity/);
});

test("a nonresponding worker is terminated and the import slot is released", async (t) => {
    let terminated = 0;
    class IdleWorker { postMessage() {} terminate() { terminated++; } }
    Object.defineProperty(globalThis, "Worker", { value: IdleWorker, configurable: true });
    t.after(() => { delete globalThis.Worker; });
    const input = new Uint8Array();
    const timedOut = importInWorker(input, 5);
    await assert.rejects(importInWorker(input), /already running/);
    await assert.rejects(timedOut, /timed out/);
    await assert.rejects(importInWorker(input, 5), /timed out/);
    assert.equal(terminated, 2);
});

test("extra result data is limited in UTF-8 bytes before it crosses the worker boundary", () => {
    const result = { deck: {}, warnings: ["日本語"] };
    const bytes = Buffer.byteLength(JSON.stringify({ warnings: result.warnings }));
    assert.equal(checkedReply(result, bytes), result);
    assert.throws(() => checkedReply(result, bytes - 1), /too large/);
});

test("the server exposes only the intended worker assets with same-origin script and worker policies", async (t) => {
    const server = await startServer({ store: {}, deckId: "synthetic-import" });
    t.after(() => server.close());
    for (const path of ["/pptx-import-worker.mjs", "/pptx-worker-channel.mjs", "/pptx-xml.mjs", "/image-dimensions.mjs", "/vendor/slimdom.esm.js"]) {
        const response = await fetch(server.origin + path);
        assert.equal(response.status, 200);
        assert.match(response.headers.get("content-type"), /^text\/javascript\b/);
        assert.equal(response.headers.get("x-content-type-options"), "nosniff");
        const policy = response.headers.get("content-security-policy").split(";").map((p) => p.trim());
        assert.ok(policy.includes("worker-src 'self'") && policy.includes("script-src 'self'"));
        await response.body.cancel();
    }
    const nonAsset = await fetch(`${server.origin}/vendor/slimdom.esm.js.map`);
    assert.equal(nonAsset.status, 403);
    await nonAsset.body.cancel();
});

// Use a static resource as the same-origin harness, not the editor or a saved deck.
const channel = process.env.COPILOT_SLIDES_BROWSER;
test("Chromium imports a synthetic PPTX in the module worker with the page's chosen locale", { skip: !channel }, async (t) => {
    const { chromium } = createRequire(import.meta.url)("playwright");
    const pptx = new PptxGenJS();
    pptx.layout = "LAYOUT_WIDE";
    const slide = pptx.addSlide();
    slide.addText("Budget & 内容", { x: 1, y: 1, w: 4, h: 1 });
    slide.addTable([["Q1", "12"]], { x: 1, y: 3, w: 4, h: 1 });
    slide.addNotes("Synthetic notes");
    const bytes = await pptx.write({ outputType: "uint8array", compression: true });
    const server = await startServer({ store: {}, deckId: "synthetic-import" });
    t.after(() => server.close());
    const browser = await chromium.launch({ channel });
    t.after(() => browser.close());
    const page = await browser.newPage({ locale: "en-US" });
    const response = await page.goto(`${server.origin}/style.css`);
    assert.match(response.headers()["content-security-policy"], /script-src 'self'/);
    const workers = [];
    page.on("worker", (w) => workers.push(new URL(w.url()).pathname));
    const imported = await page.evaluate(async (data) => {
        const { readPowerPoint } = await import("./import.mjs");
        const { exportHtml } = await import("./render.mjs");
        const { setLocale } = await import("./i18n.mjs");
        DOMParser.prototype.parseFromString = () => { throw new Error("Unexpected XML parse in Window"); };
        const buffer = Uint8Array.from(data).buffer;
        const out = [];
        for (const locale of ["ja", "en"]) {
            setLocale(locale);
            const { deck, warnings } = locale === "ja" ? await readPowerPoint(buffer) : await readPowerPoint(buffer, DOMParser);
            const slide = deck.slides[0];
            out.push([slide.title, slide.notes, slide.elements.find((e) => e.type === "table")?.rows,
                warnings, exportHtml(deck).includes(`<html lang="${locale}">`)]);
        }
        return out;
    }, [...bytes]);
    for (const [title, notes, rows, , htmlLocalized] of imported) {
        assert.equal(title, "Budget & 内容");
        assert.equal(notes, "Synthetic notes");
        assert.deepEqual(rows, [["Q1", "12"]]);
        assert.equal(htmlLocalized, true);
    }
    assert.ok(imported[0][3].some((w) => w.includes("表のセル幅")));
    assert.ok(imported[1][3].some((w) => w.includes("Table cell widths")));
    assert.deepEqual(workers, ["/pptx-import-worker.mjs", "/pptx-import-worker.mjs"]);
    t.diagnostic(`Chromium ${browser.version()}: two dedicated imports; main-thread DOMParser disabled.`);
});
