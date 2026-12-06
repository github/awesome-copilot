import test from "node:test";
import assert from "node:assert/strict";
import { mkdir, mkdtemp, open, readFile, rename, rm, stat, writeFile } from "node:fs/promises";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createDeckStore, emptyDeck } from "./store.mjs";
import { validateDeck } from "./model.mjs";
import { createOptions } from "./provider.mjs";
import { startServer } from "./server.mjs";
import { randomUUID } from "node:crypto";
import { setTimeout as delay } from "node:timers/promises";
import { createContext, Script } from "node:vm";
import { createPowerPoint } from "./export.mjs";

async function setup(t, options = {}) {
    const directory = await mkdtemp(join(tmpdir(), "slides-integration-"));
    const store = createDeckStore(directory);
    const server = await startServer({ store, deckId: "test", ...options });
    t.after(async () => { await server.close(); await rm(directory, { recursive: true, force: true }); });
    const send = (route, body, extra = {}) => fetch(`${server.origin}${route}?token=${server.token}`, {
        method: "POST", headers: { Origin: server.origin, "Content-Type": "application/json", ...extra }, body: JSON.stringify(body),
    });
    return { store, server, send, directory };
}
const sample = () => ({ ...emptyDeck("test"), slides: [
    { id: "first", title: "First", notes: "Notes", elements: [{ id: "text", type: "text", x: 40, y: 40, w: 600, h: 180, text: "Hello" }] },
    { id: "second", title: "Second", elements: [] },
] });
const actions = (store, id = "test") => {
    const options = createOptions(store);
    return (name, input) => options.actions.find((a) => a.name === name).handler({
        instanceId: "check", input: { deckId: id, ...input },
    });
};

test("served browser libraries share JSZip for slides and chart workbooks", async (t) => {
    const { server, store } = await setup(t);
    const html = await (await fetch(server.origin)).text();
    const browser = createContext({ setTimeout, clearTimeout, setImmediate, clearImmediate });
    let sharedZip;
    let archives = 0;
    for (const [, src] of html.matchAll(/<script src="([^"]+)" defer><\/script>/g)) {
        const response = await fetch(new URL(src, server.origin));
        assert.equal(response.status, 200);
        new Script(await response.text(), { filename: src }).runInContext(browser);
        if (!sharedZip && browser.JSZip) {
            sharedZip = new Proxy(browser.JSZip, {
                construct(target, args) { archives++; return Reflect.construct(target, args); },
            });
            browser.JSZip = sharedZip;
        }
        assert.equal(browser.JSZip, sharedZip, "A later script must not load another JSZip");
    }
    const input = sample();
    input.slides[0].elements.push({
        id: "chart", type: "chart", x: 40, y: 240, w: 600, h: 300,
        labels: ["A", "B"], values: [10, 20],
    });
    const deck = await store.replace("test", 0, input);
    const bytes = await createPowerPoint(deck, browser.PptxGenJS).write({ outputType: "arraybuffer" });
    assert.ok(archives >= 2, "Both the presentation and chart workbook must use the shared JSZip");
    const zip = await sharedZip.loadAsync(bytes);
    assert.match(await zip.file("ppt/slides/slide1.xml").async("string"), /Hello/);
    assert.match(await zip.file("ppt/notesSlides/notesSlide1.xml").async("string"), /Notes/);
    const workbook = Object.keys(zip.files).find((name) => /^ppt\/embeddings\/.+\.xlsx$/.test(name));
    assert.ok(workbook, "Chart data must remain editable");
    const data = await sharedZip.loadAsync(await zip.file(workbook).async("uint8array"));
    assert.match(await data.file("xl/worksheets/sheet1.xml").async("string"), /<v>20<\/v>/);
});

test("the bounded PowerPoint archive reader is served as a JavaScript module", async (t) => {
    const { server } = await setup(t);
    const response = await fetch(`${server.origin}/pptx-archive.mjs`);
    assert.equal(response.status, 200);
    assert.match(response.headers.get("content-type"), /^text\/javascript\b/);
    assert.equal(await response.text(), await readFile(new URL("pptx-archive.mjs", import.meta.url), "utf8"));
});

