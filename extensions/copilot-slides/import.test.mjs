import test from "node:test";
import assert from "node:assert/strict";
import PptxGenJS from "pptxgenjs";
import JSZip from "jszip";
import { DOMParser } from "@xmldom/xmldom";
import { createImportImageReader, readPowerPoint } from "./import.mjs";
import { collectEntry, openPptxArchive } from "./pptx-archive.mjs";
import { setLocale } from "./i18n.mjs";
import { createPowerPoint, writePowerPoint } from "./export.mjs";
import { emptyDeck, validateDeck } from "./model.mjs";
import { slideSvg, exportHtml } from "./render.mjs";

const source = () => validateDeck({ ...emptyDeck("import-test"), slides: [{
    id: "opening", title: "日本語の資料", notes: "ノートを保持", transition: "fade",
    elements: [
        { id: "heading", type: "text", x: 64, y: 64, w: 1152, h: 150, text: "日本語の資料", fontSize: 48, bold: true },
        { id: "picture", type: "image", x: 64, y: 240, w: 100, h: 100, alt: "テスト画像", src: "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC1sAAAAASUVORK5CYII=" },
        { id: "table", type: "table", x: 240, y: 240, w: 500, h: 200, rows: [["名前", "値"], ["資料", "12"]], fontSize: 24 },
        { id: "chart", type: "chart", x: 760, y: 240, w: 450, h: 380, chartType: "line", labels: ["A", "B"], values: [10, 20], color: "#0017c1" },
    ],
}] }, "import-test");
const output = async (deck) => writePowerPoint(deck, createPowerPoint(deck, PptxGenJS), JSZip);
function png(width, height) {
    const bytes = new Uint8Array(24);
    bytes.set([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a], 0);
    bytes.set([0x49, 0x48, 0x44, 0x52], 12);
    new DataView(bytes.buffer).setUint32(16, width);
    new DataView(bytes.buffer).setUint32(20, height);
    return bytes;
}

test("PPTX imports editable text, pictures, table, chart, notes and fade; reports simplifications", async () => {
    const result = await readPowerPoint(await output(source()), DOMParser);
    assert.equal(result.deck.slides.length, 1);
    const slide = result.deck.slides[0];
    assert.equal(slide.notes, "ノートを保持");
    assert.equal(slide.transition, "fade");
    assert.equal(slide.elements.find((e) => e.type === "text").text, "日本語の資料");
    assert.equal(slide.elements.find((e) => e.type === "text").fontSize, 48);
    assert.equal(slide.elements.find((e) => e.type === "text").x, 64);
    assert.ok(slide.elements.some((e) => e.type === "image" && e.src.startsWith("data:image/png;base64,")));
    assert.deepEqual(slide.elements.find((e) => e.type === "table").rows, [["名前", "値"], ["資料", "12"]]);
    assert.deepEqual(slide.elements.find((e) => e.type === "chart").values, [10, 20]);
    assert.equal(slide.elements.find((e) => e.type === "chart").chartType, "line");
    assert.equal(result.brandAvailable, true);
    assert.equal(result.brand.foreground, "#1a1a1c");
    assert.equal(result.brand.accent, "#0017c1");
    assert.equal(result.brand.fontFamily, "Noto Sans JP");
    assert.ok(result.warnings.some((w) => w.includes("Table cell widths")));
    assert.deepEqual(result.deck.openQuestions, result.warnings);
});

