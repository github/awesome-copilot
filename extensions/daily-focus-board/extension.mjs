// Extension: daily-focus-board
// Renders the daily focus board as a GHCP canvas, backed by a JSON state file
// that both the canvas UI and the AI partner read and write. All the real logic
// (server, state, mutations, recap) lives in board-core.mjs so it can be tested
// without the SDK; this file only wires the canvas/session lifecycle + actions.

import { joinSession, createCanvas } from "@github/copilot-sdk/extension";
import manifest from "./extension.json" with { type: "json" };
import {
    startServer, ensureStateFile, loadDoc, mutate, recapMarkdown,
    opStatus, opNote, opCount, opCarry, opFocus, opAddTask,
} from "./board-core.mjs";

// instanceId -> { server, url, stateFile }
const servers = new Map();

// Run a mutation for the canvas instance and return { ok, state } / { error }.
async function act(ctx, fn) {
    const entry = servers.get(ctx.instanceId);
    if (!entry) return { error: "Board not open" };
    return await mutate(entry.stateFile, fn);
}
async function read(ctx) {
    const entry = servers.get(ctx.instanceId);
    if (!entry) return null;
    return await loadDoc(entry.stateFile);
}

const [declaration] = manifest.canvases;

const actionHandlers = {
    get_board: async (ctx) => {
        const doc = await read(ctx);
        return doc ? { ok: true, state: doc } : { error: "Board not open" };
    },
    recap: async (ctx) => {
        const doc = await read(ctx);
        return doc ? { ok: true, markdown: recapMarkdown(doc) } : { error: "Board not open" };
    },
    set_status: (ctx) => act(ctx, doc => opStatus(doc, ctx.input.taskId, ctx.input.status)),
    log_progress: (ctx) => act(ctx, doc => opNote(doc, ctx.input.taskId, ctx.input.note)),
    set_count: (ctx) => act(ctx, doc => opCount(doc, ctx.input.taskId, { value: ctx.input.value })),
    carry_over: (ctx) => act(ctx, doc => opCarry(doc, ctx.input.taskId, ctx.input.carried)),
    add_task: (ctx) => act(ctx, doc => opAddTask(doc, ctx.input)),
    focus: (ctx) => act(ctx, doc => opFocus(doc, ctx.input.taskId || null)),
    refresh: async (ctx) => {
        const doc = await read(ctx);
        return doc ? { ok: true, state: doc } : { error: "Board not open" };
    },
};

const session = await joinSession({
    canvases: [
        createCanvas({
            ...declaration,
            actions: declaration.actions.map((action) => {
                if (!Object.hasOwn(actionHandlers, action.name)) {
                    throw new Error(`No handler for action "${action.name}" declared in extension.json`);
                }
                return { ...action, handler: actionHandlers[action.name] };
            }),
            open: async (ctx) => {
                const stateFile = await ensureStateFile(ctx.input?.stateFile, ctx.input?.seed);
                let entry = servers.get(ctx.instanceId);
                if (!entry) {
                    entry = await startServer(stateFile);
                    entry.stateFile = stateFile;
                    servers.set(ctx.instanceId, entry);
                }
                return { title: "🔥 Daily Focus Board", url: entry.url };
            },
            onClose: async (ctx) => {
                const entry = servers.get(ctx.instanceId);
                if (entry) {
                    servers.delete(ctx.instanceId);
                    await new Promise((resolve) => entry.server.close(() => resolve()));
                }
            },
        }),
    ],
});
