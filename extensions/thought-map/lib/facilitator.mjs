// The Facilitator: a background agent that keeps the Thought Map in sync and briefs the main
// assistant, so the assistant can focus on the conversation. Each job runs as a short workflow
// with one workflow-owned subagent (small model, no tools); results are applied in-process.

import { defineWorkflow } from "@github/copilot-sdk/extension";
import { modelRules, NODE_TYPES, EDGE_KINDS, STATUSES } from "./store.mjs";
import { readPrompt, SYNC_TAG } from "./prompt.mjs";
import { getSettings, globalInstructions, DEFAULTS, DETAIL } from "./settings.mjs";

export const DEFAULT_MODEL = DEFAULTS.model;
export const DEFAULT_EFFORT = DEFAULTS.effort;
const AGENT_TIMEOUT_S = 240;
const BACKFILL_CHUNK = 5;
const PRI = { answer: 9, chat: 8, briefNow: 7, sync: 5, briefAhead: 2 };

const clip = (s, n) => {
    const t = String(s ?? "").trim();
    return t.length > n ? `${t.slice(0, n - 1)}…` : t;
};

// Resolves with the promise's value, or null after ms; never leaves a timer behind.
function within(promise, ms) {
    let timer;
    return Promise.race([promise, new Promise((r) => (timer = setTimeout(() => r(null), ms)))]).finally(() => clearTimeout(timer));
}

const PERSONA = `You are the Facilitator for a live conversation between a user and an AI assistant (GitHub Copilot). You never speak in that conversation and you have no tools; work only from the material in each request.
Your jobs:
1. Keep the Thought Map (a visual story of the discussion that the user watches beside the chat) accurate and easy to follow, by returning incremental edit ops as JSON.
2. When the assistant has lost older turns to context compaction, brief it on the map items the user points at.
3. Talk with the user directly in a private side channel when they message you, about the map, its layout and how you keep it. The assistant never sees that channel.
Be faithful: capture only what was actually said, asked or decided; never invent decisions, numbers or claims. Prefer fewer, clearer items over many small ones. Follow the user's standing instructions for the map.`;

const OPS = ["add_node", "update_node", "remove_node", "merge_nodes", "add_edge", "remove_edge", "focus", "set_title"];

const OPS_SPEC = `Ops (JSON objects):
- {"op":"add_node","id":"kebab-id","label":"≤ 7 words","type":"${NODE_TYPES.join("|")}","summary":"1–2 sentences","status":"${STATUSES.join("|")}","group":"<topic id>","importance":1|2|3}
- {"op":"update_node","id":"…", plus any of label, summary, type, status, group, importance}
- {"op":"merge_nodes","keep":"id","remove":["id"]}
- {"op":"remove_node","id":"…"}
- {"op":"add_edge","source":"id","target":"id","kind":"${EDGE_KINDS.join("|")}","label":"optional 1–2 words"}
- {"op":"remove_edge","source":"id","target":"id"}
- {"op":"focus","ids":["…"]}  (the items the turn was about; put it last)
- {"op":"set_title","title":"…"}  (only while the map has its placeholder title)
Topics are add_node with type "topic"; items join a topic through "group". Reuse existing ids; never duplicate an item.`;

// The modeling rules, sized to the configured detail level.
function rulesText() {
    const d = DETAIL[getSettings().detail] || DETAIL.balanced;
    const rules = modelRules({ maxNew: d.maxNew }).map((r, i) => `${i + 1}. ${r}`);
    if (d.guide) rules.push(`${rules.length + 1}. ${d.guide}`);
    return rules.join("\n");
}

