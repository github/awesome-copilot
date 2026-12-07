// Extension: thought-map
// Live whiteboard that visualizes the conversation's ideas, decisions, questions and their
// relationships. A background facilitator agent updates the map after each turn and briefs the
// main agent only when the user points at something, so the assistant can focus on the conversation.
// An alternative "assistant" mode (the main agent updates the map itself every turn) is kept in the
// code; add it to AVAILABLE_MODES to bring it back, along with the Kept-by switch on the canvas.
// User selections on the canvas reach the main agent with the next prompt.

import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { joinSession, createCanvas } from "@github/copilot-sdk/extension";
import { MapStore, NODE_TYPES, EDGE_KINDS, STATUSES } from "./lib/store.mjs";
import { startMapServer } from "./lib/server.mjs";
import { readPrompt, SYNC_TAG } from "./lib/prompt.mjs";
import { TurnLog } from "./lib/turnlog.mjs";
import { createFacilitator } from "./lib/facilitator.mjs";
import { getSettings, saveSettings, settingsFile } from "./lib/settings.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.normalize(path.join(here, "web"));
// Modes offered to the user; the first is the default. Supported: "facilitator", "assistant".
const AVAILABLE_MODES = ["facilitator"];
const BRIEF_WAIT_MS = 15000;

let session;
let store;
let turnLog;
let serverPromise;
let syncedThisTurn = true;
let remindedTurn = -1;
// Turn whose assistant excerpt is being recorded; null while handling non-user prompts.
let recordingTurn = null;
// True while the main agent answers the extension's own sync reminder (not part of the conversation).
let internalTurn = false;

// The host may re-open an existing canvas during joinSession (before `session` is assigned),
// so resolve the session folder without depending on the session object.
function sessionFilesDir() {
    if (session?.workspacePath) return path.join(session.workspacePath, "files");
    if (process.env.SESSION_ID) {
        const home = process.env.COPILOT_HOME || path.join(os.homedir(), ".copilot");
        return path.join(home, "session-state", process.env.SESSION_ID, "files");
    }
    const m = here.match(/^(.*[\\/]session-state[\\/][^\\/]+)[\\/]extensions[\\/]/);
    return m ? path.join(m[1], "files") : path.join(here, "data");
}

function getStore() {
    store ??= new MapStore(path.join(sessionFilesDir(), "thought-map.json"));
    return store;
}

function getLog() {
    turnLog ??= new TurnLog(path.join(sessionFilesDir(), "thought-map-log.json"), { canWrite: () => getStore().state.active });
    return turnLog;
}

const warn = (m) => session?.log(m, { level: "warning" });
const hasItems = () => Object.values(getStore().state.nodes).some((n) => n.type !== "topic");

const facilitator = createFacilitator({ getStore, getLog, getSession: () => session, onLog: warn });

function getServer() {
    serverPromise ??= startMapServer({
        store: getStore(),
        webDir,
        log: warn,
        onAsk: async (text) => {
            await session.send({ prompt: text });
        },
        onSelect: (ids) => facilitator.onSelection(ids),
        onMode: (mode) => applyMode(mode),
        onFacChat: (text) => {
            messageFacilitator(text).catch((e) => warn(`Thought Map facilitator chat: ${e?.message || e}`));
        },
        onFacNoteRemove: (id) => getStore().removeFacNote(id),
        getPreview: () => selectionPreview(),
        getSettings: () => ({ ...getSettings(), file: settingsFile() }),
        onSettings: (patch) => {
            const before = getSettings();
            const next = saveSettings(patch);
            // Switching from "only when asked" to automatic maps whatever is waiting.
            if (before.updateEvery !== next.updateEvery && next.updateEvery > 0 && getLog().pendingCount() >= next.updateEvery) facilitator.requestSync();
            return next;
        },
        onSyncNow: () => facilitator.requestSync(),
        listModels: () => listModels(),
    });
    return serverPromise;
}

function startBackfill() {
    facilitator.backfill().catch((e) => {
        getStore().setFacilitator({ status: "error", detail: "", error: `Couldn't build the map from earlier turns: ${e?.message || e}` });
    });
}

