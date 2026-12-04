import path from "node:path";
import { fileURLToPath } from "node:url";
import { CanvasError } from "@github/copilot-sdk/extension";
import { joinSession as sdkJoinSession, createCanvas as sdkCreateCanvas } from "@github/copilot-sdk/extension";
import { configureErrorHandoff } from "./error-handoff.mjs";
const { joinSession, createCanvas } = configureErrorHandoff({ joinSession: sdkJoinSession, createCanvas: sdkCreateCanvas });
import { createServer } from "./error-handoff.mjs";
import { startBoardServer, expectedError } from "../open-pr-board/lib/server.mjs";
import { BoardStore } from "./lib/state.mjs";
import { createGitHub } from "./lib/github.mjs";
import { Publisher } from "./lib/publish.mjs";
import { buildReviewPrompt } from "./lib/review.mjs";
import manifest from "./extension.json" with { type: "json" };

const [canvasDeclaration] = manifest.canvases;
const publicDir = path.join(path.dirname(fileURLToPath(import.meta.url)), "public");
const panels = new Map();
const github = createGitHub();
let store;
let publisher;
let ready;
let session;

const pick = (value, fields) => Object.fromEntries(fields.filter((field) => Object.hasOwn(value, field)).map((field) => [field, value[field]]));
function agentSnapshot(snapshot) {
    return {
        ...pick(snapshot, ["repo", "selected", "snapshotSequence"]),
        columns: snapshot.columns.map((column) => pick(column, ["id", "label"])),
        reports: snapshot.reports.map((report) => pick(report, ["number", "title", "url", "state", "importedAt"])),
        items: snapshot.items.map((item) => ({
            ...pick(item, [
                "id", "number", "title", "reason", "accepted", "fingerprint", "removed", "column",
                "queueId", "agentId", "reviewError", "changed", "revision",
            ]),
            resources: item.resources.map((resource) => pick(resource, ["path", "type", "description"])),
            review: item.review && pick(item.review, ["recommendation", "rationale", "at"]),
            publication: item.publication && pick(item.publication, ["kind", "status", "at", "url"]),
        })),
    };
}

async function startReview(number, id, instanceId, guidance = "") {
    if (typeof guidance !== "string" || guidance.length > 4000) throw new Error("Guidance must be at most 4000 characters.");
    const item = await store.queue(number, id);
    try {
        if (!session.rpc.tasks?.startAgent) throw new Error("This runtime does not support background agent tasks. Update Copilot; foreground fallback is disabled.");
        const { agentId } = await session.rpc.tasks.startAgent({
            agentType: "general-purpose",
            name: `duplicate-group-${item.number}`,
            description: `Compare duplicate report #${number}, group ${item.number}`,
            prompt: buildReviewPrompt({ number, item, instanceId, guidance }),
        });
        await store.attachAgent(number, id, item.queueId, agentId);
        return { queued: item.id, queueId: item.queueId, agentId };
    } catch (error) {
        if (store.item(number, id).queueId === item.queueId) {
            await store.finish(number, id, item.queueId, { error: `Could not dispatch background review: ${error.message}` });
        }
        throw error;
    }
}

const resourceCache = new Map();
const MAX_RESOURCE_CHARS = 200_000;

async function readResource({ number, id, path: file }) {
    const item = store.item(number, id);
    if (!item.resources.some((resource) => resource.path === file)) throw new Error("That file is not part of this duplicate group.");
    const cached = resourceCache.get(file);
    if (cached && Date.now() - cached.at < 10 * 60_000) return cached.value;
    const content = await github.content(file);
    const value = {
        path: file, ref: "main",
        content: content.slice(0, MAX_RESOURCE_CHARS),
        truncated: content.length > MAX_RESOURCE_CHARS,
    };
    resourceCache.set(file, { at: Date.now(), value });
    return value;
}

