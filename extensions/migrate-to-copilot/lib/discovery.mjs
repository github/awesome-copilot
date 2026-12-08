import { existsSync, readFileSync, statSync } from "node:fs";
import { lstat, open, readdir, readFile, realpath, stat } from "node:fs/promises";
import { basename, dirname, join, resolve, sep } from "node:path";
import { homedir } from "node:os";
import { getCopilotHome, makeSessionKey } from "./state.mjs";

const HEAD_BYTES = 256 * 1024;
const TAIL_BYTES = 32 * 1024;
const CATALOG_TTL_MS = 15_000;
const MAX_HYDRATED_CACHE = 1000;
const MAX_COUNT_META_CACHE = 20_000;
const MAX_WORKSPACE_CACHE = 500;
const MAX_SNAPSHOTS = 3;

let snapshotSeq = 0;
let catalogCache = { snapshotId: 0, at: 0, entries: [], warnings: [] };
let inFlightCatalog = null;
const snapshots = new Map(); // snapshotId -> { entries, warnings }
const hydratedCache = new Map(); // cacheKey -> full session meta (interactive pagination)
const countMetaCache = new Map(); // cacheKey -> lightweight count/workspace meta (background scan)
const workspaceResolveCache = new Map(); // cacheKey -> resolved workspace

let countsState = {
    snapshotId: 0,
    ready: false,
    scanning: false,
    error: null,
    counts: emptyCounts(),
    workspaces: [],
    codexRolloutsByKey: new Map(),
};

function emptyCounts() {
    return {
        codex: 0,
        claude: 0,
        "copilot-cli": 0,
        "copilot-acp": 0,
        "copilot-vscode": 0,
        "copilot-sdk": 0,
        "copilot-app": 0,
    };
}

function setBounded(map, key, value, maxSize) {
    if (map.has(key)) map.delete(key);
    map.set(key, value);
    if (map.size > maxSize) {
        const oldest = map.keys().next().value;
        map.delete(oldest);
    }
}

export function stripWindowsExtendedPrefix(p) {
    if (typeof p !== "string") return "";
    // Preserve Windows extended UNC semantics: \\?\UNC\server\share -> \\server\share
    if (/^\\\\\?\\UNC\\/i.test(p)) {
        return "\\\\" + p.slice(8);
    }
    return p.replace(/^\\\\\?\\/, "");
}

function stripTrailingSlashesKeepRoot(p) {
    if (!p) return "";
    // Keep Windows drive roots like "C:\" and POSIX root "/".
    if (/^[a-zA-Z]:[\\/]+$/.test(p)) return p.slice(0, 2) + (process.platform === "win32" ? "\\" : "/");
    if (/^[\\/]+$/.test(p)) return "/";
    return p.replace(/[\\/]+$/, "");
}

