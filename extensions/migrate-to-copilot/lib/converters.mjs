import { createReadStream } from "node:fs";
import { createInterface } from "node:readline";
import { randomUUID } from "node:crypto";

const DEFAULT_MAX_TOOL_OUTPUT = 4000;
const MAX_INLINE_IMAGE_BYTES = 2 * 1024 * 1024;
const CODEX_WRAPPER_RE = /^\s*(#\s*AGENTS\.md instructions|<environment_context>|<INSTRUCTIONS>|<permissions instructions>)/i;

function truncateText(text, maxChars) {
    if (typeof text !== "string") return "";
    if (!maxChars || maxChars <= 0 || text.length <= maxChars) return text;
    const omitted = text.length - maxChars;
    return `${text.slice(0, maxChars)}\n... [truncated ${omitted} chars]`;
}

function safeJsonParse(raw) {
    if (raw === undefined || raw === null) return undefined;
    if (typeof raw !== "string") return raw;
    try {
        return JSON.parse(raw);
    } catch {
        return { raw };
    }
}

function extractTextFromBlocks(content) {
    if (typeof content === "string") return content;
    if (!Array.isArray(content)) return "";
    const parts = [];
    for (const block of content) {
        if (!block || typeof block !== "object") continue;
        if ((block.type === "text" || block.type === "input_text" || block.type === "output_text") && typeof block.text === "string") {
            parts.push(block.text);
        }
    }
    return parts.join("\n").trim();
}

function buildImageBlob(mimeType, data, displayName, counters) {
    if (typeof data !== "string" || !data) {
        counters.omittedImages += 1;
        return null;
    }
    const approxBytes = Math.floor((data.length * 3) / 4);
    if (approxBytes > MAX_INLINE_IMAGE_BYTES) {
        counters.omittedImages += 1;
        return null;
    }
    const safeMime = mimeType || "image/png";
    const ext = safeMime.split("/")[1] || "bin";
    return {
        type: "blob",
        mimeType: safeMime,
        displayName: displayName || `image.${ext}`,
        data,
    };
}

function extractImagesFromClaudeBlocks(content, includeImages, counters) {
    if (!Array.isArray(content) || !includeImages) return [];
    const attachments = [];
    let idx = 1;
    for (const block of content) {
        if (block?.type !== "image") continue;
        const mimeType = block.source?.media_type || "image/png";
        const ext = mimeType.split("/")[1] || "bin";
        const blob = block.source?.type === "base64"
            ? buildImageBlob(mimeType, block.source.data, `image-${idx}.${ext}`, counters)
            : (counters.omittedImages += 1, null);
        if (blob) { attachments.push(blob); idx += 1; }
    }
    return attachments;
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

function stringifyToolOutput(output) {
    if (typeof output === "string") return output;
    if (Array.isArray(output)) {
        const parts = [];
        for (const item of output) {
            if (typeof item === "string") parts.push(item);
            else if (item && typeof item === "object") {
                if (typeof item.text === "string") parts.push(item.text);
                else parts.push(JSON.stringify(item));
            }
        }
        return parts.join("\n");
    }
    if (output && typeof output === "object") {
        if (typeof output.content === "string") return output.content;
        return JSON.stringify(output);
    }
    return "";
}

async function streamJsonl(filePath, onRecord, counters, signal) {
    const stream = createReadStream(filePath, { encoding: "utf8" });
    const rl = createInterface({ input: stream, crlfDelay: Infinity });
    const onAbort = () => { rl.close(); stream.destroy(); };
    if (signal) {
        if (signal.aborted) { onAbort(); return; }
        signal.addEventListener("abort", onAbort, { once: true });
    }
    try {
        for await (const line of rl) {
            if (signal?.aborted) break;
            const trimmed = line.trim();
            if (!trimmed) continue;
            let obj;
            try {
                obj = JSON.parse(trimmed);
            } catch {
                counters.skippedLines += 1;
                continue;
            }
            if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
                counters.skippedLines += 1;
                continue;
            }
            onRecord(obj);
        }
    } finally {
        if (signal) signal.removeEventListener("abort", onAbort);
        stream.destroy();
    }
}

/**
 * Normalize & validate an event sequence so it strictly satisfies
 * session.history.importConversation batch validation:
 * - Every toolCallId in assistant.message.toolRequests has matching
 *   tool.execution_start and tool.execution_complete.
 * - Every assistant.message has a unique messageId.
 * - Tool calls are stripped when includeTools is false.
 */
function normalizeImportEvents(rawEvents, { includeTools = true, maxToolOutputChars = DEFAULT_MAX_TOOL_OUTPUT } = {}) {
    const events = [];
    const seenMessageIds = new Set();

    const startedTools = new Map();
    const completedTools = new Set();
    const requestedTools = new Set();

    function uniqueMsgId(candidate) {
        let id = typeof candidate === "string" && candidate.trim() ? candidate.trim() : randomUUID();
        if (seenMessageIds.has(id)) id = randomUUID();
        seenMessageIds.add(id);
        return id;
    }

    for (const ev of rawEvents) {
        if (ev.type === "user.message") {
            const content = typeof ev.data?.content === "string" ? ev.data.content : "";
            const attachments = Array.isArray(ev.data?.attachments) && ev.data.attachments.length > 0 ? ev.data.attachments : undefined;
            if (!content.trim() && !attachments) continue;
            events.push({
                type: "user.message",
                data: attachments ? { content: content || "[attachment]", attachments } : { content },
            });
        } else if (ev.type === "assistant.message") {
            const content = typeof ev.data?.content === "string" ? ev.data.content : "";
            const toolRequests = includeTools && Array.isArray(ev.data?.toolRequests) && ev.data.toolRequests.length > 0
                ? ev.data.toolRequests
                    .filter((tr) => tr && typeof tr.toolCallId === "string" && typeof tr.name === "string")
                    .map((tr) => {
                        requestedTools.add(tr.toolCallId);
                        const req = { toolCallId: tr.toolCallId, name: tr.name };
                        if (tr.arguments !== undefined) req.arguments = tr.arguments;
                        return req;
                    })
                : undefined;
            if (!content.trim() && (!toolRequests || toolRequests.length === 0)) continue;
            const data = {
                messageId: uniqueMsgId(ev.data?.messageId),
                content,
            };
            if (ev.data?.model) data.model = ev.data.model;
            if (ev.data?.turnId) data.turnId = ev.data.turnId;
            if (toolRequests && toolRequests.length > 0) data.toolRequests = toolRequests;
            events.push({ type: "assistant.message", data });
        } else if (ev.type === "tool.execution_start") {
            if (!includeTools) continue;
            const toolCallId = ev.data?.toolCallId;
            const toolName = ev.data?.toolName || "tool";
            if (!toolCallId || startedTools.has(toolCallId)) continue;
            if (!requestedTools.has(toolCallId)) {
                requestedTools.add(toolCallId);
                const req = { toolCallId, name: toolName };
                if (ev.data?.arguments !== undefined) req.arguments = ev.data.arguments;
                events.push({
                    type: "assistant.message",
                    data: {
                        messageId: uniqueMsgId(),
                        content: "",
                        ...(ev.data?.turnId ? { turnId: ev.data.turnId } : {}),
                        toolRequests: [req],
                    },
                });
            }
            const startData = { toolCallId, toolName };
            if (ev.data?.arguments !== undefined) startData.arguments = ev.data.arguments;
            if (ev.data?.turnId) startData.turnId = ev.data.turnId;
            startedTools.set(toolCallId, startData);
            events.push({ type: "tool.execution_start", data: startData });
        } else if (ev.type === "tool.execution_complete") {
            if (!includeTools) continue;
            const toolCallId = ev.data?.toolCallId;
            if (!toolCallId || completedTools.has(toolCallId)) continue;
            if (!startedTools.has(toolCallId)) continue;
            completedTools.add(toolCallId);
            const success = Boolean(ev.data?.success);
            const completeData = { toolCallId, success };
            if (ev.data?.turnId) completeData.turnId = ev.data.turnId;
            if (success) {
                completeData.result = {
                    content: truncateText(ev.data?.result?.content ?? "", maxToolOutputChars),
                };
            } else {
                completeData.error = {
                    message: truncateText(ev.data?.error?.message || "Tool execution failed", maxToolOutputChars),
                    ...(ev.data?.error?.code ? { code: String(ev.data.error.code) } : {}),
                };
            }
            events.push({ type: "tool.execution_complete", data: completeData });
        }
    }

    if (includeTools) {
        for (const [toolCallId, startData] of startedTools.entries()) {
            if (!completedTools.has(toolCallId)) {
                events.push({
                    type: "tool.execution_complete",
                    data: {
                        toolCallId,
                        success: false,
                        ...(startData.turnId ? { turnId: startData.turnId } : {}),
                        error: { message: "Tool call did not complete in original session." },
                    },
                });
            }
        }
        for (const ev of events) {
            if (ev.type === "assistant.message" && Array.isArray(ev.data.toolRequests)) {
                ev.data.toolRequests = ev.data.toolRequests.filter((tr) => startedTools.has(tr.toolCallId));
                if (ev.data.toolRequests.length === 0) delete ev.data.toolRequests;
            }
        }
    }

    return events.filter((ev) => !(ev.type === "assistant.message" && !ev.data.content && !ev.data.toolRequests?.length));
}

async function streamCodexRecords(filePath, options, counters, emit, signal) {
    let currentModel = "";
    let currentTurnId = "";

    await streamJsonl(filePath, (rec) => {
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
            const text = stringifyToolOutput(payload.output);
            emit({
                type: "tool.execution_complete",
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

async function streamClaudeRecords(filePath, options, counters, emit, signal) {
    await streamJsonl(filePath, (rec) => {
        if (rec.isSidechain || rec.isMeta) return;
        const msg = rec.message;
        if (!msg || typeof msg !== "object") return;

        if (rec.type === "user" && msg.role === "user") {
            const content = msg.content;
            if (typeof content === "string") {
                if (content.trim()) emit({ type: "user.message", data: { content } });
                return;
            }
            if (!Array.isArray(content)) return;

            const textParts = [];
            for (const block of content) {
                if (!block || typeof block !== "object") continue;
                if (block.type === "tool_result" && block.tool_use_id) {
                    const outText = stringifyToolOutput(block.content);
                    const isErr = Boolean(block.is_error);
                    emit({
                        type: "tool.execution_complete",
                        data: isErr
                            ? { toolCallId: block.tool_use_id, success: false, error: { message: outText || "Tool error" } }
                            : { toolCallId: block.tool_use_id, success: true, result: { content: outText } },
                    });
                } else if (block.type === "text" && typeof block.text === "string") {
                    textParts.push(block.text);
                }
            }
            const attachments = extractImagesFromClaudeBlocks(content, options.includeImages, counters);
            const joined = textParts.join("\n").trim();
            if (joined || attachments.length > 0) {
                emit({
                    type: "user.message",
                    data: {
                        content: joined || "[image attachment]",
                        ...(attachments.length > 0 ? { attachments } : {}),
                    },
                });
            }
        } else if (rec.type === "assistant" && msg.role === "assistant") {
            const content = msg.content;
            const model = msg.model && msg.model !== "<synthetic>" ? msg.model : undefined;
            const textParts = [];
            const toolUses = [];

            if (typeof content === "string") {
                textParts.push(content);
            } else if (Array.isArray(content)) {
                for (const block of content) {
                    if (!block || typeof block !== "object") continue;
                    if (block.type === "text" && typeof block.text === "string") {
                        textParts.push(block.text);
                    } else if (block.type === "tool_use" && block.id && block.name) {
                        toolUses.push({
                            toolCallId: block.id,
                            name: block.name,
                            ...(block.input !== undefined ? { arguments: block.input } : {}),
                        });
                    }
                }
            }

            const joined = textParts.join("\n").trim();
            if (joined || toolUses.length > 0) {
                emit({
                    type: "assistant.message",
                    data: {
                        messageId: msg.id || rec.uuid || randomUUID(),
                        content: joined,
                        ...(model ? { model } : {}),
                        ...(toolUses.length > 0 ? { toolRequests: toolUses } : {}),
                    },
                });
                for (const tu of toolUses) {
                    emit({
                        type: "tool.execution_start",
                        data: {
                            toolCallId: tu.toolCallId,
                            toolName: tu.name,
                            ...(tu.arguments !== undefined ? { arguments: tu.arguments } : {}),
                        },
                    });
                }
            }
        }
    }, counters, signal);
}

async function streamCopilotRecords(filePath, options, counters, emit, signal) {
    await streamJsonl(filePath, (rec) => {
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
                        ? { result: { content: stringifyToolOutput(rec.data.result?.content ?? rec.data.result ?? "") } }
                        : { error: { message: rec.data.error?.message || stringifyToolOutput(rec.data.error || "Tool error") } }),
                },
            });
        }
    }, counters, signal);
}

function formatPreviewItem(ev) {
    if (ev.type === "user.message") {
        const text = ev.data.content.length > 800 ? `${ev.data.content.slice(0, 800)}...` : ev.data.content;
        return { type: ev.type, text };
    }
    if (ev.type === "assistant.message") {
        const tools = ev.data.toolRequests?.length ? ` [${ev.data.toolRequests.map((t) => t.name).join(", ")}]` : "";
        const body = ev.data.content.length > 800 ? `${ev.data.content.slice(0, 800)}...` : ev.data.content;
        return { type: ev.type, model: ev.data.model, text: `${body}${tools}`.trim() };
    }
    if (ev.type === "tool.execution_start") {
        const argsStr = ev.data.arguments !== undefined ? JSON.stringify(ev.data.arguments) : "";
        return {
            type: ev.type,
            toolCallId: ev.data.toolCallId,
            toolName: ev.data.toolName,
            text: argsStr.length > 300 ? `${argsStr.slice(0, 300)}...` : argsStr || "(no arguments)",
        };
    }
    if (ev.type === "tool.execution_complete") {
        const raw = ev.data.success ? ev.data.result?.content || "(ok)" : `ERROR: ${ev.data.error?.message || "failed"}`;
        return {
            type: ev.type,
            toolCallId: ev.data.toolCallId,
            toolName: ev.data.success ? "result" : "error",
            text: raw.length > 400 ? `${raw.slice(0, 400)}...` : raw,
        };
    }
    return null;
}

function eventOverlapFingerprint(ev) {
    if (ev.type === "tool.execution_start" || ev.type === "tool.execution_complete") {
        return `${ev.type}:${ev.data?.toolCallId || ""}`;
    }
    if (ev.type === "assistant.message") {
        const trIds = Array.isArray(ev.data?.toolRequests) ? ev.data.toolRequests.map((t) => t.toolCallId).join(",") : "";
        return `a:${ev.data?.turnId || ""}:${trIds}:${ev.data?.content || ""}`;
    }
    if (ev.type === "user.message") {
        const attCount = Array.isArray(ev.data?.attachments) ? ev.data.attachments.length : 0;
        return `u:${attCount}:${ev.data?.content || ""}`;
    }
    return "";
}

function findBoundaryOverlap(prevFps, nextFps) {
    const maxOverlap = Math.min(prevFps.length, nextFps.length);
    for (let k = maxOverlap; k >= 1; k -= 1) {
        let match = true;
        for (let i = 0; i < k; i += 1) {
            if (prevFps[prevFps.length - k + i] !== nextFps[i]) {
                match = false;
                break;
            }
        }
        if (match) return k;
    }
    return 0;
}

async function runSourceStreamer(session, opts, counters, emit, signal) {
    if (session.source === "codex") {
        const paths = Array.isArray(session.rolloutPaths) && session.rolloutPaths.length > 0
            ? session.rolloutPaths
            : [session.filePath];
        if (paths.length === 1) {
            return streamCodexRecords(paths[0], opts, counters, emit, signal);
        }
        // Replay multi-segment Codex rollout files chronologically, trimming only true suffix/prefix boundary overlap
        // so legitimate repeated prompts (e.g., "continue") in later turns are preserved.
        const emittedFps = [];
        for (const segPath of paths) {
            if (signal?.aborted) break;
            const segEvents = [];
            const segFps = [];
            await streamCodexRecords(segPath, opts, counters, (ev) => {
                segEvents.push(ev);
                segFps.push(eventOverlapFingerprint(ev));
            }, signal);
            const overlap = findBoundaryOverlap(emittedFps, segFps);
            for (let i = overlap; i < segEvents.length; i += 1) {
                emit(segEvents[i]);
                emittedFps.push(segFps[i]);
            }
        }
        return;
    }
    if (session.source === "claude") return streamClaudeRecords(session.filePath, opts, counters, emit, signal);
    return streamCopilotRecords(session.filePath, opts, counters, emit, signal);
}

export async function convertSessionToImportEvents(session, options = {}) {
    const opts = {
        includeTools: options.includeTools !== false,
        includeImages: Boolean(options.includeImages),
        // 0 means no truncation; omit/undefined defaults to DEFAULT_MAX_TOOL_OUTPUT.
        maxToolOutputChars: typeof options.maxToolOutputChars === "number" ? options.maxToolOutputChars : DEFAULT_MAX_TOOL_OUTPUT,
    };
    const counters = { skippedLines: 0, omittedImages: 0 };
    const rawEvents = [];
    await runSourceStreamer(session, opts, counters, (ev) => rawEvents.push(ev));
    const events = normalizeImportEvents(rawEvents, opts);
    return {
        events,
        skippedLines: counters.skippedLines,
        omittedImages: counters.omittedImages,
    };
}

/**
 * Stream a session for preview without retaining the entire event array in memory.
 */
export async function previewSession(session, { maxItems = 60, signal } = {}) {
    const opts = { includeTools: true, includeImages: false, maxToolOutputChars: 1000 };
    const counters = { skippedLines: 0, omittedImages: 0 };
    const summary = { totalEvents: 0, userMessages: 0, assistantMessages: 0, toolCalls: 0 };
    const preview = [];

    await runSourceStreamer(session, opts, counters, (ev) => {
        summary.totalEvents += 1;
        if (ev.type === "user.message") summary.userMessages += 1;
        else if (ev.type === "assistant.message") summary.assistantMessages += 1;
        else if (ev.type === "tool.execution_start") summary.toolCalls += 1;

        if (preview.length < maxItems) {
            const item = formatPreviewItem(ev);
            if (item) preview.push(item);
        }
    }, signal);

    return {
        summary,
        skippedLines: counters.skippedLines,
        truncated: summary.totalEvents > maxItems,
        preview,
    };
}

export function summarizeEvents(events) {
    let userMessages = 0;
    let assistantMessages = 0;
    let toolCalls = 0;
    for (const ev of events) {
        if (ev.type === "user.message") userMessages += 1;
        else if (ev.type === "assistant.message") assistantMessages += 1;
        else if (ev.type === "tool.execution_start") toolCalls += 1;
    }
    return { totalEvents: events.length, userMessages, assistantMessages, toolCalls };
}
