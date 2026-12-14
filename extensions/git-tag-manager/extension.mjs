import { CanvasError, createCanvas, joinSession } from "@github/copilot-sdk/extension";
import manifest from "./extension.json" with { type: "json" };
import { TagManager } from "./manager.mjs";
import { openSchema, remoteSchema, TagError, validate } from "./schemas.mjs";
import { startServer, stopServer } from "./server.mjs";

const instances = new Map();
const [declaration] = manifest.canvases;

async function guarded(task) {
    try {
        return await task();
    } catch (error) {
        throw new CanvasError(error.code ?? "tag_manager_failed", error.message);
    }
}

function manager(instanceId) {
    const entry = instances.get(instanceId);
    if (!entry) throw new TagError("canvas_not_open", "Open the Git Tag Manager first.");
    return entry.manager;
}

const actionHandlers = {
    refresh: ctx => guarded(() => manager(ctx.instanceId).refresh()),
    select_remote: ctx => guarded(() => {
        validate(ctx.input, remoteSchema);
        return manager(ctx.instanceId).selectRemote(ctx.input.remote);
    }),
    prepare_operation: ctx => guarded(() => manager(ctx.instanceId).prepare(ctx.input)),
};

const session = await joinSession({
    canvases: [createCanvas({
        ...declaration,
        actions: declaration.actions.map(action => {
            if (!Object.hasOwn(actionHandlers, action.name)) {
                throw new Error(`No handler for action "${action.name}" declared in extension.json`);
            }
            return { ...action, handler: actionHandlers[action.name] };
        }),
        open: ctx => guarded(async () => {
            validate(ctx.input, openSchema);
            const next = await TagManager.open(ctx.input);
            let entry = instances.get(ctx.instanceId);
            if (entry) {
                if (entry.manager.repository === next.repository && entry.manager.remote === next.remote) {
                    entry.manager.snapshot = next.snapshot;
                } else {
                    entry.manager = next;
                }
            } else {
                entry = await startServer(next, message => session.log(message));
                instances.set(ctx.instanceId, entry);
            }
            return { title: "Git Tag Manager", url: entry.url, status: `${entry.manager.snapshot.tags.length} tags` };
        }),
        onClose: ctx => guarded(async () => {
            const entry = instances.get(ctx.instanceId);
            if (entry) {
                await stopServer(entry);
                instances.delete(ctx.instanceId);
            }
        }),
    })],
});
