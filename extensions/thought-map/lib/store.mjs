import fs from "node:fs";
import path from "node:path";

export const NODE_TYPES = ["topic", "idea", "option", "decision", "question", "action", "risk", "insight", "fact", "note"];
export const EDGE_KINDS = ["relates", "leads_to", "supports", "contradicts", "depends_on", "answers", "alternative", "refines", "part_of"];
export const STATUSES = ["open", "resolved", "decided", "parked", "rejected", "done"];

const EXCERPT_USER = 600;
const EXCERPT_ASSISTANT = 900;

const clip = (s, n) => {
    if (s == null) return "";
    const t = String(s).replace(/\s+/g, " ").trim();
    return t.length > n ? `${t.slice(0, n - 1)}…` : t;
};

const slug = (s) =>
    String(s || "")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-+|-+$/g, "")
        .slice(0, 40);

const edgeId = (a, b) => `${a}__${b}`;

function emptyState() {
    return {
        version: 1,
        title: "Conversation map",
        active: false,
        turn: 0,
        seq: 0,
        nodes: {},
        edges: {},
        turns: {},
        selection: { ids: [], at: null, turn: null },
        focus: { ids: [], at: null },
        removedByUser: [],
        updatedAt: null,
        rev: 0,
        // "facilitator": a background agent keeps the map; "assistant": the main agent does.
        mode: "facilitator",
        facilitator: { status: "idle", detail: "", model: null, lastSyncedTurn: 0, error: null, at: null },
        briefs: {},
    };
}

export class MapStore {
    constructor(file) {
        this.file = file;
        // Per-update limits the facilitator applies from its settings.
        this.limits = { maxNew: 4 };
        this.listeners = new Set();
        this.state = this.#load();
    }