test("all chart types produce native editable PPTX and reload their data", async () => {
    for (const chartType of ["bar", "line", "pie"]) {
        const deck = source(), chart = deck.slides[0].elements.find((e) => e.type === "chart");
        chart.chartType = chartType;
        const bytes = await output(deck), zip = await JSZip.loadAsync(bytes);
        const chartPath = Object.keys(zip.files).find((path) => /^ppt\/charts\/chart\d+\.xml$/.test(path));
        const xml = await zip.file(chartPath).async("string");
        assert.ok(xml.includes(`<c:${chartType}Chart>`));
        if (chartType !== "pie") {
            const chartNode = new DOMParser().parseFromString(xml, "application/xml").getElementsByTagNameNS("*", `${chartType}Chart`)[0];
            assert.equal(chartNode.getElementsByTagNameNS("*", "axId").length, 2);
            if (chartType === "line") {
                assert.equal(chartNode.firstChild.localName, "grouping");
                assert.equal(chartNode.firstChild.getAttribute("val"), "standard");
                assert.equal(chartNode.getElementsByTagNameNS("*", "invertIfNegative").length, 0);
                const series = chartNode.getElementsByTagNameNS("*", "ser")[0];
                const childNames = [...series.childNodes].filter((node) => node.nodeType === 1).map((node) => node.localName);
                assert.ok(childNames.indexOf("marker") < childNames.indexOf("dLbls"));
            }
        }
        const presentation = await zip.file("ppt/presentation.xml").async("string");
        assert.ok(presentation.indexOf("<p:notesMasterIdLst>") < presentation.indexOf("<p:sldIdLst>"));
        assert.equal((await readPowerPoint(bytes, DOMParser)).deck.slides[0].elements.find((e) => e.type === "chart").chartType, chartType);
        const svg = slideSvg(deck, deck.slides[0]);
        if (chartType === "pie") assert.match(svg, /33.3%/);
        if (chartType === "line") assert.match(svg, /<polyline/);
    }
});

test("image references share one encoded value while every occurrence consumes serialized budget", async () => {
    let reads = 0;
    const bytes = png(1, 1), expected = `data:image/png;base64,${Buffer.from(bytes).toString("base64")}`;
    const archive = { read: async () => { reads++; return bytes; } };
    const read = createImportImageReader(archive, 2 * expected.length);
    assert.equal(await read("picture.png", bytes.length), expected);
    assert.equal(await read("picture.png", bytes.length), expected);
    await assert.rejects(read("second.png", bytes.length), /20 MB/);
    assert.equal(reads, 1);
});

test("a full slide stops before encoding another picture", async (t) => {
    const zip = await JSZip.loadAsync(await output(source())), path = "ppt/slides/slide1.xml";
    const xml = await zip.file(path).async("string"), heading = xml.match(/<p:sp>[\s\S]*?<\/p:sp>/)[0];
    zip.file(path, xml.replace(heading, () => heading.repeat(80)));
    const bytes = await zip.generateAsync({ type: "uint8array" });
    const encode = t.mock.method(globalThis, "btoa");
    await assert.rejects(readPowerPoint(bytes, DOMParser), /limit of 80 elements/);
    assert.equal(encode.mock.callCount(), 0);
});

test("import warns for lost shape styling, mixed runs and merged tables; color inherits past an uncolored run", async () => {
    const zip = await JSZip.loadAsync(await output(source())), path = "ppt/slides/slide1.xml";
    const xml = await zip.file(path).async("string");
    const shape = xml.match(/<p:sp>[\s\S]*?<\/p:sp>/)[0];
    const altered = shape.replace(/<p:txBody>[\s\S]*?<\/p:txBody>/, `<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill></a:defRPr></a:pPr><a:r><a:rPr lang="en-US"/><a:t>Mixed </a:t></a:r><a:r><a:rPr b="1"/><a:t>runs</a:t></a:r></a:p></p:txBody>`);
    const outline = shape.replace(/<p:txBody>[\s\S]*?<\/p:txBody>/,"").replace(/<a:prstGeom[\s\S]*?<\/a:prstGeom>/,'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>').replace("</p:spPr>","<a:ln><a:solidFill><a:srgbClr val=\"000000\"/></a:solidFill></a:ln></p:spPr>");
    zip.file(path, xml.replace(shape, altered + outline).replace("<a:tc>", '<a:tc gridSpan="2">'));
    const result = await readPowerPoint(await zip.generateAsync({ type: "uint8array" }), DOMParser);
    assert.equal(result.deck.slides[0].elements.find(e => e.text === "Mixed runs").color.toLowerCase(), "#ffffff");
    for (const warning of ["Mixed text formatting", "shape fills", "merged cells"]) assert.ok(result.warnings.some(w => w.includes(warning)), warning);
    assert.ok(!result.deck.slides[0].elements.some(e => e.type === "table"));
    assert.ok(result.deck.slides[0].elements.some(e => e.type === "chart"));
});

