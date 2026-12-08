import { join, resolve } from "node:path";
import { randomUUID } from "node:crypto";
import { makeSessionKey } from "../state.mjs";
import {
    cleanText,
    getAppConfigBase,
    openReadOnlySqlite,
    resolveConfinedPath,
    resolveRealRoots,
    safeJsonParse,
    stringifyOutput,
    uriToLocalPath,
} from "./shared.mjs";

export const id = "cursor";
export const sources = ["cursor"];
export const label = "Cursor";

export function getRoots() {
    return {
        deleteRoots: [],
        revealRoots: [resolve(getAppConfigBase("Cursor"), "globalStorage")],
    };
}

export function getDeletePlan() {
    return {
        kind: "unsupported",
        reason: "Deleting SQLite-backed Cursor sessions is not supported to protect state.vscdb.",
    };
}

export async function index({ cursorUserDir = getAppConfigBase("Cursor") } = {}) {
    const storageRoot = resolve(cursorUserDir, "globalStorage");
    const realRoots = await resolveRealRoots([storageRoot]);
    const ok = await resolveConfinedPath(join(storageRoot, "state.vscdb"), realRoots, { kind: "file" });
    if (!ok) return [];
    const dbPath = ok.realPath;

    const out = [];
    let db;
    try {
        db = await openReadOnlySqlite(dbPath);
        if (!db) return [];
        const rows = db.prepare("SELECT key, value FROM cursorDiskKV WHERE key LIKE 'composerData:%'").all();
        for (const row of rows) {
            try {
                const data = JSON.parse(row.value);
                const composerId = data.composerId || row.key.slice("composerData:".length);
                const mtimeMs = data.lastUpdatedAt || data.createdAt || Date.now();
                const headers = Array.isArray(data.fullConversationHeadersOnly) ? data.fullConversationHeadersOnly : [];
                const legacyConv = Array.isArray(data.conversation) ? data.conversation : [];
                if (!headers.length && !legacyConv.length) continue;
                out.push({
                    kind: id,
                    id: composerId,
                    filePath: dbPath,
                    title: cleanText(data.name || composerId, composerId),
                    cwd: uriToLocalPath(data.workspaceUri),
                    model: data.modelConfig?.modelName || "",
                    size: Buffer.byteLength(row.value, "utf8"),
                    createdAt: data.createdAt ? new Date(data.createdAt).toISOString() : new Date(mtimeMs).toISOString(),
                    mtimeMs,
                });
            } catch {
                // skip corrupt row
            }
        }
    } catch {
        return [];
    } finally {
        try { db?.close(); } catch {}
    }
    return out;
}

export async function hydrate(item) {
    return {
        key: makeSessionKey(id, item.id),
        source: id,
        sourceLabel: label,
        clientName: id,
        sessionId: item.id,
        title: item.title,
        cwd: item.cwd,
        repository: "",
        branch: "",
        model: item.model,
        filePath: item.filePath,
        fileSize: item.size,
        deletable: false,
        createdAt: item.createdAt,
        updatedAt: new Date(item.mtimeMs).toISOString(),
        updatedAtMs: item.mtimeMs,
    };
}

export async function streamEvents(session, _options, counters, emit, signal) {
    const db = await openReadOnlySqlite(session.filePath);
    if (!db) throw new Error("node:sqlite is unavailable in this Node.js runtime.");
    try {
        const headerRow = db.prepare("SELECT value FROM cursorDiskKV WHERE key = ?").get(`composerData:${session.sessionId}`);
        if (!headerRow) return;
        let composer;
        try {
            composer = JSON.parse(headerRow.value);
        } catch {
            if (counters) counters.skippedLines += 1;
            return;
        }
        if (!composer || typeof composer !== "object" || Array.isArray(composer)) return;
        const headers = Array.isArray(composer.fullConversationHeadersOnly) ? composer.fullConversationHeadersOnly : [];
        const getBubble = db.prepare("SELECT value FROM cursorDiskKV WHERE key = ?");

        const bubbles = [];
        if (headers.length) {
            for (const h of headers) {
                if (!h || typeof h !== "object" || !h.bubbleId) continue;
                const row = getBubble.get(`bubbleId:${session.sessionId}:${h.bubbleId}`);
                if (!row) continue;
                try {
                    const parsed = JSON.parse(row.value);
                    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) bubbles.push(parsed);
                    else if (counters) counters.skippedLines += 1;
                } catch {
                    if (counters) counters.skippedLines += 1;
                }
            }
        } else if (Array.isArray(composer.conversation)) {
            for (const b of composer.conversation) {
                if (b && typeof b === "object" && !Array.isArray(b)) bubbles.push(b);
            }
        }

        for (const b of bubbles) {
            if (signal?.aborted) break;
            const text = typeof b.text === "string" ? b.text : "";
            if (b.type === 1) {
                if (text.trim()) emit({ type: "user.message", data: { content: text } });
            } else if (b.type === 2) {
                const tf = b.toolFormerData;
                if (tf && tf.name) {
                    const toolCallId = tf.toolCallId || b.bubbleId || randomUUID();
                    const args = safeJsonParse(tf.rawArgs ?? tf.params);
                    emit({
                        type: "assistant.message",
                        data: { messageId: b.bubbleId || randomUUID(), content: text, toolRequests: [{ toolCallId, name: tf.name, ...(args !== undefined ? { arguments: args } : {}) }] },
                    });
                    emit({ type: "tool.execution_start", data: { toolCallId, toolName: tf.name, ...(args !== undefined ? { arguments: args } : {}) } });
                    const ok = tf.status !== "error" && !tf.error;
                    emit({
                        type: "tool.execution_complete",
                        data: ok
                            ? { toolCallId, success: true, result: { content: stringifyOutput(tf.result ?? "") } }
                            : { toolCallId, success: false, error: { message: stringifyOutput(tf.error || "Tool failed") } },
                    });
                } else if (text.trim()) {
                    emit({ type: "assistant.message", data: { messageId: b.bubbleId || randomUUID(), content: text } });
                }
            }
        }
    } finally {
        try { db.close(); } catch {}
    }
}
