import { basename, join, resolve } from "node:path";
import { homedir } from "node:os";
import { createHash, randomUUID } from "node:crypto";
import { makeSessionKey } from "../state.mjs";
import {
    buildImageBlob,
    cleanText,
    collectFilesRecursive,
    extractTextFromBlocks,
    HEAD_BYTES,
    parseJsonLines,
    readHeadOnly,
    resolveConfinedPath,
    resolveRealRoots,
    safeJsonParse,
    streamJsonlStrict,
    stringifyOutput,
    stripWindowsExtendedPrefix,
} from "./shared.mjs";

export const id = "codex";
export const sources = ["codex"];
export const label = "Codex";

const CODEX_WRAPPER_RE = /^\s*(#\s*AGENTS\.md instructions|<environment_context>|<INSTRUCTIONS>|<permissions instructions>)/i;

export function getRoots() {
    const root = resolve(homedir(), ".codex", "sessions");
    return { deleteRoots: [root], revealRoots: [root] };
}

export function getDeletePlan(sessionMeta) {
    const paths = Array.isArray(sessionMeta?.rolloutPaths) && sessionMeta.rolloutPaths.length > 0
        ? sessionMeta.rolloutPaths
        : (sessionMeta?.filePath ? [sessionMeta.filePath] : []);
    return { kind: "files", paths };
}

export async function index({ warnings = [], root = join(homedir(), ".codex", "sessions") } = {}) {
    const realRoots = await resolveRealRoots([root]);
    if (!realRoots.length) return [];
    const files = await collectFilesRecursive(root, (name) => name.endsWith(".jsonl"), [], warnings);
    const out = [];
    for (const filePath of files) {
        const ok = await resolveConfinedPath(filePath, realRoots, { kind: "file" });
        if (ok && ok.st.size > 0) {
            out.push({ kind: id, filePath: ok.realPath, size: ok.st.size, mtimeMs: ok.st.mtimeMs });
        }
    }
    return out;
}

export async function hydrate(item) {
    const headText = await readHeadOnly(item.filePath, item.size, HEAD_BYTES);
    const records = parseJsonLines(headText, false);
    let sessionId = "";
    let cwd = "";
    let model = "";
    let createdAt = "";
    let segmentFirstTs = "";
    let title = "";
    let branch = "";

    for (const rec of records) {
        if (!segmentFirstTs && typeof rec.timestamp === "string") segmentFirstTs = rec.timestamp;
        if (!createdAt && typeof rec.timestamp === "string") createdAt = rec.timestamp;
        const payload = rec.payload && typeof rec.payload === "object" ? rec.payload : {};
        if (rec.type === "session_meta") {
            if (payload.source && typeof payload.source === "object" && payload.source.subagent) {
                return null;
            }
            sessionId = payload.session_id || payload.id || sessionId;
            cwd = stripWindowsExtendedPrefix(payload.cwd || cwd);
            if (payload.timestamp) createdAt = payload.timestamp;
            if (payload.git?.branch) branch = payload.git.branch;
        } else if (rec.type === "turn_context") {
            if (!cwd && payload.cwd) cwd = stripWindowsExtendedPrefix(payload.cwd);
            if (!model && payload.model) model = payload.model;
        } else if (rec.type === "event_msg" && payload.type === "thread_settings_applied") {
            if (!model && payload.thread_settings?.model) model = payload.thread_settings.model;
        } else if (rec.type === "response_item" && payload.type === "message" && payload.role === "user" && !title) {
            const text = extractTextFromBlocks(payload.content);
            if (CODEX_WRAPPER_RE.test(text)) continue;
            const candidate = cleanText(text, "");
            if (candidate) title = candidate;
        }
    }

    if (!sessionId) {
        const match = basename(item.filePath).match(/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/i);
        sessionId = match ? match[1] : basename(item.filePath, ".jsonl");
    }

    const createdAtIso = createdAt || new Date(item.mtimeMs).toISOString();
    // Preserve segment-specific first-record timestamp separately so rollouts that repeat session_meta.timestamp still order chronologically.
    const segmentStartMs = (segmentFirstTs && Date.parse(segmentFirstTs)) || Date.parse(createdAtIso) || item.mtimeMs;
    return {
        key: makeSessionKey(id, sessionId),
        source: id,
        sourceLabel: label,
        clientName: id,
        sessionId,
        title: title || basename(item.filePath, ".jsonl"),
        cwd,
        repository: "",
        branch,
        model,
        filePath: item.filePath,
        fileSize: item.size,
        createdAt: createdAtIso,
        segmentStartMs,
        updatedAt: new Date(item.mtimeMs).toISOString(),
        updatedAtMs: item.mtimeMs,
    };
}

function extractImagesFromCodexBlocks(content, includeImages, counters) {
    if (!Array.isArray(content) || !includeImages) return [];
    const attachments = [];
    let idx = 1;
    for (const block of content) {
        if (block?.type !== "input_image" && block?.type !== "image") continue;
        const url = typeof block.image_url === "string" ? block.image_url : block.image_url?.url;
        const match = typeof url === "string" ? url.match(/^data:([^;]+);base64,(.+)$/i) : null;
        if (!match) { counters.omittedImages += 1; continue; }
        const ext = match[1].split("/")[1] || "bin";
        const blob = buildImageBlob(match[1], match[2], `image-${idx}.${ext}`, counters);
        if (blob) { attachments.push(blob); idx += 1; }
    }
    return attachments;
}

async function streamSingleCodexFile(filePath, options, counters, emit, signal) {
    let currentModel = "";
    let currentTurnId = "";

    await streamJsonlStrict(filePath, (rec) => {
        const payload = rec.payload && typeof rec.payload === "object" ? rec.payload : {};
        if (rec.type === "turn_context") {
            if (payload.model) currentModel = payload.model;
            if (payload.turn_id) currentTurnId = payload.turn_id;
            return;
        }
        if (rec.type === "event_msg" && payload.type === "thread_settings_applied") {
            if (payload.thread_settings?.model) currentModel = payload.thread_settings.model;
            return;
        }
        if (rec.type !== "response_item") return;

        if (payload.type === "message") {
            if (payload.role === "user") {
                const text = extractTextFromBlocks(payload.content);
                if (text && CODEX_WRAPPER_RE.test(text)) return;
                const attachments = extractImagesFromCodexBlocks(payload.content, options.includeImages, counters);
                if (text || attachments.length > 0) {
                    emit({
                        type: "user.message",
                        _stableId: payload.id || (currentTurnId ? `u:${currentTurnId}` : ""),
                        data: {
                            content: text || "[image attachment]",
                            ...(attachments.length > 0 ? { attachments } : {}),
                        },
                    });
                }
            } else if (payload.role === "assistant") {
                const text = extractTextFromBlocks(payload.content);
                if (text) {
                    emit({
                        type: "assistant.message",
                        _stableId: payload.id || (currentTurnId ? `a:${currentTurnId}` : ""),
                        data: {
                            messageId: payload.id || randomUUID(),
                            content: text,
                            ...(currentModel ? { model: currentModel } : {}),
                            ...(currentTurnId ? { turnId: currentTurnId } : {}),
                        },
                    });
                }
            }
        } else if (payload.type === "function_call" || payload.type === "custom_tool_call") {
            const toolCallId = payload.call_id || payload.id || randomUUID();
            const toolName = payload.name || "codex_tool";
            const args = payload.type === "function_call"
                ? safeJsonParse(payload.arguments)
                : safeJsonParse(payload.input);
            emit({
                type: "assistant.message",
                _stableId: `tr:${toolCallId}`,
                data: {
                    messageId: payload.id || randomUUID(),
                    content: "",
                    ...(currentModel ? { model: currentModel } : {}),
                    ...(currentTurnId ? { turnId: currentTurnId } : {}),
                    toolRequests: [{ toolCallId, name: toolName, ...(args !== undefined ? { arguments: args } : {}) }],
                },
            });
            emit({
                type: "tool.execution_start",
                _stableId: `ts:${toolCallId}`,
                data: {
                    toolCallId,
                    toolName,
                    ...(args !== undefined ? { arguments: args } : {}),
                    ...(currentTurnId ? { turnId: currentTurnId } : {}),
                },
            });
        } else if (payload.type === "function_call_output" || payload.type === "custom_tool_call_output") {
            const toolCallId = payload.call_id;
            if (!toolCallId) return;
            const text = stringifyOutput(payload.output);
            emit({
                type: "tool.execution_complete",
                _stableId: `tc:${toolCallId}`,
                data: {
                    toolCallId,
                    success: true,
                    ...(currentTurnId ? { turnId: currentTurnId } : {}),
                    result: { content: text },
                },
            });
        }
    }, counters, signal);
}

function hashOverlapKey(raw) {
    return createHash("sha256").update(raw).digest("base64url").slice(0, 22);
}

function stableOverlapKey(ev) {
    if (ev.type === "tool.execution_start" || ev.type === "tool.execution_complete") {
        return ev.data?.toolCallId ? `${ev.type}:${ev.data.toolCallId}` : "";
    }
    if (ev._stableId) {
        if (ev.type === "assistant.message") {
            const trIds = Array.isArray(ev.data?.toolRequests) ? ev.data.toolRequests.map((t) => t.toolCallId).join(",") : "";
            return hashOverlapKey(`a:${ev._stableId}:${trIds}:${ev.data?.content || ""}`);
        }
        if (ev.type === "user.message") {
            const attSig = Array.isArray(ev.data?.attachments) ? ev.data.attachments.map((a) => `${a.mimeType}:${a.data?.length || 0}`).join(",") : "";
            return hashOverlapKey(`u:${ev._stableId}:${attSig}:${ev.data?.content || ""}`);
        }
    }
    // Without stable record/turn identity, only match non-trivial assistant outputs with turnId; never collapse ambiguous bare user prompts.
    if (ev.type === "assistant.message" && ev.data?.turnId) {
        const trIds = Array.isArray(ev.data?.toolRequests) ? ev.data.toolRequests.map((t) => t.toolCallId).join(",") : "";
        return hashOverlapKey(`a:${ev.data.turnId}:${trIds}:${ev.data?.content || ""}`);
    }
    return "";
}

function stripInternalFields(ev) {
    if (!("_stableId" in ev)) return ev;
    const { _stableId, ...rest } = ev;
    return rest;
}

const MAX_SEEN_STABLE_KEYS = 10_000;

export async function streamEvents(session, options, counters, emit, signal) {
    const paths = Array.isArray(session.rolloutPaths) && session.rolloutPaths.length > 0
        ? session.rolloutPaths
        : [session.filePath];
    if (paths.length === 1) {
        return streamSingleCodexFile(paths[0], options, counters, (ev) => emit(stripInternalFields(ev)), signal);
    }

    // Track stable event identities emitted in earlier segments (bounded FIFO set) so even long (>64)
    // repeated prefixes with stable IDs are skipped without duplicating history, while ambiguous
    // events without stable IDs (stableOverlapKey === "") are always preserved.
    const emittedStableKeys = new Set();
    const recordStableKey = (key) => {
        if (!key) return;
        emittedStableKeys.add(key);
        if (emittedStableKeys.size > MAX_SEEN_STABLE_KEYS) {
            const oldest = emittedStableKeys.values().next().value;
            emittedStableKeys.delete(oldest);
        }
    };

    for (let segIdx = 0; segIdx < paths.length; segIdx += 1) {
        if (signal?.aborted) break;
        const segPath = paths[segIdx];
        const segKeys = [];
        // Only skip leading contiguous prefix events whose stable key was already emitted in an earlier segment.
        let inLeadingOverlap = segIdx > 0;
        await streamSingleCodexFile(segPath, options, counters, (ev) => {
            const key = stableOverlapKey(ev);
            if (inLeadingOverlap) {
                if (key && emittedStableKeys.has(key)) return;
                inLeadingOverlap = false;
            }
            if (key) {
                segKeys.push(key);
                if (segKeys.length > MAX_SEEN_STABLE_KEYS) segKeys.shift();
            }
            emit(stripInternalFields(ev));
        }, signal);
        for (const k of segKeys) recordStableKey(k);
    }
}