test("chart caches retain their indexed pairing; incomplete caches and combination charts warn and skip", async () => {
    const zip = await JSZip.loadAsync(await output(source()));
    const path = Object.keys(zip.files).find(name => /^ppt\/charts\/chart\d+\.xml$/.test(name)), xml = await zip.file(path).async("string");
    const read = async (changed) => {
        assert.notEqual(changed, xml); zip.file(path, changed);
        return readPowerPoint(await zip.generateAsync({ type: "uint8array" }), DOMParser);
    };
    const reversed = xml.replace(/(<c:pt idx="0"><c:v>10<\/c:v><\/c:pt>)(<c:pt idx="1"><c:v>20<\/c:v><\/c:pt>)/, "$2$1");
    assert.deepEqual((await read(reversed)).deck.slides[0].elements.find(e => e.type === "chart").values, [10, 20]);
    for (const [changed, warning] of [[xml.replace('idx="1"><c:v>20', 'idx="2"><c:v>20'), "cached data"],
        [xml.replace("</c:lineChart>", "</c:lineChart><c:barChart><c:ser/></c:barChart>"), "multiple series"]]) {
        const result = await read(changed);
        assert.ok(!result.deck.slides[0].elements.some(e => e.type === "chart"));
        assert.ok(result.deck.slides[0].elements.some(e => e.type === "table"));
        assert.ok(result.warnings.some(w => w.includes(warning)));
    }
});

test("zero and single-slice pies remain valid and labeled", () => {
    const deck = source(), chart = deck.slides[0].elements.find((e) => e.type === "chart");
    chart.chartType = "pie"; chart.values = [0, 0];
    assert.match(slideSvg(deck, deck.slides[0]), /total is 0/);
    chart.values = [20, 0];
    assert.match(slideSvg(deck, deck.slides[0]), /<circle/);
    assert.match(slideSvg(deck, deck.slides[0]), /100.0%/);
});

test("PPTX and HTML retain opt-in transitions with reduced-motion and print support", async () => {
    const deck = source();
    const zip = await JSZip.loadAsync(await output(deck));
    const xml = await zip.file("ppt/slides/slide1.xml").async("string");
    assert.match(xml, /<p:transition spd="med"><p:fade\/><\/p:transition>/);
    const html = exportHtml(deck);
    assert.match(html, /data-transition="fade"/);
    assert.match(html, /prefers-reduced-motion/);
    assert.match(html, /animation:none!important/);
});

test("invalid ZIP and excessive expanded size are rejected before parsing", async () => {
    await assert.rejects(readPowerPoint(new Uint8Array([0, 1, 2]), DOMParser));
    const bytes = new Uint8Array(await output(source())), view = new DataView(bytes.buffer);
    let offset = 0;
    for (; offset < bytes.length - 46; offset++) if (view.getUint32(offset, true) === 0x02014b50) break;
    view.setUint32(offset + 24, 60000001, true);
    await assert.rejects(readPowerPoint(bytes, DOMParser), /60 MB/);
});

test("external links are not fetched and XML with a DTD is rejected", async () => {
    const zip = await JSZip.loadAsync(await output(source()));
    let rels = await zip.file("ppt/slides/_rels/slide1.xml.rels").async("string");
    rels = rels.replace("</Relationships>", '<Relationship Id="external-test" Type="hyperlink" Target="https://invalid.example/" TargetMode="External"/></Relationships>');
    zip.file("ppt/slides/_rels/slide1.xml.rels", rels);
    assert.ok((await readPowerPoint(await zip.generateAsync({ type: "arraybuffer" }), DOMParser)).warnings.some((w) => w.includes("External")));
    zip.file("ppt/presentation.xml", '<!DOCTYPE test [<!ENTITY test "x">]><test/>');
    await assert.rejects(readPowerPoint(await zip.generateAsync({ type: "arraybuffer" }), DOMParser), /DTD/);
});

