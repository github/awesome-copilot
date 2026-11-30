import test from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { rm } from "node:fs/promises";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import JSZip from "jszip";
import { emptyDeck } from "./model.mjs";
import { createDeckStore } from "./store.mjs";
import { startServer } from "./server.mjs";
import { exportHtml } from "./render.mjs";

// Opt in with an installed Playwright and COPILOT_SLIDES_BROWSER=chrome (or chromium).
const channel = process.env.COPILOT_SLIDES_BROWSER;
const src = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC1sAAAAASUVORK5CYII=";
const el = (id, type, props) => ({ id, type, x: 0, y: 0, w: 230, h: 48, fontSize: 20, ...props });
async function checkCellClip(cell) {
    const viewport = await cell.evaluate((svg) => {
        const probe = document.createElementNS(svg.namespaceURI, "rect");
        probe.setAttribute("width", "100%"); probe.setAttribute("height", "100%");
        svg.append(probe);
        const { width, height } = probe.getBBox(), style = getComputedStyle(svg);
        probe.remove();
        return [width, height, style.overflow, style.width === "100%"];
    });
    assert.deepEqual(viewport, [200, 32, "hidden", false]);
}
function browserTest(name, run) {
    test(name, { skip: !channel }, async () => {
        const { chromium } = createRequire(import.meta.url)("playwright");
        const id = "synthetic-editor-test";
        const dir = fileURLToPath(new URL(`./.browser-test-${randomUUID()}`, import.meta.url));
        const store = createDeckStore(dir);
        let entry, browser, callbacks = 0;
        try {
            await store.replace(id, 0, { ...emptyDeck(id), theme: { fontFamily: "Arial" }, slides: [
                { id: "skip", title: "Excluded", skipped: true, elements: [] },
                { id: "opening", title: "Opening", elements: [
                    el("text", "text", { text: "Customer satisfaction improved significantly" }),
                    el("box", "shape", { y: 60, text: "Readable", shape: "rect", color: "#0017c1" }),
                    el("table", "table", { y: 120, w: 400, h: 64, rows: [["Region", "Units"], ["North", "17"]] }),
                    el("chart", "chart", { y: 200, h: 180, labels: ["North"], values: [17], animation: { step: 4, effect: "fade" } }),
                    el("image", "image", { x: 600, src, alt: "Synthetic product icon" }),
                ] },
                { id: "end", title: "Ending", elements: [el("last", "text", { text: "Final reveal", animation: { step: 1, effect: "appear" } })] },
            ], comments: [{ id: "draft", slideId: "opening", text: "Synthetic request" }] });
            entry = await startServer({ store, deckId: id, sendPrompt: async () => { callbacks++; } });
            const capabilities = await (await fetch(`${entry.origin}/capabilities?token=${entry.token}`)).json();
            assert.deepEqual(capabilities, { chat: true, deckId: id });
            browser = await chromium.launch({ channel });
            const context = await browser.newContext({ locale: "en", viewport: { width: 1440, height: 900 } });
            context.setDefaultTimeout(6000);
            const open = async (mode = "") => {
                const page = await context.newPage();
                await page.goto(`${entry.origin}/?lang=en&mode=${mode}&slide=skip#${entry.token}`);
                if (!mode) await page.locator(".thumbnail[data-slide=opening]").click();
                else await page.locator(mode === "presenter" ? "#presenter-current>svg" : "#slide>svg").waitFor();
                return page;
            };
            const state = () => store.get(id);
            const change = async (edit) => store.change(id, (await state()).version, (d) => { edit(d); return d; });
            await run({ open, context, state, change, callbacks: () => callbacks });
        } finally {
            await browser?.close();
            await entry?.close();
            await rm(dir, { recursive: true, force: true });
        }
    });
}