    #load() {
        try {
            const raw = JSON.parse(fs.readFileSync(this.file, "utf8"));
            return { ...emptyState(), ...raw };
        } catch {
            return emptyState();
        }
    }

    onChange(fn) {
        this.listeners.add(fn);
        return () => this.listeners.delete(fn);
    }

    save({ broadcast = true } = {}) {
        this.state.updatedAt = new Date().toISOString();
        // Sessions that never opened the map keep turn counts in memory only, leaving no file behind.
        if (this.state.active || fs.existsSync(this.file)) {
            fs.mkdirSync(path.dirname(this.file), { recursive: true });
            const tmp = `${this.file}.tmp`;
            fs.writeFileSync(tmp, JSON.stringify(this.state, null, 1));
            fs.renameSync(tmp, this.file);
        }
        if (broadcast) for (const fn of this.listeners) fn(this.state);
    }

    // ---------- turn bookkeeping ----------

    beginTurn(userText) {
        const s = this.state;
        s.turn += 1;
        s.turns[s.turn] = { user: clip(userText, EXCERPT_USER), assistant: "", at: new Date().toISOString() };
        this.save();
        return s.turn;
    }

    recordAssistant(text) {
        const s = this.state;
        if (!s.turn || !text || !String(text).trim()) return;
        s.turns[s.turn] = { ...(s.turns[s.turn] || {}), assistant: clip(text, EXCERPT_ASSISTANT) };
        this.save();
    }

    // ---------- helpers ----------

    #uniqueId(base) {
        let id = slug(base) || `n${++this.state.seq}`;
        if (!this.state.nodes[id]) return id;
        let i = 2;
        while (this.state.nodes[`${id}-${i}`]) i++;
        return `${id}-${i}`;
    }

    #findByLabel(label) {
        const want = clip(label, 200).toLowerCase();
        return Object.values(this.state.nodes).find((n) => n.label.toLowerCase() === want);
    }

    #touch(node, turn) {
        const t = turn ?? this.state.turn;
        if (t && !node.turns.includes(t)) node.turns.push(t);
        node.updatedTurn = Math.max(node.updatedTurn || 0, t || 0);
    }

    #validGroup(id, group, warnings) {
        if (group == null || group === "") return null;
        const g = this.state.nodes[group];
        if (!g) {
            warnings.push(`group "${group}" not found for ${id}; left ungrouped`);
            return null;
        }
        if (g.type !== "topic") {
            warnings.push(`group "${group}" is not a topic; ${id} left ungrouped`);
            return null;
        }
        let cur = g;
        while (cur) {
            if (cur.id === id) {
                warnings.push(`group "${group}" would create a cycle for ${id}`);
                return null;
            }
            cur = cur.group ? this.state.nodes[cur.group] : null;
        }
        return group;
    }

    #setFields(node, op, by, warnings) {
        const locked = new Set(by !== "user" ? node.userLocked || [] : []);
        const set = (field, value) => {
            if (value === undefined) return;
            if (locked.has(field)) {
                warnings.push(`${node.id}.${field} was edited by the user; kept user value`);
                return;
            }
            node[field] = value;
        };
        if (op.label !== undefined) set("label", clip(op.label, 120));
        if (op.summary !== undefined) set("summary", clip(op.summary, 600));
        if (op.type !== undefined) {
            if (NODE_TYPES.includes(op.type)) set("type", op.type);
            else warnings.push(`unknown type "${op.type}" for ${node.id}`);
        }
        if (op.status !== undefined) {
            if (STATUSES.includes(op.status)) set("status", op.status);
            else warnings.push(`unknown status "${op.status}" for ${node.id}`);
        }
        if (op.importance !== undefined) set("importance", Math.max(1, Math.min(3, Number(op.importance) || 2)));
        if (op.group !== undefined) node.group = this.#validGroup(node.id, op.group, warnings);
    }

    // ---------- ops (agent + user) ----------

    applyOps(ops, { by = "agent", turn, source } = {}) {
        const s = this.state;
        const r = { added: [], updated: [], removed: [], linked: 0, unlinked: 0, newEdges: [], warnings: [], flow: null };
        if (!Array.isArray(ops)) {
            r.warnings.push("ops must be an array");
            return r;
        }
        for (const op of ops) {
            try {
                const before = by === "user" ? this.#snapshot(op) : null;
                this.#applyOne(op || {}, by, r);
                if (before) this.#recordUserEdit(op, before, source);
            } catch (e) {
                r.warnings.push(`op ${JSON.stringify(op).slice(0, 80)} failed: ${e.message}`);
            }
        }
        if (by !== "user") {
            s.active = true;
            r.flow = this.#flowCheck(r, Number.isInteger(turn) ? turn : s.turn);
            s.flowIssues = r.flow.issues;
        }
        s.rev = (s.rev || 0) + 1;
        this.save();
        return r;
    }

    // ---------- user edits (reported to the main agent, which can't see the canvas) ----------

    #snapshot(op) {
        const s = this.state;
        const n = s.nodes[op?.id] || s.nodes[op?.keep];
        const names = (ids) => (ids || []).map((id) => s.nodes[id]?.label).filter(Boolean);
        return { node: n ? { label: n.label, status: n.status, type: n.type, summary: n.summary } : null, removed: names(op?.remove) };
    }

    #recordUserEdit(op, before, source) {
        const s = this.state;
        const q = (t) => `“${clip(t, 60)}”`;
        const n = s.nodes[op.id] || s.nodes[op.keep];
        const out = [];
        switch (op.op) {
            case "add_node": {
                const added = Object.values(s.nodes).find((x) => x.label === clip(op.label, 120));
                if (added) out.push(`added ${added.type === "note" ? "a note" : `a ${added.type}`} ${q(added.label)}${added.summary ? `: ${clip(added.summary, 200)}` : ""}`);
                break;
            }
            case "update_node": {
                const b = before.node;
                if (!b || !n) break;
                if (op.label !== undefined && op.label !== b.label) out.push(`renamed ${q(b.label)} to ${q(n.label)}`);
                if (op.status !== undefined && op.status !== b.status) out.push(`marked ${q(n.label)} as ${n.status}`);
                if (op.type !== undefined && op.type !== b.type) out.push(`changed ${q(n.label)} to a ${n.type}`);
                if (op.summary !== undefined && op.summary !== b.summary) out.push(`rewrote the description of ${q(n.label)}: ${clip(n.summary, 200)}`);
                break;
            }
            case "remove_node":
                if (before.node) out.push(`removed ${q(before.node.label)}`);
                break;
            case "merge_nodes":
                if (n && before.removed.length) out.push(`merged ${before.removed.map(q).join(", ")} into ${q(n.label)}`);
                break;
            case "add_edge":
                if (s.nodes[op.source] && s.nodes[op.target]) out.push(`linked ${q(s.nodes[op.source].label)} → ${q(s.nodes[op.target].label)}`);
                break;
            case "remove_edge":
                if (s.nodes[op.source] && s.nodes[op.target]) out.push(`unlinked ${q(s.nodes[op.source].label)} and ${q(s.nodes[op.target].label)}`);
                break;
            default:
                break;
        }
        if (!out.length) return;
        s.userEdits = [...(s.userEdits || []), ...out.map((text) => ({ text, source: source || "canvas", at: Date.now() }))].slice(-12);
    }

    takeUserEdits() {
        const edits = this.state.userEdits || [];
        if (edits.length) {
            this.state.userEdits = [];
            this.save({ broadcast: false });
        }
        return edits;
    }

    // ---------- what the main agent can already see ----------

    // Turns up to this number may only survive as a summary in the main agent's context.
    markCompacted(throughTurn) {
        this.state.compactedThrough = Math.max(this.state.compactedThrough || 0, throughTurn);
        this.save({ broadcast: false });
    }

    // True when an item's own turns have been compacted out of the main agent's context.
    needsBriefing(ids) {
        const c = this.state.compactedThrough || 0;
        if (!c) return false;
        return ids.some((id) => {
            const n = this.state.nodes[id];
            return n && n.turns.length > 0 && Math.max(...n.turns) <= c;
        });
    }

    // The minimal pointer the main agent needs to resolve "this": which item, where it came from,
    // what it connects to, and any text it can't have seen (user-written or user-edited).
    pointer(ids) {
        const s = this.state;
        const span = (t) => (t.length ? (t.length === 1 ? `T${t[0]}` : `T${t[0]}–T${t[t.length - 1]}`) : "");
        // A few words of the user's message from the item's first turn anchor it in the agent's own memory.
        const anchor = (t) => {
            const u = String(s.turns[t]?.user || "").replace(/\s+/g, " ").trim();
            return u ? ` when the user said “${clip(u, 70)}”` : "";
        };
        return ids
            .map((id) => s.nodes[id])
            .filter(Boolean)
            .map((n) => {
                const turns = [...n.turns].sort((a, b) => a - b);
                const topic = n.group && s.nodes[n.group] ? `, topic “${s.nodes[n.group].label}”` : "";
                const head = `• “${n.label}” (${n.type}${n.status && n.status !== "open" ? `, ${n.status}` : ""}${topic}) [id ${n.id}]${turns.length ? `; came up in ${span(turns)}${anchor(turns[0])}` : ""}`;
                const links = Object.values(s.edges)
                    .filter((e) => e.source === n.id || e.target === n.id)
                    .slice(0, 4)
                    .map((e) => {
                        const out = e.source === n.id;
                        const other = s.nodes[out ? e.target : e.source];
                        const verb = e.label || e.kind.replace("_", " ");
                        return other ? (out ? `${verb} → “${other.label}”` : `“${other.label}” ${verb} → this`) : null;
                    })
                    .filter(Boolean);
                const lines = [head];
                if (links.length) lines.push(`  links: ${links.join("; ")}`);
                const userText = n.createdBy === "user" || (n.userLocked || []).includes("summary");
                if (userText && n.summary) lines.push(`  the user wrote: ${clip(n.summary, 300)}`);
                return lines.join("\n");
            })
            .join("\n");
    }

    setSelectionPreview(preview) {
        this.state.selectionPreview = preview;
        this.save();
    }

    // ---------- direct chat between the user and the facilitator (never shown to the main agent) ----------

    addFacChat(msg) {
        this.state.facChat = [...(this.state.facChat || []), { ...msg, at: Date.now() }].slice(-40);
        this.save();
    }

    setFacChatBusy(busy) {
        this.state.facChatBusy = !!busy;
        this.save();
    }

    addFacNote(text) {
        const t = clip(text, 240);
        if (!t || (this.state.facNotes || []).some((n) => n.text.toLowerCase() === t.toLowerCase())) return;
        this.state.facNotes = [...(this.state.facNotes || []), { id: `n${Date.now().toString(36)}`, text: t, at: Date.now() }].slice(-12);
        this.save();
    }

    removeFacNote(id) {
        this.state.facNotes = (this.state.facNotes || []).filter((n) => n.id !== id);
        this.save();
    }

    // ---------- flow check (runs after every agent update) ----------

    #topicOf(id) {
        const n = this.state.nodes[id];
        return n?.group && this.state.nodes[n.group]?.type === "topic" ? n.group : null;
    }

    #flowCheck(r, turn) {
        const s = this.state;
        const issues = [];
        const auto = [];
        const edges = Object.values(s.edges);
        const degree = (id) => edges.filter((e) => e.source === id || e.target === id).length;
        const isTopic = (n) => n?.type === "topic";

        // Auto: a decision that answers a question resolves it.
        for (const e of edges) {
            const a = s.nodes[e.source];
            const q = s.nodes[e.target];
            if (e.kind === "answers" && a?.type === "decision" && q?.type === "question" && q.status === "open" && !(q.userLocked || []).includes("status")) {
                q.status = "resolved";
                auto.push(`${q.id} marked resolved`);
            }
        }

        const added = r.added.map((id) => s.nodes[id]).filter((n) => n && !isTopic(n));
        const itemCount = Object.values(s.nodes).filter((n) => !isTopic(n)).length;
        for (const n of added) {
            if (!degree(n.id) && itemCount > 1) issues.push(`${n.id} is isolated: link it to what raised it (leads_to) or to what it answers/supports/contradicts.`);
            if (n.label.split(/\s+/).length > 7) issues.push(`${n.id} label is over 7 words; shorten it.`);
            if ((n.type === "question" || n.type === "decision") && !n.summary) issues.push(`${n.id} (${n.type}) needs a summary.`);
        }

        const touched = new Set([...r.added, ...r.updated]);
        for (const id of touched) {
            const n = s.nodes[id];
            if (n?.type !== "decision") continue;
            if (n.summary && !/\b(because|since|so that|given)\b/i.test(n.summary)) issues.push(`${n.id} summary should say why ("because …").`);
            const t = this.#topicOf(n.id);
            if (t && s.nodes[t].updatedTurn < turn) issues.push(`Update topic ${t}'s summary to its current outcome ("Q: … → Decided: … because …").`);
        }

        for (const id of r.newEdges) {
            const e = s.edges[id];
            if (!e) continue;
            const cross = this.#topicOf(e.source) !== this.#topicOf(e.target);
            if (e.kind === "relates" && cross) issues.push(`${e.source}→${e.target} is a cross-topic "relates"; use a specific kind (leads_to, supports, …) or drop it.`);
            if (e.kind === "leads_to" && cross && !e.label) issues.push(`Label the through-line ${e.source}→${e.target} with 1–2 words ("raises", "then asks", "built as").`);
            const a = s.nodes[e.source];
            const b = s.nodes[e.target];
            if (e.kind === "leads_to" && ((a?.type === "option" && b?.type === "decision") || (a?.type === "decision" && b?.type === "option")) && a.group === b.group) {
                const [opt, dec] = a.type === "option" ? [a, b] : [b, a];
                issues.push(`${opt.id} (option) and ${dec.id} (decision) look like one thing: merge_nodes keep ${dec.id} remove [${opt.id}], or update ${opt.id} to type decision.`);
            }
        }

        const turnNew = Object.values(s.nodes).filter((n) => !isTopic(n) && n.createdTurn === turn);
        const hasOlder = Object.values(s.nodes).some((n) => !isTopic(n) && n.createdTurn < turn);
        if (Object.values(s.nodes).some(isTopic)) {
            for (const n of turnNew) if (!this.#topicOf(n.id)) issues.push(`${n.id} isn't in a topic: set group to an existing topic id or the topic this turn added.`);
        }
        const choice = (n) => n?.type === "option" || n?.type === "decision";
        for (const e of edges) {
            if (e.turn !== turn || e.kind !== "alternative") continue;
            if (!choice(s.nodes[e.source]) || !choice(s.nodes[e.target]))
                issues.push(`${e.source}→${e.target} uses "alternative", which only links options/decisions to each other: remove it or use leads_to/refines.`);
        }
        if (turnNew.length && hasOlder) {
            const ids = new Set(turnNew.map((n) => n.id));
            const linked = edges.some((e) => (ids.has(e.source) && !ids.has(e.target)) || (ids.has(e.target) && !ids.has(e.source)));
            if (!linked) issues.push("This turn's new items don't connect to earlier discussion: add a leads_to from the question or decision that raised them, with a 1–2 word label.");
        }
        const maxNew = this.limits?.maxNew || 4;
        if (turnNew.length > maxNew) issues.push(`${turnNew.length} new items this turn; aim for ${maxNew} or fewer (merge or drop minor ones).`);
        for (const t of Object.values(s.nodes).filter(isTopic)) {
            const kids = Object.values(s.nodes).filter((n) => !isTopic(n) && n.group === t.id);
            if (kids.length > 8 && kids.some((n) => n.createdTurn === turn))
                issues.push(`Topic ${t.id} has ${kids.length} items; split it into smaller topics, one per question or thread (add topics and move items with update_node group), so the map stays readable.`);
        }

        return { issues: [...new Set(issues)].slice(0, 8), auto };
    }

    #applyOne(op, by, r) {
        const s = this.state;
        const turn = Number.isInteger(op.turn) ? op.turn : undefined;
        switch (op.op) {
            case "add_node": {
                if (!op.label) throw new Error("label required");
                const existing = (op.id && s.nodes[slug(op.id)]) || this.#findByLabel(op.label);
                if (existing) {
                    this.#setFields(existing, { ...op, label: undefined }, by, r.warnings);
                    this.#touch(existing, turn);
                    r.updated.push(existing.id);
                    if (op.id && existing.id !== slug(op.id)) r.warnings.push(`"${op.label}" already exists as ${existing.id}; updated it`);
                    return;
                }
                const id = op.id ? this.#uniqueId(op.id) : this.#uniqueId(op.label);
                const node = {
                    id,
                    label: "",
                    type: "idea",
                    summary: "",
                    status: "open",
                    importance: 2,
                    group: null,
                    turns: [],
                    createdTurn: turn ?? s.turn,
                    updatedTurn: 0,
                    createdBy: by,
                    userLocked: [],
                    pos: op.pos && Number.isFinite(op.pos.x) ? { x: op.pos.x, y: op.pos.y } : null,
                    pinned: false,
                };
                s.nodes[id] = node;
                this.#setFields(node, { type: "idea", ...op }, "user", r.warnings);
                if (op.status === undefined && node.type === "decision") node.status = "decided";
                this.#touch(node, turn);
                r.added.push(id);
                return;
            }
            case "update_node": {
                const node = s.nodes[op.id];
                if (!node) throw new Error(`node "${op.id}" not found`);
                this.#setFields(node, op, by, r.warnings);
                if (by === "user") {
                    const lock = new Set(node.userLocked || []);
                    for (const f of ["label", "summary", "status", "type"]) if (op[f] !== undefined) lock.add(f);
                    node.userLocked = [...lock];
                }
                this.#touch(node, turn);
                r.updated.push(node.id);
                return;
            }
            case "remove_node": {
                const node = s.nodes[op.id];
                if (!node) throw new Error(`node "${op.id}" not found`);
                this.#removeNode(node);
                if (by === "user") s.removedByUser = [...new Set([...s.removedByUser, node.label])].slice(-50);
                r.removed.push(node.id);
                return;
            }
            case "merge_nodes": {
                const keep = s.nodes[op.keep];
                if (!keep) throw new Error(`node "${op.keep}" not found`);
                for (const rid of op.remove || []) {
                    const gone = s.nodes[rid];
                    if (!gone || gone.id === keep.id) continue;
                    for (const e of Object.values(s.edges)) {
                        if (e.source !== gone.id && e.target !== gone.id) continue;
                        const src = e.source === gone.id ? keep.id : e.source;
                        const tgt = e.target === gone.id ? keep.id : e.target;
                        delete s.edges[e.id];
                        if (src !== tgt && !s.edges[edgeId(src, tgt)]) s.edges[edgeId(src, tgt)] = { ...e, id: edgeId(src, tgt), source: src, target: tgt };
                    }
                    keep.turns = [...new Set([...keep.turns, ...gone.turns])].sort((a, b) => a - b);
                    for (const n of Object.values(s.nodes)) if (n.group === gone.id) n.group = keep.type === "topic" ? keep.id : gone.group;
                    delete s.nodes[gone.id];
                    r.removed.push(gone.id);
                }
                if (op.label || op.summary) this.#setFields(keep, { label: op.label, summary: op.summary }, by, r.warnings);
                this.#touch(keep, turn);
                r.updated.push(keep.id);
                return;
            }
            case "add_edge": {
                const { source, target } = op;
                if (!s.nodes[source]) throw new Error(`source "${source}" not found`);
                if (!s.nodes[target]) throw new Error(`target "${target}" not found`);
                if (source === target) throw new Error("self-links are not allowed");
                const kind = EDGE_KINDS.includes(op.kind) ? op.kind : "relates";
                if (op.kind && kind !== op.kind) r.warnings.push(`unknown edge kind "${op.kind}"; used relates`);
                const reverse = s.edges[edgeId(target, source)];
                if (reverse && kind === "alternative") return;
                const id = edgeId(source, target);
                let label = op.label ? clip(op.label, 40) : "";
                if (!label && kind === "answers" && s.nodes[target].type === "risk") label = "mitigates";
                s.edges[id] = { id, source, target, kind, label, turn: turn ?? s.turn, createdBy: by };
                r.linked++;
                r.newEdges.push(id);
                return;
            }
            case "remove_edge": {
                const id = op.id || edgeId(op.source, op.target);
                if (s.edges[id]) {
                    delete s.edges[id];
                    r.unlinked++;
                } else if (s.edges[edgeId(op.target, op.source)]) {
                    delete s.edges[edgeId(op.target, op.source)];
                    r.unlinked++;
                } else throw new Error(`edge ${id} not found`);
                return;
            }
            case "focus": {
                s.focus = { ids: (op.ids || []).filter((id) => s.nodes[id]), at: Date.now() };
                return;
            }
            case "set_title": {
                if (op.title) s.title = clip(op.title, 80);
                return;
            }
            case "note_turn": {
                if (!Number.isInteger(op.turn) || op.turn < 1) throw new Error("turn must be a positive integer");
                s.turns[op.turn] = {
                    ...(s.turns[op.turn] || {}),
                    user: clip(op.user ?? s.turns[op.turn]?.user, EXCERPT_USER),
                    assistant: clip(op.assistant ?? s.turns[op.turn]?.assistant, EXCERPT_ASSISTANT),
                };
                s.turn = Math.max(s.turn, op.turn);
                return;
            }
            default:
                throw new Error(`unknown op "${op.op}"`);
        }
    }

    #removeNode(node) {
        const s = this.state;
        for (const e of Object.values(s.edges)) if (e.source === node.id || e.target === node.id) delete s.edges[e.id];
        for (const n of Object.values(s.nodes)) if (n.group === node.id) n.group = node.group || null;
        delete s.nodes[node.id];
        s.selection.ids = s.selection.ids.filter((id) => id !== node.id);
        s.focus.ids = s.focus.ids.filter((id) => id !== node.id);
    }

    // ---------- canvas-originated state ----------

    setSelection(ids) {
        const s = this.state;
        s.selection = { ids: (ids || []).filter((id) => s.nodes[id]), at: Date.now(), turn: s.turn };
        this.save();
    }

    setPositions(positions, pinned) {
        const s = this.state;
        for (const [id, p] of Object.entries(positions || {})) {
            if (s.nodes[id] && Number.isFinite(p?.x) && Number.isFinite(p?.y)) s.nodes[id].pos = { x: Math.round(p.x), y: Math.round(p.y) };
        }
        for (const id of pinned || []) if (s.nodes[id]) s.nodes[id].pinned = true;
        this.save({ broadcast: false });
    }

    setPinned(id, pinned) {
        if (id === "*") {
            for (const n of Object.values(this.state.nodes)) n.pinned = !!pinned;
            this.save({ broadcast: false });
            return;
        }
        if (!this.state.nodes[id]) return;
        this.state.nodes[id].pinned = !!pinned;
        this.save();
    }

    setView(view) {
        const next = { ...(this.state.view || {}) };
        if (Array.isArray(view?.collapsed)) next.collapsed = view.collapsed.filter((id) => this.state.nodes[id]?.type === "topic");
        if (typeof view?.layout === "string") next.layout = view.layout.slice(0, 20);
        if (Number.isInteger(view?.autoCols)) next.autoCols = Math.max(1, Math.min(8, view.autoCols));
        this.state.view = next;
        this.save({ broadcast: false });
    }

    // Layout changes requested through the facilitator; the canvas re-arranges when layoutRev changes.
    // Returns a plain-language list of what changed.
    setLayout({ cols, collapse, expand, unpin } = {}) {
        const s = this.state;
        const v = { ...(s.view || {}) };
        const changes = [];
        const isTopic = (id) => s.nodes[id]?.type === "topic";
        if (cols !== undefined && cols !== null && Number.isFinite(Number(cols))) {
            const c = Math.max(0, Math.min(8, Math.round(Number(cols))));
            if (c !== (v.cols || 0)) {
                v.cols = c;
                changes.push(c ? `rows now hold ${c} card${c === 1 ? "" : "s"}` : "row width now fits the panel");
            }
        }
        const set = new Set((v.collapsed || []).filter(isTopic));
        const all = (list) => (list?.includes("*") ? Object.keys(s.nodes).filter(isTopic) : list || []);
        for (const id of all(collapse)) {
            if (isTopic(id) && !set.has(id)) {
                set.add(id);
                changes.push(`collapsed “${s.nodes[id].label}”`);
            }
        }
        for (const id of all(expand)) if (set.delete(id)) changes.push(`expanded “${s.nodes[id].label}”`);
        v.collapsed = [...set];
        if (unpin) {
            let n = 0;
            for (const x of Object.values(s.nodes))
                if (x.pinned) {
                    x.pinned = false;
                    n++;
                }
            if (n) changes.push(`put ${n} card${n === 1 ? "" : "s"} you'd moved back into the lanes`);
        }
        if (!changes.length) return changes;
        v.layoutRev = (v.layoutRev || 0) + 1;
        s.view = v;
        this.save();
        return changes;
    }

    // How the canvas currently lays the map out, in words the facilitator can act on.
    describeLayout() {
        const s = this.state;
        const v = s.view || {};
        const topics = this.storyOrder();
        const itemsIn = (id) => Object.values(s.nodes).filter((n) => n.type !== "topic" && n.group === id).length;
        const cols = v.cols >= 1 ? `${v.cols} cards per row (fixed)` : `about ${v.autoCols || 4} cards per row (auto, fits the user's panel)`;
        const collapsed = (v.collapsed || []).filter((id) => s.nodes[id]).map((id) => `“${s.nodes[id].label}”`);
        const pinned = Object.values(s.nodes).filter((n) => n.pinned).length;
        return [
            `Layout: ${topics.length} topic lane${topics.length === 1 ? "" : "s"}, stacked top to bottom in story order (${topics.map((t) => `${t.id}: ${itemsIn(t.id)} items`).join(", ") || "none"}).`,
            `Inside a lane, cards run left to right in turn order and wrap at ${cols}; questions, ideas and insights sit above options, decisions and actions.`,
            collapsed.length ? `Collapsed topics: ${collapsed.join(", ")}.` : "No topics are collapsed.",
            pinned ? `${pinned} card${pinned === 1 ? "" : "s"} the user dragged stay where they put them.` : "",
        ]
            .filter(Boolean)
            .join(" ");
    }

    // Topics in the order they first came up (nested topics follow their parent).
    storyOrder() {
        const s = this.state;
        const nodes = Object.values(s.nodes);
        const index = new Map(Object.keys(s.nodes).map((k, i) => [k, i]));
        const span = (tid) => {
            let first = Infinity;
            let last = 0;
            const walk = (gid) => {
                for (const n of nodes) {
                    if (n.group !== gid) continue;
                    if (n.type === "topic") walk(n.id);
                    else {
                        first = Math.min(first, n.createdTurn || 0);
                        last = Math.max(last, n.createdTurn || 0);
                    }
                }
            };
            walk(tid);
            if (first === Infinity) first = last = s.nodes[tid].createdTurn || 0;
            return { first, last };
        };
        const out = [];
        const visit = (gid, depth) => {
            nodes
                .filter((n) => n.type === "topic" && (n.group || null) === gid)
                .map((t) => ({ id: t.id, depth, start: t.createdTurn || 0, ...span(t.id) }))
                .sort((a, b) => a.start - b.start || a.first - b.first || index.get(a.id) - index.get(b.id))
                .forEach((t) => {
                    out.push(t);
                    visit(t.id, depth + 1);
                });
        };
        visit(null, 0);
        out.forEach((t, i) => (t.order = i + 1));
        return out;
    }

    setActive(active) {
        this.state.active = !!active;
        this.save();
    }

    setMode(mode) {
        if (mode !== "assistant" && mode !== "facilitator") return false;
        this.state.mode = mode;
        this.save();
        return true;
    }

    setFacilitator(patch) {
        this.state.facilitator = { ...(this.state.facilitator || {}), ...patch, at: Date.now() };
        this.save();
    }

    // ---------- facilitator briefings ----------

    briefKey(ids) {
        return [...new Set(ids)].sort().join(",");
    }

    // Changes whenever anything the briefing is based on changes (the items, their links, their turns).
    briefSig(ids) {
        const text = this.describeNodes([...new Set(ids)].sort());
        let h = 0;
        for (let i = 0; i < text.length; i++) h = (h * 31 + text.charCodeAt(i)) >>> 0;
        return h.toString(36);
    }

    getBrief(ids) {
        const b = this.state.briefs?.[this.briefKey(ids)];
        return b && b.sig === this.briefSig(ids) ? b : null;
    }

    setBrief(ids, patch) {
        const key = this.briefKey(ids);
        const briefs = { ...(this.state.briefs || {}) };
        briefs[key] = { ...(briefs[key] || {}), ids: key.split(","), ...patch, at: Date.now() };
        const keys = Object.keys(briefs).sort((a, b) => briefs[b].at - briefs[a].at);
        for (const k of keys.slice(12)) delete briefs[k];
        this.state.briefs = briefs;
        this.save();
    }

    // ---------- context for the agent ----------

    #neighbors(id) {
        const s = this.state;
        const out = [];
        for (const e of Object.values(s.edges)) {
            if (e.source === id && s.nodes[e.target]) out.push(`-${e.kind}${e.label ? ` "${e.label}"` : ""}-> ${e.target} "${s.nodes[e.target].label}"`);
            else if (e.target === id && s.nodes[e.source]) out.push(`<-${e.kind}${e.label ? ` "${e.label}"` : ""}- ${e.source} "${s.nodes[e.source].label}"`);
        }
        return out;
    }

    describeNodes(ids) {
        const s = this.state;
        return ids
            .map((id) => s.nodes[id])
            .filter(Boolean)
            .map((n) => {
                const lines = [`• ${n.id} [${n.type}, ${n.status}] "${n.label}"${n.group ? ` (in topic ${n.group}: "${s.nodes[n.group]?.label || ""}")` : ""}`];
                if (n.summary) lines.push(`  summary: ${n.summary}`);
                const nb = this.#neighbors(n.id);
                if (nb.length) lines.push(`  links: ${nb.join("; ")}`);
                if (n.turns.length) lines.push(`  discussed in turn(s): ${n.turns.join(", ")}`);
                return lines.join("\n");
            })
            .join("\n");
    }

    excerpts(turnNumbers) {
        const s = this.state;
        return [...new Set(turnNumbers)]
            .sort((a, b) => a - b)
            .map((t) => `Turn ${t}: user: ${s.turns[t]?.user || "?"}\n  assistant: ${s.turns[t]?.assistant || "?"}`)
            .join("\n");
    }

    // One line per topic in story order, for orienting an agent that doesn't maintain the map.
    topicLine() {
        const s = this.state;
        const span = (t) => (t.first === t.last ? `T${t.first}` : `T${t.first}-${t.last}`);
        return this.storyOrder()
            .map((t) => `${t.order}. ${s.nodes[t.id].label} (${span(t)})`)
            .join(" · ");
    }

    // The map as a story-ordered outline plus links and user constraints.
    renderOutline({ selection = this.state.selection.ids } = {}) {
        const s = this.state;
        const nodes = Object.values(s.nodes);
        const big = nodes.length > 60;
        const recent = new Set(nodes.filter((n) => n.updatedTurn >= s.turn - 2).map((n) => n.id));
        const sel = new Set(selection);
        const index = new Map(Object.keys(s.nodes).map((k, i) => [k, i]));
        const span = (t) => (t.first === t.last ? `T${t.first}` : `T${t.first}-${t.last}`);

        const out = [];
        const itemLine = (n, depth) => {
            const detail = !big || recent.has(n.id) || sel.has(n.id) || n.type === "decision" || n.type === "question";
            const sum = detail && n.summary ? ` — ${clip(n.summary, 140)}` : "";
            return `${"  ".repeat(depth)}- ${n.id} (${n.type}, ${n.status}, T${n.createdTurn}): "${n.label}"${sum}`;
        };
        const items = (gid) =>
            nodes
                .filter((n) => n.type !== "topic" && (n.group || null) === gid)
                .sort((a, b) => (a.createdTurn || 0) - (b.createdTurn || 0) || index.get(a.id) - index.get(b.id));
        for (const t of this.storyOrder()) {
            const n = s.nodes[t.id];
            out.push(`${"  ".repeat(t.depth)}[topic ${t.order} · ${span(t)}] ${n.id}: "${n.label}"${n.summary ? ` — outcome: ${clip(n.summary, 180)}` : " — (no outcome summary yet)"}`);
            for (const c of items(n.id)) out.push(itemLine(c, t.depth + 1));
        }
        const loose = items(null);
        if (loose.length) {
            out.push("[no topic]");
            for (const c of loose) out.push(itemLine(c, 1));
        }

        const edgeList = Object.values(s.edges);
        const shown = big ? edgeList.filter((e) => recent.has(e.source) || recent.has(e.target) || sel.has(e.source) || sel.has(e.target)) : edgeList;
        const edgeText = shown.map((e) => `${e.source} -${e.kind}${e.label ? ` "${e.label}"` : ""}-> ${e.target}`);
        const locked = nodes.filter((n) => n.userLocked?.length || n.createdBy === "user");

        const parts = [nodes.length ? "Map:" : "Map: (empty — start it from this conversation)", ...out];
        if (edgeText.length) parts.push(`Links${big ? ` (recent only; ${edgeList.length - shown.length} older omitted)` : ""}: ${edgeText.join("; ")}`);
        if (locked.length) parts.push(`User-authored/edited nodes (never overwrite their label/summary): ${locked.map((n) => n.id).join(", ")}`);
        if (s.removedByUser.length) parts.push(`User removed these; do not re-add: ${s.removedByUser.map((l) => `"${l}"`).join(", ")}`);
        return parts.join("\n");
    }

    // Per-turn context when the main agent keeps the map ("assistant" mode).
    renderContext() {
        const s = this.state;
        const nodes = Object.values(s.nodes);
        const parts = [
            "<thought_map>",
            `A live "Thought Map" canvas beside the chat shows this conversation to the user as a story (title: "${s.title}", turn ${s.turn}, ${nodes.length} nodes). You keep it in sync. Topics are listed in story order; T# = turn an item came from.`,
            this.renderOutline(),
        ];
        if (s.flowIssues?.length) parts.push(`Flow issues left from your last update (fix them this turn):\n${s.flowIssues.map((i) => `  ! ${i}`).join("\n")}`);
        if (s.selection.ids.length) {
            parts.push(
                this.selectionIsFresh()
                    ? 'USER SELECTION — the user selected these on the map for this message. Resolve "this/it/that/these" to them and center your reply on them:'
                    : "User still has these selected on the map (selected earlier; use only if relevant):",
                this.describeNodes(s.selection.ids),
            );
        }
        parts.push(FLOW_RECIPE, "</thought_map>");
        return parts.join("\n");
    }

    selectionIsFresh() {
        const s = this.state;
        return s.selection.ids.length > 0 && (s.selection.turn === s.turn - 1 || s.selection.turn === s.turn);
    }
}

