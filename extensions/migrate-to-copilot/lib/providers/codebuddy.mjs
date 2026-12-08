import { readdir } from "node:fs/promises";
import { basename, join, resolve } from "node:path";
import { homedir } from "node:os";
import { randomUUID } from "node:crypto";
import { makeSessionKey } from "../state.mjs";
import {
    cleanText,
    emitAnthropicContentMessage,
    HEAD_BYTES,
    parseJsonLines,
    readHeadOnly,
    resolveConfinedPath,
    resolveRealRoots,
    safeJsonParse,
    streamJsonlStrict,
    stringifyOutput,
} from "./shared.mjs";

export const id = "codebuddy";
export const sources = ["codebuddy"];
export const label = "CodeBuddy";

export function getRoots() {
    const root = resolve(process.env.CODEBUDDY_CONFIG_DIR || resolve(homedir(), ".codebuddy"), "projects");
    return { deleteRoots: [root], revealRoots: [root] };
}

export function getDeletePlan(sessionMeta) {
    return { kind: "files", paths: sessionMeta?.filePath ? [sessionMeta.filePath] : [] };
}

export async function index({ root = join(process.env.CODEBUDDY_CONFIG_DIR || join(homedir(), ".codebuddy"), "projects") } = {}) {
    const realRoots = await resolveRealRoots([root]);
    if (!realRoots.length) return [];
    const out = [];
    let projectDirs;
    try {
        projectDirs = await readdir(root, { withFileTypes: true });
    } catch {
        return out;
    }
    for (const dir of projectDirs) {
        if (!dir.isDirectory() || dir.isSymbolicLink()) continue;
        const projPath = join(root, dir.name);
        let files;
        try {
            files = await readdir(projPath, { withFileTypes: true });
        } catch {
            continue;
        }
        for (const f of files) {
            if (!f.isFile() || f.isSymbolicLink() || !f.name.endsWith(".jsonl")) continue;
            const ok = await resolveConfinedPath(join(projPath, f.name), realRoots, { kind: "file" });
            if (ok && ok.st.size > 0) {
                out.push({ kind: id, filePath: ok.realPath, size: ok.st.size, mtimeMs: ok.st.mtimeMs });
            }
        }
    }
    return out;
}

export async function hydrate(item) {
    const headText = await readHeadOnly(item.filePath, item.size, HEAD_BYTES);
    const records = parseJsonLines(headText, false);
    let sessionId = basename(item.filePath, ".jsonl");
    let cwd = "";
    let model = "";
    let title = "";
    let createdAt = "";
    for (const rec of records) {
        if (rec.sessionId && typeof rec.sessionId === "string") sessionId = rec.sessionId;
        if (!cwd && typeof rec.cwd === "string") cwd = rec.cwd;
        if (!model && typeof rec.model === "string") model = rec.model;
        if (!model && typeof rec.message?.model === "string") model = rec.message.model;
        if (!createdAt && rec.timestamp) {
            createdAt = typeof rec.timestamp === "number" ? new Date(rec.timestamp).toISOString() : String(rec.timestamp);
        }
        if (!title && (rec.type === "user" || rec.role === "user" || rec.message?.role === "user")) {
            const text = stringifyOutput(rec.content ?? rec.message?.content ?? "");
            const c = cleanText(text, "");
            if (c) title = c;
        }
        if (title && cwd && model && createdAt) break;
    }
    return {
        key: makeSessionKey(id, sessionId),
        source: id,
        sourceLabel: label,
        clientName: id,
        sessionId,
        title: title || sessionId,
        cwd,
        repository: "",
        branch: "",
        model,
        filePath: item.filePath,
        fileSize: item.size,
        createdAt: createdAt || new Date(item.mtimeMs).toISOString(),
        updatedAt: new Date(item.mtimeMs).toISOString(),
        updatedAtMs: item.mtimeMs,
    };
}

export async function streamEvents(session, _options, counters, emit, signal) {
    await streamJsonlStrict(session.filePath, (rec) => {
        const msg = rec.message && typeof rec.message === "object" ? rec.message : rec;
        const role = msg.role || rec.type;
        if (role === "user" || role === "assistant") {
            emitAnthropicContentMessage(
                { ...msg, role },
                { fallbackMessageId: rec.id || "" },
                counters,
                emit,
            );
        } else if (rec.type === "function_call" && rec.name) {
            const toolCallId = rec.call_id || rec.id || randomUUID();
            const args = safeJsonParse(rec.arguments ?? rec.input);
            emit({ type: "assistant.message", data: { messageId: randomUUID(), content: "", toolRequests: [{ toolCallId, name: rec.name, ...(args !== undefined ? { arguments: args } : {}) }] } });
            emit({ type: "tool.execution_start", data: { toolCallId, toolName: rec.name, ...(args !== undefined ? { arguments: args } : {}) } });
        } else if (rec.type === "function_call_result" && (rec.call_id || rec.tool_use_id)) {
            const toolCallId = rec.call_id || rec.tool_use_id;
            const ok = !rec.is_error && !rec.error;
            emit({
                type: "tool.execution_complete",
                data: ok
                    ? { toolCallId, success: true, result: { content: stringifyOutput(rec.output ?? rec.result ?? rec.content ?? "") } }
                    : { toolCallId, success: false, error: { message: stringifyOutput(rec.error ?? rec.output ?? "Tool error") } },
            });
        }
    }, counters, signal);
}