browserTest("failed handoff flush preserves undo and a conflicting draft until explicit discard, with zero sends", async ({ open, state, change, callbacks }) => {
    const page = await open(), title = page.locator("#slide-title"), send = page.getByRole("button", { name: "Send to Copilot" });
    let requests = 0;
    page.on("request", (req) => { if (new URL(req.url()).pathname === "/request") requests++; });
    await page.route("**/save?*", (route) => route.fulfill({ status: 503, json: { error: "Synthetic save failure" } }));
    await title.fill("Local edit");
    await send.click();
    await page.getByRole("alert").filter({ hasText: "Synthetic save failure" }).waitFor();
    await page.locator("#undo").click();
    assert.equal(await title.inputValue(), "Opening");
    await page.locator("#redo").click();
    await change((d) => { d.slides[1].title = "Remote revision"; });
    await page.locator("#conflict").waitFor();
    await send.click();
    await page.getByRole("alert").filter({ hasText: "Resolve the conflict" }).waitFor();
    assert.equal(await title.inputValue(), "Local edit");
    assert.equal(await page.locator("#save-status").textContent(), "Conflict · draft kept");
    const draftDownload = page.waitForEvent("download");
    await page.locator("#draft-download").click();
    const stream = await (await draftDownload).createReadStream(), chunks = [];
    for await (const chunk of stream) chunks.push(chunk);
    assert.equal(JSON.parse(Buffer.concat(chunks)).slides[1].title, "Local edit");
    assert.equal((await state()).comments[0].status, "draft");
    assert.equal(requests, 0);
    assert.equal(callbacks(), 0);
    page.once("dialog", (dialog) => dialog.accept());
    await page.locator("#reload").click();
    await page.waitForFunction(() => document.getElementById("slide-title").value === "Remote revision");
});

browserTest("Space, theme spacing, word wrapping and image-target races in the editor", async ({ open, state, change }) => {
    const page = await open(), shape = page.locator("#slide [data-element=box]");
    await shape.focus();
    await page.keyboard.press("Space");
    assert.equal(await page.locator("#element-picker").inputValue(), "box");
    assert.equal(await page.locator("#slide-title").inputValue(), "Opening");
    assert.equal(await page.locator("#inline-text:focus").evaluate((e) => getComputedStyle(e).color), "rgb(255, 255, 255)");
    assert.equal(await shape.locator("text").getAttribute("fill"), "#ffffff");
    await page.keyboard.press("Escape");
    const table = page.locator("#slide [data-element=table]");
    await table.focus(); await page.keyboard.press("Space");
    assert.equal(await page.locator("#element-picker").inputValue(), "table");
    assert.equal(await table.evaluate((e) => e === document.activeElement), true);
    assert.deepEqual(await page.locator("#slide [data-element=text] tspan").allTextContents(), ["Customer satisfaction", "improved significantly"]);
    await checkCellClip(page.locator(".thumbnail.active [role=cell] svg").first());
    await page.locator("summary").filter({ hasText: /^Theme$/ }).click();
    const before = await page.locator("#slide [data-element=text] tspan").nth(1).getAttribute("y");
    await page.locator("#theme").selectOption("digital");
    await page.locator("#save").click();
    await page.getByText("Saved v2", { exact: true }).waitFor();
    assert.equal((await state()).slides[1].elements[0].lineHeight, 1.2);
    assert.equal(await page.locator("#slide [data-element=text] tspan").nth(1).getAttribute("y"), before);

    await page.evaluate(() => {
        const decode = Image.prototype.decode;
        Image.prototype.decode = async function () {
            await new Promise((resolve) => { window.finishDecode = resolve; });
            delete window.finishDecode;
            return decode.call(this);
        };
    });
    const upload = async () => {
        await page.locator("#image").setInputFiles({ name: "synthetic.png", mimeType: "image/png", buffer: Buffer.from(src.split(",")[1], "base64") });
        await page.waitForFunction(() => typeof window.finishDecode === "function");
    };
    const finish = async () => {
        await page.evaluate(() => window.finishDecode());
        await page.waitForFunction(() => !document.getElementById("image").value);
        assert.match(await page.locator("#error").textContent(), /deck changed/);
    };
    await upload(); await page.locator(".thumbnail[data-slide=end]").click(); await finish();
    await upload(); await change((d) => { d.title = "New revision"; });
    await page.getByText("Saved v3", { exact: true }).waitFor(); await finish();
    assert.equal((await state()).slides.flatMap((s) => s.elements).filter((e) => e.type === "image").length, 1);
});