test("PPTX resolves placeholder geometry, expands nested groups and imports master/layout decorations", async () => {
    const zip = await JSZip.loadAsync(await output(source()));
    const namespaces = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"';
    const point = (tag, x, y) => `<a:${tag} x="${x * 9525}" y="${y * 9525}"/>`;
    const size = (tag, w, h) => `<a:${tag} cx="${w * 9525}" cy="${h * 9525}"/>`;
    const transform = (x, y, w, h) => `<a:xfrm>${point("off", x, y)}${size("ext", w, h)}</a:xfrm>`;
    const text = (value) => `<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>${value}</a:t></a:r></a:p></p:txBody>`;
    const shape = (id, x, y, w, h, content, fill = "") =>
        `<p:sp><p:nvSpPr><p:cNvPr id="${id}" name="Shape ${id}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>${transform(x, y, w, h)}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>${fill ? `<a:solidFill><a:srgbClr val="${fill}"/></a:solidFill>` : ""}</p:spPr>${text(content)}</p:sp>`;
    const group = (id, x, y, w, h, ox, oy, cw, ch, content) =>
        `<p:grpSp><p:nvGrpSpPr><p:cNvPr id="${id}" name="Group"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm>${point("off", x, y)}${size("ext", w, h)}${point("chOff", ox, oy)}${size("chExt", cw, ch)}</a:xfrm></p:grpSpPr>${content}</p:grpSp>`;
    const placeholder = `<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr/><p:nvPr><p:ph type="title" idx="1"/></p:nvPr></p:nvSpPr><p:spPr/>${text("Inherited title")}</p:sp>`;
    const grouped = group(3, 200, 300, 400, 200, 50, 25, 200, 100,
        shape(4, 75, 50, 100, 40, "Grouped text") +
        group(5, 100, 50, 50, 50, 0, 0, 50, 50, shape(6, 10, 10, 20, 10, "Nested")));
    const masterStyled = shape(9, 900, 100, 300, 80, "Master styled");
    const slideXml = `<p:sld ${namespaces}><p:cSld><p:spTree>${placeholder}${grouped}${masterStyled}</p:spTree></p:cSld></p:sld>`;
    zip.file("ppt/slides/slide1.xml", slideXml);
    zip.file("ppt/slideLayouts/slideLayout1.xml", `<p:sldLayout ${namespaces}><p:cSld><p:spTree>
        <p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr/><p:nvPr><p:ph type="title" idx="1"/></p:nvPr></p:nvSpPr>
        <p:spPr>${transform(64, 64, 800, 120)}</p:spPr><p:txBody><a:bodyPr/><a:lstStyle><a:lvl1pPr><a:defRPr sz="3600"/></a:lvl1pPr></a:lstStyle><a:p><a:r><a:t>Layout prompt must not be copied</a:t></a:r></a:p></p:txBody></p:sp>
        ${shape(7, 1000, 64, 120, 40, "", "0017c1")}</p:spTree></p:cSld></p:sldLayout>`);
    zip.file("ppt/slideMasters/slideMaster1.xml", `<p:sldMaster ${namespaces}><p:cSld><p:spTree>${shape(8, 20, 620, 96, 48, "", "123456")}</p:spTree></p:cSld><p:txStyles><p:otherStyle><a:lvl1pPr><a:defRPr sz="3000" b="1"><a:solidFill><a:srgbClr val="123456"/></a:solidFill></a:defRPr></a:lvl1pPr></p:otherStyle></p:txStyles></p:sldMaster>`);
    const result = await readPowerPoint(await zip.generateAsync({ type: "arraybuffer" }), DOMParser);
    const slide = result.deck.slides[0], title = slide.elements.find((e) => e.text === "Inherited title");
    assert.equal(slide.title, "Inherited title");
    assert.deepEqual([title.x, title.y, title.w, title.h, title.fontSize], [64, 64, 800, 120, 48]);
    const masterStyle = slide.elements.find((e) => e.text === "Master styled");
    assert.deepEqual([masterStyle.fontSize, masterStyle.bold, masterStyle.color], [40, true, "#123456"]);
    assert.ok(!slide.elements.some((e) => e.text.includes("Layout prompt")));
    const groupedText = slide.elements.find((e) => e.text === "Grouped text");
    assert.deepEqual([groupedText.x, groupedText.y, groupedText.w, groupedText.h], [250, 350, 200, 80]);
    const nested = slide.elements.find((e) => e.text === "Nested");
    assert.deepEqual([nested.x, nested.y, nested.w, nested.h], [320, 370, 40, 20]);
    assert.equal(slide.elements.filter((e) => e.type === "shape").length, 2);
    assert.ok(result.warnings.some((w) => w.includes("Groups were expanded")));
    assert.ok(result.warnings.some((w) => w.includes("Master and layout decoration")));
    zip.file("ppt/slides/slide1.xml", slideXml.replace("<p:sld ", '<p:sld showMasterSp="0" '));
    const noMaster = await readPowerPoint(await zip.generateAsync({ type: "arraybuffer" }), DOMParser);
    assert.ok(!noMaster.deck.slides[0].elements.some((e) => e.type === "shape" && e.color === "#123456"));
    assert.ok(!noMaster.deck.slides[0].elements.some((e) => e.color === "#0017c1"));
    zip.file("ppt/slides/slide1.xml", slideXml);
    zip.file("ppt/slideLayouts/slideLayout1.xml", (await zip.file("ppt/slideLayouts/slideLayout1.xml").async("string"))
        .replace("<p:sldLayout ", '<p:sldLayout showMasterSp="0" '));
    const noLayoutMaster = await readPowerPoint(await zip.generateAsync({ type: "arraybuffer" }), DOMParser);
    assert.ok(!noLayoutMaster.deck.slides[0].elements.some((e) => e.type === "shape" && e.color === "#123456"));
    assert.ok(noLayoutMaster.deck.slides[0].elements.some((e) => e.color === "#0017c1"));
});

