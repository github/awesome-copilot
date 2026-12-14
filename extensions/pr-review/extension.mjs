import { joinSession, createCanvas, CanvasError } from "@github/copilot-sdk/extension";
import manifest from "./extension.json" with { type: "json" };
import { createGitHubClient } from "./github.mjs";
import { ReviewStore } from "./review.mjs";
import { startServer } from "./server.mjs";

const panels = new Map();
let store;
let session;
const github = createGitHubClient();

function documentFor(ctx, allowEmpty = false) {
    const panel = panels.get(ctx.instanceId);
    if (panel && !panel.reviewUrl && allowEmpty) return null;
    if (!panel?.reviewUrl) throw new Error("Load a pull request first.");
    return store.get(panel.reviewUrl);
}

const [canvasDeclaration] = manifest.canvases;

const actionHandlers = {
    get_state: (doc) => doc ? store.summary(doc) : { url: null, snapshot: null, pending: null },
    get_request: (doc, input) => store.requestContext(doc, input.requestId),
    finish_review: (doc, input, ctx) => panels.get(ctx.instanceId).finish(doc, input),
    answer_question: (doc, input) => store.answer(doc, input),
    fail_request: (doc, input) => store.fail(doc, input),
};

session = await joinSession({
    canvases: [createCanvas({
        ...canvasDeclaration,
        actions: canvasDeclaration.actions.map((action) => ({
            ...action,
            handler: async (ctx) => {
                try {
                    return await actionHandlers[action.name](
                        documentFor(ctx, action.name === "get_state"),
                        ctx.input,
                        ctx,
                    );
                } catch (error) {
                    throw new CanvasError("pr_review_error", error.message);
                }
            },
        })),
        open: async (ctx) => {
            if (!store && session?.workspacePath) store = new ReviewStore(session.workspacePath);
            if (!store) throw new CanvasError("not_ready", "The extension is still starting. Retry opening it.");
            let panel = panels.get(ctx.instanceId);
            if (!panel) {
                panel = await startServer({
                    store, instanceId: ctx.instanceId,
                    github,
                    send: (options) => session.send(options),
                    log: (message) => session.log(message, { level: "error" }),
                });
                panels.set(ctx.instanceId, panel);
            }
            const savedUrl = ctx.input?.url || store.viewUrl(ctx.instanceId);
            if (savedUrl && !panel.reviewUrl) await panel.load(savedUrl, false);
            return { title: "PR Review", url: panel.url };
        },
        onClose: async (ctx) => {
            const panel = panels.get(ctx.instanceId);
            if (panel) {
                panels.delete(ctx.instanceId);
                await panel.close();
            }
        },
    })],
});

if (!session.workspacePath) throw new Error("PR Review needs the session workspace to save review snapshots.");
store = new ReviewStore(session.workspacePath);
