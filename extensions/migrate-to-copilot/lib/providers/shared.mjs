import { createReadStream } from "node:fs";
import { lstat, open, readdir, realpath } from "node:fs/promises";
import { createInterface } from "node:readline";
import { isAbsolute, join, relative, resolve } from "node:path";
import { homedir } from "node:os";
import { randomUUID } from "node:crypto";
import { fileURLToPath } from "node:url";

export const HEAD_BYTES = 256 * 1024;
const TAIL_BYTES = 32 * 1024;
const MAX_INLINE_IMAGE_BYTES = 2 * 1024 * 1024;
const SQLITE_BUSY_TIMEOUT_MS = 2000;
const SAFE_PATH_SEGMENT_RE = /^(?!\.{1,2}$)[^\\/:*?"<>|\u0000-\u001F]{1,200}$/;

let sqlitePromise = null;
async function getDatabaseSync() {
    if (!sqlitePromise) {
        sqlitePromise = import("node:sqlite").then((m) => m.DatabaseSync).catch(() => null);
    }
    return sqlitePromise;
}

export async function openReadOnlySqlite(dbPath, timeout = SQLITE_BUSY_TIMEOUT_MS) {
    const DatabaseSync = await getDatabaseSync();
    if (!DatabaseSync) return null;
    return new DatabaseSync(dbPath, { open: true, readOnly: true, timeout });
}

export function normalizeFsKey(p) {
    if (typeof p !== "string") return "";
    return process.platform === "win32" ? p.toLowerCase() : p;
}

export function isNetworkPath(p) {
    return typeof p === "string" && (p.startsWith("\\\\") || p.startsWith("//"));
}

export function isPidAlive(pid) {
    if (!Number.isInteger(pid) || pid <= 0) return false;
    try {
        process.kill(pid, 0);
        return true;
    } catch (err) {
        return err?.code === "EPERM";
    }
}

export function isSafePathSegment(seg) {
    return typeof seg === "string" && SAFE_PATH_SEGMENT_RE.test(seg);
}

export async function resolveRealRoots(roots) {
    const out = [];
    const seen = new Set();
    for (const root of roots) {
        if (typeof root !== "string" || !root) continue;
        try {
            const realRoot = await realpath(root);
            const key = normalizeFsKey(realRoot);
            if (!seen.has(key)) {
                seen.add(key);
                out.push({ realRoot, normRoot: key });
            }
        } catch {
            // Root does not exist on this machine.
        }
    }
    return out;
}

function isStrictlyUnderRoot(normTarget, normRoot) {
    const rel = relative(normRoot, normTarget);
    return Boolean(rel && rel !== "." && !rel.startsWith("..") && !isAbsolute(rel));
}

/**
 * Validate that targetPath is not a symlink, matches the expected kind ("file" | "dir" | "any"),
 * and resolves canonically inside one of the pre-resolved realRoots.
 */
export async function resolveConfinedPath(targetPath, realRoots, { kind = "file" } = {}) {
    if (typeof targetPath !== "string" || !targetPath || !realRoots.length) return null;
    try {
        const st = await lstat(targetPath);
        if (st.isSymbolicLink()) return null;
        if (kind === "file" && !st.isFile()) return null;
        if (kind === "dir" && !st.isDirectory()) return null;
        const realTarget = await realpath(targetPath);
        const normTarget = normalizeFsKey(realTarget);
        for (const { normRoot } of realRoots) {
            if (isStrictlyUnderRoot(normTarget, normRoot)) {
                return { realPath: realTarget, st };
            }
        }
    } catch {
        // Unreadable or missing.
    }
    return null;
}

export function uriToLocalPath(raw) {
    if (typeof raw !== "string" || !raw.trim()) return "";
    const trimmed = raw.trim();
    if (!trimmed.startsWith("file:")) return trimmed;
    try {
        return fileURLToPath(trimmed);
    } catch {
        return "";
    }
}

export function cleanText(raw, fallback = "Untitled session") {
    if (typeof raw !== "string") return fallback;
    const cleaned = raw
        .replace(/<system_reminder>[\s\S]*?<\/system_reminder>/gi, " ")
        .replace(/<current_datetime>[\s\S]*?<\/current_datetime>/gi, " ")
        .replace(/<environment_context>[\s\S]*?<\/environment_context>/gi, " ")
        .replace(/<feishu-context[^>]*\/?>/gi, " ")
        .replace(/<humming-hint>[\s\S]*?<\/humming-hint>/gi, " ")
        .replace(/<[^>]+>/g, " ")
        .replace(/\s+/g, " ")
        .trim();
    if (!cleaned) return fallback;
    return cleaned.length > 140 ? `${cleaned.slice(0, 137)}...` : cleaned;
}

export function stringifyOutput(output) {
    if (typeof output === "string") return output;
    if (Array.isArray(output)) {
        return output
            .map((x) => (typeof x === "string" ? x : (typeof x?.text === "string" ? x.text : JSON.stringify(x))))
            .join("\n");
    }
    if (output && typeof output === "object") {
        if (typeof output.content === "string") return output.content;
        if (typeof output.output === "string") return output.output;
        return JSON.stringify(output);
    }
    return "";
}

export function safeJsonParse(raw) {
    if (raw === undefined || raw === null) return undefined;
    if (typeof raw !== "string") return raw;
    try {
        return JSON.parse(raw);
    } catch {
        return { raw };
    }
}

export function getAppConfigBase(appName) {
    if (process.platform === "win32") {
        return join(process.env.APPDATA || join(homedir(), "AppData", "Roaming"), appName, "User");
    }
    if (process.platform === "darwin") {
        return join(homedir(), "Library", "Application Support", appName, "User");
    }
    return join(homedir(), ".config", appName, "User");
}

export function stripWindowsExtendedPrefix(p) {
    if (typeof p !== "string") return "";
    if (/^\\\\\?\\UNC\\/i.test(p)) return `\\\\${p.slice(8)}`;
    return p.replace(/^\\\\\?\\/, "");
}

export async function collectFilesRecursive(dir, predicate, results = [], warnings = []) {
    let entries;
    try {
        entries = await readdir(dir, { withFileTypes: true });
    } catch (err) {
        if (err?.code && err.code !== "ENOENT") {
            warnings.push(`Could not read ${dir}: ${err.code}`);
        }
        return results;
    }
    for (const entry of entries) {
        if (entry.isSymbolicLink()) continue;
        const full = join(dir, entry.name);
        if (entry.isDirectory()) {
            await collectFilesRecursive(full, predicate, results, warnings);
        } else if (entry.isFile() && predicate(entry.name, full)) {
            results.push(full);
        }
    }
    return results;
}

export async function readHeadAndTail(filePath, size) {
    const handle = await open(filePath, "r");
    try {
        const headLen = Math.min(size, HEAD_BYTES);
        const headBuf = Buffer.allocUnsafe(headLen);
        const { bytesRead: headRead } = await handle.read(headBuf, 0, headLen, 0);
        const headText = headBuf.subarray(0, headRead).toString("utf8");

        let tailText = "";
        if (size > HEAD_BYTES) {
            const tailLen = Math.min(TAIL_BYTES, size - HEAD_BYTES);
            const tailBuf = Buffer.allocUnsafe(tailLen);
            const { bytesRead: tailRead } = await handle.read(tailBuf, 0, tailLen, size - tailLen);
            tailText = tailBuf.subarray(0, tailRead).toString("utf8");
        }
        return { headText, tailText };
    } finally {
        await handle.close();
    }
}

export async function readHeadOnly(filePath, size, maxBytes = 64 * 1024) {
    const handle = await open(filePath, "r");
    try {
        const len = Math.min(size, maxBytes);
        const buf = Buffer.allocUnsafe(len);
        const { bytesRead } = await handle.read(buf, 0, len, 0);
        return buf.subarray(0, bytesRead).toString("utf8");
    } finally {
        await handle.close();
    }
}

export function parseJsonLines(text, skipFirstPartial = false) {
    const lines = text.split(/\r?\n/);
    const start = skipFirstPartial ? 1 : 0;
    const out = [];
    for (let i = start; i < lines.length; i += 1) {
        const line = lines[i].trim();
        if (!line || !line.startsWith("{")) continue;
        try {
            out.push(JSON.parse(line));
        } catch {
            // Partial or malformed line
        }
    }
    return out;
}

export function extractTextFromBlocks(content) {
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

export function buildImageBlob(mimeType, data, displayName, counters) {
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

export async function streamJsonlStrict(filePath, onRecord, counters, signal) {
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
                if (counters) counters.skippedLines += 1;
                continue;
            }
            if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
                if (counters) counters.skippedLines += 1;
                continue;
            }
            onRecord(obj);
        }
    } finally {
        if (signal) signal.removeEventListener("abort", onAbort);
        rl.close();
        stream.destroy();
    }
}

