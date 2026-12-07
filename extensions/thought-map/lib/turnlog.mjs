import fs from "node:fs";
import path from "node:path";

const USER_MAX = 6000;
const ASSISTANT_MAX = 12000;
const EVENT_MAX = 3000;

// Fuller per-turn record of the conversation for the facilitator (the map keeps short excerpts only).
export class TurnLog {
    constructor(file, { canWrite }) {
        this.file = file;
        this.canWrite = canWrite;
        this.dirty = new Set();
        this.timer = null;
        try {
            this.data = JSON.parse(fs.readFileSync(file, "utf8"));
        } catch {
            this.data = { turns: {} };
        }
    }

    #turn(n) {
        this.data.turns[n] ??= { user: "", assistant: "", events: [], tools: {} };
        return this.data.turns[n];
    }

    setUser(n, text) {
        this.#turn(n).user = String(text || "").slice(0, USER_MAX);
        this.#touch(n);
    }

    appendAssistant(n, text) {
        const t = this.#turn(n);
        const joined = t.assistant ? `${t.assistant}\n\n${text}` : String(text);
        // Keep the end: a turn's final reply comes last.
        t.assistant = joined.length > ASSISTANT_MAX ? `…${joined.slice(-ASSISTANT_MAX)}` : joined;
        this.#touch(n);
    }

    addEvent(n, text) {
        if (!text) return;
        const t = this.#turn(n);
        t.events.push(String(text).slice(0, EVENT_MAX));
        if (t.events.length > 6) t.events.shift();
        this.#touch(n);
    }

    addTool(n, name) {
        if (!name) return;
        const t = this.#turn(n);
        t.tools[name] = (t.tools[name] || 0) + 1;
        this.#save();
    }

    get(n) {
        return this.data.turns[n] || null;
    }

    takeDirty() {
        const out = [...this.dirty].sort((a, b) => a - b);
        this.dirty.clear();
        return out;
    }

    // Turns finished but not yet mapped.
    pendingCount() {
        return this.dirty.size;
    }

    markDirty(turns) {
        for (const n of turns) this.dirty.add(n);
    }

    #touch(n) {
        this.dirty.add(n);
        this.#save();
    }

    #save() {
        clearTimeout(this.timer);
        this.timer = setTimeout(() => {
            if (!this.canWrite()) return;
            try {
                fs.mkdirSync(path.dirname(this.file), { recursive: true });
                fs.writeFileSync(this.file, JSON.stringify(this.data));
            } catch {
                /* best effort */
            }
        }, 400);
    }
}
