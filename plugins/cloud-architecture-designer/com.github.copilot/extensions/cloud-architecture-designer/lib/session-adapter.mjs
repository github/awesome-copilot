// Direct send: puts a canvas request into Copilot chat.
//
// The SDK session sits behind an adapter. Only extension.mjs hands the real
// session in (attachSession); tests hand in a fake the same way. No setting,
// file or action input can supply or replace one.
//
// One DirectSender serves every canvas panel of the extension process:
//   - send({ prompt, mode: "enqueue" }) returning a message ID means the host
//     admitted the message: "queued". Copilot's user.message (or an assistant
//     reply) for that ID means it was picked up: "sent".
//   - a throw is "failed" (reason busy or refused); no ID, a timeout or a closed
//     session is "delivery_unknown". Nothing is ever resent automatically.
//   - only events about our own message ID count; subagent events are ignored.
//   - at most 10 sends a minute in total, across all panels.
// Pattern from awesome-copilot's chronicle-stats extension (waitForCoachReply).

import { CodedError } from "./worker-jobs.mjs";

export const SEND_LIMIT_PER_MINUTE = 10;
export const DEFAULT_SEND_TIMEOUT_MS = 30_000;
const WINDOW_MS = 60_000;
/** Recent session events kept for a send whose message ID has not arrived yet. */
const MAX_RECENT_EVENTS = 100;
const BUSY = /cannot run while the agent is active|busy/i;
const ATTENTION_ON = new Set(["user_input.requested", "elicitation.requested", "permission.requested"]);
const ATTENTION_OFF = new Set(["user_input.completed", "elicitation.completed", "permission.completed"]);

/** Wraps an SDK session, or returns null when it cannot send and report events. */
export function createSessionAdapter(session) {
    if (!session || typeof session.send !== "function" || typeof session.on !== "function") return null;
    return {
        send: (prompt) => session.send({ prompt, mode: "enqueue" }),
        subscribe: (listener) => session.on(listener),
    };
}

export class DirectSender {
    #adapter = null;
    #unsubscribe = null;
    #clock;
    #timeoutMs;
    #sentAt = []; // ms timestamps of sends in the last minute
    #pending = new Set(); // trackers still waiting for a message ID
    #byId = new Map(); // messageId -> tracker
    #recent = []; // recent top-level events, for trackers still waiting for their ID
    #activeTurn = null; // the tracker whose message Copilot is working on

    constructor({ clock = Date.now, timeoutMs = DEFAULT_SEND_TIMEOUT_MS } = {}) {
        this.#clock = clock;
        this.#timeoutMs = timeoutMs;
    }

    get available() {
        return this.#adapter !== null;
    }

    /** Connects a session (replacing any earlier one). Returns whether direct send is available. */
    attach(session) {
        this.#detach("session_closed");
        this.#adapter = createSessionAdapter(session);
        if (this.#adapter) {
            const off = this.#adapter.subscribe((event) => this.#onEvent(event));
            this.#unsubscribe = typeof off === "function" ? off : null;
        }
        return this.available;
    }