test("HTTP authorization, same-origin writes, revisions and persistence", async (t) => {
    const { send, server, store } = await setup(t);
    assert.equal((await fetch(`${server.origin}/state`)).status, 403);
    assert.equal((await send("/save", { expectedVersion: 0, deck: sample() }, { Origin: "https://example.com" })).status, 403);
    const result = await send("/save", { expectedVersion: 0, deck: sample() });
    assert.equal(result.status, 200);
    assert.equal((await result.json()).version, 1);
    assert.equal((await send("/save", { expectedVersion: 0, deck: sample() })).status, 409);
    assert.equal((await store.get("test")).slides[0].notes, "Notes");
    const invalid = sample(); invalid.slides[0].elements[0].type = "script";
    assert.equal((await send("/save", { expectedVersion: 1, deck: invalid })).status, 400);
    assert.equal((await store.get("test")).version, 1);
});

test("the browser model and /save enforce the same serialized UTF-8 deck limit", async (t) => {
    const { send, store } = await setup(t);
    const input = sample();
    input.updatedAt = new Date().toISOString(); // Same serialized length as the server-assigned timestamp.
    input.slides[0].elements = Array.from({ length: 34 }, (_, i) => ({
        id: `table-${i}`, type: "table", x: 0, y: 0, w: 1, h: 1,
        rows: Array.from({ length: 20 }, () => Array(10).fill("")),
    }));
    const deck = validateDeck(input, "test");
    let remaining = 20_000_000 - Buffer.byteLength(JSON.stringify(deck));
    for (const table of deck.slides[0].elements) for (const row of table.rows) {
        for (let i = 0; i < row.length && remaining; i++) {
            const chars = Math.min(1_000, Math.floor(remaining / 3));
            const ascii = Math.min(1_000 - chars, remaining - 3 * chars);
            row[i] = "字".repeat(chars) + "x".repeat(ascii);
            remaining -= 3 * chars + ascii;
        }
    }
    assert.equal(Buffer.byteLength(JSON.stringify(deck)), 20_000_000);
    assert.doesNotThrow(() => validateDeck(deck, "test"));
    const saved = await send("/save", { expectedVersion: 0, deck });
    assert.equal(saved.status, 200);
    await saved.body.cancel();
    deck.slides[0].notes += "x";
    assert.throws(() => validateDeck(deck, "test"), { code: "invalid_deck", message: /20 MB/ });
    const rejected = await send("/save", { expectedVersion: 1, deck });
    assert.equal(rejected.status, 400);
    assert.equal((await rejected.json()).code, "invalid_deck");
    assert.equal((await store.get("test")).version, 1);
});

test("window readiness crosses HTTP clients, is launch-specific and does not change the deck", async (t) => {
    const { server, store } = await setup(t);
    const saved = await store.replace("test", 0, sample());
    const launchId = `window-${randomUUID()}`, otherId = `window-${randomUUID()}`;
    const status = async (id) => (await fetch(`${server.origin}/window-status/${id}?token=${server.token}`)).json();
    assert.equal((await fetch(`${server.origin}/window-status/${launchId}`)).status, 403);
    assert.equal((await fetch(`${server.origin}/window-status/invalid?token=${server.token}`)).status, 400);
    assert.equal((await status(launchId)).opened, false);
    const controller = new AbortController();
    const response = await fetch(`${server.origin}/events?token=${server.token}&launch=${launchId}`, { signal: controller.signal });
    try {
        assert.equal(response.status, 200);
        assert.equal((await status(launchId)).opened, true);
        assert.equal((await status(otherId)).opened, false);
        assert.deepEqual(await store.get("test"), saved);
    } finally { controller.abort(); }
    for (let attempt = 0; attempt < 20 && (await status(launchId)).opened; attempt++) await delay(25);
    assert.equal((await status(launchId)).opened, false, "Closed windows cannot confirm another launch");
});

async function* events(server, signal) {
    const response = await fetch(`${server.origin}/events?token=${server.token}`, { signal });
    assert.equal(response.status, 200);
    let buffer = "";
    for await (const chunk of response.body.pipeThrough(new TextDecoderStream())) {
        buffer += chunk;
        let boundary;
        while ((boundary = buffer.indexOf("\n\n")) !== -1) {
            const event = buffer.slice(0, boundary);
            buffer = buffer.slice(boundary + 2);
            const data = JSON.parse(event.match(/^data: (.+)$/m)[1]);
            if (data.error) assert.match(event, /^event: storage-error\n/);
            yield data;
        }
    }
}

