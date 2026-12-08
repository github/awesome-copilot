// Extension: migrate-to-copilot
// Browse, group, preview, and import sessions from Codex, Claude Code, and Copilot CLI/SDK into a new GitHub Copilot session via importConversation.

import { joinSession, createCanvas, CanvasError } from "@github/copilot-sdk/extension";
import manifest from "./extension.json" with { type: "json" };
import { assertSessionPathsInAllowedRoots, findSessionByKey, getSessionPage, getSourceCounts, listSessionsForAction, removeDeletedFromCatalog } from "./lib/discovery.mjs";
import { previewSession } from "./lib/converters.mjs";
import { loadImportState } from "./lib/state.mjs";
import { deleteSessionFiles, startCanvasServer } from "./lib/server.mjs";

const instances = new Map();
const activeSessionOps = new Map(); // key -> "import" | "delete"

function getActiveSessionId(ctx) {
    return ctx?.sessionId || ctx?.session?.sessionId || "";
}

function normalizePathSet(paths) {
    return [...new Set((paths || []).filter((p) => typeof p === "string" && p).map((p) => (process.platform === "win32" ? p.toLowerCase() : p)))].sort();
}

function resolveSessionPathsList(target) {
    if (Array.isArray(target?.rolloutPaths) && target.rolloutPaths.length > 0) {
        return [...new Set(target.rolloutPaths.filter((p) => typeof p === "string" && p))];
    }
    return target?.filePath ? [target.filePath] : [];
}

async function withSessionOpGuard(key, opName, fn) {
    const existing = activeSessionOps.get(key);
    if (existing) {
        const err = new Error(`Cannot ${opName} session while another ${existing} operation is already in progress for ${key}.`);
        err.statusCode = 409;
        throw err;
    }
    activeSessionOps.set(key, opName);
    try {
        return await fn();
    } finally {
        if (activeSessionOps.get(key) === opName) activeSessionOps.delete(key);
    }
}

async function getImporter() {
    return import("./lib/importer.mjs");
}

async function resolveTargetSession(key, { currentSessionId, filePath = "" }) {
    const state = await loadImportState();
    const target = await findSessionByKey(key, { currentSessionId, filePath, imported: state.imported });
    if (!target) {
        const err = new Error(`Session not found: ${key}`);
        err.statusCode = 404;
        throw err;
    }
    return target;
}

async function importSessionByKey(key, options, { currentSessionId, fallbackCwd, logSession, filePath = "" }) {
    return withSessionOpGuard(key, "import", async () => {
        const target = await resolveTargetSession(key, { currentSessionId, filePath });
        const validatedTarget = await assertSessionPathsInAllowedRoots(target);
        const { importIntoNewSession } = await getImporter();
        return importIntoNewSession(validatedTarget, options, { fallbackCwd, logSession });
    });
}

const actionHandlers = {
    list_sessions: async (ctx) => {
        const source = ctx.input?.source || "all";
        const limit = Math.min(Math.max(Number(ctx.input?.limit) || 50, 1), 200);
        const state = await loadImportState();
        const result = await listSessionsForAction({
            source,
            limit,
            currentSessionId: getActiveSessionId(ctx),
            imported: state.imported,
        });
        return {
            returned: result.sessions.length,
            hasMore: result.hasMore,
            countsReady: result.countsReady,
            sourceCounts: result.sourceCounts,
            sessions: result.sessions.map((s) => ({
                key: s.key,
                source: s.source,
                sourceLabel: s.sourceLabel,
                sessionId: s.sessionId,
                title: s.title,
                cwd: s.cwd,
                workspaceLabel: s.workspaceLabel,
                branch: s.branch,
                model: s.model,
                updatedAt: s.updatedAt,
                imported: Boolean(state.imported[s.key]),
                importedSessionId: state.imported[s.key]?.targetSessionId || null,
            })),
        };
    },
    import_session: async (ctx) => {
        const key = ctx.input?.key;
        if (!key || typeof key !== "string") {
            throw new CanvasError("invalid_input", "key is required in '<source>:<sessionId>' format.");
        }
        try {
            return await importSessionByKey(
                key,
                {
                    includeTools: ctx.input?.includeTools !== false,
                    includeImages: Boolean(ctx.input?.includeImages),
                },
                {
                    currentSessionId: getActiveSessionId(ctx),
                    fallbackCwd: ctx.workingDirectory || ctx.session?.workingDirectory,
                    logSession: ctx.session,
                },
            );
        } catch (err) {
            if (err?.statusCode === 404) throw new CanvasError("not_found", err.message);
            if (err?.statusCode === 400) throw new CanvasError("invalid_input", err.message);
            throw new CanvasError("internal", err?.message || String(err));
        }
    },
};