    /**
     * Sends one prompt. `update(delivery)` is called with every state change:
     * { state, at, reason?, attention? }. The first call ("sending") happens before this returns.
     * @throws {CodedError} DIRECT_SEND_UNAVAILABLE or RATE_LIMITED; nothing is sent then
     */
    send(prompt, update) {
        if (!this.#adapter) {
            throw new CodedError("DIRECT_SEND_UNAVAILABLE", "This Copilot session cannot receive messages from the canvas.", {
                hint: "Copy the request and paste it into Copilot chat instead.",
            });
        }
        const now = this.#clock();
        this.#sentAt = this.#sentAt.filter((t) => now - t < WINDOW_MS);
        if (this.#sentAt.length >= SEND_LIMIT_PER_MINUTE) {
            const wait = Math.ceil((WINDOW_MS - (now - this.#sentAt[0])) / 1000);
            throw new CodedError("RATE_LIMITED", `The canvas sends at most ${SEND_LIMIT_PER_MINUTE} messages a minute.`, {
                hint: `Wait about ${wait} s, or copy the request instead.`,
            });
        }
        this.#sentAt.push(now);

        const t = { messageId: null, state: null, attention: false, update, recentFrom: this.#recent.length, done: false };
        const set = (state, extra = {}) => {
            t.state = state;
            t.update({ state, at: new Date(this.#clock()).toISOString(), attention: t.attention, ...extra });
        };
        t.set = set;
        set("sending");
        this.#pending.add(t);
        const timer = setTimeout(() => {
            if (t.state === "sending") {
                this.#pending.delete(t);
                set("delivery_unknown", { reason: "timeout" });
            }
        }, this.#timeoutMs);
        timer.unref?.();

        let result;
        try {
            result = Promise.resolve(this.#adapter.send(prompt));
        } catch (err) {
            result = Promise.reject(err);
        }
        const adapter = this.#adapter;
        result.then((id) => {
            clearTimeout(timer);
            this.#pending.delete(t);
            if (typeof id !== "string" || !id) {
                if (t.state === "sending") set("delivery_unknown", { reason: "no_id" });
                return;
            }
            if (adapter !== this.#adapter) return; // the session closed meanwhile: already unknown
            t.messageId = id;
            this.#byId.set(id, t);
            if (t.state === "sending" || t.state === "delivery_unknown") set("queued");
            this.#replay(t);
        }, (err) => {
            clearTimeout(timer);
            this.#pending.delete(t);
            if (t.state === "sending" || t.state === "delivery_unknown") {
                set("failed", { reason: BUSY.test(String(err?.message ?? "")) ? "busy" : "refused" });
            }
        });
    }

    /** Applies events that arrived before the tracker knew its message ID. */
    #replay(t) {
        for (const event of this.#recent.slice(t.recentFrom)) this.#apply(event, t);
    }

    #onEvent(event) {
        if (!event || typeof event.type !== "string") return;
        if (event.agentId || event.data?.parentToolCallId) return; // a subagent's events are not ours
        if (event.type === "session.shutdown") {
            this.#detach("session_closed");
            return;
        }
        if (this.#pending.size) {
            this.#recent.push(event);
            if (this.#recent.length > MAX_RECENT_EVENTS) {
                this.#recent.shift();
                for (const t of this.#pending) t.recentFrom = Math.max(0, t.recentFrom - 1);
            }
        } else {
            this.#recent = [];
        }
        this.#apply(event, null);
    }

    /**
     * Applies one event. With `only`, it is a replayed event and may only
     * change that tracker.
     */
    #apply(event, only) {
        const data = event.data ?? {};
        const mine = (t) => t && !t.done && (!only || t === only);
        const pickedUp = (t) => {
            if (!mine(t)) return;
            if (this.#activeTurn && this.#activeTurn !== t) this.#endTurn(this.#activeTurn);
            this.#activeTurn = t;
            if (t.state !== "sent") t.set("sent");
        };
        switch (event.type) {
            case "user.message": {
                const t = this.#byId.get(data.messageId);
                if (t) pickedUp(t);
                else if (!only && this.#activeTurn) this.#endTurn(this.#activeTurn); // someone else's turn began
                break;
            }
            case "assistant.message": {
                const t = this.#byId.get(data.originatingMessageId);
                if (t && t.state !== "sent") pickedUp(t);
                break;
            }
            case "session.idle":
                if (this.#activeTurn && mine(this.#activeTurn)) this.#endTurn(this.#activeTurn);
                break;
            default:
                if (ATTENTION_ON.has(event.type) && mine(this.#activeTurn) && !this.#activeTurn.attention) {
                    this.#activeTurn.attention = true;
                    this.#activeTurn.set("sent");
                } else if (ATTENTION_OFF.has(event.type) && mine(this.#activeTurn) && this.#activeTurn.attention) {
                    this.#activeTurn.attention = false;
                    this.#activeTurn.set("sent");
                }
        }
    }

    /** Copilot's turn on this message ended: it stays sent, attention clears, tracking stops. */
    #endTurn(t) {
        if (t.attention) {
            t.attention = false;
            t.set("sent");
        }
        t.done = true;
        this.#byId.delete(t.messageId);
        if (this.#activeTurn === t) this.#activeTurn = null;
    }

    /** Disconnects the session: sends not yet picked up become delivery_unknown. */
    #detach(reason) {
        try {
            this.#unsubscribe?.();
        } catch {
            // the old session is gone; nothing to unsubscribe from
        }
        this.#unsubscribe = null;
        this.#adapter = null;
        for (const t of [...this.#pending, ...this.#byId.values()]) {
            if (t.state === "sending" || t.state === "queued") t.set("delivery_unknown", { reason });
            else if (t.attention) {
                t.attention = false;
                t.set(t.state);
            }
            t.done = true;
        }
        this.#pending.clear();
        this.#byId.clear();
        this.#recent = [];
        this.#activeTurn = null;
    }
}
