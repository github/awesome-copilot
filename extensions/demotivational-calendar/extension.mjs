import { createCanvas, joinSession } from "@github/copilot-sdk/extension";
import manifest from "./extension.json" with { type: "json" };
import { startCalendarServer, today } from "./server.mjs";

const panels = new Map();
const [declaration] = manifest.canvases;
const actionHandlers = {
    get_today: () => today(),
};

await joinSession({
    canvases: [createCanvas({
        ...declaration,
        actions: declaration.actions.map(action => {
            if (!Object.hasOwn(actionHandlers, action.name)) {
                throw new Error(`No handler for action "${action.name}" declared in extension.json`);
            }
            return { ...action, handler: actionHandlers[action.name] };
        }),
        open: async ctx => {
            let panel = panels.get(ctx.instanceId);
            if (!panel) {
                panel = startCalendarServer();
                panels.set(ctx.instanceId, panel);
                try {
                    await panel;
                } catch (error) {
                    panels.delete(ctx.instanceId);
                    throw error;
                }
            }
            return { title: "The Daily Letdown", url: (await panel).url };
        },
        onClose: async ctx => {
            const panel = panels.get(ctx.instanceId);
            panels.delete(ctx.instanceId);
            if (panel) await (await panel).close();
        },
    })],
});