// Models this chat can use, with their reasoning levels, for the facilitator settings.
// The selection policy is the authoritative source of per-model reasoning levels and price tiers.
let modelsCache = null;
async function listModels() {
    if (modelsCache && Date.now() - modelsCache.at < 10 * 60 * 1000) return modelsCache.models;
    const res = await session.rpc.model.list();
    let policy = [];
    try {
        const p = await session.rpc.model.getSelectionPolicy();
        policy = p?.ready ? p.models || [] : [];
    } catch {
        /* older runtimes: fall back to the list's own fields */
    }
    // Native Copilot models carry providerId "copilot"; other providers' entries are qualified ids.
    const byId = new Map();
    for (const e of policy) if (!e.providerId || e.providerId === "copilot") if (!byId.has(e.modelId)) byId.set(e.modelId, e);
    const models = (res?.list || [])
        .filter((m) => m && typeof m.id === "string" && m.policy?.state !== "disabled")
        .map((m) => {
            const pol = byId.get(m.id);
            const listEfforts = m.supportedReasoningEfforts || m.capabilities?.supports?.reasoning_effort;
            return {
                id: m.id,
                name: m.name || m.id,
                efforts: pol?.reasoningEfforts || (Array.isArray(listEfforts) ? listEfforts : []),
                defaultEffort: pol?.defaultReasoningEffort || m.defaultReasoningEffort || "",
                price: pol?.priceCategory || m.modelPickerPriceCategory || m.model_picker_price_category || "",
                needsEnablement: !!pol?.needsEnablement,
            };
        })
        .filter((m) => !m.needsEnablement);
    modelsCache = { at: Date.now(), models };
    return models;
}

async function applyMode(mode) {
    const st = getStore();
    if (!AVAILABLE_MODES.includes(mode)) return false;
    if (st.state.mode === mode) return true;
    st.setMode(mode);
    // Turns logged so far were already mapped under the previous mode.
    facilitator.reset();
    try {
        await session.setTools(toolsFor(mode));
    } catch (e) {
        warn(`Thought Map: couldn't switch tools for ${mode} mode: ${e?.message || e}`);
    }
    if (mode === "facilitator") {
        st.setFacilitator({ status: "idle", detail: "Watching the conversation", error: null, lastSyncedTurn: st.state.turn });
        if (st.state.active && !hasItems()) startBackfill();
    }
    return true;
}

// ---------- tools ----------

const summarize = (r) => {
    const s = getStore().state;
    const bits = [];
    if (r.added.length) bits.push(`added ${r.added.join(", ")}`);
    if (r.updated.length) bits.push(`updated ${[...new Set(r.updated)].join(", ")}`);
    if (r.removed.length) bits.push(`removed ${r.removed.join(", ")}`);
    if (r.linked) bits.push(`${r.linked} link(s)`);
    if (r.unlinked) bits.push(`${r.unlinked} unlink(s)`);
    const head = bits.length ? `Map synced: ${bits.join("; ")}.` : "Map unchanged.";
    const warnText = r.warnings.length ? ` Warnings: ${r.warnings.join(" | ")}` : "";
    const auto = r.flow?.auto?.length ? ` Auto-fixed: ${r.flow.auto.join("; ")}.` : "";
    const flow = r.flow?.issues?.length
        ? `\nFlow issues (fix with one more thought_map_update call):\n${r.flow.issues.map((i) => `- ${i}`).join("\n")}`
        : " Flow check passed.";
    return `${head} Now ${Object.keys(s.nodes).length} nodes / ${Object.keys(s.edges).length} links.${warnText}${auto}${flow}`;
};

const opSchema = {
    type: "object",
    properties: {
        op: {
            type: "string",
            enum: ["add_node", "update_node", "remove_node", "merge_nodes", "add_edge", "remove_edge", "focus", "set_title", "note_turn"],
        },
        id: { type: "string", description: "Node id (short kebab-case). For add_node you may choose it so later ops in the same batch can reference it." },
        label: { type: "string", description: "Short title, ≤ 7 words." },
        summary: { type: "string", description: "1–2 sentence gist." },
        type: { type: "string", enum: NODE_TYPES },
        status: { type: "string", enum: STATUSES },
        group: { type: "string", description: "Id of a topic node this item belongs to." },
        importance: { type: "integer", minimum: 1, maximum: 3 },
        source: { type: "string", description: "add_edge/remove_edge: from node id" },
        target: { type: "string", description: "add_edge/remove_edge: to node id" },
        kind: { type: "string", enum: EDGE_KINDS },
        keep: { type: "string", description: "merge_nodes: id to keep" },
        remove: { type: "array", items: { type: "string" }, description: "merge_nodes: ids to fold into keep" },
        ids: { type: "array", items: { type: "string" }, description: "focus: ids the current reply is about" },
        title: { type: "string", description: "set_title: map title" },
        turn: { type: "integer", description: "Backfill only: conversation turn this op belongs to." },
        user: { type: "string", description: "note_turn: user message excerpt" },
        assistant: { type: "string", description: "note_turn: assistant reply excerpt" },
    },
    required: ["op"],
};

