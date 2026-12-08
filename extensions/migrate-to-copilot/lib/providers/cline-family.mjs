import { readdir, readFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { homedir } from "node:os";
import { makeSessionKey } from "../state.mjs";
import {
    cleanText,
    emitAnthropicContentMessage,
    getAppConfigBase,
    resolveConfinedPath,
    resolveRealRoots,
    stringifyOutput,
} from "./shared.mjs";

export function getClineFamilyRoots(extensionId) {
    const roots = [
        ...(process.env.APPDATA ? [resolve(process.env.APPDATA, "Code", "User", "globalStorage", extensionId, "tasks")] : []),
        resolve(homedir(), "Library", "Application Support", "Code", "User", "globalStorage", extensionId, "tasks"),
        resolve(homedir(), ".config", "Code", "User", "globalStorage", extensionId, "tasks"),
    ];
    return { deleteRoots: roots, revealRoots: roots };
}

export function getClineFamilyDeletePlan(sessionMeta) {
    return {
        kind: "dir",
        target: sessionMeta?.filePath ? dirname(resolve(sessionMeta.filePath)) : "",
    };
}

export async function indexClineFamily(kind, extensionId, tasksRoot) {
    const root = tasksRoot || join(getAppConfigBase("Code"), "globalStorage", extensionId, "tasks");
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
        if (!d.isDirectory() || d.isSymbolicLink() || d.name.startsWith("_")) continue;
        const dirPath = join(root, d.name);
        const ok = await resolveConfinedPath(join(dirPath, "api_conversation_history.json"), realRoots, { kind: "file" });
        if (ok && ok.st.size > 2) {
            const metaOk = await resolveConfinedPath(join(dirPath, "history_item.json"), realRoots, { kind: "file" });
            out.push({
                kind,
                id: d.name,
                dirPath,
                filePath: ok.realPath,
                metaPath: metaOk ? metaOk.realPath : "",
                size: ok.st.size,
                mtimeMs: ok.st.mtimeMs,
            });
        }
    }
    return out;
}

export async function hydrateClineFamily(item, source, sourceLabel) {
    let title = "";
    let cwd = "";
    let model = "";
    if (item.metaPath) {
        try {
            const meta = JSON.parse(await readFile(item.metaPath, "utf8"));
            if (meta.task) title = cleanText(meta.task, "");
            if (meta.workspace) cwd = meta.workspace;
            if (meta.modelId) model = meta.modelId;
        } catch {
            // optional
        }
    }
    if (!title) {
        try {
            const arr = JSON.parse(await readFile(item.filePath, "utf8"));
            if (Array.isArray(arr)) {
                const firstUser = arr.find((m) => m?.role === "user");
                if (firstUser) title = cleanText(stringifyOutput(firstUser.content), "");
            }
        } catch {
            // ignore
        }
    }
    return {
        key: makeSessionKey(source, item.id),
        source,
        sourceLabel,
        clientName: source,
        sessionId: item.id,
        title: title || item.id,
        cwd,
        repository: "",
        branch: "",
        model,
        filePath: item.filePath,
        fileSize: item.size,
        createdAt: new Date(item.mtimeMs).toISOString(),
        updatedAt: new Date(item.mtimeMs).toISOString(),
        updatedAtMs: item.mtimeMs,
    };
}

export async function streamAnthropicMessagesJson(session, _options, counters, emit, signal) {
    const arr = JSON.parse(await readFile(session.filePath, "utf8"));
    if (!Array.isArray(arr)) return;
    for (const msg of arr) {
        if (signal?.aborted) break;
        if (!msg || typeof msg !== "object") continue;
        emitAnthropicContentMessage(msg, {}, counters, emit);
    }
}
