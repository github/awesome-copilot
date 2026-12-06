import test from "node:test";
import assert from "node:assert/strict";
import PptxGenJS from "pptxgenjs";
import JSZip from "jszip";
import { emptyDeck, validateDeck } from "./model.mjs";
import { createPowerPoint, writePowerPoint } from "./export.mjs";
import { escapeXml, exportHtml, slideSvg } from "./render.mjs";

function fixture() {
    return validateDeck({ ...emptyDeck("export-test"), slides: [
        { id: "visible", title: "日本語 & <slide>", notes: "Speaker notes 日本語", elements: [
            { id: "title", type: "text", x: 40, y: 30, w: 600, h: 100, text: '<script>alert("bad")</script>日本語', color: "#123456" },
            { id: "shape", type: "shape", shape: "ellipse", x: 900, y: 40, w: 200, h: 120, color: "#123456" },
            { id: "image", type: "image", x: 1100, y: 40, w: 100, h: 100, alt: "Test image",
                src: "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC1sAAAAASUVORK5CYII=" },
            { id: "table", type: "table", x: 40, y: 200, w: 500, h: 150, rows: [["A", "B"], ["1", "2"]], fontSize: 24 },
            { id: "chart", type: "chart", x: 650, y: 200, w: 500, h: 360, labels: ["A", "B"], values: [10, 20], color: "#123456" },
        ] },
        { id: "skipped", title: "Excluded", skipped: true, elements: [] },
    ] }, "export-test");
}
test("SVG and standalone HTML escape user content and omit skipped slides", () => {
    const deck = fixture();
    const svg = slideSvg(deck, deck.slides[0]);
    assert.ok(svg.includes("&lt;script&gt;"));
    assert.ok(!svg.includes('<script>alert("bad")'));
    const html = exportHtml(deck);
    assert.equal((html.match(/<section /g) || []).length, 1);
    assert.ok(!html.includes("Excluded"));
});

test("SVG omits clipped text lines while retaining the complete accessible label", () => {
    const deck = validateDeck({ ...emptyDeck("clip-test"), slides: [{
        id: "slide", title: "Clipped", elements: [
            { id: "text", type: "text", x: 0, y: 0, w: 500, h: 40, fontSize: 24, text: "Visible\nHidden line" },
        ],
    }] }, "clip-test");
    const svg = slideSvg(deck, deck.slides[0]);
    assert.equal((svg.match(/<tspan\b/g) || []).length, 1);
    assert.ok(svg.includes('aria-label="Text: Visible\nHidden line"'));
    assert.ok(!svg.includes(">Hidden line</tspan>"));
    deck.slides[0].elements[0].h = 20;
    assert.ok(!slideSvg(deck, deck.slides[0]).includes("<tspan"));
});

test("thumbnails bound element work and omit expanded tables and embedded image bytes", () => {
    const deck = emptyDeck("thumbnail-budget");
    deck.slides.push({ id: "slide", title: "Bounded", elements: [
        { id: "image", type: "image", x: 0, y: 0, w: 200, h: 100, alt: "Synthetic image",
            src: "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC1sAAAAASUVORK5CYII=" },
        ...Array.from({ length: 79 }, (_, index) => ({
            id: `table-${index}`, type: "table", x: 0, y: 0, w: 200, h: 100,
            rows: Array.from({ length: 20 }, () => Array(10).fill("")),
        })),
    ] });
    const valid = validateDeck(deck, deck.id);
    const thumbnails = Array.from({ length: 60 }, (_, index) =>
        slideSvg(valid, { ...valid.slides[0], id: `slide-${index}` }, { thumbnail: true })).join("");
    assert.equal((thumbnails.match(/<g\b/g) || []).length, 60 * 16);
    assert.doesNotMatch(thumbnails, /role="(?:cell|columnheader)"|data:image/);
    assert.ok((thumbnails.match(/<(?:g|rect|path|ellipse)\b/g) || []).length <= 60 * (1 + 16 * 3));
    assert.ok(thumbnails.length < 1_000_000);
});