test("PPTX skips unsupported images with a slide-specific warning and truncates titles safely", async () => {
    setLocale("en");
    const imageZip = await JSZip.loadAsync(await output(source()));
    const mediaPath = Object.keys(imageZip.files).find((path) => path.startsWith("ppt/media/") && /\.png$/i.test(path));
    assert.ok(mediaPath);
    imageZip.file(mediaPath, png(8193, 1));
    const imageResult = await readPowerPoint(await imageZip.generateAsync({ type: "uint8array" }), DOMParser);
    assert.ok(!imageResult.deck.slides[0].elements.some((e) => e.type === "image"));
    assert.ok(imageResult.warnings.some((warning) => warning.includes("Slide 1: Images exceeding safe decoding limits")));

    const titleZip = await JSZip.loadAsync(await output(source()));
    const slidePath = "ppt/slides/slide1.xml", slideXml = await titleZip.file(slidePath).async("string");
    const original = "日本語の資料", longTitle = `${"A".repeat(159)}😀`;
    titleZip.file(slidePath, slideXml.replaceAll(original, longTitle));
    const titleResult = await readPowerPoint(await titleZip.generateAsync({ type: "uint8array" }), DOMParser);
    assert.equal(titleResult.deck.slides[0].title, "A".repeat(159));
});

