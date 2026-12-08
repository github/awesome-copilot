import { readdir } from "node:fs/promises";
import { basename, join, resolve } from "node:path";
import { homedir } from "node:os";
import { makeSessionKey } from "../state.mjs";
import {
    buildImageBlob,
    cleanText,
    emitAnthropicContentMessage,
    extractTextFromBlocks,
    parseJsonLines,
    readHeadAndTail,
    resolveConfinedPath,
    resolveRealRoots,
    streamJsonlStrict,
    stripWindowsExtendedPrefix,
} from "./shared.mjs";

export const id = "claude";
export const sources = ["claude"];
export const label = "Claude Code";

export function getRoots() {
    const root = resolve(homedir(), ".claude", "projects");
    return { deleteRoots: [root], revealRoots: [root] };
}

export function getDeletePlan(sessionMeta) {
    return { kind: "files", paths: sessionMeta?.filePath ? [sessionMeta.filePath] : [] };
}

export async function index({ warnings = [], root = join(homedir(), ".claude", "projects") } = {}) {
    const realRoots = await resolveRealRoots([root]);
    if (!realRoots.length) return [];
    let projectDirs = [];
    try {
        projectDirs = await readdir(root, { withFileTypes: true });
    } catch (err) {
        if (err?.code && err.code !== "ENOENT") {
            warnings.push(`Could not read ${root}: ${err.code}`);
        }
        return [];
    }
    const out = [];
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
            if (!f.isFile() || f.isSymbolicLink() || !f.name.endsWith(".jsonl") || f.name.startsWith("agent-")) continue;
            const ok = await resolveConfinedPath(join(projPath, f.name), realRoots, { kind: "file" });
            if (ok && ok.st.size > 0) {
                out.push({ kind: id, filePath: ok.realPath, size: ok.st.size, mtimeMs: ok.st.mtimeMs });
            }
        }
    }
    return out;
}

export async function hydrate(item) {
    const { headText, tailText } = await readHeadAndTail(item.filePath, item.size);
    const headRecords = parseJsonLines(headText, false);
    const tailRecords = tailText ? parseJsonLines(tailText, true) : [];
    const allRecords = [...headRecords, ...tailRecords];

    let sessionId = "";
    let cwd = "";
    let branch = "";
    let model = "";
    let createdAt = "";
    let aiTitle = "";
    let summaryTitle = "";
    let firstUserTitle = "";

    for (const rec of allRecords) {
        if (!sessionId && typeof rec.sessionId === "string") sessionId = rec.sessionId;
        if (!createdAt && typeof rec.timestamp === "string") createdAt = rec.timestamp;
        if (!cwd && typeof rec.cwd === "string") cwd = stripWindowsExtendedPrefix(rec.cwd);
        if (!cwd && rec.type === "attachment" && rec.attachment?.snapshot?.workingDirectory) {
            cwd = stripWindowsExtendedPrefix(rec.attachment.snapshot.workingDirectory);
        }
        if (!branch && typeof rec.gitBranch === "string") branch = rec.gitBranch;
        if (rec.type === "ai-title" && typeof rec.aiTitle === "string") aiTitle = rec.aiTitle;
        if (rec.type === "summary" && typeof rec.summary === "string") summaryTitle = rec.summary;
        if (!model && rec.type === "attachment" && rec.attachment?.identity?.modelId) {
            model = rec.attachment.identity.modelId;
        }
        if (!model && rec.type === "assistant" && rec.message?.model && rec.message.model !== "<synthetic>") {
            model = rec.message.model;
        }
        if (!firstUserTitle && rec.type === "user" && !rec.isSidechain && !rec.isMeta) {
            const text = extractTextFromBlocks(rec.message?.content);
            const candidate = cleanText(text, "");
            if (candidate && !candidate.startsWith("[Image: source:")) {
                firstUserTitle = candidate;
            }
        }
    }

    if (!sessionId) sessionId = basename(item.filePath, ".jsonl");
    const title = cleanText(aiTitle || summaryTitle || firstUserTitle, sessionId);

    return {
        key: makeSessionKey(id, sessionId),
        source: id,
        sourceLabel: label,
        clientName: "claude-code",
        sessionId,
        title,
        cwd,
        repository: "",
        branch,
        model,
        filePath: item.filePath,
        fileSize: item.size,
        createdAt: createdAt || new Date(item.mtimeMs).toISOString(),
        updatedAt: new Date(item.mtimeMs).toISOString(),
        updatedAtMs: item.mtimeMs,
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

export async function streamEvents(session, options, counters, emit, signal) {
    await streamJsonlStrict(session.filePath, (rec) => {
        if (rec.isSidechain || rec.isMeta) return;
        const msg = rec.message;
        if (!msg || typeof msg !== "object") return;
        if ((rec.type === "user" && msg.role === "user") || (rec.type === "assistant" && msg.role === "assistant")) {
            emitAnthropicContentMessage(
                msg,
                { includeImages: options.includeImages, fallbackMessageId: rec.uuid || "", extractImages: extractImagesFromClaudeBlocks },
                counters,
                emit,
            );
        }
    }, counters, signal);
}
