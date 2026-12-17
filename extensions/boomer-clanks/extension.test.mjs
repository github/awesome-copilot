import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { test } from "node:test";
import manifest from "./extension.json" with { type: "json" };

const working = processing => ({ metadata: { isProcessing: async () => ({ processing }) } });
const event = (id, type, data = {}) => ({ id, type, data, timestamp: new Date().toISOString() });

async function load(t, session) {
    const key = `__boomerClanks${Math.random()}`;
    globalThis[key] = { session };
    const sdk = `data:text/javascript,${encodeURIComponent(`
        export const createCanvas = options => options;
        export class CanvasError extends Error { constructor(code, message) { super(message); this.code = code; } }
        export async function joinSession(options) { const test = globalThis["${key}"]; test.canvas = options.canvases[0]; return test.session; }`)}`;
    const hooks = registerHooks({
        resolve: (specifier, context, next) => {
            if (specifier === "@github/copilot-sdk/extension") return { url: sdk, shortCircuit: true };
            // Every test gets an extension of its own.
            return next(specifier === "./extension.mjs" ? `${specifier}?test=${key}` : specifier, context);
        },
    });
    t.after(() => { hooks.deregister(); delete globalThis[key]; });
    await import("./extension.mjs");
    const { canvas } = globalThis[key];
    // A test that fails halfway must not leave a server running, or the run never ends.
    t.after(() => Promise.all(["a", "b", "c", "d"].map(instanceId => canvas.onClose({ instanceId }))));
    return canvas;
}

test("opens once, catches up on the session, follows it live and closes", async t => {
    let tell;
    const history = Promise.withResolvers();
    const canvas = await load(t, { on: handler => { tell = handler; return () => {}; }, getEvents: () => history.promise, rpc: working(true) });
    const act = name => canvas.actions.find(action => action.name === name).handler({ instanceId: "a", input: {} });
    assert.deepEqual(canvas.actions.map(({ name, handler }) => [name, typeof handler]), manifest.canvases[0].actions.map(({ name }) => [name, "function"]));
    await assert.rejects(act("get_log"), { code: "office_closed" });

    const session = { workingDirectory: "/x" };
    const opening = [canvas.open({ instanceId: "a", session }), canvas.open({ instanceId: "a", session })];
    await new Promise(setImmediate);
    // This one arrives while the history is still loading, and is in the history too.
    const create = [event("2", "tool.execution_start", { toolCallId: "c", toolName: "create", arguments: { path: "/x/a.ts" } }),
        event("3", "tool.execution_complete", { toolCallId: "c", success: true })];
    create.forEach(each => tell(each));
    history.resolve([event("1", "user.message"), create[0]]);
    const [first, second] = await Promise.all(opening);
    assert.equal(first.url, second.url);
    assert.equal((await fetch(first.url)).status, 200);
    assert.deepEqual((await act("get_log")).filesChanged, [{ path: "a.ts", edits: 1, created: true, deleted: false }]);
    tell(event("4", "session.idle"));
    assert.equal((await act("get_log")).state, "idle");

    await canvas.onClose({ instanceId: "a" });
    await assert.rejects(fetch(first.url));
    const again = await canvas.open({ instanceId: "a" });
    assert.equal((await act("get_log")).request, "WR-001");
    assert.notEqual(again.url, first.url);
    await canvas.onClose({ instanceId: "a" });
});

test("still opens when the history can't be read", async t => {
    const canvas = await load(t, { on: () => () => {}, getEvents: async () => { throw new Error("no history"); } });
    const { url } = await canvas.open({ instanceId: "b" });
    assert.equal((await fetch(url)).status, 200);
    await canvas.onClose({ instanceId: "b" });
});

test("knows the work was already over when it's opened afterwards", async t => {
    for (const [id, events, subject] of [["c", [], /^DONE/], ["d", [event("2", "abort")], /^Let's circle back/]]) {
        const canvas = await load(t, { on: () => () => {}, getEvents: async () => [event("1", "user.message"), ...events], rpc: working(false) });
        const { url } = await canvas.open({ instanceId: id });
        assert.equal((await canvas.actions.find(({ name }) => name === "get_log").handler({ instanceId: id })).state, "idle");
        const reader = (await fetch(`${url}events`)).body.getReader();
        const { emails, status } = JSON.parse(new TextDecoder().decode((await reader.read()).value).slice("data: ".length));
        assert.match(emails.at(-1).subject, subject);
        assert.equal(status.text, "Everyone is back at their desks");
        await reader.cancel();
        await canvas.onClose({ instanceId: id });
    }
});

test("listens only while a panel is open", async t => {
    let listeners = 0;
    const canvas = await load(t, { on: () => { listeners++; return () => { listeners--; }; }, getEvents: async () => [], rpc: working(false) });
    assert.equal(listeners, 0);
    await canvas.open({ instanceId: "a" });
    await canvas.open({ instanceId: "b" });
    assert.equal(listeners, 1);
    await canvas.onClose({ instanceId: "a" });
    assert.equal(listeners, 1);
    await canvas.onClose({ instanceId: "b" });
    assert.equal(listeners, 0);
    await assert.rejects(canvas.actions[0].handler({ instanceId: "b", input: {} }), { code: "office_closed" });
});

test("a panel closed while it's still opening leaves nothing running", async t => {
    let listeners = 0;
    const history = Promise.withResolvers();
    const canvas = await load(t, { on: () => { listeners++; return () => { listeners--; }; }, getEvents: () => history.promise, rpc: working(false) });
    const opening = canvas.open({ instanceId: "a" });
    await new Promise(setImmediate);
    const closing = canvas.onClose({ instanceId: "a" });
    history.resolve([]);
    const { url } = await opening;
    await closing;
    await assert.rejects(fetch(url));
    assert.equal(listeners, 0);
});