test("hidden objects are skipped and color transforms produce an import warning", async () => {
    const deck = source();
    deck.slides[0].elements.push({ id: "colored", type: "shape", shape: "rect", x: 100, y: 100, w: 200, h: 80, color: "#123456" });
    const zip = await JSZip.loadAsync(await output(deck));
    const path = "ppt/slides/slide1.xml";
    let xml = await zip.file(path).async("string");
    const shape = xml.match(/<p:sp>[\s\S]*?<\/p:sp>/)[0];
    const hidden = shape.replace(/<p:cNvPr\b/, '<p:cNvPr hidden="true"');
    xml = xml.replace(shape, hidden).replace('<a:srgbClr val="123456"/>', '<a:srgbClr val="123456"><a:lumMod val="50000"/></a:srgbClr>');
    zip.file(path, xml);
    const result = await readPowerPoint(await zip.generateAsync({ type: "arraybuffer" }), DOMParser);
    assert.ok(!result.deck.slides[0].elements.some((element) => element.text === "日本語の資料"));
    assert.ok(result.warnings.some((warning) => warning.includes("Color brightness transforms")));
});

test("line spacing ignores paragraph spacing, explicit bold false is retained, and notes are capped", async () => {
    const zip = await JSZip.loadAsync(await output(source()));
    const path = "ppt/slides/slide1.xml";
    let xml = await zip.file(path).async("string");
    const shape = xml.match(/<p:sp>[\s\S]*?<\/p:sp>/)[0];
    const body = `<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:spcBef><a:spcPct val="250000"/></a:spcBef><a:spcAft><a:spcPct val="250000"/></a:spcAft><a:lnSpc><a:spcPct val="150000"/></a:lnSpc><a:defRPr b="0"/></a:pPr><a:r><a:rPr/><a:t>Spacing</a:t></a:r></a:p></p:txBody>`;
    xml = xml.replace(shape, shape.replace(/<p:txBody>[\s\S]*?<\/p:txBody>/, body));
    zip.file(path, xml);
    const notesPath = "ppt/notesSlides/notesSlide1.xml";
    const notesXml = (await zip.file(notesPath).async("string")).replace("ノートを保持", "x".repeat(20001));
    zip.file(notesPath, notesXml);
    const result = await readPowerPoint(await zip.generateAsync({ type: "arraybuffer" }), DOMParser);
    const imported = result.deck.slides[0].elements.find((element) => element.text === "Spacing");
    assert.equal(imported.bold, false);
    assert.equal(imported.lineHeight, 1.5);
    assert.equal(result.deck.slides[0].notes.length, 20000);
    assert.ok(result.warnings.some((warning) => warning.includes("Speaker notes longer than 20,000")));
});

test("import warnings and errors follow the active locale", async () => {
    const zip = await JSZip.loadAsync(await output(source()));
    let rels = await zip.file("ppt/slides/_rels/slide1.xml.rels").async("string");
    rels = rels.replace("</Relationships>", '<Relationship Id="external-test" Type="hyperlink" Target="https://invalid.example/" TargetMode="External"/></Relationships>');
    zip.file("ppt/slides/_rels/slide1.xml.rels", rels);
    try {
        setLocale("ja");
        const warnings = (await readPowerPoint(await zip.generateAsync({ type: "arraybuffer" }), DOMParser)).warnings;
        assert.ok(warnings.includes("外部リンク・外部画像は取得していません。"));
        assert.ok(!warnings.some((w) => w.includes("External links")));
        zip.file("ppt/presentation.xml", '<!DOCTYPE test [<!ENTITY test "x">]><test/>');
        await assert.rejects(readPowerPoint(await zip.generateAsync({ type: "arraybuffer" }), DOMParser), /DTDを含むXML/);
    } finally { setLocale("en"); }
    assert.ok((await readPowerPoint(await zip.generateAsync({ type: "arraybuffer" }), DOMParser).catch((e) => e)).message.includes("XML containing a DTD"));
});

