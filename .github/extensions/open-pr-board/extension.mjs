// Extension: open-pr-board
// Review board for open pull requests: AI review with persistent state tracking,
// approve / request-changes / needs-insight / probably-reject / close recommendations, visible labels,
// and GitHub actions. Decisions are applied through the authenticated gh CLI and
// recorded on the board. Board state is persisted under session.workspacePath
// so writes do not change the extension fingerprint.

import path from "node:path";
import { fileURLToPath } from "node:url";
import { CanvasError } from "@github/copilot-sdk/extension";
import { joinSession as sdkJoinSession, createCanvas as sdkCreateCanvas } from "@github/copilot-sdk/extension";
import { configureErrorHandoff } from "./error-handoff.mjs";
const { joinSession, createCanvas } = configureErrorHandoff({ joinSession: sdkJoinSession, createCanvas: sdkCreateCanvas });
import { BoardStore, isEligibleForAutomaticReview } from "./lib/state.mjs";
import * as gh from "./lib/github.mjs";
import { applyConfirmedDecisions, applyDecisionOnGitHub, approveWorkflowOnGitHub } from "./lib/decisions.mjs";
import { buildReviewPrompt, buildRereviewPrompt } from "./lib/review-prompt.mjs";
import { startBoardServer, expectedError } from "./lib/server.mjs";
import { expectedNotice } from "./lib/errors.mjs";
import manifest from "./extension.json" with { type: "json" };

const [canvasDeclaration] = manifest.canvases;
const CANVAS_ID = canvasDeclaration.id;
const DEFAULT_REPO = "github/awesome-copilot";
const REPO_PATTERN = "^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$";
const REPO_RE = new RegExp(REPO_PATTERN);
const EXT_DIR = path.dirname(fileURLToPath(import.meta.url));
const PUBLIC_DIR = path.join(EXT_DIR, "public");
const GUIDANCE_PATH = path.join(EXT_DIR, "review-guidance.md");
const DETAIL_TTL_MS = 2 * 60 * 1000;
const MAX_GUIDANCE_LENGTH = 4000;

const stores = new Map();
const servers = new Map();
const detailCache = new Map();
const refreshInFlight = new Map();
let session;

function normalizeRepo(value) {
    const repo = String(value ?? "").trim();
    if (!repo) return DEFAULT_REPO;
    if (!REPO_RE.test(repo)) throw new Error(`"${repo}" is not a valid owner/repo.`);
    return repo;
}

async function getStore(repo) {
    let store = stores.get(repo);
    if (!store) {
        // The repo is validated against REPO_PATTERN above, so it cannot escape the state directory.
        const filename = `${repo.replace("/", "__")}.json`;
        const file = path.join(session.workspacePath, "extensions", CANVAS_ID, "state", filename);
        store = await new BoardStore({ file, repo }).load();
        stores.set(repo, store);
    }
    return store;
}

/** Resolves the repo for a canvas action: the open instance wins over any input override. */
async function storeForContext(ctx) {
    const instance = servers.get(ctx.instanceId);
    return getStore(instance?.repo ?? normalizeRepo(ctx.input?.repo));
}

function cacheKey(repo, number) {
    return `${repo}#${number}`;
}

async function refresh(store) {
    let inFlight = refreshInFlight.get(store.repo);
    if (!inFlight) {
        inFlight = (async () => {
            try {
                const pullRequests = await gh.listOpenPullRequests(store.repo);
                for (const key of [...detailCache.keys()]) {
                    if (key.startsWith(`${store.repo}#`)) detailCache.delete(key);
                }
                return await store.syncPullRequests(pullRequests);
            } finally {
                refreshInFlight.delete(store.repo);
            }
        })();
        refreshInFlight.set(store.repo, inFlight);
    }
    return inFlight;
}

async function resetBoard(store) {
    await refreshInFlight.get(store.repo)?.catch(() => {});
    for (const key of [...detailCache.keys()]) {
        if (key.startsWith(`${store.repo}#`)) detailCache.delete(key);
    }
    await store.reset();
    try {
        return { board: await refresh(store), warning: null };
    } catch (error) {
        return {
            board: store.snapshot(),
            warning: `Board reset, but open pull requests could not be reloaded: ${error.message}`,
        };
    }
}