function normalizeWorkspaceKey(cwd) {
    if (!cwd || typeof cwd !== "string") return "";
    const normalized = stripTrailingSlashesKeepRoot(stripWindowsExtendedPrefix(cwd))
        .replace(/\//g, process.platform === "win32" ? "\\" : "/");
    return process.platform === "win32" ? normalized.toLowerCase() : normalized;
}

function shortWorkspaceLabel(cwd) {
    if (!cwd) return "(No workspace)";
    const parts = cwd.replace(/[\\/]+$/, "").split(/[\\/]/).filter(Boolean);
    return parts.length >= 2 ? parts.slice(-2).join("/") : (parts[0] || cwd);
}

function classifyWorkspaceCategory(workspacePath, isGitRepo) {
    const lower = (workspacePath || "").toLowerCase();
    if (
        lower.includes("\\appdata\\local\\temp") ||
        lower.includes("/tmp/") ||
        lower.includes("\\.copilot\\chats") ||
        lower.includes("/.copilot/chats") ||
        lower.includes("\\.gradle\\caches") ||
        lower.includes("\\documents\\codex\\") ||
        lower.includes("\\documents\\copilotdeeplink")
    ) {
        return "temp";
    }
    if (isGitRepo || lower.includes("\\workspace\\") || lower.includes("/workspace/")) {
        return "project";
    }
    return "other";
}

function verifyRepoRemoteMatches(repoDir, repository) {
    if (!repository || !repoDir) return false;
    try {
        const cfgPath = join(repoDir, ".git", "config");
        if (!existsSync(cfgPath)) return false;
        const cfg = readFileSync(cfgPath, "utf8");
        const target = repository.toLowerCase().replace(/\.git$/, "");
        for (const line of cfg.split(/\r?\n/)) {
            const m = line.match(/^\s*url\s*=\s*(.+)$/i);
            if (!m) continue;
            const url = m[1].trim().toLowerCase().replace(/\.git$/, "");
            if (url.endsWith("/" + target) || url.endsWith(":" + target)) return true;
        }
        return false;
    } catch {
        return false;
    }
}

function isNetworkPath(p) {
    return typeof p === "string" && (p.startsWith("\\\\") || p.startsWith("//"));
}

export function resolveCanonicalWorkspace(cwd, repository = "") {
    const cleanCwd = stripTrailingSlashesKeepRoot(stripWindowsExtendedPrefix(cwd || ""));
    const cacheKey = `${normalizeWorkspaceKey(cleanCwd)}|${(repository || "").toLowerCase()}`;
    if (workspaceResolveCache.has(cacheKey)) return workspaceResolveCache.get(cacheKey);

    let workspacePath = cleanCwd;
    let isWorktree = false;
    let isGitRepo = Boolean(repository);

    // Never probe transcript-provided UNC/network paths on disk during automatic discovery (prevents unintended SMB auth).
    if (cleanCwd && !isNetworkPath(cleanCwd) && existsSync(cleanCwd)) {
        let dir = cleanCwd;
        while (true) {
            const dotGit = join(dir, ".git");
            if (existsSync(dotGit)) {
                isGitRepo = true;
                try {
                    const st = statSync(dotGit);
                    if (st.isFile()) {
                        const content = readFileSync(dotGit, "utf8");
                        const m = content.match(/^gitdir:\s*(.+)$/m);
                        if (m) {
                            const absGitDir = resolve(dir, m[1].trim());
                            // Prefer Git's official commondir metadata to locate the main repo's .git directory.
                            const commonDirFile = join(absGitDir, "commondir");
                            let resolvedFromCommon = false;
                            if (existsSync(commonDirFile)) {
                                try {
                                    const relCommon = readFileSync(commonDirFile, "utf8").trim();
                                    const absCommonGit = resolve(absGitDir, relCommon);
                                    if (basename(absCommonGit).toLowerCase() === ".git") {
                                        workspacePath = dirname(absCommonGit);
                                        isWorktree = true;
                                        resolvedFromCommon = true;
                                    }
                                } catch {
                                    // Fall back to path heuristic below.
                                }
                            }
                            if (!resolvedFromCommon) {
                                const wtMatch = absGitDir.match(/^(.*)[\\/]\.git[\\/]worktrees[\\/][^\\/]+$/i);
                                if (wtMatch && wtMatch[1]) {
                                    workspacePath = wtMatch[1];
                                    isWorktree = true;
                                }
                            }
                        }
                    } else if (st.isDirectory()) {
                        workspacePath = dir;
                    }
                } catch {
                    // Ignore unreadable .git.
                }
                break;
            }
            const parent = dirname(dir);
            if (parent === dir) break;
            dir = parent;
        }
    } else if (cleanCwd) {
        // Deleted worktree fallback: only merge into a local checkout when corroborated by repository remote or repo identity.
        const wtMatch =
            cleanCwd.match(/[\\/]copilot-worktrees[\\/]([^\\/]+)[\\/][^\\/]+/i) ||
            cleanCwd.match(/[\\/]([^\\/]+)\.worktrees[\\/][^\\/]+/i) ||
            cleanCwd.match(/[\\/]\.codex[\\/]worktrees[\\/][^\\/]+[\\/]([^\\/]+)/i) ||
            cleanCwd.match(/[\\/]\.claude[\\/]worktrees[\\/][^\\/]+[\\/]([^\\/]+)/i);
        if (wtMatch && wtMatch[1]) {
            isWorktree = true;
            isGitRepo = true;
            const repoName = wtMatch[1];
            const home = homedir();
            const candidates = [join(home, "workspace", repoName), join(home, "Workspace", repoName)].filter((p) => existsSync(p));
            // Only merge a deleted worktree into a local checkout when repository remote identity is corroborated.
            const verified = repository ? candidates.find((p) => verifyRepoRemoteMatches(p, repository)) : null;
            workspacePath = verified || (repository ? `repo:${repository}` : cleanCwd);
        } else if (repository) {
            const repoName = repository.split("/").pop();
            const home = homedir();
            const candidates = repoName
                ? [join(home, "workspace", repoName), join(home, "Workspace", repoName)].filter((p) => verifyRepoRemoteMatches(p, repository))
                : [];
            workspacePath = candidates[0] || `repo:${repository}`;
        }
    } else if (repository) {
        const repoName = repository.split("/").pop();
        const home = homedir();
        const candidates = repoName
            ? [join(home, "workspace", repoName), join(home, "Workspace", repoName)].filter((p) => verifyRepoRemoteMatches(p, repository))
            : [];
        workspacePath = candidates[0] || `repo:${repository}`;
    }

    const key = normalizeWorkspaceKey(workspacePath);
    const label = workspacePath.startsWith("repo:")
        ? workspacePath.slice(5)
        : (basename(workspacePath) || shortWorkspaceLabel(workspacePath));
    const category = classifyWorkspaceCategory(workspacePath, isGitRepo);
    const result = { workspaceKey: key, workspacePath, workspaceLabel: label, isWorktree, category };
    setBounded(workspaceResolveCache, cacheKey, result, MAX_WORKSPACE_CACHE);
    return result;
}

function cleanTitle(raw, fallback = "Untitled session") {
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

async function readHeadAndTail(filePath, size) {
    const handle = await open(filePath, "r");
    try {
        const headLen = Math.min(size, HEAD_BYTES);
        const headBuf = Buffer.allocUnsafe(headLen);
        const { bytesRead: headRead } = await handle.read(headBuf, 0, headLen, 0);
        const headText = headBuf.subarray(0, headRead).toString("utf8");

        let tailText = "";
        if (size > HEAD_BYTES) {
            const tailLen = Math.min(size - HEAD_BYTES, TAIL_BYTES);
            const tailBuf = Buffer.allocUnsafe(tailLen);
            const { bytesRead: tailRead } = await handle.read(tailBuf, 0, tailLen, size - tailLen);
            tailText = tailBuf.subarray(0, tailRead).toString("utf8");
        }
        return { headText, tailText };
    } finally {
        await handle.close();
    }
}

function parseJsonLines(text, skipFirst = false) {
    const lines = text.split(/\r?\n/);
    const start = skipFirst ? 1 : 0;
    const items = [];
    for (let i = start; i < lines.length; i += 1) {
        const line = lines[i].trim();
        if (!line || !line.startsWith("{")) continue;
        try {
            items.push(JSON.parse(line));
        } catch {
            // Partial line at buffer boundary is expected.
        }
    }
    return items;
}

function extractTextFromContent(content) {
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

async function collectFilesRecursive(dir, predicate, results = [], warnings = []) {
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

function getCoreSessionRoots() {
    return [
        resolve(homedir(), ".codex", "sessions"),
        resolve(homedir(), ".claude", "projects"),
        resolve(getCopilotHome(), "session-state"),
    ];
}

async function validateRealFileUnderRoots(filePath, roots) {
    if (typeof filePath !== "string" || !filePath) return null;
    try {
        const st = await lstat(filePath);
        if (st.isSymbolicLink() || !st.isFile()) return null;
        const realFile = await realpath(filePath);
        const normFile = process.platform === "win32" ? realFile.toLowerCase() : realFile;
        for (const root of roots) {
            let realRoot;
            try {
                realRoot = await realpath(root);
            } catch {
                continue;
            }
            const normRoot = process.platform === "win32" ? realRoot.toLowerCase() : realRoot;
            if (normFile.startsWith(normRoot + sep)) return { realFile, st };
        }
    } catch {
        // ignore unreadable/missing
    }
    return null;
}

export async function assertSessionPathsInAllowedRoots(session) {
    const roots = getCoreSessionRoots();
    const candidates = Array.isArray(session?.rolloutPaths) && session.rolloutPaths.length > 0
        ? session.rolloutPaths
        : (session?.filePath ? [session.filePath] : []);
    if (!candidates.length) {
        const err = new Error("Session file path is missing.");
        err.statusCode = 400;
        throw err;
    }
    const validated = [];
    for (const p of candidates) {
        const ok = await validateRealFileUnderRoots(p, roots);
        if (!ok) {
            const err = new Error("Refusing to read session file outside allowed session directories or via symlink.");
            err.statusCode = 400;
            throw err;
        }
        validated.push(ok.realFile);
    }
    return {
        ...session,
        filePath: validated[validated.length - 1],
        ...(validated.length > 1 ? { rolloutPaths: validated } : {}),
    };
}

async function indexCodex(warnings) {
    const root = join(homedir(), ".codex", "sessions");
    const files = await collectFilesRecursive(root, (name) => name.endsWith(".jsonl"), [], warnings);
    const out = [];
    for (const filePath of files) {
        const ok = await validateRealFileUnderRoots(filePath, [root]);
        if (ok && ok.st.size > 0) {
            out.push({ kind: "codex", filePath: ok.realFile, size: ok.st.size, mtimeMs: ok.st.mtimeMs });
        }
    }
    return out;
}

async function indexClaude(warnings) {
    const root = join(homedir(), ".claude", "projects");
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
            const filePath = join(projPath, f.name);
            const ok = await validateRealFileUnderRoots(filePath, [root]);
            if (ok && ok.st.size > 0) {
                out.push({ kind: "claude", filePath: ok.realFile, size: ok.st.size, mtimeMs: ok.st.mtimeMs });
            }
        }
    }
    return out;
}

async function indexCopilot(warnings) {
    const root = join(getCopilotHome(), "session-state");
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
            const filePath = join(dirPath, "events.jsonl");
            const ok = await validateRealFileUnderRoots(filePath, [root]);
            if (!ok || ok.st.size === 0) return null;
            let yamlMtimeMs = 0;
            const yamlOk = await validateRealFileUnderRoots(join(dirPath, "workspace.yaml"), [root]);
            if (yamlOk) yamlMtimeMs = yamlOk.st.mtimeMs;
            return {
                kind: "copilot",
                id: entry.name,
                dirPath,
                filePath: ok.realFile,
                size: ok.st.size,
                mtimeMs: ok.st.mtimeMs,
                yamlMtimeMs,
                birthtimeMs: ok.st.birthtimeMs || ok.st.mtimeMs,
            };
        }));
        for (const item of chunk) if (item) out.push(item);
    }
    return out;
}