/**
 * Shared Anthropic-style message emitter used by Claude Code, Cline, Roo Code, and CodeBuddy.
 */
export function emitAnthropicContentMessage(msg, { includeImages = false, fallbackMessageId = "", extractImages = null } = {}, counters, emit) {
    const role = msg?.role;
    const content = msg?.content;
    if (role === "user") {
        if (typeof content === "string") {
            if (content.trim()) emit({ type: "user.message", data: { content } });
            return;
        }
        if (!Array.isArray(content)) return;
        const texts = [];
        for (const block of content) {
            if (!block || typeof block !== "object") continue;
            if (block.type === "tool_result" && block.tool_use_id) {
                const outText = stringifyOutput(block.content);
                emit({
                    type: "tool.execution_complete",
                    data: block.is_error
                        ? { toolCallId: block.tool_use_id, success: false, error: { message: outText || "Tool error" } }
                        : { toolCallId: block.tool_use_id, success: true, result: { content: outText } },
                });
            } else if (block.type === "text" && typeof block.text === "string") {
                texts.push(block.text);
            }
        }
        const attachments = extractImages ? extractImages(content, includeImages, counters) : [];
        const joined = texts.join("\n").trim();
        if (joined || attachments.length > 0) {
            emit({
                type: "user.message",
                data: {
                    content: joined || "[image attachment]",
                    ...(attachments.length > 0 ? { attachments } : {}),
                },
            });
        }
    } else if (role === "assistant") {
        const model = msg.model && msg.model !== "<synthetic>" ? msg.model : undefined;
        const texts = [];
        const toolUses = [];
        if (typeof content === "string") {
            texts.push(content);
        } else if (Array.isArray(content)) {
            for (const block of content) {
                if (!block || typeof block !== "object") continue;
                if (block.type === "text" && typeof block.text === "string") {
                    texts.push(block.text);
                } else if ((block.type === "tool_use" || block.type === "function_call") && (block.id || block.call_id) && block.name) {
                    const rawArgs = block.input !== undefined ? block.input : block.arguments;
                    toolUses.push({
                        toolCallId: block.id || block.call_id,
                        name: block.name,
                        ...(rawArgs !== undefined ? { arguments: safeJsonParse(rawArgs) } : {}),
                    });
                }
            }
        }
        const joined = texts.join("\n").trim();
        if (joined || toolUses.length > 0) {
            emit({
                type: "assistant.message",
                data: {
                    messageId: msg.id || fallbackMessageId || randomUUID(),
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
}