test("XML serialization removes forbidden control characters", () => {
    assert.equal(escapeXml("Before\u0000After\uD800"), "BeforeAfter");
});
test("PPTX contains editable text, shapes, table, chart, notes and one unskipped slide", async () => {
    const pptx = createPowerPoint(fixture(), PptxGenJS);
    const bytes = await pptx.write({ outputType: "arraybuffer", compression: true });
    const zip = await JSZip.loadAsync(bytes);
    const slideFiles = Object.keys(zip.files).filter((name) => /^ppt\/slides\/slide\d+\.xml$/.test(name));
    assert.equal(slideFiles.length, 1);
    const xml = await zip.file(slideFiles[0]).async("string");
    assert.match(xml, /日本語/);
    assert.match(xml, /<a:tbl>/);
    assert.match(xml, /prst="ellipse"/);
    assert.match(xml, /<c:chart/);
    assert.match(xml, /<p:pic>/);
    assert.ok(Object.keys(zip.files).some((name) => /^ppt\/media\/.+\.png$/.test(name)));
    const notes = await zip.file("ppt/notesSlides/notesSlide1.xml").async("string");
    assert.match(notes, /Speaker notes 日本語/);
    assert.ok(Object.keys(zip.files).some((name) => name.startsWith("ppt/embeddings/")));
});

test("default typography survives SVG, HTML and editable PowerPoint export", async () => {
    const deck = validateDeck({ ...emptyDeck("design-export"), slides: [{
        id: "body", title: "Typography", elements: [
            { id: "text", type: "text", x: 64, y: 272, w: 1152, h: 384, text: "First\nSecond", fontSize: 32 },
        ],
    }] }, "design-export");
    const svg = slideSvg(deck, deck.slides[0]);
    assert.match(svg, /fill="#1a1a1c"/);
    assert.match(svg, /Noto Sans JP/);
    assert.match(svg, /y="86">Second/); // 6px padding + 32px baseline + 48px line step.
    assert.ok(exportHtml(deck).includes(svg));
    const zip = await JSZip.loadAsync(await createPowerPoint(deck, PptxGenJS).write({ outputType: "arraybuffer" }));
    const xml = await zip.file("ppt/slides/slide1.xml").async("string");
    assert.match(xml, /typeface="Noto Sans JP"/);
    assert.match(xml, /<a:spcPct val="150000"\s*\/>/);
    assert.match(xml, /<a:srgbClr val="1a1a1c"/i);
    deck.theme = { background: "#ffffff", foreground: "#1f2328", accent: "#0969da", fontFamily: "Arial" };
    delete deck.slides[0].elements[0].lineHeight;
    assert.match(slideSvg(deck, deck.slides[0]), /y="76.4">Second/);
});

test("PowerPoint font names are XML escaped without escaping script-font insertion twice", async () => {
    const deck = validateDeck({ ...emptyDeck("font-escape"), theme: {
        background: "#ffffff", foreground: "#1f2328", accent: "#0969da", fontFamily: "A&B, 東アジア",
    }, slides: [{ id: "slide", title: "Fonts", elements: [
        { id: "text", type: "text", x: 0, y: 0, w: 500, h: 100, text: "Text" },
    ] }] }, "font-escape");
    const zip = await JSZip.loadAsync(await createPowerPoint(deck, PptxGenJS).write({ outputType: "arraybuffer" }));
    const slide = await zip.file("ppt/slides/slide1.xml").async("string");
    const theme = await zip.file("ppt/theme/theme1.xml").async("string");
    assert.ok(slide.includes('typeface="A&amp;B"') || theme.includes('typeface="A&amp;B"'));
    assert.ok(!slide.includes("&amp;amp;") && !theme.includes("&amp;amp;"));
});

test("PowerPoint export normalizes duplicate shape IDs before adding animation targets", async () => {
    const deck = validateDeck({ ...emptyDeck("shape-ids"), slides: [{
        id: "slide", title: "IDs", elements: ["first", "second"].map((id, index) => ({
            id, type: "text", x: 80, y: 80 + index * 100, w: 600, h: 80, text: id,
            animation: { effect: "appear", step: index + 1 },
        })),
    }] }, "shape-ids");
    const pptx = createPowerPoint(deck, PptxGenJS);
    const input = await JSZip.loadAsync(await pptx.write({ outputType: "arraybuffer" }));
    const path = "ppt/slides/slide1.xml";
    const original = await input.file(path).async("string");
    const ids = [...original.matchAll(/<p:cNvPr\b[^>]*\bid="(\d+)"[^>]*>/g)].map((match) => match[1]);
    assert.ok(ids.length >= 3);
    const second = /<p:cNvPr\b(?=[^>]*\bname="copilot-second")[^>]*>/.exec(original)?.[0];
    assert.ok(second);
    input.file(path, original.replace(second, second.replace(/\bid="\d+"/, `id="${ids[1]}"`)));
    pptx.write = async () => input.generateAsync({ type: "arraybuffer" });

    const result = await JSZip.loadAsync(await writePowerPoint(deck, pptx, JSZip));
    const xml = await result.file(path).async("string");
    const finalIds = [...xml.matchAll(/<p:cNvPr\b[^>]*\bid="(\d+)"[^>]*>/g)].map((match) => match[1]);
    assert.equal(finalIds[0], "1");
    assert.equal(new Set(finalIds).size, finalIds.length);
    for (const name of ["copilot-first", "copilot-second"]) {
        const tag = new RegExp(`<p:cNvPr\\b(?=[^>]*\\bname="${name}")[^>]*>`).exec(xml)?.[0];
        const id = /\bid="(\d+)"/.exec(tag)?.[1];
        assert.ok(id);
        assert.ok(xml.includes(`<p:spTgt spid="${id}"/>`));
    }
});

