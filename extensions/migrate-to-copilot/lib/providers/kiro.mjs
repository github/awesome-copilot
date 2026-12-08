import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { homedir } from "node:os";
import { randomUUID } from "node:crypto";
import { makeSessionKey } from "../state.mjs";
import { cleanText, openReadOnlySqlite, resolveConfinedPath, resolveRealRoots, stringifyOutput } from "./shared.mjs";

export const id = "kiro";
export const sources = ["kiro"];
export const label = "Kiro";

function getKiroDbPath() {
    const candidates = [
        join(homedir(), ".local", "share", "kiro-cli", "data.sqlite3"),
        process.env.LOCALAPPDATA ? join(process.env.LOCALAPPDATA, "kiro-cli", "data.sqlite3") : "",
        join(homedir(), ".kiro", "data.sqlite3"),
    ].filter(Boolean);
    return candidates.find((p) => existsSync(p)) || candidates[0];
}

export function getRoots() {
    return {
        deleteRoots: [],
        revealRoots: [
            resolve(homedir(), ".local", "share", "kiro-cli"),
            ...(process.env.LOCALAPPDATA ? [resolve(process.env.LOCALAPPDATA, "kiro-cli")] : []),
            resolve(homedir(), ".kiro"),
        ],
    };
}

export function getDeletePlan() {
    return {
        kind: "unsupported",
        reason: "Deleting SQLite-backed Kiro sessions is not supported to protect data.sqlite3.",
    };
}

export async function index({ dbPath = getKiroDbPath() } = {}) {
    if (!dbPath) return [];
    const realRoots = await resolveRealRoots([dirname(resolve(dbPath))]);
    const ok = await resolveConfinedPath(dbPath, realRoots, { kind: "file" });
    if (!ok) return [];
    const canonicalDbPath = ok.realPath;

    const out = [];
    let db;
    try {
        db = await openReadOnlySqlite(canonicalDbPath);
        if (!db) return [];
        const rows = db.prepare("SELECT key, conversation_id, value, created_at, updated_at FROM conversations_v2").all();
        for (const row of rows) {
            try {
                const data = JSON.parse(row.value);
                const history = Array.isArray(data.history) ? data.history : [];
                if (!history.length) continue;
                let title = data.latest_summary || "";
                if (!title) {
                    const firstPrompt = history[0]?.user?.content?.Prompt?.prompt;
                    if (typeof firstPrompt === "string") title = cleanText(firstPrompt, "");
                }
                const mtimeMs = Number(row.updated_at) || Number(row.created_at) || Date.now();
                out.push({
                    kind: id,
                    id: row.conversation_id,
                    filePath: canonicalDbPath,
                    title: cleanText(title, row.conversation_id),
                    cwd: row.key || "",
                    model: data.model_info?.model_name || data.model_info?.model_id || "",
                    size: Buffer.byteLength(row.value, "utf8"),
                    createdAt: row.created_at ? new Date(Number(row.created_at)).toISOString() : new Date(mtimeMs).toISOString(),
                    mtimeMs,
                });
            } catch {
                // skip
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

export async function streamEvents(session, _options, _counters, emit, signal) {
    const db = await openReadOnlySqlite(session.filePath);
    if (!db) throw new Error("node:sqlite is unavailable in this Node.js runtime.");
    try {
        const row = db.prepare("SELECT value FROM conversations_v2 WHERE conversation_id = ?").get(session.sessionId);
        if (!row) return;
        const data = JSON.parse(row.value);
        const history = Array.isArray(data.history) ? data.history : [];
        for (const turn of history) {
            if (signal?.aborted) break;
            const promptText = turn?.user?.content?.Prompt?.prompt;
            if (typeof promptText === "string" && promptText.trim()) {
                emit({ type: "user.message", data: { content: promptText } });
            }
            const toolResults = turn?.user?.content?.ToolUseResults?.tool_use_results;
            if (Array.isArray(toolResults)) {
                for (const tr of toolResults) {
                    const toolCallId = tr.tool_use_id;
                    if (!toolCallId) continue;
                    const ok = tr.status !== "Error";
                    emit({
                        type: "tool.execution_complete",
                        data: ok
                            ? { toolCallId, success: true, result: { content: stringifyOutput(tr.content) } }
                            : { toolCallId, success: false, error: { message: stringifyOutput(tr.content) || "Tool error" } },
                    });
                }
            }
            const asst = turn?.assistant;
            if (asst?.Response) {
                const text = stringifyOutput(asst.Response.content);
                if (text.trim()) emit({ type: "assistant.message", data: { messageId: asst.Response.message_id || randomUUID(), content: text } });
            } else if (asst?.ToolUse) {
                const text = stringifyOutput(asst.ToolUse.content);
                const uses = Array.isArray(asst.ToolUse.tool_uses) ? asst.ToolUse.tool_uses : [];
                const toolRequests = uses.map((u) => ({
                    toolCallId: u.id || randomUUID(),
                    name: u.name || "kiro_tool",
                    ...(u.args !== undefined ? { arguments: u.args } : {}),
                }));
                emit({
                    type: "assistant.message",
                    data: { messageId: asst.ToolUse.message_id || randomUUID(), content: text, ...(toolRequests.length ? { toolRequests } : {}) },
                });
                for (const tr of toolRequests) {
                    emit({ type: "tool.execution_start", data: { toolCallId: tr.toolCallId, toolName: tr.name, ...(tr.arguments !== undefined ? { arguments: tr.arguments } : {}) } });
                }
            }
        }
    } finally {
        try { db.close(); } catch {}
    }
}
