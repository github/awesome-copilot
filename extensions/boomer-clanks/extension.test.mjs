import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { test } from "node:test";
import manifest from "./extension.json" with { type: "json" };

const event = (id, type, data = {}) => ({ id, type, data, timestamp: new Date().toISOString() });

async function load(t, session) {
    const key = `__boomerClanks${Math.random()}`;
    globalThis[key] = { session };
    const sdk = `data:text/javascript,${encodeURIComponent(`
        export const createCanvas = options => options;
        export class CanvasError extends Error { constructor(code, message) { super(message); this.code = code; } }
        export async function joinSession(options) { const test = globalThis["${key}"]; test.canvas = options.canvases[0]; return test.session; }`)}`;
    const entry = new URL("./extension.mjs", import.meta.url);
    entry.searchParams.set("test", key);
    const hooks = registerHooks({
        resolve: (specifier, context, next) => specifier === "@github/copilot-sdk/extension" ? { url: sdk, shortCircuit: true } : next(specifier, context),
    });
    t.after(() => { hooks.deregister(); delete globalThis[key]; });
    await import(entry.href);
    return globalThis[key].canvas;
}

test("opens once, catches up on the session, follows it live and closes", async t => {
    let tell;
    const history = Promise.withResolvers();
    const canvas = await load(t, { on: handler => { tell = handler; return () => {}; }, getEvents: () => history.promise });
    const act = name => canvas.actions.find(action => action.name === name).handler({ instanceId: "a", input: {} });
    assert.deepEqual(canvas.actions.map(({ name, handler }) => [name, typeof handler]), manifest.canvases[0].actions.map(({ name }) => [name, "function"]));
    assert.throws(() => act("get_log"), { code: "office_closed" });

    const opening = [canvas.open({ instanceId: "a" }), canvas.open({ instanceId: "a" })];
    await new Promise(setImmediate);
    // This one arrives while the history is still loading, and is in the history too.
    const create = [event("2", "tool.execution_start", { toolCallId: "c", toolName: "create", arguments: { path: "/x/a.ts" } }),
        event("3", "tool.execution_complete", { toolCallId: "c", success: true })];
    create.forEach(each => tell(each));
    history.resolve([event("1", "user.message"), create[0]]);
    const [first, second] = await Promise.all(opening);
    assert.equal(first.url, second.url);
    assert.equal((await fetch(first.url)).status, 200);
    assert.deepEqual(act("get_log").filesChanged, [{ path: "/x/a.ts", edits: 1, created: true }]);
    tell(event("4", "session.idle"));
    assert.equal(act("get_log").state, "idle");

    await canvas.onClose({ instanceId: "a" });
    await assert.rejects(fetch(first.url));
    const again = await canvas.open({ instanceId: "a" });
    assert.equal(act("get_log").request, "WR-001");
    assert.notEqual(again.url, first.url);
    await canvas.onClose({ instanceId: "a" });
});

test("still opens when the history can't be read", async t => {
    const canvas = await load(t, { on: () => () => {}, getEvents: async () => { throw new Error("no history"); } });
    const { url } = await canvas.open({ instanceId: "b" });
    assert.equal((await fetch(url)).status, 200);
    await canvas.onClose({ instanceId: "b" });
});