// How to model a conversation as a followable story; shared by the main agent and the facilitator.
export function modelRules({ maxNew = 4 } = {}) {
    return [
        'One topic per thread of discussion; when a topic passes ~8 items or spans several questions, split it into one topic per question. Keep each topic\'s summary = its current outcome ("Q: … → Decided: … because …"); update it when the outcome changes.',
        'User question → question node. Alternatives → option nodes linked "alternative". When one is chosen, update_node that option to type decision (never a duplicate card); losers → parked/rejected; decision -answers-> question (it auto-resolves).',
        'Edges read as sentences "source kind target": reasons -supports-> decision; objections -contradicts-> every option they rule out; fixes -answers-> risk (auto-labelled "mitigates"); leads_to always runs earlier → later.',
        'Keep the through-line: link each turn\'s new items to the question or decision that raised them with leads_to + a 1–2 word label ("raises", "then asks", "built as"). Never use "relates" across topics.',
        `At most ${maxNew} new items per turn. Labels ≤ 7 words and clear on their own. Questions and decisions always get a summary; decisions say "because …". Importance 3 only for decisions and decisive insights.`,
        'Built things → done; answered questions → resolved. Skip housekeeping (spawns, reviews, tips) unless the user asks; follow-ups go in a "Next steps" topic.',
    ];
}
export const MODEL_RULES = modelRules();

export const FLOW_RECIPE = [
    "FLOW RECIPE — keep the map a story the user can follow, every turn:",
    "1. Before your final reply call thought_map_update once (ops: [] if nothing changed). Its result lists flow issues; fix them with one more call.",
    ...MODEL_RULES.map((r, i) => `${i + 2}. ${r}`),
    `${MODEL_RULES.length + 2}. Corrections/backfills: pass turn = the original turn. Reuse ids; never duplicate. Add a focus op for what your reply is about. Don't mention the map unless asked.`,
].join("\n");