/**
 * Single authoritative lightweight reader for Copilot workspace.yaml metadata.
 * Shared by both list hydration and background source/workspace counting.
 */
async function readCopilotLightMeta(item) {
    let meta = {};
    try {
        const yamlText = await readFile(join(item.dirPath, "workspace.yaml"), "utf8");
        meta = parseSimpleYaml(yamlText);
    } catch {
        // workspace.yaml optional.
    }
    const clientName = meta.last_client_name || meta.client_name || "copilot-sdk";
    const { source, sourceLabel } = classifyCopilotClient(clientName);
    const cwd = stripWindowsExtendedPrefix(meta.cwd || meta.git_root || "");
    const repository = meta.repository || "";
    const ws = resolveCanonicalWorkspace(cwd, repository);
    // Use the exact same events.jsonl mtimeMs used for catalog sorting so global newest-first order is consistent.
    const updatedAtMs = item.mtimeMs;
    return { meta, clientName, source, sourceLabel, cwd, repository, ws, updatedAtMs };
}

const CATEGORY_ORDER = { project: 0, other: 1, temp: 2 };

function buildWorkspaceList(wsMap) {
    return Array.from(wsMap.values()).sort((a, b) =>
        (CATEGORY_ORDER[a.category] - CATEGORY_ORDER[b.category]) ||
        (b.latestMs - a.latestMs) ||
        (b.count - a.count) ||
        a.label.localeCompare(b.label)
    );
}

