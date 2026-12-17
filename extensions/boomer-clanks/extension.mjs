/**
 * Boomer Clanks: ten office workers email each other about whatever Copilot is doing.
 *
 * office.mjs turns session events into email, server.mjs shows them in the panel, and this file connects both to Copilot.
 */
import { CanvasError, createCanvas, joinSession } from "@github/copilot-sdk/extension";
import manifest from "./extension.json" with { type: "json" };
import { createOffice } from "./office.mjs";
import { startServer } from "./server.mjs";

/** Panels that are open or opening. Each one is the promise of its server. */
const panels = new Map();
/** The office they all show. It exists, and listens to the session, only while there is a panel. */
let current = null;

/** Starts listening to the session, and catches up on whatever happened in it before. */
function openOffice(root) {
    const office = createOffice({ root });
    let early = [];
    let closed = false;
    let stopListening = () => {};

    async function catchUp() {
        const session = await joining;
        if (closed) return;
        stopListening = session.on(event => {
            if (early) early.push(event);
            else office.handle(event);
        });
        try {
            await replay(session, office);
        } catch (error) {
            // The office still works. It just missed the morning.
            process.stderr.write(`[boomer-clanks] Could not catch up on the session: ${error.message}\n`);
        }
        // These are whole events, with everything the office leaves out, so they must not outlive this.
        const waiting = early;
        early = null;
        for (const event of waiting) office.handle(event);
    }

    return {
        office,
        ready: catchUp(),
        close() {
            closed = true;
            stopListening();
        },
    };
}

async function replay(session, office) {
    const history = await session.getEvents();
    for (const event of history) office.handle(event);
    // Copilot doesn't store the event that says it finished, so ask whether the last request is still going.
    if ((await session.rpc.metadata.isProcessing()).processing) return;
    const last = type => history.findLastIndex(event => event.type === type && !event.agentId);
    office.handle({ type: "session.idle", data: { aborted: last("abort") > last("user.message") }, timestamp: history.at(-1)?.timestamp });
}

async function openPanel(root) {
    current ??= openOffice(root);
    const { office, ready } = current;
    await ready;
    return startServer(office);
}

/** Forgets a panel. When the last one goes, the office stops listening and is forgotten too. */
function leave(instanceId) {
    panels.delete(instanceId);
    if (panels.size) return;
    current?.close();
    current = null;
}

function currentOffice() {
    if (!current) throw new CanvasError("office_closed", "Open the Boomer Clanks canvas first.");
    return current;
}

const [declaration] = manifest.canvases;
const handlers = {
    get_log: async () => {
        const { office, ready } = currentOffice();
        await ready;
        return office.log();
    },
    call_meeting: async ctx => {
        const { office, ready } = currentOffice();
        await ready;
        return office.callMeeting(ctx.input?.topic);
    },
};

const joining = joinSession({
    canvases: [createCanvas({
        ...declaration,
        actions: declaration.actions.map(action => ({ ...action, handler: handlers[action.name] })),
        open: async ({ instanceId, session }) => {
            // The process may have started somewhere else, such as ~/.copilot, so the session says where the project is.
            if (!panels.has(instanceId)) panels.set(instanceId, openPanel(session?.workingDirectory));
            const panel = panels.get(instanceId);
            try {
                return { url: (await panel).url, title: declaration.displayName };
            } catch (error) {
                if (panels.get(instanceId) === panel) leave(instanceId);
                throw error;
            }
        },
        onClose: async ({ instanceId }) => {
            const panel = panels.get(instanceId);
            if (!panel) return;
            leave(instanceId);
            // It may still be opening. A panel that never opened has nothing to close, and open() has reported why.
            const server = await panel.catch(() => null);
            await server?.close();
        },
    })],
});
await joining;
