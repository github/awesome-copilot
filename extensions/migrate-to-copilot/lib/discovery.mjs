import { existsSync, lstatSync, readFileSync, realpathSync, statSync } from "node:fs";
import { basename, dirname, join, resolve } from "node:path";
import { homedir } from "node:os";
import { makeSessionKey } from "./state.mjs";
import {
    ALL_SOURCES,
    getAllSessionRoots,
    hydrateProviderEntry,
    indexAllProviders,
    readCopilotLightMeta,
} from "./providers/index.mjs";
import {
    isNetworkPath,
    normalizeFsKey,
    resolveConfinedPath,
    resolveRealRoots,
    stripWindowsExtendedPrefix,
} from "./providers/shared.mjs";

const CATALOG_TTL_MS = 15_000;
const MAX_HYDRATED_CACHE = 1000;
const MAX_COUNT_META_CACHE = 20_000;
const MAX_WORKSPACE_CACHE = 500;
const MAX_SNAPSHOTS = 3;
const MAX_RECENT_DELETED = 500;

let snapshotSeq = 0;
let activeSnapshotId = 0;
let deleteGeneration = 0;
let inFlightCatalog = null;
const snapshots = new Map(); // snapshotId -> { snapshotId, at, entries, warnings, countsState }
const recentDeletedPaths = new Map(); // normPath -> deleteGeneration
const hydratedCache = new Map(); // cacheKey -> full session meta (interactive pagination)
const countMetaCache = new Map(); // cacheKey -> lightweight count/workspace meta (background scan)
const workspaceResolveCache = new Map(); // cacheKey -> resolved workspace

function emptyCounts() {
    const out = {};
    for (const s of ALL_SOURCES) out[s] = 0;
    return out;
}