const ASSISTANT_TOOLS = [
    {
        name: "thought_map_update",
        description:
            "Sync the live Thought Map canvas with the conversation using incremental ops. Model the chat as a story: question → options (alternative) → chosen option becomes the decision (answers the question; reasons support it; objections contradict the options they rule out) → leads_to the next question or action, with short labels on cross-topic links. Call once per turn before your final reply (ops: [] when nothing changed); the result reports flow issues to fix with one more call.",
        skipPermission: true,
        defer: "never",
        parameters: {
            type: "object",
            properties: { ops: { type: "array", items: opSchema } },
            required: ["ops"],
        },
        handler: async ({ ops }) => {
            const st = getStore();
            if (st.state.mode !== "assistant") return "The facilitator keeps the map in this mode; no update needed.";
            const r = st.applyOps(ops, { by: "agent" });
            syncedThisTurn = true;
            return summarize(r);
        },
    },
    {
        name: "thought_map_read",
        description: "Read Thought Map details: full outline, or given node ids with summaries, links and the conversation excerpts they came from.",
        skipPermission: true,
        parameters: {
            type: "object",
            properties: { ids: { type: "array", items: { type: "string" } } },
        },
        handler: async ({ ids }) => {
            const st = getStore();
            if (!ids?.length) return st.renderContext();
            const turns = ids.flatMap((id) => st.state.nodes[id]?.turns || []);
            return `${st.describeNodes(ids)}\n\nConversation excerpts:\n${st.excerpts(turns)}`;
        },
    },
];

const FACILITATOR_TOOLS = [
    {
        name: "thought_map_context",
        description:
            "Ask the conversation's facilitator (who maintains the Thought Map) for context from earlier in this conversation. Use it only when your own context lacks it, e.g. older turns were compacted out of your memory, or you need the map's view of how items connect. Pass map item ids for a briefing on them, and/or a question like \"what did we decide about X, and why?\". Answers cite turns.",
        skipPermission: true,
        defer: "never",
        parameters: {
            type: "object",
            properties: {
                ids: { type: "array", items: { type: "string" }, description: "Map item ids to be briefed on." },
                question: { type: "string", description: "What you need to know from earlier in the conversation." },
            },
        },
        handler: async ({ ids, question }) => {
            const st = getStore();
            const valid = (ids || []).filter((id) => st.state.nodes[id]);
            if (question) return facilitator.answer(question, valid);
            if (valid.length) return (await facilitator.briefFor(valid, 180000)).text;
            return `Map outline:\n${st.renderOutline()}`;
        },
    },
];

const toolsFor = (mode) => (mode === "facilitator" ? FACILITATOR_TOOLS : ASSISTANT_TOOLS);

// ---------- context for the main agent in facilitator mode ----------

// The main agent already holds the conversation, so it's only told what it can't see itself:
// which items the user pointed at, map edits the user made, and (only for turns compacted out of
// its context) the facilitator's briefing. Nothing is added on ordinary turns.
async function facilitatorContext() {
    const st = getStore();
    const s = st.state;
    const parts = [];
    if (st.selectionIsFresh()) {
        const ids = s.selection.ids.filter((id) => s.nodes[id]);
        parts.push(
            'The user selected these on the Thought Map for this message; resolve "this/it/these" to them. They came from this conversation, so rely on your own memory of it:',
            st.pointer(ids),
        );
        if (facilitator.wantsBriefing(ids)) {
            const brief = await facilitator.briefFor(ids, BRIEF_WAIT_MS);
            const why = st.needsBriefing(ids) ? "Those turns were compacted out of your context. " : "";
            parts.push(
                brief.source === "facilitator"
                    ? `${why}The facilitator's briefing:\n${brief.text}`
                    : `${why}What the map recorded:\n${brief.text}`,
            );
        }
    }
    const edits = st.takeUserEdits();
    if (edits.length) {
        parts.push(`Since your last reply the user changed the Thought Map:\n${edits.map((e) => `- ${e.text}${e.source === "facilitator chat" ? " (via the facilitator)" : ""}`).join("\n")}`);
    }
    if (!parts.length) return null;
    return ["<thought_map>", ...parts, "</thought_map>"].join("\n");
}

// What the side sheet shows under "What Copilot will be told" for the current selection.
function selectionPreview() {
    const st = getStore();
    const ids = st.state.selection.ids.filter((id) => st.state.nodes[id]);
    if (!ids.length) return null;
    const key = st.briefKey(ids);
    const briefing = facilitator.wantsBriefing(ids);
    const b = briefing ? st.state.briefs?.[key] : null;
    return {
        key,
        text: st.pointer(ids),
        briefing,
        compacted: st.needsBriefing(ids),
        briefStatus: b?.status || (briefing ? "pending" : null),
        briefText: b?.text || "",
        edits: (st.state.userEdits || []).map((e) => e.text),
    };
}