async function getPullRequest(store, number, { force = false } = {}) {
    const key = cacheKey(store.repo, number);
    const cached = detailCache.get(key);
    if (!force && cached?.data && Date.now() - cached.at < DETAIL_TTL_MS) return cached.data;
    const request = {};
    detailCache.set(key, request);
    try {
        const data = await gh.getPullRequestDetail(store.repo, number);
        if (detailCache.get(key) === request) detailCache.set(key, { at: Date.now(), data });
        return data;
    } finally {
        if (detailCache.get(key) === request) detailCache.delete(key);
    }
}

function requireItem(store, number) {
    const item = store.getItem(number);
    if (!item) throw expectedNotice(`Pull request #${number} is not on the board. Refresh first.`);
    return item;
}

function pendingReview(store, numbers) {
    const snapshot = store.snapshot();
    const candidates = snapshot.items.filter(isEligibleForAutomaticReview);
    if (Array.isArray(numbers) && numbers.length) {
        const wanted = new Set(numbers.map(Number));
        return candidates.filter((item) => wanted.has(item.number));
    }
    return candidates;
}

async function startReview({ store, numbers, instanceId, send }) {
    const candidates = pendingReview(store, numbers);
    const snapshot = store.snapshot();
    const wanted = Array.isArray(numbers) && numbers.length ? new Set(numbers.map(Number)) : null;
    const selected = snapshot.items.filter((item) => !wanted || wanted.has(item.number));
    const parked = selected.filter((item) => !item.decision && item.reviewParked).length;
    if (!candidates.length) {
        return {
            queued: [],
            message: parked
                ? `Nothing queued — ${parked} pull request(s) are parked for maintainer attention. Use a guided re-review with new evidence or direction to queue one.`
                : "Nothing to review — every eligible open pull request already has a current AI review.",
        };
    }
    const { previous, queued } = await store.markQueued(candidates.map((item) => item.number));
    const queueIds = new Map(queued.map((entry) => [entry.number, entry.queueId]));
    const items = candidates.map((item) => ({ ...item, queueId: queueIds.get(item.number) }));
    const prompt = buildReviewPrompt({
        instanceId,
        repo: store.repo,
        guidancePath: GUIDANCE_PATH,
        items,
        decisions: store.state.history,
    });
    if (!send) return { queued: items.map((item) => item.number), instructions: prompt };
    try {
        await session.send({ prompt });
    } catch (error) {
        await store.restoreQueueState(previous);
        throw error;
    }
    return {
        queued: items.map((item) => item.number),
        message: `Asked the agent to review ${items.length} pull request${items.length === 1 ? "" : "s"}.${parked ? ` Skipped ${parked} parked pull request(s); use guided re-review to revisit them.` : ""}`,
    };
}

async function startRereview({ store, number, guidance, instanceId, send, headRefOid, column }) {
    const item = requireItem(store, Number(number));
    const snapshotItem = store.snapshot().items.find((entry) => entry.number === item.number);
    if (item.decision) throw expectedNotice(`#${item.number} was already actioned (${item.decision.kind}).`);
    if (item.reviewStatus === "queued") throw expectedNotice(`#${item.number} is already queued for review.`);
    if (column !== undefined && (snapshotItem?.column !== column || (item.headRefOid ?? null) !== headRefOid)) {
        throw expectedNotice(`#${item.number} moved or changed; review it again.`);
    }
    const text = String(guidance ?? "")
        .trim()
        .slice(0, MAX_GUIDANCE_LENGTH);
    if ((snapshotItem?.reviewParked || (item.review && !snapshotItem?.reviewStale)) && !text) {
        throw expectedNotice("Add the new evidence or maintainer direction that justifies re-reviewing this parked or unchanged pull request.");
    }
    const previousReview = item.review;
    const { previous, queued } = await store.markQueued([item.number]);
    const prompt = buildRereviewPrompt({
        instanceId,
        repo: store.repo,
        guidancePath: GUIDANCE_PATH,
        item: { ...item, queueId: queued[0]?.queueId },
        guidance: text,
        previousReview,
    });
    if (!send) return { queued: [item.number], instructions: prompt };
    try {
        await session.send({ prompt });
    } catch (error) {
        await store.restoreQueueState(previous);
        throw error;
    }
    return { queued: [item.number], message: `Asked the agent to re-review #${item.number}.` };
}

