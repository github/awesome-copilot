import { existsSync } from "node:fs";
import { readdir } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { homedir } from "node:os";
import { randomUUID } from "node:crypto";
import { makeSessionKey } from "../state.mjs";
import {
    cleanText,
    HEAD_BYTES,
    parseJsonLines,
    readHeadOnly,
    resolveConfinedPath,
    resolveRealRoots,
    safeJsonParse,
    streamJsonlStrict,
    stringifyOutput,
} from "./shared.mjs";

export const id = "antigravity";
export const sources = ["antigravity"];
export const label = "Antigravity";
const TRANSCRIPT_FILES = ["transcript_full.jsonl", "transcript.jsonl"];

export function getRoots() {
    const root = resolve(homedir(), ".gemini", "antigravity", "brain");
    return { deleteRoots: [root], revealRoots: [root] };
}

export function getDeletePlan(sessionMeta) {
    if (!sessionMeta?.filePath) return { kind: "files", paths: [] };
    const brainDir = dirname(resolve(sessionMeta.filePath));
    const paths = [resolve(sessionMeta.filePath)];
    for (const name of TRANSCRIPT_FILES) {
        const sibling = join(brainDir, name);
        if (!paths.includes(sibling)) paths.push(sibling);
    }
    return { kind: "files", paths, optionalTail: true };
}

export async function index({ root = join(homedir(), ".gemini", "antigravity", "brain") } = {}) {
    const realRoots = await resolveRealRoots([root]);
    if (!realRoots.length) return [];
    const out = [];
    let dirs;
    try {
        dirs = await readdir(root, { withFileTypes: true });
    } catch {
        return out;
    }
    for (const d of dirs) {
        if (!d.isDirectory() || d.isSymbolicLink() || d.name.startsWith(".")) continue;
        const dirPath = join(root, d.name);
        const fullPath = join(dirPath, TRANSCRIPT_FILES[0]);
        const compactPath = join(dirPath, TRANSCRIPT_FILES[1]);
        const chosen = existsSync(fullPath) ? fullPath : (existsSync(compactPath) ? compactPath : null);
        if (!chosen) continue;
        const ok = await resolveConfinedPath(chosen, realRoots, { kind: "file" });
        if (ok && ok.st.size > 0) {
            out.push({ kind: id, id: d.name, dirPath, filePath: ok.realPath, size: ok.st.size, mtimeMs: ok.st.mtimeMs });
        }
    }
    return out;
}

export async function hydrate(item) {
    const headText = await readHeadOnly(item.filePath, item.size, HEAD_BYTES);
    const records = parseJsonLines(headText, false);
    let title = "";
    let cwd = "";
    let model = "";
    let createdAt = "";
    for (const rec of records) {
        if (!createdAt && typeof rec.timestamp === "string") createdAt = rec.timestamp;
        if (!cwd && typeof rec.cwd === "string") cwd = rec.cwd;
        if (!cwd && typeof rec.workspace === "string") cwd = rec.workspace;
        if (!model && typeof rec.model === "string") model = rec.model;
        if (!title && (rec.role === "user" || rec.type === "user" || rec.type === "user_input")) {
            const text = stringifyOutput(rec.content ?? rec.text ?? rec.message?.content ?? "");
            const c = cleanText(text, "");
            if (c) title = c;
        }
        if (title && cwd && model && createdAt) break;
    }
    return {
        key: makeSessionKey(id, item.id),
        source: id,
        sourceLabel: label,
        clientName: id,
        sessionId: item.id,
        title: title || item.id,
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
        const role = rec.role || rec.message?.role || rec.type;
        if (role === "user" || role === "user_input") {
            const text = stringifyOutput(rec.content ?? rec.text ?? rec.message?.content ?? "");
            if (text.trim()) emit({ type: "user.message", data: { content: text } });
        } else if (role === "assistant" || role === "model" || role === "agent") {
            const text = stringifyOutput(rec.content ?? rec.text ?? rec.message?.content ?? "");
            if (text.trim()) {
                emit({
                    type: "assistant.message",
                    data: { messageId: rec.id || randomUUID(), content: text, ...(rec.model ? { model: rec.model } : {}) },
                });
            }
        } else if (rec.type === "tool_call" || rec.type === "tool_use") {
            const toolCallId = rec.toolCallId || rec.call_id || rec.id || randomUUID();
            const toolName = rec.toolName || rec.name || "tool";
            const args = safeJsonParse(rec.arguments ?? rec.input);
            emit({
                type: "assistant.message",
                data: { messageId: randomUUID(), content: "", toolRequests: [{ toolCallId, name: toolName, ...(args !== undefined ? { arguments: args } : {}) }] },
            });
            emit({ type: "tool.execution_start", data: { toolCallId, toolName, ...(args !== undefined ? { arguments: args } : {}) } });
        } else if (rec.type === "tool_result" || rec.type === "tool_output") {
            const toolCallId = rec.toolCallId || rec.call_id || rec.tool_use_id;
            if (!toolCallId) return;
            const ok = !rec.is_error && !rec.error;
            emit({
                type: "tool.execution_complete",
                data: ok
                    ? { toolCallId, success: true, result: { content: stringifyOutput(rec.output ?? rec.content ?? rec.result ?? "") } }
                    : { toolCallId, success: false, error: { message: stringifyOutput(rec.error ?? rec.content ?? "Tool failed") } },
            });
        }
    }, counters, signal);
}