// ---------- private channel to the facilitator ----------

async function messageFacilitator(text, { reply } = {}) {
    const st = getStore();
    const msg = String(text || "").trim();
    if (!msg) {
        reply?.("Usage: /map <message for the facilitator>, e.g. /map merge the two sync options");
        return;
    }
    if (!st.state.active) {
        reply?.("Open the Thought Map first (ask Copilot to open it); then the facilitator can take messages.");
        return;
    }
    reply?.("Sent privately to the Thought Map facilitator. Its reply appears in the map's facilitator chat.");
    const res = await facilitator.chat(msg);
    if (res?.reply) reply?.(`Facilitator: ${res.reply}`);
}

const commandReply = (m) => session?.log(m, { ephemeral: true });
const FACILITATOR_COMMAND = /^\/(map|facilitator)\b\s*([\s\S]*)$/i;

// ---------- session ----------

// Maps saved under a mode that's no longer offered (e.g. older Copilot-kept maps) switch to the default.
{
    const st = getStore();
    if (!AVAILABLE_MODES.includes(st.state.mode)) {
        st.setMode(AVAILABLE_MODES[0]);
        if (AVAILABLE_MODES[0] === "facilitator") st.setFacilitator({ status: "idle", detail: "Watching the conversation", error: null, lastSyncedTurn: st.state.turn });
    }
    st.state.modes = AVAILABLE_MODES;
}

const multiMode = AVAILABLE_MODES.length > 1;
const MAP_DESCRIPTION = multiMode
    ? "Live whiteboard of this conversation's ideas, options, decisions, questions and how they connect; the user can select items to discuss and the agent sees the selection. Open it when the user asks for the Thought Map (or a conversation map/whiteboard). In assistant mode, right after opening an empty map, build it from the conversation so far with thought_map_update (note_turn + turn on each op to backfill earlier turns); in facilitator mode a background facilitator builds and maintains it. Switch modes with the set_mode action."
    : "Live whiteboard of this conversation's ideas, options, decisions, questions and how they connect, kept up to date by a background facilitator; when the user selects items, you get the facilitator's briefing on them. Open it when the user asks for the Thought Map (or a conversation map/whiteboard). The facilitator builds the map from the conversation so far on its own; don't build or update it yourself.";

const setModeAction = {
    name: "set_mode",
    description:
        'Choose who keeps the map in sync: "assistant" (the main agent updates it every turn) or "facilitator" (a background agent updates it and briefs the main agent when the user selects items).',
    inputSchema: { type: "object", properties: { mode: { type: "string", enum: AVAILABLE_MODES } }, required: ["mode"] },
    handler: async (ctx) => {
        const mode = ctx?.input?.mode;
        const ok = await applyMode(mode);
        return ok ? `Thought Map is now kept by the ${mode === "facilitator" ? "facilitator" : "assistant"}.` : `Unknown mode "${mode}".`;
    },
};

