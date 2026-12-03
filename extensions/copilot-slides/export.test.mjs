import test from "node:test";
import assert from "node:assert/strict";
import PptxGenJS from "pptxgenjs";
import JSZip from "jszip";
import { emptyDeck, validateDeck } from "./model.mjs";
import { createPowerPoint } from "./export.mjs";
import { exportHtml, slideSvg } from "./render.mjs";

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