test("idle panels skip full file reads and both receive another process's atomic replacement", async (t) => {
    const { server, store, directory } = await setup(t);
    const saved = await store.replace("test", 0, sample());
    const second = await startServer({ store: createDeckStore(directory), deckId: "test" });
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(15_000)]);
    try {
        const handle = await open(join(directory, "test.json"));
        const reads = t.mock.method(Object.getPrototypeOf(handle), "readFile");
        await handle.close();
        const streams = [server, second].map((panel) => events(panel, signal));
        const next = () => Promise.all(streams.map(async (stream) => (await stream.next()).value));
        assert.deepEqual(await next(), [saved, saved]);
        assert.equal(reads.mock.callCount(), 2);
        await delay(1_650); // At least two idle polling intervals with both clients connected.
        assert.equal(reads.mock.callCount(), 2, "Unchanged files were not reread for polling");

        await promisify(execFile)(process.execPath, ["--input-type=module", "-e", `
            import { createDeckStore } from ${JSON.stringify(new URL("store.mjs", import.meta.url).href)};
            await createDeckStore(process.argv[1]).change("test", 1, (deck) => ({ ...deck, title: "External presentation" }));
        `, directory]);
        const [one, two] = await next();
        assert.equal(one.version, 2);
        assert.equal(one.title, "External presentation");
        assert.deepEqual(one.slides, saved.slides);
        assert.deepEqual(two, one);
        assert.equal(reads.mock.callCount(), 4);

        const replaceFile = async (json) => {
            const tmp = join(directory, "replacement.tmp");
            await writeFile(tmp, json);
            await rename(tmp, join(directory, "test.json"));
        };
        await replaceFile("{bad");
        const errors = await next();
        assert.match(errors[0].error, /not valid JSON/);
        assert.deepEqual(errors[1], errors[0]);
        await delay(1_650);
        assert.equal(reads.mock.callCount(), 6, "Unchanged corrupt content is reported, not repeatedly parsed");
        const repaired = { ...one, version: 3 };
        await replaceFile(JSON.stringify(repaired));
        assert.deepEqual(await next(), [repaired, repaired]);
    } finally { controller.abort(); await second.close(); }
});

test("partial actions preserve other slides and comments; reorder is an exact permutation", async (t) => {
    const { store } = await setup(t);
    const input = sample();
    input.comments = [{ id: "request", slideId: "first", elementId: "text", text: "Review", reply: "Done", status: "resolved" }];
    await store.replace("test", 0, input);
    const invoke = actions(store);
    const deck = await invoke("get_deck");
    const summary = await invoke("update_slides", { expectedVersion: 1, slides: [{ ...deck.slides[0], title: "Revised" }] });
    assert.deepEqual(summary, { id: "test", version: 2, slideCount: 2, slideIds: ["first"] });
    const changed = await invoke("get_deck");
    assert.deepEqual(changed.slides[1], deck.slides[1]);
    assert.deepEqual(changed.comments, deck.comments);
    assert.equal(changed.slides[0].title, "Revised");
    assert.equal(changed.slides[0].notes, "Notes");
    await assert.rejects(invoke("reorder_slides", { expectedVersion: 2, slideIds: ["first", "first"] }), { code: "invalid_deck" });
    const reordered = await invoke("reorder_slides", { expectedVersion: 2, slideIds: ["second", "first"] });
    assert.deepEqual(reordered, { id: "test", version: 3, slideCount: 2, slideIds: ["second", "first"] });
    assert.deepEqual((await invoke("get_deck")).slides, [changed.slides[1], changed.slides[0]]);
});