browserTest("audience, presenter and standalone HTML expose only the current reveal in their accessibility trees", async ({ open, context, state, change }) => {
    const audience = await open("present"), presenter = await open("presenter"), editor = await open();
    const active = audience.locator("#slide"), speaking = presenter.locator("#presenter-current");
    const html = await context.newPage();
    await html.setContent(exportHtml(await state()));
    const section = html.locator("section.active");
    const check = async (stage, revealed) => {
        const tree = await stage.ariaSnapshot();
        for (const name of ["Customer satisfaction improved significantly", "columnheader \"Region\"", "cell \"17\"", "Synthetic product icon"]) assert.ok(tree.includes(name), tree);
        assert.equal(tree.includes("Bar chart: North: 17"), revealed, tree);
        await checkCellClip(stage.locator("[role=cell] svg").first());
    };
    await check(active, false); await check(speaking, false); await check(section, false);
    await html.emulateMedia({ media: "print" });
    await html.evaluate(() => window.dispatchEvent(new Event("beforeprint")));
    await check(section, true);
    await html.emulateMedia({ media: "screen" });
    await html.evaluate(() => window.dispatchEvent(new Event("afterprint")));
    await check(section, false);
    await audience.evaluate(() => {
        const observer = new BroadcastChannel(`copilot-slides-${location.hash.slice(1)}`);
        window.skipSelection = new Promise((resolve) => {
            observer.onmessage = ({ data }) => { if (data.slideId === "skip") { observer.close(); resolve(); } };
        });
    });
    await editor.locator(".thumbnail[data-slide=skip]").click();
    await audience.evaluate(() => window.skipSelection);
    await check(active, false); await check(speaking, false);
    await audience.locator("#next").click(); await html.locator("#next").click();
    await check(active, true); await check(speaking, true); await check(section, true);
    await audience.locator("#next").click();
    await audience.locator("#next").click(); // leave the second included slide at build 1
    await change((d) => { d.slides.pop(); }); // deletion fallback must bypass the excluded first slide
    await audience.getByText("1 / 1 · Step 0/1", { exact: true }).waitFor();
    await check(active, false); await check(speaking, false);
    await change((d) => { d.slides[1].skipped = true; });
    await audience.getByText("0 / 0", { exact: true }).waitFor();
    await presenter.locator("#presenter-next-button:disabled").waitFor();
    assert.equal(await active.locator("svg").count(), 0);
    assert.equal(await speaking.locator("svg").count(), 0);
    await change((d) => { d.slides[0].skipped = false; });
    await active.getByRole("group", { name: "Excluded", exact: true }).waitFor();
});

browserTest("editing during PPTX generation does not change the slides or builds written to the file", async ({ open }) => {
    const page = await open();
    await page.evaluate(() => {
        const Original = window.PptxGenJS;
        window.PptxGenJS = class extends Original {
            async write(options) {
                await new Promise((resolve) => { window.finishWrite = resolve; });
                return super.write(options);
            }
        };
    });
    // Hold the pre-export save as well as the PPTX writer: edits in either window must stay out.
    let release, reachedSave;
    const gate = new Promise((resolve) => { release = resolve; });
    const saving = new Promise((resolve) => { reachedSave = resolve; });
    await page.route("**/save?*", async (route) => { reachedSave(); await gate; await route.continue(); }, { times: 1 });
    await page.locator("#slide-title").fill("Export snapshot");
    await page.getByText("Export", { exact: true }).click();
    await page.locator("[data-export=pptx]").click();
    await saving;
    try { await page.locator("#add-slide").click(); } finally { release(); }
    await page.waitForFunction(() => typeof window.finishWrite === "function");
    await page.locator("#add-slide").click();
    const downloading = page.waitForEvent("download");
    await page.evaluate(() => window.finishWrite());
    const stream = await (await downloading).createReadStream(), chunks = [];
    for await (const chunk of stream) chunks.push(chunk);
    const zip = await JSZip.loadAsync(Buffer.concat(chunks));
    assert.equal(zip.file(/^ppt\/slides\/slide\d+\.xml$/).length, 2);
    assert.match(await zip.file("ppt/slides/slide2.xml").async("string"), /Final reveal/);
    assert.match(await zip.file("ppt/slides/slide2.xml").async("string"), /<p:timing>/);
});