const SYNC_SCHEMA = {
    type: "object",
    required: ["ops", "note"],
    properties: {
        ops: {
            type: "array",
            items: {
                type: "object",
                required: ["op"],
                properties: {
                    op: { type: "string", enum: OPS },
                    id: { type: "string" },
                    label: { type: "string" },
                    summary: { type: "string" },
                    type: { type: "string" },
                    status: { type: "string" },
                    group: { type: "string" },
                    importance: { type: "integer" },
                    source: { type: "string" },
                    target: { type: "string" },
                    kind: { type: "string" },
                    keep: { type: "string" },
                    remove: { type: "array", items: { type: "string" } },
                    ids: { type: "array", items: { type: "string" } },
                    title: { type: "string" },
                },
            },
        },
        note: { type: "string" },
    },
};

const CHAT_SCHEMA = {
    type: "object",
    required: ["reply", "ops", "remember"],
    properties: {
        reply: { type: "string" },
        ops: SYNC_SCHEMA.properties.ops,
        layout: {
            type: "object",
            properties: {
                cols: { type: "integer" },
                collapse: { type: "array", items: { type: "string" } },
                expand: { type: "array", items: { type: "string" } },
                unpin: { type: "boolean" },
            },
        },
        remember: { type: "string" },
        forget: { type: "array", items: { type: "string" } },
    },
};

const LAYOUT_SPEC = `Layout controls (optional "layout" object; the canvas re-arranges immediately and keeps card order):
- "cols": cards per row in every lane, 1–8. Fewer = narrower and taller (more vertical), more = wider. 0 = fit the user's panel (default).
- "collapse" / "expand": topic ids ("*" for all). A collapsed topic shows as one card with its outcome.
- "unpin": true puts cards the user dragged back into the lanes.
Changing structure also changes the layout: each topic is its own lane, so splitting a big topic into several (add topics, move items with update_node "group") gives more, shorter lanes stacked vertically, and moving an item to another topic moves it to that lane. Links never move cards.`;