test("action results omit image bytes; references round-trip without changing stored or browser JSON", async (t) => {
    const { store, server, send, directory } = await setup(t);
    const invoke = actions(store);
    const png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC1sAAAAASUVORK5CYII=";
    const jpeg = "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAFA3PEY8MlBGQUZaVVBfeMiCeG5uePWvuZHI////////////////////////////////////////////////////2wBDAVVaWnhpeOuCguv/////////////////////////////////////////////////////////////////////////wAARCAACAAQDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAT/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFAEBAAAAAAAAAAAAAAAAAAAAAP/EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAMAwEAAhEDEQA/AIgAf//Z";
    const assertCompact = (result) => assert.doesNotMatch(JSON.stringify(result), /base64|c3ludGhldGlj/);
    const write = async (name, expectedVersion, input, affected) => {
        const result = await invoke(name, { expectedVersion, ...input });
        assertCompact(result);
        assert.deepEqual(result, { id: "test", version: expectedVersion + 1, slideCount: 2, ...affected });
    };
    const input = sample();
    input.openQuestions = ["Which photo?"];
    input.comments = [{ id: "request", slideId: "first", text: "Keep both photos" }];
    input.slides[0].elements.push({ id: "photo", type: "image", x: 0, y: 0, w: 2, h: 2, alt: "First photo", src: png });
    await write("replace_deck", 0, { deck: input });
    const compact = await invoke("get_deck");
    assertCompact(compact);
    const image = compact.slides[0].elements[1], ref = image.src;
    assert.ok(ref);
    const raw = await store.get("test");
    assert.equal(raw.slides[0].elements[1].src, png);
    raw.slides[0].elements[1].src = ref;
    assert.deepEqual(compact, raw, "Only image src changes in the action view");
    const first = { ...compact.slides[0], elements: [...compact.slides[0].elements, { ...image, id: "new", src: jpeg }] };
    await write("update_slides", 1, { slides: [first] }, { slideIds: ["first"] });
    const updated = await actions(createDeckStore(directory))("get_deck");
    assertCompact(updated);
    assert.equal(updated.slides[0].elements[1].src, ref, "Stable across versions and independent stores");
    assert.notEqual(updated.slides[0].elements[2].src, ref);
    // Move the existing PNG to a different slide/element ID using its reference.
    updated.slides[0].elements.splice(1, 1);
    updated.slides[1].elements.push({ ...image, id: "moved" });
    await write("replace_deck", 2, { deck: updated });
    await write("reorder_slides", 3, { slideIds: ["second", "first"] }, { slideIds: ["second", "first"] });
    await write("reply_comment", 4, { commentId: "request", reply: "Kept both", resolved: true }, { commentId: "request" });

    const reread = await invoke("get_deck");
    assertCompact(reread);
    assert.equal(reread.slides[0].elements[0].src, ref);
    assert.equal(reread.comments[0].reply, "Kept both");
    assert.equal(reread.comments[0].status, "resolved");
    const state = await (await fetch(`${server.origin}/state?token=${server.token}`)).json();
    assert.equal(state.slides[0].elements[0].src, png);
    assert.equal(state.slides[1].elements[1].src, jpeg);
    assert.deepEqual(JSON.parse(await readFile(join(directory, "test.json"), "utf8")), state);
    // The browser saves/exports self-contained JSON, never action-only references.
    assert.equal((await send("/save", { expectedVersion: 5, deck: reread })).status, 400);
    const saved = await send("/save", { expectedVersion: 5, deck: state });
    assert.equal(saved.status, 200);
    assert.equal((await saved.json()).slides[0].elements[0].src, png);
});

test("writes check the version before resolving references against the current deck only", async (t) => {
    const { store } = await setup(t);
    const image = { id: "photo", type: "image", x: 0, y: 0, w: 2, h: 2, src: "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC1sAAAAASUVORK5CYII=" };
    const deck = sample();
    deck.slides[0].elements.push(image);
    await store.replace("other", 0, { ...deck, id: "other" });
    await store.replace("test", 0, deck);
    const other = await actions(store, "other")("get_deck");
    const invoke = actions(store);
    const current = await invoke("get_deck");
    const ref = current.slides[0].elements[1].src;
    const wrongDeck = other.slides[0].elements[1].src;
    assert.notEqual(ref, wrongDeck, "Identical image bytes in different decks do not share a reference");
    for (const bad of [wrongDeck, `${ref}-unknown`]) {
        current.slides[0].elements[1].src = bad;
        for (const [action, input] of [["replace_deck", { deck: current }], ["update_slides", { slides: current.slides }]]) {
            await assert.rejects(invoke(action, { expectedVersion: 0, ...input }), { code: "conflict" });
            await assert.rejects(invoke(action, { expectedVersion: 1, ...input }), { code: "invalid_deck", message: /image reference/ });
        }
    }
    assert.equal((await store.get("test")).version, 1);
    await invoke("replace_deck", { expectedVersion: 1, deck: sample() });
    current.slides[0].elements[1].src = ref;
    await assert.rejects(invoke("update_slides", { expectedVersion: 2, slides: current.slides }), { message: /image reference/ });
    assert.deepEqual((await store.get("test")).slides[0].elements.map((e) => e.id), ["text"]);
});