test("ZIP directory, local ranges and both entry counters must agree", async () => {
    const zip = new JSZip();
    zip.file("first", "one"); zip.file("second", "two");
    const bytes = await zip.generateAsync({ type: "uint8array", compression: "DEFLATE", streamFiles: true, comment: "sample" });
    const archive = openPptxArchive(bytes);
    assert.deepEqual([...archive.names], ["first", "second"]);
    assert.equal(new TextDecoder().decode(await archive.read("second")), "two");
    const end = bytes.length - 22 - "sample".length;
    for (const delta of [8, 10, 12, 16]) {
        const inconsistent = bytes.slice();
        inconsistent[end + delta]++;
        assert.throws(() => openPptxArchive(inconsistent), /index/);
    }
    assert.throws(() => openPptxArchive(bytes.subarray(0, bytes.length - 1)), /structure/);
});

test("streamed reads charge one shared budget before buffering and cancel the producer", async () => {
    let cancellations = 0;
    const stream = (sizes) => new ReadableStream({
        pull(c) { if (sizes.length) c.enqueue(new Uint8Array(sizes.shift())); else c.close(); },
        cancel() { cancellations++; },
    }, { highWaterMark: 0 });
    const budget = { remaining: 5 };
    assert.equal((await collectEntry(stream([1, 2]), 3, budget)).length, 3);
    await assert.rejects(collectEntry(stream([3, 1]), 2, budget), /60 MB/);
    assert.equal(budget.remaining, 2);
    await assert.rejects(collectEntry(stream([2, 1]), 1, budget), /index/);
    assert.equal(cancellations, 2);
    assert.equal((await collectEntry(stream([2]), 2, budget)).length, 2);
    assert.equal(budget.remaining, 0);
});

test("Office import preserves distinct font scripts and limits only unsupported elements", async () => {
    const zip = await JSZip.loadAsync(await output(source()));
    const slidePath = "ppt/slides/slide1.xml", themePath = "ppt/theme/theme1.xml";
    const slide = await zip.file(slidePath).async("string"), theme = await zip.file(themePath).async("string");
    const chart = Object.keys(zip.files).find((name) => /^ppt\/charts\/chart\d+\.xml$/.test(name));
    const chartXml = await zip.file(chart).async("string");
    zip.file(chart, chartXml.replace("<c:v>A</c:v>", `<c:v>${"A".repeat(61)}</c:v>`));
    zip.file(themePath, theme.replace(/<a:latin typeface="[^"]*"/g, '<a:latin typeface="Aptos"')
        .replace(/<a:ea typeface="[^"]*"/g, '<a:ea typeface=""').replace(/(<a:font script="Jpan" typeface=")[^"]*/g, "$1Yu Gothic"));
    for (const hidden of ["0", "false"]) {
        zip.file(slidePath, slide.replace("<p:sld ", `<p:sld show="${hidden}" `).replace(/descr="[^"]*"/, `descr="${"x".repeat(501)}"`));
        const result = await readPowerPoint(await zip.generateAsync({ type: "uint8array" }), DOMParser);
        assert.equal(result.brand.fontFamily, "Aptos, Yu Gothic");
        const s = result.deck.slides[0];
        assert.equal(s.skipped, true);
        assert.equal(s.elements.find((e) => e.type === "image").alt.length, 500);
        assert.ok(!s.elements.some((e) => e.type === "chart"));
        assert.ok(s.elements.some((e) => e.type === "table"));
        assert.ok(result.warnings.some((w) => w.includes("descriptions")));
        assert.ok(result.warnings.some((w) => w.includes("Charts")));
        assert.ok(!exportHtml(result.deck).includes("<section "));
        s.skipped = false;
        for (const basic of [false, true]) {
            const out = await JSZip.loadAsync(await writePowerPoint(result.deck, createPowerPoint(result.deck, PptxGenJS, basic), JSZip));
            const xml = await out.file(slidePath).async("string");
            assert.ok(xml.includes(`<a:latin typeface="${basic ? "Arial" : "Aptos"}"`));
            assert.ok(xml.includes(`<a:ea typeface="${basic ? "Arial" : "Yu Gothic"}"`));
        }
    }
});
