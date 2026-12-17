/**
 * Boomer Clanks: ten office workers email each other about whatever Copilot is doing.
 *
 * office.mjs turns session events into email, server.mjs shows them in the panel, and this file connects both to Copilot.
 */
import { CanvasError, createCanvas, joinSession } from "@github/copilot-sdk/extension";
import manifest from "./extension.json" with { type: "json" };
import { createOffice } from "./office.mjs";
import { startServer } from "./server.mjs";

const panels = new Map();
let office;
let ready;

/** Opens the office, and catches it up on whatever happened in the session before the panel did. */
async function openOffice(session) {
    const early = [];
    let caughtUp = false;
    office = createOffice({ root: process.cwd() });
    session.on(event => {
        if (caughtUp) office.handle(event);
        else early.push(event);
    });
    try {
        for (const event of await session.getEvents()) office.handle(event);
    } catch (error) {
        // The office still works. It just missed the morning.
        process.stderr.write(`[boomer-clanks] Could not read earlier events: ${error.message}\n`);
    }
    caughtUp = true;
    for (const event of early) office.handle(event);
}

function current() {
    if (!office) throw new CanvasError("office_closed", "Open the Boomer Clanks canvas first.");
    return office;
}

const [declaration] = manifest.canvases;
const handlers = {
    get_log: () => current().log(),
    call_meeting: ctx => current().callMeeting(ctx.input?.topic),
};

const joining = joinSession({
    canvases: [createCanvas({
        ...declaration,
        actions: declaration.actions.map(action => ({ ...action, handler: handlers[action.name] })),
        open: async ctx => {
            ready ??= joining.then(openOffice);
            await ready;
            let panel = panels.get(ctx.instanceId);
            if (!panel) {
                panel = startServer(office).catch(error => {
                    panels.delete(ctx.instanceId);
                    throw error;
                });
                panels.set(ctx.instanceId, panel);
            }
            return { url: (await panel).url, title: declaration.displayName };
        },
        onClose: async ctx => {
            const panel = panels.get(ctx.instanceId);
            panels.delete(ctx.instanceId);
            if (panel) await (await panel).close();
        },
    })],
});
await joining;