function boardSummary(store) {
    const snapshot = store.snapshot();
    return {
        repo: snapshot.repo,
        updatedAt: snapshot.updatedAt,
        counts: snapshot.counts,
        items: snapshot.items.map((item) => ({
            number: item.number,
            headRefOid: item.headRefOid,
            title: item.title,
            author: item.author,
            url: item.url,
            column: item.column,
            isDraft: item.isDraft,
            labels: item.labels.map((label) => label.name),
            checksState: item.checksState,
            workflowApprovals: item.workflowApprovals ?? [],
            workflowApprovalError: item.workflowApprovalError ?? null,
            reviewDecision: item.reviewDecision,
            aiRecommendation: item.review?.recommendation ?? null,
            aiRationale: item.review?.rationale ?? null,
            reviewStale: item.reviewStale,
            reviewParked: item.reviewParked,
            approvalStale: item.approvalStale,
            reviewStatus: item.reviewStatus,
            manualOverride: item.manualColumn ?? null,
            suggestedComment: item.review?.suggestedComment ?? null,
            decision: item.decision
                ? { kind: item.decision.kind, at: item.decision.at, status: item.decision.status }
                : null,
        })),
    };
}

function routesFor(instanceId, store) {
    const routes = {
        "GET /api/board": () => store.snapshot(),
        "POST /api/refresh": () => refresh(store),
        "POST /api/reset": () => resetBoard(store),
        "POST /api/review": ({ body }) => startReview({ store, numbers: body.numbers, instanceId, send: true }),
        "POST /api/rereview": ({ body }) =>
            startRereview({ store, number: body.number, guidance: body.guidance, headRefOid: body.headRefOid,
                column: body.column, instanceId, send: true }),
        "POST /api/move": ({ body }) => store.moveItem(Number(body.number), String(body.column), body.headRefOid),
        "GET /api/pr/:number": ({ number }) => getPullRequest(store, number),
        "POST /api/pr/:number": ({ number }) => getPullRequest(store, number, { force: true }),
        "POST /api/decision": ({ body }) =>
            applyDecisionOnGitHub({
                store, number: Number(body.number), kind: body.kind, comment: body.comment,
                headRefOid: body.headRefOid, refresh,
            }),
        "POST /api/workflow-approval": ({ body }) =>
            approveWorkflowOnGitHub({
                store, number: Number(body.number), runId: body.runId, attempt: body.attempt,
                headRefOid: body.headRefOid, confirmed: body.confirmed, refresh,
            }),
    };
    // Board errors are user-facing messages (gh failures, "already actioned", ...); surface only the
    // message text, never the stack, and log the full error for debugging.
    return Object.fromEntries(
        Object.entries(routes).map(([key, handler]) => [
            key,
            async (args) => {
                try {
                    return await handler(args);
                } catch (error) {
                    session?.log(`Open PR board ${key} failed: ${error?.stack ?? error}`, {
                        level: "warning",
                        ephemeral: true,
                    });
                    throw Object.assign(expectedError(String(error?.message ?? "Request failed"), 400),
                        { handoff: error.handoff !== false });
                }
            },
        ]),
    );
}

function wrap(fn) {
    return async (ctx) => {
        try {
            return await fn(ctx);
        } catch (error) {
            if (error instanceof CanvasError) throw error;
            throw new CanvasError("board_error", error?.message ?? String(error));
        }
    };
}