session = await joinSession({
    tools: { definitions: toolsFor(getStore().state.mode) },
    workflows: [facilitator.workflow],
    interaction: {
        commands: ["map", "facilitator"].map((name) => ({
            name,
            description: "Message the Thought Map facilitator privately (Copilot doesn't see it), e.g. /map merge the two sync options",
            handler: async (ctx) => messageFacilitator(ctx?.args, { reply: commandReply }),
        })),
    },
    hooks: {
        handlers: {
            onUserPromptSubmitted: async (input) => {
                const st = getStore();
                const p = readPrompt(input.prompt);
                // If the app passes "/map …" through as an ordinary message, keep it out of the conversation.
                const direct = p.isUser && p.gist.match(FACILITATOR_COMMAND);
                if (direct) {
                    messageFacilitator(direct[2], { reply: commandReply }).catch(() => {});
                    return { decision: "block", reason: "Sent privately to the Thought Map facilitator; its reply appears in the map's facilitator chat." };
                }
                if (p.internal === "facilitator") return;
                if (p.internal === "reminder") {
                    internalTurn = true;
                    return;
                }
                internalTurn = false;
                if (p.isUser) {
                    recordingTurn = st.beginTurn(p.gist);
                    getLog().setUser(recordingTurn, p.gist);
                    syncedThisTurn = false;
                } else {
                    recordingTurn = null;
                    if (p.background && st.state.turn) getLog().addEvent(st.state.turn, p.background);
                }
                if (!st.state.active) return;
                if (st.state.mode === "facilitator") {
                    const extra = await facilitatorContext();
                    return extra ? { additionalContext: extra } : undefined;
                }
                return { additionalContext: st.renderContext() };
            },
            onAgentStop: async (input) => {
                const st = getStore();
                if (!st.state.active || st.state.mode !== "assistant" || syncedThisTurn || input.stopHookActive || remindedTurn === st.state.turn) return;
                remindedTurn = st.state.turn;
                return {
                    decision: "block",
                    reason: `${SYNC_TAG} Sync reminder: you didn't update the Thought Map this turn. Call thought_map_update with this turn's changes following the flow recipe (ops: [] if none). Don't repeat your answer; a one-line acknowledgement is enough.`,
                };
            },
        },
    },
    canvases: {
        definitions: [
            createCanvas({
                id: "thought-map",
                displayName: "Thought Map",
                description: MAP_DESCRIPTION,
                inputSchema: { type: "object", properties: {} },
                actions: [
                    {
                        name: "get_selection",
                        description: "Return the nodes the user currently has selected on the map.",
                        handler: async () => {
                            const st = getStore();
                            return st.state.selection.ids.length ? st.describeNodes(st.state.selection.ids) : "Nothing selected.";
                        },
                    },
                    {
                        name: "sync_now",
                        description:
                            "Facilitator mode: map the latest turns now instead of waiting for the end of the turn. Pass turns to re-map specific earlier turns (the facilitator repairs what it mapped for them). Returns the facilitator's status.",
                        inputSchema: { type: "object", properties: { turns: { type: "array", items: { type: "integer" } } } },
                        handler: async (ctx) => {
                            const st = getStore();
                            if (st.state.mode !== "facilitator") return "Only available when the facilitator keeps the map.";
                            const turns = (ctx?.input?.turns || []).filter((t) => Number.isInteger(t) && t >= 1 && t <= st.state.turn).sort((a, b) => a - b);
                            const r = await facilitator.requestSync(turns.length ? turns : undefined, { remap: turns.length > 0 });
                            const f = st.state.facilitator || {};
                            return r
                                ? `Synced turn(s) ${r.turns.join(", ")}: ${r.changes} change(s). ${f.detail || ""}${r.issues.length ? ` Open flow issues: ${r.issues.join(" | ")}` : ""}`
                                : `Nothing new to map. Status: ${f.status}${f.error ? ` (${f.error})` : ""}.`;
                        },
                    },
                    ...(multiMode ? [setModeAction] : []),
                ],
                open: async () => {
                    const st = getStore();
                    if (!st.state.active) st.setActive(true);
                    const srv = await getServer();
                    if (st.state.mode === "facilitator" && !hasItems()) startBackfill();
                    return { title: "Thought Map", url: srv.url };
                },
            }),
        ],
    },
});

session.on("assistant.message", (event) => {
    const d = event?.data || {};
    if (event?.agentId || d.parentToolCallId || !d.content) return;
    const st = getStore();
    if (internalTurn || !st.state.turn) return;
    try {
        getLog().appendAssistant(st.state.turn, d.content);
        if (recordingTurn === st.state.turn) st.recordAssistant(d.content);
    } catch {
        /* best effort */
    }
});

session.on("tool.execution_start", (event) => {
    if (event?.agentId) return;
    const name = event?.data?.toolName;
    const st = getStore();
    if (!name || name.startsWith("thought_map_") || internalTurn || !st.state.turn) return;
    getLog().addTool(st.state.turn, name);
});

session.on("session.idle", (event) => {
    if (event?.agentId) return;
    const st = getStore();
    if (!st.state.active) return;
    if (st.state.mode !== "facilitator") {
        getLog().takeDirty();
        return;
    }
    const every = getSettings().updateEvery;
    const pending = getLog().pendingCount();
    if (every > 0 && pending >= every) facilitator.requestSync();
    else if (pending !== (st.state.facilitator?.pending || 0)) st.setFacilitator({ pending });
});

// Track when older turns leave the main agent's context, so briefings are added only then.
session.on((event) => {
    if (event?.agentId) return;
    const st = getStore();
    const d = event?.data || {};
    if (event.type === "session.compaction_complete" || event.type === "session.truncation") {
        if (d.error || d.messagesRemoved === 0 || d.messagesRemovedDuringTruncation === 0) return;
        if (st.state.turn > 1) st.markCompacted(st.state.turn - 1);
    } else if (event.type === "session.context_cleared") {
        st.markCompacted(st.state.turn);
    }
});