test("reusing a short reference cannot bypass the expanded deck byte limit", async (t) => {
    const { store } = await setup(t);
    const invoke = actions(store), deck = sample();
    deck.slides[0].elements = [{ id: "image", type: "image", x: 0, y: 0, w: 1, h: 1,
        src: `data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC1sAAAAASUVORK5CYII${"A".repeat(999_900)}=` }];
    await invoke("replace_deck", { expectedVersion: 0, deck });
    const [slide] = (await invoke("get_deck")).slides;
    slide.elements = Array.from({ length: 20 }, (_, i) => ({ ...slide.elements[0], id: `copy-${i}` }));
    await assert.rejects(invoke("update_slides", { expectedVersion: 1, slides: [slide] }), { code: "invalid_deck", message: /20 MB/ });
    assert.equal((await store.get("test")).version, 1);
});

test("comments require an explicit request; duplicate delivery is rejected", async (t) => {
    const sent = [];
    const { store, send } = await setup(t, { sendPrompt: async (prompt) => sent.push(prompt) });
    const deck = sample();
    deck.comments = [{ id: "comment", slideId: "first", text: "Make the title clearer" }];
    await store.replace("test", 0, deck);
    assert.equal(sent.length, 0);
    const result = await send("/request", { expectedVersion: 1, commentId: "comment" });
    assert.equal(result.status, 200);
    const saved = await result.json();
    assert.equal(saved.comments[0].status, "sent");
    assert.equal(sent.length, 1);
    assert.match(sent[0], /Make the title clearer/);
    assert.equal((await send("/request", { expectedVersion: saved.version, commentId: "comment" })).status, 400);
    assert.equal(sent.length, 1);
});

test("delivery status backs off on contention; recovery never sends a second prompt", async (t) => {
    let deliveries = 0, release, scenario = "brief";
    const { send, store, directory } = await setup(t, { sendPrompt: async () => {
        deliveries++;
        const lock = join(directory, "test.json.lock");
        await mkdir(lock);
        release = () => rm(lock, { recursive: true });
        if (scenario === "brief") void delay(70).then(release);
    } });
    const deck = sample(); deck.comments = ["brief", "long", "restart"].map((id) => ({ id, slideId: "first", text: "Synthetic request" }));
    await store.replace("test", 0, deck);
    const submit = async (id, route) => send(route, { expectedVersion: (await store.get("test")).version, commentId: id });
    assert.equal((await (await submit("brief", "/request")).json()).comments[0].status, "sent");
    scenario = "long";
    const failure = await submit("long", "/request");
    assert.equal(failure.status, 409);
    assert.match((await failure.json()).error, /test\.json\.lock.*no writer is active/);
    await release();
    const saved = await store.get("test");
    const recovery = { commentId: "long", expectedVersion: saved.version };
    assert.equal((await send("/recover-request", recovery, { Origin: "https://invalid.example" })).status, 403);
    assert.equal((await send("/recover-request", { ...recovery, expectedVersion: saved.version - 1 })).status, 409);
    assert.equal((await store.get("test")).version, saved.version);
    assert.equal((await (await submit("long", "/recover-request")).json()).comments[1].status, "sent");
    assert.equal((await submit("long", "/request")).status, 400);
    await store.change("test", (await store.get("test")).version, (d) => { d.comments[2].status = "sending"; return d; });
    assert.equal((await (await submit("restart", "/recover-request")).json()).comments[2].status, "unknown");
    assert.equal(deliveries, 2);
});

test("deck saves use private POSIX permissions", { skip: process.platform === "win32" }, async (t) => {
    const { store, directory } = await setup(t);
    await store.replace("test", 0, sample());
    assert.equal((await stat(join(directory, "test.json"))).mode & 0o777, 0o600);
});

test("non-string colors are rejected by the model and HTTP save without changing the saved revision", async (t) => {
    const { store, send } = await setup(t);
    const input = sample(); await store.replace("test", 0, input);
    for (const where of [input.theme, input.slides[0].elements[0]]) {
        const key = where === input.theme ? "accent" : "color", valid = where[key]; where[key] = ["#ffffff"];
        assert.throws(() => validateDeck(input, "test"), /six-digit/);
        assert.equal((await send("/save", { expectedVersion: 1, deck: input })).status, 400);
        where[key] = valid;
    }
    assert.equal((await store.get("test")).version, 1);
});