const operations = {
    reports: () => github.list(),
    resource: readResource,
    import: async ({ number }) => store.import(await github.get(number)),
    select: ({ number }) => store.select(number),
    update: ({ number, id, ...changes }) => store.update(number, id, changes),
    cancel: ({ number, id }) => store.cancel(number, id),
    preview: ({ number, id }) => publisher.preview(number, id),
    publish: ({ token }) => publisher.publish(token),
    reconcile: ({ number, id }) => publisher.reconcile(number, id),
};

function wrapAction(handler) {
    return async (ctx) => {
        try {
            if (!store && ready) await ready;
            if (!store) throw new Error("The duplicate review board is still starting.");
            return await handler(ctx.input ?? {}, ctx);
        } catch (error) {
            throw new CanvasError("duplicate_board_error", error.message);
        }
    };
}

const actionHandlers = {
    get_board: wrapAction(() => agentSnapshot(store.snapshot())),
    list_reports: wrapAction(operations.reports),
    import_report: wrapAction(async (input) => agentSnapshot(await operations.import(input))),
    read_resource: wrapAction(operations.resource),
    select_report: wrapAction(async (input) => agentSnapshot(await operations.select(input))),
    start_review: wrapAction((input, ctx) => startReview(input.number, input.id, ctx.instanceId, input.guidance)),
    record_review: wrapAction(async (input) => agentSnapshot(await store.finish(input.number, input.id, input.queueId, input))),
    fail_review: wrapAction(async (input) => agentSnapshot(await store.finish(input.number, input.id, input.queueId, input))),
};

session = await joinSession({
    canvases: [createCanvas({
        ...canvasDeclaration,
        actions: canvasDeclaration.actions
            .filter((entry) => entry.name !== "record_error_handoff")
            .map((entry) => {
                const handler = actionHandlers[entry.name];
                if (!handler) throw new Error(`Missing handler for declared canvas action "${entry.name}".`);
                return { ...entry, handler };
            }),
        open: async (ctx) => {
            if (!store && ready) await ready;
            if (!store) throw new CanvasError("not_ready", "The board is still starting. Retry opening it.");
            let panel = panels.get(ctx.instanceId);
            if (!panel) {
                const routes = {
                    "GET /api/board": () => store.snapshot(),
                    ...Object.fromEntries(Object.entries(operations).map(([name, handler]) => [`POST /api/${name}`, ({ body }) => handler(body)])),
                    "POST /api/review": ({ body }) => startReview(body.number, body.id, ctx.instanceId, body.guidance),
                };
                const wrapped = Object.fromEntries(Object.entries(routes).map(([key, handler]) => [key, async (args) => {
                    try { return await handler(args); }
                    catch (error) {
                        session.log(`Duplicate board ${key}: ${error.stack ?? error}`, { level: "warning", ephemeral: true });
                        throw Object.assign(expectedError(error.message, 400),
                            { handoff: error.handoff !== false });
                    }
                }]));
                // This loopback token is not a trusted caller identity: same-user local agents can fetch the page and token.
                // Keep human confirmation as UI workflow, not authorization; the SDK exposes no authenticated caller context.
                panel = await startBoardServer({
                    serverFactory: createServer,
                    publicDir,
                    api: {
                        snapshot: () => store.snapshot(), subscribe: (listener) => store.subscribe(listener), routes: wrapped,
                        logger: { error: (message, error) => session.log(`${message}: ${error}`, { level: "error" }) },
                    },
                });
                panels.set(ctx.instanceId, panel);
            }
            return { title: "Duplicate review board", url: panel.url };
        },
        onClose: async (ctx) => {
            const panel = panels.get(ctx.instanceId);
            panels.delete(ctx.instanceId);
            await panel?.close();
        },
    })],
});

if (!session.workspacePath) throw new Error("Duplicate Review Board requires a session workspace for persistent local state.");
ready = (async () => {
    store = await new BoardStore(path.join(session.workspacePath, "extensions", "duplicate-review-board", "state", "board.json")).load();
    publisher = new Publisher(store, github);
})();
await ready;
