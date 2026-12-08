import { existsSync } from "node:fs";
import { readdir, readFile } from "node:fs/promises";
import { basename, join, resolve } from "node:path";
import { homedir } from "node:os";
import { randomUUID } from "node:crypto";
import { makeSessionKey } from "../state.mjs";
import { cleanText, resolveConfinedPath, resolveRealRoots, stringifyOutput } from "./shared.mjs";

export const id = "gemini";
export const sources = ["gemini"];
export const label = "Gemini CLI";

export function getRoots() {
    const root = resolve(homedir(), ".gemini", "tmp");
    return { deleteRoots: [root], revealRoots: [root] };
}

export function getDeletePlan(sessionMeta) {
    return { kind: "files", paths: sessionMeta?.filePath ? [sessionMeta.filePath] : [] };
}

export async function index({ root = join(homedir(), ".gemini", "tmp") } = {}) {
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
        const chatsDir = join(root, dir.name, "chats");
        if (!existsSync(chatsDir)) continue;
        let files;
        try {
            files = await readdir(chatsDir, { withFileTypes: true });
        } catch {
            continue;
        }
        for (const f of files) {
            if (!f.isFile() || f.isSymbolicLink() || !f.name.endsWith(".json")) continue;
            const ok = await resolveConfinedPath(join(chatsDir, f.name), realRoots, { kind: "file" });
            if (ok && ok.st.size > 0) {
                out.push({ kind: id, filePath: ok.realPath, size: ok.st.size, mtimeMs: ok.st.mtimeMs });
            }
        }
    }
    return out;
}

export async function hydrate(item) {
    const raw = JSON.parse(await readFile(item.filePath, "utf8"));
    const sessionId = raw.sessionId || basename(item.filePath, ".json");
    const messages = Array.isArray(raw.messages) ? raw.messages : [];
    let title = raw.title || raw.summary || "";
    let model = "";
    for (const m of messages) {
        if (!title && m?.type === "user" && typeof m.content === "string") title = cleanText(m.content, "");
        if (!model && m?.type === "gemini" && typeof m.model === "string") model = m.model;
        if (title && model) break;
    }
    const updatedAtMs = raw.lastUpdated ? (Date.parse(raw.lastUpdated) || item.mtimeMs) : item.mtimeMs;
    return {
        key: makeSessionKey(id, sessionId),
        source: id,
        sourceLabel: label,
        clientName: "gemini-cli",
        sessionId,
        title: cleanText(title, sessionId),
        cwd: raw.cwd || raw.projectRoot || "",
        repository: "",
        branch: "",
        model,
        filePath: item.filePath,
        fileSize: item.size,
        createdAt: raw.startTime || new Date(updatedAtMs).toISOString(),
        updatedAt: new Date(updatedAtMs).toISOString(),
        updatedAtMs,
    };
}

export async function streamEvents(session, _options, _counters, emit, signal) {
    const raw = JSON.parse(await readFile(session.filePath, "utf8"));
    const messages = Array.isArray(raw.messages) ? raw.messages : [];
    for (const m of messages) {
        if (signal?.aborted) break;
        if (!m || typeof m !== "object") continue;
        if (m.type === "user") {
            const text = stringifyOutput(m.content);
            if (text.trim()) emit({ type: "user.message", data: { content: text } });
        } else if (m.type === "gemini" || m.type === "assistant") {
            const text = stringifyOutput(m.content);
            const toolCalls = Array.isArray(m.toolCalls) ? m.toolCalls : [];
            const toolRequests = toolCalls.map((tc) => ({
                toolCallId: tc.id || randomUUID(),
                name: tc.name || "gemini_tool",
                ...(tc.args !== undefined ? { arguments: tc.args } : {}),
            }));
            if (text.trim() || toolRequests.length) {
                emit({
                    type: "assistant.message",
                    data: {
                        messageId: m.id || randomUUID(),
                        content: text,
                        ...(m.model ? { model: m.model } : {}),
                        ...(toolRequests.length ? { toolRequests } : {}),
                    },
                });
            }
            for (let i = 0; i < toolCalls.length; i += 1) {
                const tc = toolCalls[i];
                const tr = toolRequests[i];
                emit({
                    type: "tool.execution_start",
                    data: { toolCallId: tr.toolCallId, toolName: tr.name, ...(tr.arguments !== undefined ? { arguments: tr.arguments } : {}) },
                });
                const ok = tc.status !== "error" && !tc.error;
                emit({
                    type: "tool.execution_complete",
                    data: ok
                        ? { toolCallId: tr.toolCallId, success: true, result: { content: stringifyOutput(tc.result ?? tc.resultDisplay ?? "") } }
                        : { toolCallId: tr.toolCallId, success: false, error: { message: stringifyOutput(tc.error || "Tool failed") } },
                });
            }
        }
    }
}