export function createFacilitator({ getStore, getLog, getSession, onLog }) {
    const jobs = new Map();
    const queue = [];
    const pendingBriefs = new Map();
    let seq = 0;
    let running = false;
    let syncQueued = false;
    let selectTimer = null;

    const workflow = defineWorkflow({
        meta: {
            name: "thought-map-facilitator",
            description:
                "Internal to the Thought Map extension: a background facilitator that keeps the map in sync and prepares briefings. The extension starts it; don't run it directly.",
            phases: [{ title: "Facilitate" }],
        },
        agents: {
            facilitator: {
                name: "thought-map-facilitator",
                displayName: "Thought Map facilitator",
                description: "Keeps the Thought Map in sync and briefs the assistant.",
                prompt: PERSONA,
                tools: [],
                infer: false,
            },
        },
        run: async (ctx) => {
            const job = jobs.get(ctx.args?.jobId);
            if (!job) return { skipped: true };
            return await job.exec(ctx);
        },
    });

    async function callAgent(ctx, prompt, { schema, label }) {
        const cfg = getSettings();
        const model = cfg.model || DEFAULT_MODEL;
        const reasoningEffort = cfg.effort || undefined;
        const base = { label, timeoutSeconds: AGENT_TIMEOUT_S, ...(schema ? { schema } : {}) };
        let timedOut = false;
        let firstError = null;
        const attempt = async (p, opts, { soft = false } = {}) => {
            try {
                return await ctx.agent(p, opts);
            } catch (e) {
                if (/workflow_agent_timeout/.test(String(e?.data?.code || e?.message))) {
                    timedOut = true;
                    return null;
                }
                if (ctx.signal?.aborted || !soft) throw e;
                firstError = e;
                return null;
            }
        };
        const dedicated = { ...base, model, ...(reasoningEffort ? { reasoningEffort } : {}), ...(ctx.agents?.facilitator ? { agent: ctx.agents.facilitator } : {}) };
        let out = await attempt(ctx.agents?.facilitator ? prompt : `${PERSONA}\nDo not call any tools.\n\n${prompt}`, dedicated, { soft: true });
        // Fall back to a plain subagent on the chat's own model if the configured model or the
        // dedicated agent can't run (but don't pay for a second slow attempt after a timeout).
        if (out == null && !timedOut) {
            out = await attempt(`${PERSONA}\nDo not call any tools.\n\n${prompt}`, { ...base, label: `${label}:fallback` });
            if (out != null && firstError) {
                getStore().setFacilitator({ warning: `${model}${reasoningEffort ? ` (${reasoningEffort})` : ""} didn't run (${clip(firstError?.message || firstError, 120)}), so the chat's own model was used. Check the facilitator settings.` });
            }
        } else if (out != null && getStore().state.facilitator?.warning) {
            getStore().setFacilitator({ warning: null });
        }
        return out;
    }

    // ---------- queue ----------

    function enqueue(kind, pri, exec, { skip } = {}) {
        const job = { kind, pri, exec, skip, at: Date.now() };
        job.promise = new Promise((resolve, reject) => {
            job.resolve = resolve;
            job.reject = reject;
        });
        queue.push(job);
        queue.sort((a, b) => b.pri - a.pri || a.at - b.at);
        queueMicrotask(pump);
        return job;
    }

    async function pump() {
        if (running) return;
        running = true;
        try {
            while (queue.length) {
                const job = queue.shift();
                if (job.skip?.(job)) {
                    job.resolve(null);
                    continue;
                }
                try {
                    job.resolve(await runJob(job));
                } catch (e) {
                    job.reject(e);
                }
            }
        } finally {
            running = false;
        }
    }

    async function runJob(job) {
        const id = `job-${Date.now().toString(36)}-${++seq}`;
        jobs.set(id, job);
        try {
            const res = await getSession().workflow.run(workflow, {
                args: { jobId: id, kind: job.kind },
                notifyOnComplete: false,
                logPhaseNames: false,
            });
            if (res?.status !== "completed") throw new Error(res?.error || res?.reason || `facilitator run ${res?.status || "failed"}`);
            return res.result ?? null;
        } finally {
            jobs.delete(id);
        }
    }

    // ---------- sync ----------

    function turnBlock(n) {
        const st = getStore();
        const t = getLog().get(n) || {};
        const ex = st.state.turns[n] || {};
        const tools = Object.entries(t.tools || {})
            .map(([k, v]) => `${k}×${v}`)
            .join(", ");
        return [
            `--- Turn ${n} ---`,
            `USER: ${t.user || ex.user || "(no user message; background activity)"}`,
            ...(t.events || []).map((e) => `EVENT: ${e}`),
            `ASSISTANT: ${t.assistant || ex.assistant || "(no reply recorded)"}`,
            tools ? `Assistant used tools: ${tools}` : "",
        ]
            .filter(Boolean)
            .join("\n");
    }

    function syncPrompt(turns, { remap = false } = {}) {
        const st = getStore();
        const s = st.state;
        const first = turns[0];
        const last = turns[turns.length - 1];
        // Where the story stood before these turns, so new items can continue the through-line.
        const anchors = Object.values(s.nodes)
            .filter((n) => n.type !== "topic" && n.createdTurn < first && (n.type === "decision" || n.type === "question"))
            .sort((a, b) => b.createdTurn - a.createdTurn)
            .slice(0, 2)
            .map((n) => `${n.id} (${n.type}, T${n.createdTurn}) "${n.label}"`);
        return [
            `${SYNC_TAG} SYNC: update the Thought Map for turn${turns.length > 1 ? "s" : ""} ${turns.join(", ")}.`,
            `Map title: "${s.title}"${s.title === "Conversation map" ? " (placeholder: set a real one)" : ""}.`,
            standingNotes(),
            st.renderOutline({ selection: [] }),
            anchors.length ? `The story before turn ${first} ended at: ${anchors.join("; ")}. If the new turn follows on, link its first new question or decision from there with leads_to + a 1–2 word label.` : "",
            s.flowIssues?.length ? `Flow issues left from the last update (fix if still relevant):\n${s.flowIssues.map((i) => `- ${i}`).join("\n")}` : "",
            remap
                ? `RE-MAP: these turns were mapped before. Review every item and link from turn${turns.length > 1 ? "s" : ""} ${turns.join(", ")} (T${last} in the outline) against the conversation below and the modeling rules; fix labels, topic placement, types, statuses and links, remove items that don't belong, and add what's missing.`
                : "",
            `New conversation to map:\n${turns.map(turnBlock).join("\n\n")}`,
            `How to model the conversation:\n${rulesText()}`,
            OPS_SPEC,
            `Return JSON {"ops":[...],"note":"one short line on what changed"}. Every new item needs "group" set to an existing topic id or a topic you add in the same ops. Topic labels read like a chapter title ("Facilitator agent variant"). If items from these turns are already on the map, update them instead of adding new ones. New items default to turn ${last}. End with a focus op. If nothing new is worth mapping (small talk, repetition), return only a focus op.`,
        ]
            .filter(Boolean)
            .join("\n\n");
    }

    function fixPrompt(issues) {
        const st = getStore();
        return [
            `${SYNC_TAG} FIX: your last Thought Map update left these flow issues:\n${issues.map((i) => `- ${i}`).join("\n")}`,
            standingNotes(),
            st.renderOutline({ selection: [] }),
            `How to model the conversation:\n${rulesText()}`,
            OPS_SPEC,
            'Return JSON {"ops":[...],"note":"…"} that fixes them. Use ops: [] for any issue that is wrong.',
        ].join("\n\n");
    }

    function normalize(ops, turn) {
        const st = getStore();
        const list = Array.isArray(ops) ? ops : [];
        const newTopics = list.filter((o) => o?.op === "add_node" && o.type === "topic" && o.id).map((o) => o.id);
        const isTopicId = (id) => newTopics.includes(id) || st.state.nodes[id]?.type === "topic";
        return list
            .filter((o) => o && OPS.includes(o.op))
            .map((o) => {
                const op = { ...o };
                if (op.op !== "focus" && op.op !== "set_title" && !Number.isInteger(op.turn)) op.turn = turn;
                if (op.op === "set_title" && st.state.title !== "Conversation map") return null;
                // A lone new topic in the batch is where its ungrouped new items belong.
                if (op.op === "add_node" && op.type !== "topic" && !isTopicId(op.group) && newTopics.length === 1) op.group = newTopics[0];
                return op;
            })
            .filter(Boolean);
    }

    async function syncExec(ctx, turns, { remap = false } = {}) {
        const st = getStore();
        const last = turns[turns.length - 1];
        st.setFacilitator({ status: "syncing", detail: `${remap ? "Re-mapping" : "Updating the map for"} turn ${turns.length > 1 ? `${turns[0]}–${last}` : last}`, error: null });
        const out = await callAgent(ctx, syncPrompt(turns, { remap }), { schema: SYNC_SCHEMA, label: `sync:${turns.join("-")}:${Date.now()}` });
        if (!out) throw new Error("the facilitator returned no update");
        st.limits = { maxNew: (DETAIL[getSettings().detail] || DETAIL.balanced).maxNew };
        let r = st.applyOps(normalize(out.ops, last), { by: "facilitator", turn: last });
        let changes = r.added.length + r.updated.length + r.removed.length + r.linked + r.unlinked;
        const problems = [...(r.flow?.issues || []), ...r.warnings.map((w) => `Op problem: ${w}`)];
        if (problems.length) {
            const fix = await callAgent(ctx, fixPrompt(problems), { schema: SYNC_SCHEMA, label: `fix:${turns.join("-")}:${Date.now()}` });
            if (fix?.ops?.length) {
                r = st.applyOps(normalize(fix.ops, last), { by: "facilitator", turn: last });
                changes += r.added.length + r.updated.length + r.removed.length + r.linked + r.unlinked;
            }
        }
        st.setFacilitator({
            status: "idle",
            detail: clip(out.note || (changes ? `${changes} change${changes === 1 ? "" : "s"}` : "No changes"), 140),
            lastSyncedTurn: Math.max(st.state.facilitator?.lastSyncedTurn || 0, last),
            pending: getLog().pendingCount(),
            error: null,
        });
        return { turns, changes, issues: r.flow?.issues || [] };
    }

    function requestSync(explicitTurns, { remap = false } = {}) {
        const st = getStore();
        if (!st.state.active || st.state.mode !== "facilitator") return Promise.resolve(null);
        if (explicitTurns) {
            return enqueue("sync", PRI.sync, (ctx) => syncExec(ctx, explicitTurns, { remap })).promise.catch(fail);
        }
        if (syncQueued) return Promise.resolve(null);
        syncQueued = true;
        let taken = [];
        return enqueue("sync", PRI.sync, (ctx) => syncExec(ctx, taken), {
            skip: () => {
                syncQueued = false;
                taken = getLog().takeDirty();
                return !taken.length || !getStore().state.active || getStore().state.mode !== "facilitator";
            },
        }).promise.catch((e) => {
            // Keep the turns so the next idle retries them.
            getLog().markDirty(taken);
            return fail(e);
        });
    }

    function fail(e) {
        const msg = clip(e?.message || String(e), 200);
        getStore().setFacilitator({ status: "error", detail: "", error: msg });
        onLog?.(`Thought Map facilitator: ${msg}`);
        return null;
    }

    // ---------- briefings ----------

    function fallbackBrief(ids) {
        const st = getStore();
        const turns = ids.flatMap((id) => st.state.nodes[id]?.turns || []);
        return `${st.describeNodes(ids)}${turns.length ? `\nWhere it came up:\n${st.excerpts(turns)}` : ""}`;
    }

    function briefPrompt(ids) {
        const st = getStore();
        const s = st.state;
        const log = getLog();
        const nodes = ids.map((id) => s.nodes[id]).filter(Boolean);
        const turnNums = [...new Set(nodes.flatMap((n) => n.turns))].sort((a, b) => a - b).slice(-5);
        const turns = turnNums
            .map((n) => {
                const t = log.get(n) || {};
                const ex = s.turns[n] || {};
                return `--- Turn ${n} ---\nUSER: ${clip(t.user || ex.user, 1500)}\nASSISTANT: ${clip(t.assistant || ex.assistant, 2500)}`;
            })
            .join("\n\n");
        const topics = [...new Set(nodes.map((n) => n.group).filter((g) => s.nodes[g]))]
            .map((g) => `Topic "${s.nodes[g].label}": ${s.nodes[g].summary || "(no outcome yet)"}`)
            .join("\n");
        const many = nodes.length > 1;
        return [
            `${SYNC_TAG} BRIEF: the user selected ${many ? "these items" : "this item"} on the map and is about to discuss ${many ? "them" : "it"} with the assistant.`,
            st.describeNodes(ids),
            topics,
            turns ? `Where it came up:\n${turns}` : "",
            `Write the briefing for the assistant: plain text, at most 170 words, no preamble or headings. Cover (1) what it is and its status now; (2) how we got here: what raised it, the reasons for and against, citing turns like (T5); (3) what it affects next and what is still open around it;${many ? " (4) how the selected items relate or differ;" : ""} then a last line "Likely angle: …" with what the user probably wants to explore. Use only facts from this material; say "not discussed" rather than guess.`,
        ]
            .filter(Boolean)
            .join("\n\n");
    }

    function requestBrief(ids, { pri = PRI.briefNow, ahead = false } = {}) {
        const st = getStore();
        const valid = ids.filter((id) => st.state.nodes[id]);
        if (!valid.length) return Promise.resolve(null);
        const key = st.briefKey(valid);
        const sig = st.briefSig(valid);
        const ready = st.getBrief(valid);
        if (ready?.status === "ready") return Promise.resolve(ready.text);
        const pending = pendingBriefs.get(key);
        if (pending && pending.sig === sig) {
            if (pri > pending.job.pri && queue.includes(pending.job)) {
                pending.job.pri = pri;
                queue.sort((a, b) => b.pri - a.pri || a.at - b.at);
            }
            return pending.promise;
        }
        st.setBrief(valid, { status: "pending", sig, text: st.state.briefs?.[key]?.text || "" });
        const entry = { sig };
        entry.job = enqueue(
            "brief",
            pri,
            async (ctx) => {
                const text = await callAgent(ctx, briefPrompt(valid), { label: `brief:${key}:${sig}` });
                if (!text || typeof text !== "string") throw new Error("no briefing returned");
                const clean = clip(text, 1800);
                getStore().setBrief(valid, { status: "ready", sig, text: clean });
                return clean;
            },
            {
                skip: (job) => {
                    const cur = getStore();
                    const stillWanted = job.pri > PRI.briefAhead || !ahead || cur.briefKey(cur.state.selection.ids) === key;
                    const fresh = cur.briefSig(valid) === sig;
                    if (stillWanted && fresh) return false;
                    if (cur.state.briefs?.[key]?.status === "pending") cur.setBrief(valid, { status: "stale", sig });
                    return true;
                },
            },
        );
        entry.promise = entry.job.promise
            .catch((e) => {
                getStore().setBrief(valid, { status: "error", sig, error: clip(e?.message, 160) });
                return null;
            })
            .finally(() => {
                if (pendingBriefs.get(key) === entry) pendingBriefs.delete(key);
            });
        pendingBriefs.set(key, entry);
        return entry.promise;
    }

    async function briefFor(ids, waitMs) {
        const text = await within(requestBrief(ids, { pri: PRI.briefNow }), waitMs);
        return text ? { text, source: "facilitator" } : { text: fallbackBrief(ids), source: "fallback" };
    }

    // Whether Copilot should get the facilitator's briefing on these items. By default only when
    // the items' turns were compacted out of its context; otherwise the pointer is enough.
    function wantsBriefing(ids) {
        const mode = getSettings().briefings;
        if (mode === "never") return false;
        if (mode === "always") return true;
        return getStore().needsBriefing(ids);
    }

    function onSelection(ids) {
        clearTimeout(selectTimer);
        const st = getStore();
        if (!ids?.length || st.state.mode !== "facilitator" || !st.state.active || !wantsBriefing(ids)) return;
        selectTimer = setTimeout(() => requestBrief(ids, { pri: PRI.briefAhead, ahead: true }), 1200);
    }

    function standingNotes() {
        const notes = [...globalInstructions(), ...(getStore().state.facNotes || []).map((n) => n.text)];
        return notes.length ? `The user's standing instructions for the map (follow them):\n${notes.map((t) => `- ${t}`).join("\n")}` : "";
    }

    // ---------- private chat with the user ----------

    function chatPrompt(text) {
        const st = getStore();
        const s = st.state;
        const log = getLog();
        const history = (s.facChat || [])
            .slice(-11, -1)
            .map((m) => `${m.role === "user" ? "USER" : "YOU"}: ${clip(m.text, 600)}`)
            .join("\n");
        const recent = Object.keys(s.turns)
            .map(Number)
            .sort((a, b) => a - b)
            .slice(-2)
            .map((n) => {
                const t = log.get(n) || {};
                const ex = s.turns[n] || {};
                return `--- Turn ${n} ---\nUSER: ${clip(t.user || ex.user, 800)}\nASSISTANT: ${clip(t.assistant || ex.assistant, 1200)}`;
            })
            .join("\n\n");
        const sel = s.selection.ids.filter((id) => s.nodes[id]);
        const notes = s.facNotes || [];
        const global = globalInstructions();
        return [
            `${SYNC_TAG} CHAT: the user is messaging you directly in your private side channel (the assistant never sees it).`,
            notes.length ? `Standing instructions for this chat's map (id: text):\n${notes.map((n) => `- ${n.id}: ${n.text}`).join("\n")}` : "Standing instructions for this chat's map: none.",
            global.length ? `Standing instructions for every chat (the user edits these in the facilitator's Settings tab; you can't change them):\n${global.map((t) => `- ${t}`).join("\n")}` : "",
            sel.length ? `The user currently has these selected on the map ("this", "these"):\n${st.describeNodes(sel)}` : "Nothing is selected on the map.",
            st.renderOutline({ selection: sel }),
            st.describeLayout(),
            recent ? `Latest turns of the main conversation, for reference:\n${recent}` : "",
            history ? `Your chat with the user so far:\n${history}` : "",
            `USER: ${text}`,
            `How the map models the conversation:\n${rulesText()}`,
            OPS_SPEC,
            LAYOUT_SPEC,
            'Return JSON {"reply":"…","ops":[...],"layout":{…},"remember":"","forget":[]}. reply: answer briefly and plainly, and say exactly what you changed; never claim a change you didn\'t make with ops or layout. ops: map edits the user asked for, or that fix a mistake they pointed out (empty if none). layout: only when the user asks about arrangement, size, direction, density or tidiness (omit otherwise). remember: a standing instruction to keep applying to future map updates when the user states a lasting preference ("always…", "don\'t…", "from now on…"), else "". forget: ids of standing instructions the user wants dropped. Don\'t change the map unless the user asked for it or pointed out a mistake.',
        ]
            .filter(Boolean)
            .join("\n\n");
    }

    async function chat(text) {
        const st = getStore();
        const msg = clip(text, 2000);
        if (!msg) return null;
        st.addFacChat({ role: "user", text: msg });
        st.setFacChatBusy(true);
        const job = enqueue("chat", PRI.chat, async (ctx) => {
            const out = await callAgent(ctx, chatPrompt(msg), { schema: CHAT_SCHEMA, label: `chat:${Date.now()}` });
            if (!out || typeof out.reply !== "string") throw new Error("no reply");
            const cur = getStore();
            const ops = normalize(out.ops, cur.state.turn).filter((o) => o.op !== "focus");
            const r = ops.length ? cur.applyOps(ops, { by: "user", source: "facilitator chat" }) : null;
            const laid = out.layout && typeof out.layout === "object" ? cur.setLayout(out.layout) : [];
            for (const id of out.forget || []) cur.removeFacNote(id);
            if (out.remember?.trim()) cur.addFacNote(out.remember.trim());
            const changes = r ? r.added.length + r.updated.length + r.removed.length + r.linked + r.unlinked : 0;
            const failed = r?.warnings?.length ? ` (${r.warnings.length} edit${r.warnings.length === 1 ? "" : "s"} couldn't be applied)` : "";
            return { reply: clip(out.reply, 2000) + failed, changes, layout: laid, remembered: !!out.remember?.trim() };
        }).promise;
        try {
            const res = await job;
            getStore().addFacChat({ role: "facilitator", text: res.reply, changes: res.changes, layout: res.layout, remembered: res.remembered });
            return res;
        } catch (e) {
            const err = `Sorry, I couldn't respond (${clip(e?.message || String(e), 140)}). Try again in a moment.`;
            getStore().addFacChat({ role: "facilitator", text: err, error: true });
            return { reply: err, changes: 0 };
        } finally {
            getStore().setFacChatBusy(false);
        }
    }

    // ---------- answering the assistant ----------

    function answerPrompt(question, ids) {
        const st = getStore();
        const s = st.state;
        const log = getLog();
        const words = String(question || "")
            .toLowerCase()
            .split(/[^a-z0-9]+/)
            .filter((w) => w.length > 3);
        const scored = Object.values(s.nodes)
            .map((n) => ({ n, score: words.filter((w) => `${n.label} ${n.summary}`.toLowerCase().includes(w)).length }))
            .filter((x) => x.score > 0)
            .sort((a, b) => b.score - a.score)
            .slice(0, 6)
            .map((x) => x.n);
        const allTurns = Object.keys(s.turns).map(Number).sort((a, b) => a - b);
        const relevant = [...new Set([...(ids || []).flatMap((id) => s.nodes[id]?.turns || []), ...scored.flatMap((n) => n.turns), ...allTurns.slice(-4)])]
            .sort((a, b) => a - b)
            .slice(-8);
        const full = relevant
            .map((n) => {
                const t = log.get(n) || {};
                const ex = s.turns[n] || {};
                return `--- Turn ${n} ---\nUSER: ${clip(t.user || ex.user, 1200)}\nASSISTANT: ${clip(t.assistant || ex.assistant, 2000)}`;
            })
            .join("\n\n");
        return [
            `${SYNC_TAG} ASK: the assistant needs context from earlier in this conversation.`,
            `Question: ${question || "Summarize the selected items and where they came from."}`,
            ids?.length ? `Items it asked about:\n${st.describeNodes(ids)}` : "",
            st.renderOutline({ selection: ids || [] }),
            `Relevant turns:\n${full}`,
            "Answer for the assistant in at most 200 words, citing turns like (T5). If the material doesn't cover it, say so plainly.",
        ]
            .filter(Boolean)
            .join("\n\n");
    }

    async function answer(question, ids, waitMs = 180000) {
        const job = enqueue("answer", PRI.answer, async (ctx) => {
            const text = await callAgent(ctx, answerPrompt(question, ids), { label: `ask:${Date.now()}` });
            return typeof text === "string" ? clip(text, 2400) : null;
        }).promise.catch(() => null);
        const text = await within(job, waitMs);
        if (text) return text;
        return ids?.length ? `The facilitator couldn't answer in time; map details instead:\n${fallbackBrief(ids)}` : `The facilitator couldn't answer in time. Map outline:\n${getStore().renderOutline()}`;
    }

    // ---------- backfill (empty map, facilitator mode) ----------

    async function backfill() {
        const st = getStore();
        const log = getLog();
        const events = await getSession().getEvents();
        const turns = [];
        let cur = null;
        for (const e of events) {
            if (e.agentId) continue;
            if (e.type === "user.message") {
                const p = readPrompt(e.data?.content);
                if (p.internal) continue;
                if (p.isUser) {
                    cur = { user: p.gist, assistant: "", events: [] };
                    turns.push(cur);
                } else if (cur && p.background) cur.events.push(p.background);
            } else if (e.type === "assistant.message" && cur && e.data?.content && !e.data.parentToolCallId) {
                cur.assistant += `${cur.assistant ? "\n\n" : ""}${e.data.content}`;
            }
        }
        if (!turns.length) return;
        const ops = [];
        turns.forEach((t, i) => {
            const n = i + 1;
            log.setUser(n, t.user);
            log.appendAssistant(n, t.assistant);
            t.events.forEach((ev) => log.addEvent(n, ev));
            ops.push({ op: "note_turn", turn: n, user: t.user, assistant: t.assistant });
        });
        st.applyOps(ops, { by: "user" });
        log.takeDirty();
        const numbers = turns.map((_, i) => i + 1);
        for (let i = 0; i < numbers.length; i += BACKFILL_CHUNK) {
            const chunk = numbers.slice(i, i + BACKFILL_CHUNK);
            st.setFacilitator({ status: "syncing", detail: `Building the map from earlier turns (${chunk[0]}–${chunk[chunk.length - 1]} of ${numbers.length})` });
            await requestSync(chunk);
        }
    }

    function reset() {
        clearTimeout(selectTimer);
        getLog().takeDirty();
    }

    return { workflow, requestSync, requestBrief, briefFor, wantsBriefing, onSelection, answer, chat, backfill, reset, fallbackBrief };
}
