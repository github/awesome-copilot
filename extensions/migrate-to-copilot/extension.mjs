// Extension: migrate-to-copilot
// Browse, group, preview, and import sessions from Codex, Claude Code, and Copilot CLI/SDK into a new GitHub Copilot session via importConversation.

import { joinSession, createCanvas, CanvasError } from "@github/copilot-sdk/extension";
import manifest from "./extension.json" with { type: "json" };
import { assertSessionPathsInAllowedRoots, findRolloutPathsForSession, findSessionByKey, getSessionPage, getSourceCounts, listSessionsForAction, removeDeletedFromCatalog } from "./lib/discovery.mjs";
import { previewSession } from "./lib/converters.mjs";
import { loadImportState } from "./lib/state.mjs";
import { deleteSessionFiles, startCanvasServer } from "./lib/server.mjs";

const instances = new Map();

async function getImporter() {
    return import("./lib/importer.mjs");
}

async function importSessionByKey(key, options, { currentSessionId, fallbackCwd, logSession, filePath = "" }) {
    const state = await loadImportState();
    const target = await findSessionByKey(key, { currentSessionId, filePath, imported: state.imported });
    if (!target) {
        const err = new Error(`Session not found: ${key}`);
        err.statusCode = 404;
        throw err;
    }
    const validatedTarget = await assertSessionPathsInAllowedRoots(target);
    const { importIntoNewSession } = await getImporter();
    return importIntoNewSession(validatedTarget, options, { fallbackCwd, logSession });
}

const actionHandlers = {
    list_sessions: async (ctx) => {
        const source = ctx.input?.source || "all";
        const limit = Math.min(Math.max(Number(ctx.input?.limit) || 50, 1), 200);
        const state = await loadImportState();
        const result = await listSessionsForAction({
            source,
            limit,
            currentSessionId: ctx.session.sessionId,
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
                    currentSessionId: ctx.session.sessionId,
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
                                    currentSessionId: ctx.session.sessionId,
                                });
                                return {
                                    ...page,
                                    imported: state.imported,
                                    stateError: state.stateError || null,
                                };
                            },
                            getPreview: async (key, { filePath = "", signal } = {}) => {
                                const state = await loadImportState();
                                const target = await findSessionByKey(key, { currentSessionId: ctx.session.sessionId, filePath, imported: state.imported });
                                if (!target) {
                                    const err = new Error(`Session not found: ${key}`);
                                    err.statusCode = 404;
                                    throw err;
                                }
                                const validatedTarget = await assertSessionPathsInAllowedRoots(target);
                                return previewSession(validatedTarget, { maxItems: 60, signal });
                            },
                            importByKey: async (key, options, { filePath = "" } = {}) => {
                                return importSessionByKey(key, options, {
                                    currentSessionId: ctx.session.sessionId,
                                    fallbackCwd: ctx.workingDirectory || ctx.session?.workingDirectory,
                                    logSession: ctx.session,
                                    filePath,
                                });
                            },
                            deleteByKey: async (key, { filePath = "" } = {}) => {
                                const state = await loadImportState();
                                const target = await findSessionByKey(key, { currentSessionId: ctx.session.sessionId, filePath, imported: state.imported });
                                if (!target) {
                                    const err = new Error(`Session not found: ${key}`);
                                    err.statusCode = 404;
                                    throw err;
                                }
                                if (target.isCurrent) {
                                    const err = new Error("Cannot delete the currently active session.");
                                    err.statusCode = 400;
                                    throw err;
                                }
                                const rolloutPaths = await findRolloutPathsForSession(target, state.imported);
                                let res;
                                try {
                                    res = await deleteSessionFiles({ ...target, rolloutPaths });
                                } catch (err) {
                                    if (Array.isArray(err?.deletedPaths) && err.deletedPaths.length > 0) {
                                        removeDeletedFromCatalog({ key: target.key, source: target.source, deletedPaths: err.deletedPaths, partial: true });
                                    }
                                    throw err;
                                }
                                removeDeletedFromCatalog({ key: target.key, source: target.source, deletedPaths: res.deletedPaths });
                                return { ok: true, key, ...res };
                            },
                        });
                        entry = started;
                        instances.set(ctx.instanceId, entry);
                        // Pre-warm first page in the background while the host loads the WebView.
                        loadImportState()
                            .then((state) => getSessionPage({ cursor: 0, limit: 40, hideCopilotApp: true, imported: state.imported, currentSessionId: ctx.session.sessionId }))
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