function createCountsState(snapshotId) {
    return {
        snapshotId,
        ready: false,
        scanning: false,
        error: null,
        counts: emptyCounts(),
        workspaces: [],
        liveSourceKeys: null,
        copilotSdkIds: new Set(),
        codexRolloutsByKey: new Map(),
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

function isSafeLocalExistingPath(p) {
    if (!p || isNetworkPath(p)) return false;
    try {
        const st = lstatSync(p);
        if (st.isSymbolicLink()) return false;
        const real = realpathSync(p);
        return !isNetworkPath(real);
    } catch {
        return false;
    }
}

export function resolveCanonicalWorkspace(cwd, repository = "") {
    const cleanCwd = stripTrailingSlashesKeepRoot(stripWindowsExtendedPrefix(cwd || ""));
    const cacheKey = `${normalizeWorkspaceKey(cleanCwd)}|${(repository || "").toLowerCase()}`;
    if (workspaceResolveCache.has(cacheKey)) return workspaceResolveCache.get(cacheKey);

    let workspacePath = cleanCwd;
    let isWorktree = false;
    let isGitRepo = Boolean(repository);
    let resolvedOnDisk = false;

    // Never probe transcript-provided, symlinked, or derived UNC/network paths on disk during automatic discovery.
    if (isSafeLocalExistingPath(cleanCwd)) {
        resolvedOnDisk = true;
        let dir = cleanCwd;
        while (true) {
            const dotGit = join(dir, ".git");
            if (isSafeLocalExistingPath(dotGit)) {
                isGitRepo = true;
                try {
                    const st = statSync(dotGit);
                    if (st.isFile()) {
                        const content = readFileSync(dotGit, "utf8");
                        const m = content.match(/^gitdir:\s*(.+)$/m);
                        if (m) {
                            const absGitDir = resolve(dir, m[1].trim());
                            if (isSafeLocalExistingPath(absGitDir)) {
                                const commonDirFile = join(absGitDir, "commondir");
                                let resolvedFromCommon = false;
                                if (isSafeLocalExistingPath(commonDirFile)) {
                                    try {
                                        const relCommon = readFileSync(commonDirFile, "utf8").trim();
                                        const absCommonGit = resolve(absGitDir, relCommon);
                                        if (!isNetworkPath(absCommonGit) && basename(absCommonGit).toLowerCase() === ".git") {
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
                                    if (wtMatch && wtMatch[1] && !isNetworkPath(wtMatch[1])) {
                                        workspacePath = wtMatch[1];
                                        isWorktree = true;
                                    }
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
    } else if (cleanCwd && !isNetworkPath(cleanCwd)) {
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
            const verified = repository ? candidates.find((p) => verifyRepoRemoteMatches(p, repository)) : null;
            workspacePath = verified || (repository ? `repo:${repository}` : cleanCwd);
            resolvedOnDisk = true;
        }
    }

    if (!resolvedOnDisk && repository) {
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

export async function assertSessionPathsInAllowedRoots(session) {
    const realRoots = await resolveRealRoots(getAllSessionRoots().revealRoots);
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
        const ok = await resolveConfinedPath(p, realRoots, { kind: "file" });
        if (!ok) {
            const err = new Error("Refusing to read session file outside allowed session directories or via symlink.");
            err.statusCode = 400;
            throw err;
        }
        validated.push(ok.realPath);
    }
    return {
        ...session,
        filePath: validated[validated.length - 1],
        ...(validated.length > 1 ? { rolloutPaths: validated } : {}),
    };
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

async function hydrateRawWithWorkspace(entry) {
    let result = null;
    try {
        result = await hydrateProviderEntry(entry);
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
    const full = hydratedCache.has(cacheKey)
        ? hydratedCache.get(cacheKey)
        : await hydrateRawWithWorkspace(entry);
    const light = full
        ? {
            key: full.key,
            source: full.source,
            filePath: full.filePath,
            segmentStartMs: full.segmentStartMs || Date.parse(full.createdAt) || entry.mtimeMs,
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

function isDeletedSince(entry, startGen) {
    if (!entry) return true;
    const ep = normalizeFsKey(entry.filePath);
    if ((recentDeletedPaths.get(ep) || 0) > startGen) return true;
    if (entry.dirPath && (recentDeletedPaths.get(normalizeFsKey(entry.dirPath)) || 0) > startGen) return true;
    return false;
}

function compareCodexRollouts(a, b) {
    return (a.segmentStartMs - b.segmentStartMs) || a.filePath.localeCompare(b.filePath) || (a.mtimeMs - b.mtimeMs);
}

function computeEffectiveCounts(cs, imported = {}) {
    const counts = { ...cs.counts };
    if (cs.ready && cs.copilotSdkIds?.size && cs.liveSourceKeys) {
        // Dynamically apply current imported-target suppression so counts stay coherent with pagination across import updates.
        let suppressed = 0;
        const countedTargets = new Set();
        for (const [srcKey, rec] of Object.entries(imported || {})) {
            const tid = rec?.targetSessionId;
            if (tid && !countedTargets.has(tid) && cs.liveSourceKeys.has(srcKey) && cs.copilotSdkIds.has(tid)) {
                countedTargets.add(tid);
                suppressed += 1;
            }
        }
        counts["copilot-sdk"] = Math.max(0, cs.copilotSdkIds.size - suppressed);
    }
    return counts;
}

function snapshotCountsMeta(snap, imported = {}) {
    const cs = snap.countsState;
    return {
        snapshotId: snap.snapshotId,
        sourceCounts: computeEffectiveCounts(cs, imported),
        workspaces: cs.workspaces,
        countsReady: cs.ready,
        countsError: cs.error,
    };
}

function startBackgroundCounts(snap, imported = {}) {
    const cs = snap.countsState;
    if (cs.ready || cs.scanning) return;
    cs.scanning = true;
    const startDeleteGen = deleteGeneration;

    (async () => {
        const BATCH = 64;
        const tally = emptyCounts();
        const wsMap = new Map();
        const codexRollouts = new Map();
        const copilotSdkIds = new Set();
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

        const nonCopilotEntries = [];
        const copilotEntries = [];
        for (const e of snap.entries) {
            if (!e || isDeletedSince(e, startDeleteGen)) continue;
            if (e.kind !== "copilot") nonCopilotEntries.push(e);
            else copilotEntries.push(e);
        }

        const seenKeys = new Set();
        for (let i = 0; i < nonCopilotEntries.length; i += 16) {
            if (!snapshots.has(snap.snapshotId)) return;
            const chunk = nonCopilotEntries.slice(i, i + 16).filter((e) => !isDeletedSince(e, startDeleteGen));
            const res = await Promise.all(chunk.map(readNonCopilotCountMeta));
            for (let j = 0; j < res.length; j += 1) {
                const s = res[j];
                if (!s || isDeletedSince(chunk[j], startDeleteGen)) continue;
                if (s.source === "codex" && s.filePath) {
                    const list = codexRollouts.get(s.key) || [];
                    list.push({ filePath: s.filePath, segmentStartMs: s.segmentStartMs || s.mtimeMs || 0, mtimeMs: s.mtimeMs || 0 });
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
                list.sort(compareCodexRollouts);
                codexRolloutsByKey.set(k, list.map((x) => x.filePath));
            }
        }

        const copilotRecords = [];
        const allLiveKeys = new Set(seenKeys);
        for (let i = 0; i < copilotEntries.length; i += BATCH) {
            if (!snapshots.has(snap.snapshotId)) return;
            const chunk = copilotEntries.slice(i, i + BATCH).filter((e) => !isDeletedSince(e, startDeleteGen));
            const infos = await Promise.all(chunk.map(async (e) => ({ e, info: await readCopilotLightMeta(e, resolveCanonicalWorkspace) })));
            for (const rec of infos) {
                if (isDeletedSince(rec.e, startDeleteGen)) continue;
                const sessionId = rec.info.meta.id || rec.e.id;
                const key = makeSessionKey(rec.info.source, sessionId);
                allLiveKeys.add(key);
                copilotRecords.push({ ...rec, sessionId, key });
            }
        }

        // If a deletion occurred while scanning, discard stale tallies and restart cleanly on the updated tombstoned snap.entries.
        if (deleteGeneration !== startDeleteGen) {
            cs.scanning = false;
            if (snapshots.has(snap.snapshotId)) {
                startBackgroundCounts(snap, imported);
            }
            return;
        }

        for (const { info, sessionId, key } of copilotRecords) {
            if (seenKeys.has(key)) continue;
            seenKeys.add(key);
            if (info.source === "copilot-sdk") {
                copilotSdkIds.add(sessionId);
            }
            tally[info.source] = (tally[info.source] || 0) + 1;
            addWs(info.ws, info.updatedAtMs);
        }

        if (snapshots.has(snap.snapshotId)) {
            cs.counts = { ...tally };
            cs.workspaces = buildWorkspaceList(wsMap);
            cs.liveSourceKeys = allLiveKeys;
            cs.copilotSdkIds = copilotSdkIds;
            cs.codexRolloutsByKey = codexRolloutsByKey;
            cs.ready = true;
            cs.scanning = false;
        }
    })().catch((err) => {
        if (snapshots.has(snap.snapshotId)) {
            cs.scanning = false;
            cs.error = err?.message || String(err);
        }
    });
}

function compareCatalogEntries(a, b) {
    return (b.mtimeMs - a.mtimeMs)
        || a.filePath.localeCompare(b.filePath)
        || (a.id || "").localeCompare(b.id || "")
        || a.kind.localeCompare(b.kind);
}

function entryCacheKey(item) {
    return `${item.kind}:${item.id || ""}:${item.filePath}:${item.mtimeMs}:${item.size}:${item.yamlMtimeMs || 0}`;
}

async function getCatalog(force = false, requestedSnapshotId = 0, imported = {}) {
    if (!force && requestedSnapshotId && snapshots.has(requestedSnapshotId)) {
        return snapshots.get(requestedSnapshotId);
    }
    const now = Date.now();
    const activeSnap = activeSnapshotId ? snapshots.get(activeSnapshotId) : null;
    if (!force && activeSnap && now - activeSnap.at < CATALOG_TTL_MS) {
        return activeSnap;
    }
    if (!force && inFlightCatalog) {
        return inFlightCatalog;
    }
    const startDeleteGen = deleteGeneration;
    const buildPromise = (async () => {
        const warnings = [];
        const rawEntries = await indexAllProviders(warnings);
        // Fence against concurrent deletions that completed while indexing was in flight.
        const entries = rawEntries.filter((e) => !isDeletedSince(e, startDeleteGen));
        entries.sort(compareCatalogEntries);

        const snapshotId = ++snapshotSeq;
        const snap = {
            snapshotId,
            at: Date.now(),
            entries,
            warnings,
            countsState: createCountsState(snapshotId),
        };
        activeSnapshotId = snapshotId;
        setBounded(snapshots, snapshotId, snap, MAX_SNAPSHOTS);
        startBackgroundCounts(snap, imported);
        return snap;
    })();
    inFlightCatalog = buildPromise;
    try {
        return await buildPromise;
    } finally {
        if (inFlightCatalog === buildPromise) inFlightCatalog = null;
    }
}

export async function getSourceCounts(requestedSnapshotId = 0, force = false, imported = {}) {
    const requestedSnap = !force && requestedSnapshotId > 0 ? snapshots.get(requestedSnapshotId) : null;
    const evicted = Boolean(!force && requestedSnapshotId > 0 && !requestedSnap);
    const snap = requestedSnap
        || (!force && activeSnapshotId ? snapshots.get(activeSnapshotId) : null)
        || await getCatalog(force, 0, imported);
    const meta = snapshotCountsMeta(snap, imported);
    return {
        snapshotId: meta.snapshotId,
        counts: meta.sourceCounts,
        workspaces: meta.workspaces,
        countsReady: meta.countsReady,
        countsError: meta.countsError,
        evicted,
        superseded: Boolean(requestedSnapshotId > 0 && (evicted || snap.snapshotId !== activeSnapshotId)),
    };
}

async function hydrateEntry(item) {
    const cacheKey = entryCacheKey(item);
    if (hydratedCache.has(cacheKey)) return hydratedCache.get(cacheKey);
    const result = await hydrateRawWithWorkspace(item);
    setBounded(hydratedCache, cacheKey, result, MAX_HYDRATED_CACHE);
    return result;
}

function matchesSourceFast(entryKind, sourceFilter) {
    if (!sourceFilter || sourceFilter === "all") return true;
    if (sourceFilter.startsWith("copilot-")) return entryKind === "copilot";
    return entryKind === sourceFilter;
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
            ...snapshotCountsMeta(fresh, imported),
            warnings: fresh.warnings,
        };
    }
    const useSnapshot = cursor > 0 && !force ? snapshotId : 0;
    const snap = await getCatalog(force, useSnapshot, imported);
    const cs = snap.countsState;
    const page = await paginateEntries(snap.entries, hydrateEntry, {
        cursor,
        limit,
        source,
        cwd,
        q,
        hideCopilotApp,
        hideImported,
        imported,
        liveSourceKeys: cs.liveSourceKeys || null,
        currentSessionId,
    });

    const enrichedSessions = page.sessions.map((s) => {
        if (s.source === "codex") {
            const rollouts = cs.codexRolloutsByKey?.get(s.key);
            if (Array.isArray(rollouts) && rollouts.length > 1) {
                return { ...s, rolloutPaths: rollouts };
            }
        }
        return s;
    });

    return {
        ...page,
        sessions: enrichedSessions,
        ...snapshotCountsMeta(snap, imported),
        warnings: snap.warnings,
    };
}

export function removeDeletedFromCatalog({ key, source, deletedPaths = [], partial = false }) {
    deleteGeneration += 1;
    const normSet = new Set(deletedPaths.map(normalizeFsKey));
    for (const np of normSet) {
        if (np) setBounded(recentDeletedPaths, np, deleteGeneration, MAX_RECENT_DELETED);
    }
    const matchesDeleted = (entry) => {
        if (!entry) return false;
        if (normSet.has(normalizeFsKey(entry.filePath))) return true;
        if (entry.dirPath && normSet.has(normalizeFsKey(entry.dirPath))) return true;
        return false;
    };
    // Preserve snapshot array index positions using null tombstones across ALL snapshots (including active)
    // and only decrement counts/live keys on snapshots that actually contained a matching entry.
    for (const snap of snapshots.values()) {
        let matchedInSnap = false;
        if (Array.isArray(snap.entries)) {
            snap.entries = snap.entries.map((e) => {
                if (matchesDeleted(e)) {
                    matchedInSnap = true;
                    return null;
                }
                return e;
            });
        }
        if (!matchedInSnap) continue;
        const cs = snap.countsState;
        if (cs.codexRolloutsByKey && key) {
            if (partial) {
                const remaining = (cs.codexRolloutsByKey.get(key) || []).filter((p) => !normSet.has(normalizeFsKey(p)));
                if (remaining.length > 1) cs.codexRolloutsByKey.set(key, remaining);
                else cs.codexRolloutsByKey.delete(key);
            } else {
                cs.codexRolloutsByKey.delete(key);
            }
        }
        if (!partial && cs.liveSourceKeys && key) {
            cs.liveSourceKeys.delete(key);
        }
        if (!partial && source === "copilot-sdk" && key) {
            const sid = key.slice(key.indexOf(":") + 1);
            cs.copilotSdkIds?.delete(sid);
        }
        if (!partial && source && cs.counts && cs.counts[source] > 0) {
            cs.counts = { ...cs.counts, [source]: cs.counts[source] - 1 };
        }
    }
    for (const cache of [hydratedCache, countMetaCache]) {
        for (const [ck, val] of cache.entries()) {
            if (val && ((!partial && val.key === key) || normSet.has(normalizeFsKey(val.filePath || "")))) {
                cache.delete(ck);
            }
        }
    }
}

async function findRolloutPathsForSession(session, imported = {}) {
    if (!session || session.source !== "codex") {
        return session?.filePath ? [session.filePath] : [];
    }
    const snap = await getCatalog(false, 0, imported);
    const cached = snap.countsState.codexRolloutsByKey?.get(session.key);
    if (Array.isArray(cached) && cached.length > 0) {
        return [...cached];
    }
    // When the background scan has completed and no multi-segment rollouts exist for this key, skip O(N) rescan.
    if (snap.countsState.ready) {
        return session.filePath ? [session.filePath] : [];
    }
    const matched = [];
    const seen = new Set();
    for (const entry of snap.entries) {
        if (!entry || entry.kind !== "codex") continue;
        const s = await readNonCopilotCountMeta(entry);
        if (s && s.key === session.key && s.filePath && !seen.has(s.filePath)) {
            seen.add(s.filePath);
            matched.push({ filePath: s.filePath, segmentStartMs: s.segmentStartMs || entry.mtimeMs || 0, mtimeMs: entry.mtimeMs || 0 });
        }
    }
    if (session.filePath && !seen.has(session.filePath)) {
        matched.push({ filePath: session.filePath, segmentStartMs: session.segmentStartMs || Date.parse(session.createdAt) || session.updatedAtMs || 0, mtimeMs: session.updatedAtMs || 0 });
    }
    matched.sort(compareCodexRollouts);
    return matched.map((m) => m.filePath);
}

export async function findSessionInEntries(entries, hydrateFn, key, { currentSessionId = "", filePath = "" } = {}) {
    const colon = key.indexOf(":");
    const source = colon > 0 ? key.slice(0, colon) : "all";
    const expectedId = colon > 0 ? key.slice(colon + 1) : "";

    if (filePath) {
        const normTarget = normalizeFsKey(filePath);
        const pathMatches = entries.filter((e) =>
            e &&
            matchesSourceFast(e.kind, source) &&
            normalizeFsKey(e.filePath) === normTarget
        );
        if (!pathMatches.length) return null;
        const prioritized = expectedId
            ? [
                ...pathMatches.filter((e) => e.id === expectedId),
                ...pathMatches.filter((e) => e.id !== expectedId),
            ]
            : pathMatches;
        for (const candidate of prioritized) {
            const s = await hydrateFn(candidate);
            if (s && s.key === key) {
                return { ...s, isCurrent: Boolean(currentSessionId && s.sessionId === currentSessionId) };
            }
        }
        return null;
    }

    for (const entry of entries) {
        if (!entry || !matchesSourceFast(entry.kind, source)) continue;
        if (expectedId && entry.id && entry.id !== expectedId) continue;
        const s = await hydrateFn(entry);
        if (s && s.key === key) {
            return { ...s, isCurrent: Boolean(currentSessionId && s.sessionId === currentSessionId) };
        }
    }
    return null;
}

export async function findSessionByKey(key, { currentSessionId = "", filePath = "", imported = {} } = {}) {
    const snap = await getCatalog(false, 0, imported);
    const found = await findSessionInEntries(snap.entries, hydrateEntry, key, { currentSessionId, filePath });
    if (!found) return null;
    if (found.source === "codex") {
        const rolloutPaths = await findRolloutPathsForSession(found, imported);
        if (rolloutPaths.length > 1) found.rolloutPaths = rolloutPaths;
    }
    return found;
}

export async function listSessionsForAction({ source = "all", limit = 50, currentSessionId = "", imported = {} } = {}) {
    const pageLimit = Math.min(Math.max(Number(limit) || 50, 1), 200);
    const snap = await getCatalog(false, 0, imported);
    const cs = snap.countsState;
    const page = await paginateEntries(snap.entries, hydrateEntry, {
        cursor: 0,
        limit: pageLimit,
        source,
        hideCopilotApp: false,
        imported,
        liveSourceKeys: cs.liveSourceKeys || null,
        currentSessionId,
    });
    return {
        sessions: page.sessions,
        hasMore: page.hasMore,
        sourceCounts: computeEffectiveCounts(cs, imported),
        countsReady: cs.ready,
    };
}