test("unconfirmed delivery remains explicit and is not retried", async (t) => {
    let deliveries = 0;
    const fallback = t.mock.method(console, "error", () => {});
    const { store, server, send } = await setup(t, {
        sendPrompt: async () => { deliveries++; throw new Error("private prompt"); },
        log: async () => { throw new Error("private session details"); },
    });
    const deck = sample(); deck.comments = [{ id: "comment", slideId: "first", text: "Request" }];
    await store.replace("test", 0, deck);
    const response = await send("/request", { expectedVersion: 1, commentId: "comment" });
    assert.equal(response.status, 200);
    const saved = await response.json();
    assert.equal(saved.comments[0].status, "unknown");
    assert.equal((await send("/request", { expectedVersion: saved.version, commentId: "comment" })).status, 400);
    assert.equal(deliveries, 1);
    t.mock.method(store, "get", async () => { throw new Error("original storage error"); });
    const failed = await fetch(`${server.origin}/state?token=${server.token}`);
    assert.equal(failed.status, 500);
    assert.equal((await failed.json()).error, "original storage error");
    assert.deepEqual(fallback.mock.calls.map((call) => call.arguments), Array(2).fill(["Copilot Slides: session logging unavailable."]));
});

test("invalid paths and corrupt persistence fail instead of appearing empty", async (t) => {
    const { store, directory } = await setup(t);
    await assert.rejects(store.get("../bad"), { code: "invalid_deck_id" });
    await assert.rejects(store.replace("test", 0, { ...sample(), schemaVersion: 999 }), { code: "invalid_deck" });
    await writeFile(join(directory, "test.json"), "{bad");
    await assert.rejects(store.get("test"), { code: "corrupt_deck" });
});

test("concurrent writers cannot both commit the same expected revision", async (t) => {
    const { store, directory } = await setup(t);
    const other = createDeckStore(directory);
    const results = await Promise.allSettled([store.replace("test", 0, sample()), other.replace("test", 0, sample())]);
    assert.equal(results.filter((r) => r.status === "fulfilled").length, 1);
    assert.ok(["busy", "conflict"].includes(results.find((r) => r.status === "rejected").reason.code));
    assert.equal((await store.get("test")).version, 1);
});

test("Canvas opens two views of the same durable deck and rehydrates after close", async (t) => {
    const { store } = await setup(t);
    const provider = createOptions(store);
    const open = (id) => provider.open({ instanceId: id, input: { deckId: "test" } });
    t.after(async () => { await provider.onClose({ instanceId: "one" }); await provider.onClose({ instanceId: "two" }); });
    const first = await open("one"), second = await open("two");
    assert.notEqual(first.url, second.url);
    assert.equal((await open("one")).url, first.url);
    await store.replace("test", 0, sample());
    await provider.onClose({ instanceId: "one" });
    const reopened = await open("one");
    const url = new URL(reopened.url);
    const result = await (await fetch(`${url.origin}/state?token=${url.hash.slice(1)}`)).json();
    assert.equal(result.version, 1);
});

test("Canvas input can force the UI language and the language modules are served", async (t) => {
    const { store } = await setup(t);
    const provider = createOptions(store);
    const ids = ["auto", "english", "japanese"];
    t.after(async () => { for (const id of ids) await provider.onClose({ instanceId: id }); });
    const open = (instanceId, locale) => provider.open({ instanceId, input: { deckId: "test", ...(locale && { locale }) } });
    const [auto, english, japanese] = [await open("auto", "auto"), await open("english", "en"), await open("japanese", "ja")];
    assert.equal(new URL(auto.url).search, "");
    assert.equal(new URL(english.url).search, "?lang=en");
    assert.equal(new URL(japanese.url).search, "?lang=ja");
    const url = new URL(japanese.url);
    assert.match(url.hash, /^#[0-9a-f]{48}$/);
    assert.equal(new URL((await open("auto", "ja")).url).origin, new URL(auto.url).origin);
    for (const path of ["/i18n.mjs", "/locale-ja.mjs", "/image-dimensions.mjs"]) {
        const response = await fetch(`${url.origin}${path}`);
        assert.equal(response.status, 200);
        assert.match(response.headers.get("content-type"), /javascript/);
        assert.match(await response.text(), /export/);
    }
    assert.equal((await fetch(`${url.origin}/state`)).status, 403);
    assert.deepEqual(provider.inputSchema.properties.locale.enum, ["auto", "en", "ja"]);
    assert.ok(provider.actions.every((action) => !action.inputSchema.properties.locale));
});
