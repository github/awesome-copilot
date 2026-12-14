import * as gh from "./github.mjs";
import { expectedNotice } from "./errors.mjs";

const DECISION_KINDS = ["approve", "request-changes", "comment", "close"];
const MAX_COMMENT_LENGTH = 60000;
const decisionsInFlight = new Set();

export async function applyConfirmedDecisions({ store, repo, items, confirmed, kind, refresh, github = gh }) {
    if (confirmed !== true) throw expectedNotice("Explicit user confirmation of this action and batch scope is required.");
    if (repo?.toLowerCase() !== store.repo.toLowerCase()) throw expectedNotice("Repository does not match the open board.");
    if (!DECISION_KINDS.includes(kind)) throw new Error(`Unknown decision "${kind}".`);
    if (!Array.isArray(items) || !items.length || items.length > 100) throw expectedNotice("Select between 1 and 100 PRs.");
    const seen = new Set();
    const targets = items.map((item) => {
        if (!Number.isSafeInteger(item.number) || item.number < 1 || seen.has(item.number)) {
            throw expectedNotice("PR numbers must be positive and unique within the batch.");
        }
        seen.add(item.number);
        if (typeof item.headRefOid !== "string" || !item.headRefOid.trim()) throw expectedNotice("Every target needs its displayed commit SHA.");
        if (typeof item.comment !== "string" || item.comment.length > MAX_COMMENT_LENGTH ||
            (["comment", "request-changes"].includes(kind) && !item.comment.trim())) {
            throw expectedNotice("Supply the exact public comment for every target; feedback must not be empty.");
        }
        return { number: item.number, headRefOid: item.headRefOid, comment: item.comment };
    });
    const results = [];
    for (const target of targets) {
        try {
            const item = store.getItem(target.number);
            if (!item || item.headRefOid !== target.headRefOid) throw expectedNotice("PR changed or is no longer on the board. Refresh first.");
            if (item.reviewStatus === "queued") throw expectedNotice("PR is queued for review. Wait before actioning it.");
            results.push(await applyDecisionOnGitHub({ store, ...target, kind, refresh, github }));
        } catch (error) {
            results.push({ number: target.number, kind, status: "failed", error: error.message, handoff: error.handoff !== false });
        }
    }
    return { repo: store.repo, results };
}

function decisionError(error) {
    if (/\bHTTP 422\b/.test(error?.message ?? "")) {
        return expectedNotice(
            "GitHub rejected this action (HTTP 422). Refresh the board and check that your account can perform this action on the pull request.",
        );
    }
    return error;
}

export async function approveWorkflowOnGitHub({ store, number, runId, attempt, headRefOid, confirmed, refresh, github = gh }) {
    if (confirmed !== true) throw expectedNotice("Confirm workflow execution approval before running checks.");
    const key = `${store.repo}#${number}`;
    if (decisionsInFlight.has(key)) throw expectedNotice(`#${number} already has a GitHub action in progress.`);
    decisionsInFlight.add(key);
    try {
        const item = store.getItem(number);
        if (!item || !headRefOid || item.headRefOid !== headRefOid) {
            throw expectedNotice("PR changed or is no longer on the board. Refresh before approving workflow execution.");
        }
        if (!item.workflowApprovals?.some((run) =>
            run.id === runId && run.attempt === attempt && run.headRefOid === headRefOid)) {
            throw expectedNotice("This workflow is not awaiting supported approval on the board. Refresh first.");
        }
        const result = await github.approveWorkflowRun(store.repo, number, { runId, attempt, headRefOid });
        const warnings = [];
        try {
            await store.recordWorkflowApproval(number, { runId, attempt, headRefOid, status: result.status });
        } catch (error) {
            warnings.push(`Workflow execution was approved, but the board could not record it: ${error.message}`);
        }
        try {
            await refresh(store);
        } catch (error) {
            warnings.push(`Workflow execution was approved, but the board could not refresh: ${error.message}`);
        }
        return { number, ...result, warning: warnings.join(" ") || null, url: item.url };
    } finally {
        decisionsInFlight.delete(key);
    }
}

export async function applyDecisionOnGitHub({ store, number, kind, comment, headRefOid, refresh, github = gh }) {
    if (!DECISION_KINDS.includes(kind)) throw new Error(`Unknown decision "${kind}".`);
    const key = `${store.repo}#${number}`;
    if (decisionsInFlight.has(key)) throw expectedNotice(`#${number} already has a GitHub action in progress.`);
    decisionsInFlight.add(key);
    try {
        const item = store.getItem(number);
        if (!item) throw expectedNotice(`Pull request #${number} is not on the board. Refresh first.`);
        if (item.decision) throw expectedNotice(`#${number} was already actioned (${item.decision.kind}).`);
        const actionHeadRefOid = item.headRefOid ?? null;
        if ((kind === "comment" || kind === "request-changes") &&
            (!headRefOid || headRefOid !== actionHeadRefOid)) {
            throw expectedNotice("PR changed since it was displayed; review the current commit before submitting feedback.");
        }

        const body = String(comment ?? "").trim().slice(0, MAX_COMMENT_LENGTH);
        if ((kind === "request-changes" || kind === "comment") && !body) {
            throw expectedNotice(`A ${kind} decision needs a non-empty comment.`);
        }

        let result;
        try {
            if (kind === "approve") {
                if (!headRefOid || headRefOid !== item.headRefOid) {
                    throw expectedNotice("PR changed since it was displayed; refresh and review it again before approving.");
                }
                result = await github.approveAndEnableAutoMerge(store.repo, number, { body, headRefOid });
            } else if (kind === "close") {
                result = await github.closePullRequest(store.repo, number, { body, headRefOid: actionHeadRefOid });
            } else {
                result = await github.submitPullRequestReview(store.repo, number, { kind, body, headRefOid });
            }
        } catch (error) {
            throw decisionError(error);
        }

        const warnings = result.warning ? [result.warning] : [];
        for (const approval of result.workflowApprovals ?? []) {
            try {
                await store.recordWorkflowApproval(number, approval);
            } catch (error) {
                warnings.push(`Workflow execution was approved, but the board could not record it: ${error.message}`);
            }
        }
        try {
            await store.recordDecision(number, { kind, comment: body, status: result.status, headRefOid: actionHeadRefOid });
        } catch (error) {
            warnings.push(`GitHub was updated, but the board could not record the action: ${error.message}`);
        }
        try {
            await refresh(store);
        } catch (error) {
            warnings.push(`GitHub was updated, but the board could not refresh: ${error.message}`);
        }
        return {
            number,
            kind,
            comment: body,
            posted: true,
            status: result.status,
            warning: warnings.length ? warnings.join(" ") : null,
            url: item.url,
        };
    } finally {
        decisionsInFlight.delete(key);
    }
}