function entryCacheKey(item) {
    return `${item.filePath}:${item.mtimeMs}:${item.size}:${item.yamlMtimeMs || 0}`;
}

async function hydrateNonCopilotRaw(entry) {
    let result = null;
    try {
        result = entry.kind === "codex" ? await hydrateCodex(entry) : await hydrateClaude(entry);
    } catch {
        result = null;
    }
    if (result && !result.workspaceKey) {
        const ws = resolveCanonicalWorkspace(result.cwd, result.repository);
        result.workspaceKey = ws.workspaceKey;
        result.workspacePath = ws.workspacePath;
        result.workspaceLabel = ws.workspaceLabel;
        result.workspaceCategory = ws.category;
        result.isWorktree = ws.isWorktree;
    }
    return result;
}

async function readNonCopilotCountMeta(entry) {
    const cacheKey = entryCacheKey(entry);
    if (countMetaCache.has(cacheKey)) return countMetaCache.get(cacheKey);
    // Reuse hydratedCache if already warm, without writing back into hydratedCache during bulk scans.
    const full = hydratedCache.has(cacheKey)
        ? hydratedCache.get(cacheKey)
        : await hydrateNonCopilotRaw(entry);
    const light = full
        ? {
            key: full.key,
            source: full.source,
            filePath: full.filePath,
            mtimeMs: entry.mtimeMs,
            workspaceKey: full.workspaceKey,
            workspacePath: full.workspacePath,
            workspaceLabel: full.workspaceLabel,
            workspaceCategory: full.workspaceCategory || "other",
            updatedAtMs: full.updatedAtMs || 0,
        }
        : null;
    setBounded(countMetaCache, cacheKey, light, MAX_COUNT_META_CACHE);
    return light;
}

function startBackgroundCounts(entries, snapshotId, imported = {}) {
    if (countsState.snapshotId === snapshotId && (countsState.ready || countsState.scanning)) return;
    const baseCounts = emptyCounts();
    const nonCopilotEntries = [];
    const copilotEntries = [];
    for (const e of entries) {
        if (e.kind === "codex" || e.kind === "claude") nonCopilotEntries.push(e);
        else copilotEntries.push(e);
    }
    countsState = { snapshotId, ready: false, scanning: true, error: null, counts: baseCounts, workspaces: [], codexRolloutsByKey: new Map() };

    (async () => {
        const BATCH = 64;
        const tally = emptyCounts();
        const wsMap = new Map();
        const codexRollouts = new Map(); // key -> Array<{ filePath, mtimeMs }>
        const addWs = (ws, mtimeMs = 0) => {
            if (!ws?.workspaceKey) return;
            const existing = wsMap.get(ws.workspaceKey);
            if (existing) {
                existing.count += 1;
                if (mtimeMs > existing.latestMs) existing.latestMs = mtimeMs;
            } else {
                wsMap.set(ws.workspaceKey, {
                    key: ws.workspaceKey,
                    path: ws.workspacePath,
                    label: ws.workspaceLabel,
                    category: ws.category,
                    count: 1,
                    latestMs: mtimeMs || 0,
                });
            }
        };

        // Scan Codex & Claude entries with the dedicated countMetaCache so large histories do not evict hydratedCache.
        const seenKeys = new Set();
        for (let i = 0; i < nonCopilotEntries.length; i += 16) {
            if (countsState.snapshotId !== snapshotId) return;
            const res = await Promise.all(nonCopilotEntries.slice(i, i + 16).map(readNonCopilotCountMeta));
            for (const s of res) {
                if (!s) continue;
                if (s.source === "codex" && s.filePath) {
                    const list = codexRollouts.get(s.key) || [];
                    list.push({ filePath: s.filePath, mtimeMs: s.mtimeMs || 0 });
                    codexRollouts.set(s.key, list);
                }
                if (seenKeys.has(s.key)) continue;
                seenKeys.add(s.key);
                tally[s.source] = (tally[s.source] || 0) + 1;
                if (s.workspaceKey) {
                    addWs({
                        workspaceKey: s.workspaceKey,
                        workspacePath: s.workspacePath,
                        workspaceLabel: s.workspaceLabel,
                        category: s.workspaceCategory || "other",
                    }, s.updatedAtMs || 0);
                }
            }
        }
        const codexRolloutsByKey = new Map();
        for (const [k, list] of codexRollouts.entries()) {
            if (list.length > 1) {
                list.sort((a, b) => (a.mtimeMs - b.mtimeMs) || a.filePath.localeCompare(b.filePath));
                codexRolloutsByKey.set(k, list.map((x) => x.filePath));
            }
        }
        // Only suppress an imported SDK target when its source session still exists on disk.
        const activeImportedTargetIds = new Set();
        for (const [srcKey, rec] of Object.entries(imported || {})) {
            if (rec?.targetSessionId && seenKeys.has(srcKey)) {
                activeImportedTargetIds.add(rec.targetSessionId);
            }
        }
        if (countsState.snapshotId === snapshotId) {
            countsState.counts = { ...tally };
            countsState.workspaces = buildWorkspaceList(wsMap);
            countsState.liveSourceKeys = new Set(seenKeys);
            countsState.codexRolloutsByKey = codexRolloutsByKey;
        }

        // Count Copilot entries using the exact same readCopilotLightMeta + deduplication + imported-target exclusion as pagination.
        for (let i = 0; i < copilotEntries.length; i += BATCH) {
            if (countsState.snapshotId !== snapshotId) return;
            const infos = await Promise.all(copilotEntries.slice(i, i + BATCH).map(async (e) => ({ e, info: await readCopilotLightMeta(e) })));
            for (const { e, info } of infos) {
                const sessionId = info.meta.id || e.id;
                const key = makeSessionKey(info.source, sessionId);
                if (seenKeys.has(key)) continue;
                if (info.source === "copilot-sdk" && activeImportedTargetIds.has(sessionId)) continue;
                seenKeys.add(key);
                tally[info.source] = (tally[info.source] || 0) + 1;
                addWs(info.ws, info.updatedAtMs);
            }
            if (countsState.snapshotId === snapshotId) {
                countsState.counts = { ...tally };
                countsState.workspaces = buildWorkspaceList(wsMap);
            }
        }
        if (countsState.snapshotId === snapshotId) {
            countsState.counts = { ...tally };
            countsState.workspaces = buildWorkspaceList(wsMap);
            countsState.ready = true;
            countsState.scanning = false;
        }
    })().catch((err) => {
        if (countsState.snapshotId === snapshotId) {
            countsState.scanning = false;
            countsState.error = err?.message || String(err);
        }
    });
}