const [declaration] = manifest.canvases;

await joinSession({
    canvases: {
        definitions: [
            createCanvas({
                ...declaration,
                actions: declaration.actions?.map((action) => ({
                    ...action,
                    handler: actionHandlers[action.name],
                })),
                open: async (ctx) => {
                    let entry = instances.get(ctx.instanceId);
                    if (!entry) {
                        const activeSessionId = getActiveSessionId(ctx);
                        const started = await startCanvasServer({
                            getCounts: async (snapshotId = 0) => {
                                const state = await loadImportState();
                                return getSourceCounts(snapshotId, false, state.imported);
                            },
                            getSessions: async (params) => {
                                const state = await loadImportState();
                                const page = await getSessionPage({
                                    ...params,
                                    imported: state.imported,
                                    currentSessionId: activeSessionId,
                                });
                                return {
                                    ...page,
                                    imported: state.imported,
                                    stateError: state.stateError || null,
                                };
                            },
                            getPreview: async (key, { filePath = "", signal } = {}) => {
                                const target = await resolveTargetSession(key, { currentSessionId: activeSessionId, filePath });
                                const validatedTarget = await assertSessionPathsInAllowedRoots(target);
                                return previewSession(validatedTarget, { maxItems: 60, signal });
                            },
                            getDeletePlan: async (key, { filePath = "" } = {}) => {
                                const target = await resolveTargetSession(key, { currentSessionId: activeSessionId, filePath });
                                return {
                                    key: target.key,
                                    deletable: target.deletable !== false && !target.isCurrent,
                                    paths: resolveSessionPathsList(target),
                                };
                            },
                            importByKey: async (key, options, { filePath = "" } = {}) => {
                                return importSessionByKey(key, options, {
                                    currentSessionId: activeSessionId,
                                    fallbackCwd: ctx.workingDirectory || ctx.session?.workingDirectory,
                                    logSession: ctx.session,
                                    filePath,
                                });
                            },
                            deleteByKey: async (key, { filePath = "", expectedPaths = null } = {}) => {
                                return withSessionOpGuard(key, "delete", async () => {
                                    const target = await resolveTargetSession(key, { currentSessionId: activeSessionId, filePath });
                                    if (target.isCurrent) {
                                        const err = new Error("Cannot delete the currently active session.");
                                        err.statusCode = 400;
                                        throw err;
                                    }
                                    const actualPaths = resolveSessionPathsList(target);
                                    if (Array.isArray(expectedPaths)) {
                                        const expectedNorm = normalizePathSet(expectedPaths);
                                        const actualNorm = normalizePathSet(actualPaths);
                                        const same = expectedNorm.length === actualNorm.length && expectedNorm.every((p, i) => p === actualNorm[i]);
                                        if (!same) {
                                            const err = new Error("Session files changed before deletion was confirmed. Please retry deletion to review the updated file list.");
                                            err.statusCode = 409;
                                            throw err;
                                        }
                                    }
                                    let res;
                                    try {
                                        res = await deleteSessionFiles(target);
                                    } catch (err) {
                                        if (Array.isArray(err?.deletedPaths) && err.deletedPaths.length > 0) {
                                            removeDeletedFromCatalog({ key: target.key, source: target.source, deletedPaths: err.deletedPaths, partial: true });
                                        }
                                        throw err;
                                    }
                                    removeDeletedFromCatalog({ key: target.key, source: target.source, deletedPaths: res.deletedPaths });
                                    return { ok: true, key, ...res };
                                });
                            },
                        });
                        entry = started;
                        instances.set(ctx.instanceId, entry);
                        // Pre-warm first page in the background while the host loads the WebView.
                        loadImportState()
                            .then((state) => getSessionPage({ cursor: 0, limit: 40, hideCopilotApp: true, imported: state.imported, currentSessionId: activeSessionId }))
                            .catch(() => {});
                    }
                    return {
                        title: declaration.displayName,
                        url: entry.url,
                    };
                },
                onClose: async (ctx) => {
                    const entry = instances.get(ctx.instanceId);
                    if (entry) {
                        instances.delete(ctx.instanceId);
                        await new Promise((resolve) => entry.server.close(() => resolve()));
                    }
                },
            }),
        ],
    },
});