function decisionAction(kind) {
    return wrap(async (ctx) => {
        if (typeof ctx.input.repo !== "string" || !ctx.input.repo.trim()) {
            throw expectedNotice("Specify the repository explicitly for a GitHub action.");
        }
        const repo = normalizeRepo(ctx.input.repo);
        const instance = servers.get(ctx.instanceId);
        if (instance && instance.repo.toLowerCase() !== repo.toLowerCase()) {
            throw expectedNotice("Repository does not match the open board.");
        }
        const result = await applyConfirmedDecisions({
            store: await getStore(instance?.repo ?? repo), repo, kind,
            items: ctx.input.items, confirmed: ctx.input.confirmed, refresh,
        });
        for (const entry of result.results) {
            if (entry.error || entry.warning) session.log(`Open PR board ${kind} #${entry.number}: ${entry.error || entry.warning}`,
                { level: "warning", ephemeral: true });
        }
        return result;
    });
}

const actionHandlers = {
    close_pr: decisionAction("close"),
    submit_feedback: decisionAction("comment"),
    request_changes: decisionAction("request-changes"),
    approve_and_auto_merge: decisionAction("approve"),
    get_board: wrap(async (ctx) => boardSummary(await storeForContext(ctx))),
    refresh: wrap(async (ctx) => refresh(await storeForContext(ctx))),
    start_review: wrap(async (ctx) =>
        startReview({
            store: await storeForContext(ctx),
            numbers: ctx.input?.numbers,
            instanceId: ctx.instanceId,
            send: false,
        }),
    ),
    start_rereview: wrap(async (ctx) =>
        startRereview({
            store: await storeForContext(ctx),
            number: ctx.input.number,
            guidance: ctx.input.guidance,
            instanceId: ctx.instanceId,
            send: false,
        }),
    ),
    record_review: wrap(async (ctx) => (await storeForContext(ctx)).recordReviews(ctx.input.reviews)),
    move_item: wrap(async (ctx) =>
        (await storeForContext(ctx)).moveItem(ctx.input.number, ctx.input.column, ctx.input.headRefOid),
    ),
    reset_board: wrap(async (ctx) => resetBoard(await storeForContext(ctx))),
    get_pr: wrap(async (ctx) => {
        const store = await storeForContext(ctx);
        return {
            review: store.getItem(ctx.input.number)?.review ?? null,
            pullRequest: await getPullRequest(store, ctx.input.number),
        };
    }),
};

session = await joinSession({
    canvases: [
        createCanvas({
            ...canvasDeclaration,
            actions: canvasDeclaration.actions
                .filter((entry) => entry.name !== "record_error_handoff")
                .map((entry) => {
                    const handler = actionHandlers[entry.name];
                    if (!handler) throw new Error(`Missing handler for declared canvas action "${entry.name}".`);
                    return { ...entry, handler };
                }),
            open: async (ctx) => {
                const repo = normalizeRepo(ctx.input?.repo);
                const store = await getStore(repo);
                let entry = servers.get(ctx.instanceId);
                if (entry && entry.repo !== repo) {
                    servers.delete(ctx.instanceId);
                    await entry.close();
                    entry = null;
                }
                if (!entry) {
                    const server = await startBoardServer({
                        publicDir: PUBLIC_DIR,
                        api: {
                            snapshot: () => store.snapshot(),
                            subscribe: (listener) => store.onChange(listener),
                            routes: routesFor(ctx.instanceId, store),
                            logger: {
                                error: (message, error) =>
                                    session?.log(`${message}: ${error?.stack ?? error}`, {
                                        level: "error",
                                        ephemeral: true,
                                    }),
                            },
                        },
                    });

                    entry = { repo, ...server };
                    servers.set(ctx.instanceId, entry);
                }
                if (!store.state.updatedAt) {
                    refresh(store).catch((error) =>
                        session?.log(`Open PR board refresh failed: ${error.message}`, { level: "warning" }),
                    );
                }
                const snapshot = store.snapshot();
                const open = snapshot.items.filter((item) => !item.decision).length;
                return { title: `Open PRs — ${repo}`, status: `${open} to triage`, url: entry.url };
            },
            onClose: async (ctx) => {
                const entry = servers.get(ctx.instanceId);
                if (entry) {
                    servers.delete(ctx.instanceId);
                    await entry.close();
                }
            },
        }),
    ],
});

if (!session.workspacePath) {
    throw new Error("Open PR Board requires a session workspace for persistent state. Enable infinite sessions.");
}