async function getCatalog(force = false, requestedSnapshotId = 0, imported = {}) {
    if (!force && requestedSnapshotId && snapshots.has(requestedSnapshotId)) {
        return { snapshotId: requestedSnapshotId, ...snapshots.get(requestedSnapshotId) };
    }
    const now = Date.now();
    if (!force && catalogCache.entries.length && now - catalogCache.at < CATALOG_TTL_MS) {
        return catalogCache;
    }
    if (!force && inFlightCatalog) {
        return inFlightCatalog;
    }
    const buildPromise = (async () => {
        const warnings = [];
        const [codex, claude, copilot] = await Promise.all([
            indexCodex(warnings),
            indexClaude(warnings),
            indexCopilot(warnings),
        ]);
        const entries = [...codex, ...claude, ...copilot];
        entries.sort((a, b) => (b.mtimeMs - a.mtimeMs) || a.filePath.localeCompare(b.filePath));

        const snapshotId = ++snapshotSeq;
        catalogCache = { snapshotId, at: Date.now(), entries, warnings };
        setBounded(snapshots, snapshotId, { entries, warnings }, MAX_SNAPSHOTS);
        startBackgroundCounts(entries, snapshotId, imported);
        return catalogCache;
    })();
    inFlightCatalog = buildPromise;
    try {
        return await buildPromise;
    } finally {
        if (inFlightCatalog === buildPromise) inFlightCatalog = null;
    }
}

export function invalidateCatalog() {
    catalogCache = { snapshotId: catalogCache.snapshotId, at: 0, entries: [], warnings: [] };
    snapshots.clear();
    countsState.snapshotId = 0;
    countsState.ready = false;
    countsState.scanning = false;
    countsState.codexRolloutsByKey = new Map();
}

export async function getSourceCounts(requestedSnapshotId = 0, force = false, imported = {}) {
    if (!force && requestedSnapshotId > 0) {
        if (countsState.snapshotId === requestedSnapshotId) {
            return {
                snapshotId: countsState.snapshotId,
                counts: { ...countsState.counts },
                workspaces: countsState.workspaces,
                countsReady: countsState.ready,
                countsError: countsState.error,
                superseded: false,
            };
        }
        if (countsState.snapshotId > 0) {
            return {
                snapshotId: countsState.snapshotId,
                counts: { ...countsState.counts },
                workspaces: countsState.workspaces,
                countsReady: countsState.ready,
                countsError: countsState.error,
                superseded: true,
            };
        }
    }
    if (force || !countsState.snapshotId) {
        await getCatalog(force, 0, imported);
    }
    return {
        snapshotId: countsState.snapshotId,
        counts: { ...countsState.counts },
        workspaces: countsState.workspaces,
        countsReady: countsState.ready,
        countsError: countsState.error,
        superseded: Boolean(requestedSnapshotId > 0 && countsState.snapshotId !== requestedSnapshotId),
    };
}

