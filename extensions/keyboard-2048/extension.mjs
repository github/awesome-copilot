import { join } from "node:path";
import { createCanvas, CanvasError, joinSession } from "@github/copilot-sdk/extension";
import manifest from "./extension.json" with { type: "json" };
import { createGameStore, startGameServer } from "./server.mjs";

const panels = new Map();
let storePromise;
let session;
function store() {
    if (!session?.workspacePath) {
        throw new CanvasError("workspace_unavailable", "Session workspace is unavailable.");
    }
    if (!storePromise) {
        storePromise = createGameStore(join(session.workspacePath, "2048-save.json"))
            .catch(error => { storePromise = undefined; throw error; });
    }
    return storePromise;
}

const [canvasDeclaration] = manifest.canvases;
const actionHandlers = {
    get_state: async () => (await store()).snapshot(),
    move: async ctx => (await store()).execute("move", ctx.input.direction),
    undo: async () => (await store()).execute("undo"),
    new_game: async () => (await store()).execute("new"),
};

session = await joinSession({
    canvases: [createCanvas({
        ...canvasDeclaration,
        actions: canvasDeclaration.actions.map(action => ({
            ...action,
            handler: actionHandlers[action.name],
        })),
        open: async ctx => {
            let panel = panels.get(ctx.instanceId);
            if (!panel) {
                panel = Promise.resolve().then(() => store()).then(startGameServer)
                    .catch(error => {
                        if (panels.get(ctx.instanceId) === panel) panels.delete(ctx.instanceId);
                        throw error;
                    });
                panels.set(ctx.instanceId, panel);
            }
            return { url: (await panel).url, title: "2048 · Keyboard edition" };
        },
        onClose: async ctx => {
            const panel = panels.get(ctx.instanceId);
            panels.delete(ctx.instanceId);
            if (panel) await (await panel).close();
        },
    })],
});