test("editable PowerPoint shape labels stay legible on dark and light fills", async () => {
    const deck = validateDeck({ ...emptyDeck("label-test"), slides: [{
        id: "labels", title: "Labels", elements: ["#222222", "#eeeeee"].map((color, i) => ({
            id: `label-${i}`, type: "shape", shape: "rect", x: 100 + 300 * i, y: 120, w: 240, h: 60, text: `Label ${i}`, color,
        })),
    }] }, "label-test");
    const zip = await JSZip.loadAsync(await createPowerPoint(deck, PptxGenJS).write({ outputType: "arraybuffer" }));
    const runs = [...(await zip.file("ppt/slides/slide1.xml").async("string")).matchAll(/<a:r>(.*?)<\/a:r>/gs)].map((match) => match[1]);
    assert.match(runs.find((r) => r.includes("Label 0")), /srgbClr val="ffffff"/i);
    assert.match(runs.find((r) => r.includes("Label 1")), /srgbClr val="1a1a1c"/i);
});

test("editable PPTX centers aspect-fitted images and preserves per-cell table formatting", async () => {
    const deck = fixture(), image = deck.slides[0].elements.find(e => e.type === "image"), table = deck.slides[0].elements.find(e => e.type === "table");
    Object.assign(image, { x: 100, y: 120, w: 200, h: 80 }); table.align = "right";
    // A 4 x 2 JPEG generated from a blank browser canvas.
    deck.slides[0].elements.push({ ...image, id: "jpeg", w: 80, h: 200,
        src: "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAFA3PEY8MlBGQUZaVVBfeMiCeG5uePWvuZHI////////////////////////////////////////////////////2wBDAVVaWnhpeOuCguv/////////////////////////////////////////////////////////////////////////wAARCAACAAQDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAT/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFAEBAAAAAAAAAAAAAAAAAAAAAP/EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAMAwEAAhEDEQA/AIgAf//Z" });
    for (const bold of [false, true]) {
        table.bold = bold;
        const zip = await JSZip.loadAsync(await createPowerPoint(deck, PptxGenJS).write({ outputType: "arraybuffer" }));
        const slide = await zip.file("ppt/slides/slide1.xml").async("string");
        const [png, jpeg] = slide.match(/<p:pic>[\s\S]*?<\/p:pic>/g);
        for (const [picture, x, y, w, h] of [[png, 160, 120, 80, 80], [jpeg, 100, 200, 80, 40]]) {
            assert.ok(picture.includes(`<a:off x="${x * 9525}" y="${y * 9525}"`));
            assert.ok(picture.includes(`<a:ext cx="${w * 9525}" cy="${h * 9525}"`));
        }
        const rows = [...slide.matchAll(/<a:tr\b[^>]*>([\s\S]*?)<\/a:tr>/g)];
        assert.equal(rows.length, 2);
        for (const [i, row] of rows.entries()) {
            const cells = [...row[1].matchAll(/<a:tc>([\s\S]*?)<\/a:tc>/g)];
            assert.equal(cells.length, 2);
            for (const cell of cells) {
                assert.match(cell[1], /algn="r"/);
                assert.equal(/<a:rPr\b[^>]*\bb="1"/.test(cell[1]), !i || bold);
            }
        }
    }
});

test("fractional charts scale to their maximum and all-zero data stays finite", () => {
    const deck = fixture(), slide = deck.slides[0], e = slide.elements.find(el => el.type === "chart");
    Object.assign(e, { w: 200, h: 170, values: [.01, .02] });
    assert.match(slideSvg(deck, slide), /height="100" fill="#123456"/);
    e.chartType = "line";
    assert.match(slideSvg(deck, slide), /points="50,75 150,25"/);
    e.values = [0, 0];
    assert.match(slideSvg(deck, slide), /points="50,125 150,125"/);
});