async function hydrateCodex(item) {
    const { headText } = await readHeadAndTail(item.filePath, item.size);
    const records = parseJsonLines(headText, false);
    let sessionId = "";
    let cwd = "";
    let model = "";
    let createdAt = "";
    let title = "";
    let branch = "";

    for (const rec of records) {
        if (!createdAt && typeof rec.timestamp === "string") createdAt = rec.timestamp;
        const payload = rec.payload && typeof rec.payload === "object" ? rec.payload : {};
        if (rec.type === "session_meta") {
            // Skip Codex subagent / guardian rollout files so they don't duplicate the parent session.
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
            const text = extractTextFromContent(payload.content);
            if (/^\s*(#\s*AGENTS\.md instructions|<environment_context>|<INSTRUCTIONS>|<permissions instructions>)/i.test(text)) {
                continue;
            }
            const candidate = cleanTitle(text, "");
            if (candidate) title = candidate;
        }
    }

    if (!sessionId) {
        const match = basename(item.filePath).match(/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/i);
        sessionId = match ? match[1] : basename(item.filePath, ".jsonl");
    }

    return {
        key: makeSessionKey("codex", sessionId),
        source: "codex",
        sourceLabel: "Codex",
        clientName: "codex",
        sessionId,
        title: title || basename(item.filePath, ".jsonl"),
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

async function hydrateClaude(item) {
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
            const text = extractTextFromContent(rec.message?.content);
            const candidate = cleanTitle(text, "");
            if (candidate && !candidate.startsWith("[Image: source:")) {
                firstUserTitle = candidate;
            }
        }
    }

    if (!sessionId) sessionId = basename(item.filePath, ".jsonl");
    const title = cleanTitle(aiTitle || summaryTitle || firstUserTitle, sessionId);

    return {
        key: makeSessionKey("claude", sessionId),
        source: "claude",
        sourceLabel: "Claude Code",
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

async function readHeadOnly(filePath, size, maxBytes = 64 * 1024) {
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

async function hydrateCopilot(item) {
    const { meta, clientName, source, sourceLabel, cwd, repository, ws, updatedAtMs } = await readCopilotLightMeta(item);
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
                if (!model && typeof concrete === "string" && concrete) {
                    model = concrete;
                }
                if (!fallbackModel) {
                    const fb =
                        (rec.type === "session.model_change" && data.newModel) ||
                        (rec.type === "session.start" && data.selectedModel) ||
                        "";
                    if (typeof fb === "string" && fb) fallbackModel = fb;
                }
                if (!title && rec.type === "user.message" && typeof data.content === "string") {
                    const candidate = cleanTitle(data.content, "");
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
        title: cleanTitle(title, sessionId),
        cwd,
        repository,
        branch: meta.branch || "",
        model,
        filePath: item.filePath,
        fileSize: item.size,
        createdAt: meta.created_at || new Date(item.birthtimeMs || updatedAtMs).toISOString(),
        updatedAt: new Date(updatedAtMs).toISOString(),
        updatedAtMs,
        workspaceKey: ws.workspaceKey,
        workspacePath: ws.workspacePath,
        workspaceLabel: ws.workspaceLabel,
        workspaceCategory: ws.category,
        isWorktree: ws.isWorktree,
    };
}

async function hydrateEntry(item) {
    const cacheKey = entryCacheKey(item);
    if (hydratedCache.has(cacheKey)) return hydratedCache.get(cacheKey);

    let result = null;
    try {
        if (item.kind === "codex") result = await hydrateCodex(item);
        else if (item.kind === "claude") result = await hydrateClaude(item);
        else result = await hydrateCopilot(item);
    } catch {
        result = null;
    }
    if (result && !result.workspaceKey) {
        const ws = resolveCanonicalWorkspace(result.cwd, result.repository);
        result.workspaceKey = ws.workspaceKey;
        result.workspacePath = ws.workspacePath;
        result.workspaceLabel = ws.workspaceLabel;
        result.workspaceCategory = ws.category;
        result.isWorktree = ws.isWorktree;
    }
    setBounded(hydratedCache, cacheKey, result, MAX_HYDRATED_CACHE);
    return result;
}

function matchesSourceFast(entryKind, sourceFilter) {
    if (!sourceFilter || sourceFilter === "all") return true;
    if (sourceFilter === "codex") return entryKind === "codex";
    if (sourceFilter === "claude") return entryKind === "claude";
    return entryKind === "copilot";
}

function matchesSessionFilters(session, { source = "all", cwd = "", q = "", hideCopilotApp = true, hideImported = false, imported = {}, importedTargetIds = null }) {
    if (hideCopilotApp && session.source === "copilot-app") return false;
    // Hide Copilot SDK sessions that were created by migrate-to-copilot itself (already linked on the original row).
    if (importedTargetIds && session.source === "copilot-sdk" && importedTargetIds.has(session.sessionId)) return false;
    if (hideImported && imported[session.key]) return false;
    if (source !== "all" && session.source !== source) return false;
    if (cwd) {
        const sessionWsKey = session.workspaceKey || normalizeWorkspaceKey(session.cwd);
        if (sessionWsKey !== cwd) return false;
    }
    if (!q) return true;
    return (
        (session.title || "").toLowerCase().includes(q) ||
        (session.sessionId || "").toLowerCase().includes(q) ||
        (session.cwd || "").toLowerCase().includes(q) ||
        (session.repository || "").toLowerCase().includes(q) ||
        (session.branch || "").toLowerCase().includes(q) ||
        (session.model || "").toLowerCase().includes(q) ||
        (session.sourceLabel || "").toLowerCase().includes(q)
    );
}

/**
 * Pure pagination over a pre-sorted entry array with an async hydrator.
 * Exported so unit tests can verify exact cursor advancement without touching disk.
 */
export async function paginateEntries(entries, hydrateFn, {
    cursor = 0,
    limit = 40,
    source = "all",
    cwd = "",
    q = "",
    hideCopilotApp = true,
    hideImported = false,
    imported = {},
    liveSourceKeys = null,
    currentSessionId = "",
    batchSize = 16,
} = {}) {
    const normalizedQ = String(q || "").trim().toLowerCase();
    const normalizedCwd = normalizeWorkspaceKey(cwd);
    const pageLimit = Math.min(Math.max(Number(limit) || 40, 1), 200);
    const importedTargetIds = new Set();
    for (const [srcKey, rec] of Object.entries(imported || {})) {
        if (!rec?.targetSessionId) continue;
        // If we know the live source keys, only suppress a target when its source still exists.
        if (liveSourceKeys && !liveSourceKeys.has(srcKey)) continue;
        importedTargetIds.add(rec.targetSessionId);
    }
    const seenKeys = new Set();
    let idx = Math.max(Number(cursor) || 0, 0);
    let nextCursor = idx;

    const sessions = [];
    while (idx < entries.length && sessions.length < pageLimit) {
        const batch = [];
        while (idx < entries.length && batch.length < batchSize) {
            const entryIndex = idx;
            const entry = entries[idx];
            idx += 1;
            if (!entry) continue;
            if (matchesSourceFast(entry.kind, source)) {
                batch.push({ entryIndex, entry });
            }
        }
        if (!batch.length) {
            nextCursor = idx;
            break;
        }

        const hydrated = await Promise.all(batch.map((b) => hydrateFn(b.entry)));
        for (let i = 0; i < hydrated.length; i += 1) {
            const s = hydrated[i];
            nextCursor = batch[i].entryIndex + 1;
            if (!s || seenKeys.has(s.key)) continue;
            if (!matchesSessionFilters(s, { source, cwd: normalizedCwd, q: normalizedQ, hideCopilotApp, hideImported, imported, importedTargetIds })) continue;
            seenKeys.add(s.key);
            sessions.push({
                ...s,
                isCurrent: Boolean(currentSessionId && s.sessionId === currentSessionId),
            });
            if (sessions.length >= pageLimit) break;
        }
        if (sessions.length < pageLimit) {
            nextCursor = idx;
        }
    }

    return {
        sessions,
        nextCursor,
        hasMore: nextCursor < entries.length,
    };
}

export async function getSessionPage({
    cursor = 0,
    snapshotId = 0,
    limit = 40,
    source = "all",
    cwd = "",
    q = "",
    hideCopilotApp = true,
    hideImported = false,
    imported = {},
    currentSessionId = "",
    force = false,
} = {}) {
    if (cursor > 0 && !force && snapshotId > 0 && !snapshots.has(snapshotId)) {
        const fresh = await getCatalog(false, 0, imported);
        return {
            snapshotExpired: true,
            sessions: [],
            nextCursor: 0,
            hasMore: false,
            snapshotId: fresh.snapshotId,
            sourceCounts: { ...countsState.counts },
            workspaces: countsState.workspaces,
            countsReady: countsState.ready,
            countsError: countsState.error,
            warnings: fresh.warnings,
        };
    }
    const useSnapshot = cursor > 0 && !force ? snapshotId : 0;
    const catalog = await getCatalog(force, useSnapshot, imported);
    const page = await paginateEntries(catalog.entries, hydrateEntry, {
        cursor,
        limit,
        source,
        cwd,
        q,
        hideCopilotApp,
        hideImported,
        imported,
        liveSourceKeys: countsState.liveSourceKeys || null,
        currentSessionId,
    });

    const enrichedSessions = page.sessions.map((s) => {
        if (s.source === "codex") {
            const rollouts = countsState.codexRolloutsByKey?.get(s.key);
            if (Array.isArray(rollouts) && rollouts.length > 1) {
                return { ...s, rolloutPaths: rollouts };
            }
        }
        return s;
    });

    return {
        ...page,
        sessions: enrichedSessions,
        snapshotId: catalog.snapshotId,
        sourceCounts: { ...countsState.counts },
        workspaces: countsState.workspaces,
        countsReady: countsState.ready,
        countsError: countsState.error,
        warnings: catalog.warnings,
    };
}

export function removeDeletedFromCatalog({ key, source, deletedPaths = [], partial = false }) {
    const normSet = new Set(
        deletedPaths.map((p) => (process.platform === "win32" ? p.toLowerCase() : p))
    );
    const matchesDeleted = (entry) => {
        if (!entry) return false;
        const ep = process.platform === "win32" ? entry.filePath.toLowerCase() : entry.filePath;
        if (normSet.has(ep)) return true;
        if (entry.dirPath) {
            const dp = process.platform === "win32" ? entry.dirPath.toLowerCase() : entry.dirPath;
            if (normSet.has(dp)) return true;
        }
        return false;
    };
    if (catalogCache.entries.length) {
        catalogCache.entries = catalogCache.entries.filter((e) => !matchesDeleted(e));
    }
    // Preserve snapshot array index positions using null tombstones so active pagination cursors never shift.
    for (const snap of snapshots.values()) {
        if (Array.isArray(snap.entries)) {
            snap.entries = snap.entries.map((e) => (matchesDeleted(e) ? null : e));
        }
    }
    for (const [ck, val] of hydratedCache.entries()) {
        if (val && ((!partial && val.key === key) || normSet.has(process.platform === "win32" ? (val.filePath || "").toLowerCase() : (val.filePath || "")))) {
            hydratedCache.delete(ck);
        }
    }
    for (const [ck, val] of countMetaCache.entries()) {
        if (val && ((!partial && val.key === key) || normSet.has(process.platform === "win32" ? (val.filePath || "").toLowerCase() : (val.filePath || "")))) {
            countMetaCache.delete(ck);
        }
    }
    if (countsState.codexRolloutsByKey && key) {
        if (partial) {
            const remaining = (countsState.codexRolloutsByKey.get(key) || []).filter(
                (p) => !normSet.has(process.platform === "win32" ? p.toLowerCase() : p)
            );
            if (remaining.length > 1) countsState.codexRolloutsByKey.set(key, remaining);
            else countsState.codexRolloutsByKey.delete(key);
        } else {
            countsState.codexRolloutsByKey.delete(key);
        }
    }
    if (!partial && countsState.liveSourceKeys && key) {
        countsState.liveSourceKeys.delete(key);
    }
    if (!partial && source && countsState.counts && countsState.counts[source] > 0) {
        countsState.counts = { ...countsState.counts, [source]: countsState.counts[source] - 1 };
    }
}

export async function findRolloutPathsForSession(session, imported = {}) {
    if (!session || session.source !== "codex") {
        return session?.filePath ? [session.filePath] : [];
    }
    const cached = countsState.codexRolloutsByKey?.get(session.key);
    if (Array.isArray(cached) && cached.length > 0) {
        return [...cached];
    }
    const catalog = await getCatalog(false, 0, imported);
    const matched = [];
    const seen = new Set();
    for (const entry of catalog.entries) {
        if (entry.kind !== "codex") continue;
        const s = await readNonCopilotCountMeta(entry);
        if (s && s.key === session.key && s.filePath && !seen.has(s.filePath)) {
            seen.add(s.filePath);
            matched.push({ filePath: s.filePath, mtimeMs: entry.mtimeMs || 0 });
        }
    }
    if (session.filePath && !seen.has(session.filePath)) {
        matched.push({ filePath: session.filePath, mtimeMs: session.updatedAtMs || 0 });
    }
    // Replay rollout segments chronologically (oldest -> newest).
    matched.sort((a, b) => (a.mtimeMs - b.mtimeMs) || a.filePath.localeCompare(b.filePath));
    return matched.map((m) => m.filePath);
}

export async function findSessionByKey(key, { currentSessionId = "", filePath = "", imported = {} } = {}) {
    const colon = key.indexOf(":");
    const source = colon > 0 ? key.slice(0, colon) : "all";
    const catalog = await getCatalog(false, 0, imported);

    const attachRollouts = async (s) => {
        const base = { ...s, isCurrent: Boolean(currentSessionId && s.sessionId === currentSessionId) };
        if (base.source === "codex") {
            const rolloutPaths = await findRolloutPathsForSession(base, imported);
            if (rolloutPaths.length > 1) base.rolloutPaths = rolloutPaths;
        }
        return base;
    };

    // If caller supplied an exact filePath (from the displayed row), match that exact entry first so duplicate IDs never cross-target.
    if (filePath) {
        const normTarget = process.platform === "win32" ? filePath.toLowerCase() : filePath;
        const exact = catalog.entries.find((e) => (process.platform === "win32" ? e.filePath.toLowerCase() : e.filePath) === normTarget);
        if (!exact) return null;
        const s = await hydrateEntry(exact);
        if (!s || s.key !== key) return null;
        return attachRollouts(s);
    }

    // Otherwise resolve in strict catalog order (identical to pagination order) so the authoritative representative always matches the list.
    for (const entry of catalog.entries) {
        if (!matchesSourceFast(entry.kind, source)) continue;
        const s = await hydrateEntry(entry);
        if (s && s.key === key) {
            return attachRollouts(s);
        }
    }
    return null;
}

export async function listSessionsForAction({ source = "all", limit = 50, currentSessionId = "", imported = {} } = {}) {
    const pageLimit = Math.min(Math.max(Number(limit) || 50, 1), 200);
    const catalog = await getCatalog(false, 0, imported);
    const page = await paginateEntries(catalog.entries, hydrateEntry, {
        cursor: 0,
        limit: pageLimit,
        source,
        hideCopilotApp: false,
        imported,
        currentSessionId,
    });
    return {
        sessions: page.sessions,
        hasMore: page.hasMore,
        sourceCounts: { ...countsState.counts },
        countsReady: countsState.ready,
    };
}
