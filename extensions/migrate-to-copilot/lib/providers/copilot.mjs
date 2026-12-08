import { readdir, readFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { randomUUID } from "node:crypto";
import { getCopilotHome, makeSessionKey } from "../state.mjs";
import {
    buildImageBlob,
    cleanText,
    HEAD_BYTES,
    parseJsonLines,
    readHeadOnly,
    resolveConfinedPath,
    resolveRealRoots,
    streamJsonlStrict,
    stringifyOutput,
    stripWindowsExtendedPrefix,
} from "./shared.mjs";

export const id = "copilot";
export const sources = ["copilot-cli", "copilot-acp", "copilot-vscode", "copilot-sdk", "copilot-app"];
export const label = "Copilot";

export function getRoots() {
    const root = resolve(getCopilotHome(), "session-state");
    return { deleteRoots: [root], revealRoots: [root] };
}

export function getDeletePlan(sessionMeta) {
    return {
        kind: "dir",
        target: sessionMeta?.filePath ? dirname(resolve(sessionMeta.filePath)) : "",
        checkCopilotLock: true,
    };
}

export function parseSimpleYaml(text) {
    const out = {};
    const lines = text.split(/\r?\n/);
    for (let i = 0; i < lines.length; i += 1) {
        const line = lines[i];
        if (!line || /^\s/.test(line)) continue;
        const idx = line.indexOf(":");
        if (idx <= 0) continue;
        const key = line.slice(0, idx).trim();
        let val = line.slice(idx + 1).trim();
        if (val === "|-" || val === "|" || val === ">-" || val === ">") {
            const block = [];
            while (i + 1 < lines.length && (/^\s+/.test(lines[i + 1]) || lines[i + 1] === "")) {
                i += 1;
                block.push(lines[i].trim());
            }
            val = block.filter(Boolean).join(" ").trim();
        } else if ((val.startsWith("\"") && val.endsWith("\"")) || (val.startsWith("'") && val.endsWith("'"))) {
            val = val.slice(1, -1);
        }
        out[key] = val;
    }
    return out;
}

export function classifyCopilotClient(clientName) {
    const c = (clientName || "").toLowerCase();
    if (c === "github/autopilot") return { source: "copilot-app", sourceLabel: "Copilot App" };
    if (c === "github/cli") return { source: "copilot-cli", sourceLabel: "Copilot CLI" };
    if (c === "github/acp") return { source: "copilot-acp", sourceLabel: "Copilot ACP" };
    if (c.includes("vscode")) return { source: "copilot-vscode", sourceLabel: "VS Code Copilot" };
    return { source: "copilot-sdk", sourceLabel: "Copilot SDK" };
}

export async function index({ warnings = [], root = join(getCopilotHome(), "session-state") } = {}) {
    const realRoots = await resolveRealRoots([root]);
    if (!realRoots.length) return [];
    let entries;
    try {
        entries = await readdir(root, { withFileTypes: true });
    } catch (err) {
        if (err?.code && err.code !== "ENOENT") {
            warnings.push(`Could not read ${root}: ${err.code}`);
        }
        return [];
    }
    const dirs = entries.filter((e) => e.isDirectory() && !e.isSymbolicLink() && !e.name.startsWith("."));
    const out = [];
    const BATCH = 64;
    for (let i = 0; i < dirs.length; i += BATCH) {
        const chunk = await Promise.all(dirs.slice(i, i + BATCH).map(async (entry) => {
            const dirPath = join(root, entry.name);
            const ok = await resolveConfinedPath(join(dirPath, "events.jsonl"), realRoots, { kind: "file" });
            if (!ok || ok.st.size === 0) return null;
            const yamlOk = await resolveConfinedPath(join(dirPath, "workspace.yaml"), realRoots, { kind: "file" });
            return {
                kind: id,
                id: entry.name,
                dirPath,
                filePath: ok.realPath,
                yamlPath: yamlOk ? yamlOk.realPath : "",
                size: ok.st.size,
                mtimeMs: ok.st.mtimeMs,
                yamlMtimeMs: yamlOk ? yamlOk.st.mtimeMs : 0,
                birthtimeMs: ok.st.birthtimeMs || ok.st.mtimeMs,
            };
        }));
        for (const item of chunk) if (item) out.push(item);
    }
    return out;
}

export async function readLightMeta(item, resolveCanonicalWorkspace) {
    let meta = {};
    // Revalidate optional workspace.yaml at the read boundary so symlinks or escaping targets are treated as absent.
    const candidateYaml = item.yamlPath || (item.dirPath ? join(item.dirPath, "workspace.yaml") : "");
    if (candidateYaml) {
        try {
            const realRoots = await resolveRealRoots(getRoots().revealRoots);
            const ok = await resolveConfinedPath(candidateYaml, realRoots, { kind: "file" });
            if (ok) {
                meta = parseSimpleYaml(await readFile(ok.realPath, "utf8"));
            }
        } catch {
            // Optional workspace.yaml.
        }
    }
    const clientName = meta.last_client_name || meta.client_name || "copilot-sdk";
    const { source, sourceLabel } = classifyCopilotClient(clientName);
    const cwd = stripWindowsExtendedPrefix(meta.cwd || meta.git_root || "");
    const repository = meta.repository || "";
    const ws = resolveCanonicalWorkspace ? resolveCanonicalWorkspace(cwd, repository) : null;
    const updatedAtMs = item.mtimeMs;
    return { meta, clientName, source, sourceLabel, cwd, repository, ws, updatedAtMs };
}

export async function hydrate(item) {
    const { meta, clientName, source, sourceLabel, cwd, repository, updatedAtMs } = await readLightMeta(item, null);
    let title = meta.name || meta.summary || "";
    let model = "";
    let fallbackModel = "";

    try {
        const headText = await readHeadOnly(item.filePath, item.size, title ? 64 * 1024 : HEAD_BYTES);
        const recs = parseJsonLines(headText, false);
        for (const rec of recs) {
            const data = rec.data && typeof rec.data === "object" ? rec.data : null;
            if (data) {
                const concrete =
                    (rec.type === "assistant.message" && data.model) ||
                    (rec.type === "session.tool_baseline" && data.model) ||
                    (rec.type === "session.usage_record" && data.model) ||
                    (rec.type === "session.model_change" && data.newModel && data.newModel !== "auto" ? data.newModel : "") ||
                    (rec.type === "session.start" && data.selectedModel && data.selectedModel !== "auto" ? data.selectedModel : "");
                if (!model && typeof concrete === "string" && concrete) model = concrete;
                if (!fallbackModel) {
                    const fb =
                        (rec.type === "session.model_change" && data.newModel) ||
                        (rec.type === "session.start" && data.selectedModel) ||
                        "";
                    if (typeof fb === "string" && fb) fallbackModel = fb;
                }
                if (!title && rec.type === "user.message" && typeof data.content === "string") {
                    const candidate = cleanText(data.content, "");
                    if (candidate) title = candidate;
                }
            }
            if (title && model) break;
        }
    } catch {
        // Ignore head read error.
    }
    if (!model && fallbackModel) model = fallbackModel;

    const sessionId = meta.id || item.id;
    return {
        key: makeSessionKey(source, sessionId),
        source,
        sourceLabel,
        clientName,
        sessionId,
        title: cleanText(title, sessionId),
        cwd,
        repository,
        branch: meta.branch || "",
        model,
        filePath: item.filePath,
        fileSize: item.size,
        createdAt: meta.created_at || new Date(item.birthtimeMs || updatedAtMs).toISOString(),
        updatedAt: new Date(updatedAtMs).toISOString(),
        updatedAtMs,
    };
}

function extractImagesFromCopilotAttachments(rawAttachments, includeImages, counters) {
    if (!Array.isArray(rawAttachments) || !includeImages) return [];
    const attachments = [];
    for (const att of rawAttachments) {
        if (!att || typeof att !== "object") continue;
        if (att.type !== "blob" || typeof att.mimeType !== "string") {
            counters.omittedImages += 1;
            continue;
        }
        const blob = buildImageBlob(att.mimeType, att.data, att.displayName || "attachment", counters);
        if (blob) attachments.push(blob);
    }
    return attachments;
}

export async function streamEvents(session, options, counters, emit, signal) {
    await streamJsonlStrict(session.filePath, (rec) => {
        if (rec.type === "user.message" && rec.data) {
            const content = typeof rec.data.content === "string" ? rec.data.content : "";
            const attachments = extractImagesFromCopilotAttachments(rec.data.attachments, options.includeImages, counters);
            if (content.trim() || attachments.length > 0) {
                emit({
                    type: "user.message",
                    data: {
                        content: content || "[attachment]",
                        ...(attachments.length > 0 ? { attachments } : {}),
                    },
                });
            }
        } else if (rec.type === "assistant.message" && rec.data) {
            const content = typeof rec.data.content === "string" ? rec.data.content : "";
            const toolRequests = Array.isArray(rec.data.toolRequests)
                ? rec.data.toolRequests
                    .filter((tr) => tr && tr.toolCallId && tr.name)
                    .map((tr) => ({
                        toolCallId: tr.toolCallId,
                        name: tr.name,
                        ...(tr.arguments !== undefined ? { arguments: tr.arguments } : {}),
                    }))
                : undefined;
            if (content.trim() || toolRequests?.length) {
                emit({
                    type: "assistant.message",
                    data: {
                        messageId: rec.data.messageId || rec.id || randomUUID(),
                        content,
                        ...(rec.data.model ? { model: rec.data.model } : {}),
                        ...(rec.data.turnId ? { turnId: rec.data.turnId } : {}),
                        ...(toolRequests?.length ? { toolRequests } : {}),
                    },
                });
            }
        } else if (rec.type === "tool.execution_start" && rec.data?.toolCallId) {
            emit({
                type: "tool.execution_start",
                data: {
                    toolCallId: rec.data.toolCallId,
                    toolName: rec.data.toolName || "tool",
                    ...(rec.data.arguments !== undefined ? { arguments: rec.data.arguments } : {}),
                    ...(rec.data.turnId ? { turnId: rec.data.turnId } : {}),
                },
            });
        } else if (rec.type === "tool.execution_complete" && rec.data?.toolCallId) {
            const success = rec.data.success !== false;
            emit({
                type: "tool.execution_complete",
                data: {
                    toolCallId: rec.data.toolCallId,
                    success,
                    ...(rec.data.turnId ? { turnId: rec.data.turnId } : {}),
                    ...(success
                        ? { result: { content: stringifyOutput(rec.data.result?.content ?? rec.data.result ?? "") } }
                        : { error: { message: rec.data.error?.message || stringifyOutput(rec.data.error || "Tool error") } }),
                },
            });
        }
    }, counters, signal);
}
