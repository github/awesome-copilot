import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import vm from "node:vm";
import { test } from "node:test";
import Ajv from "ajv";
import * as decisions from "../../../../extensions/open-pr-board/lib/decisions.mjs";
import * as github from "../../../../extensions/open-pr-board/lib/github.mjs";

const repo = "example/repo";
const target = (number = 1) => ({ number, headRefOid: "first", comment: `Feedback ${number}` });
const actions = { close_pr: "close", submit_feedback: "comment", request_changes: "request-changes", approve_and_auto_merge: "approve" };

async function fixture(t) {
    const workspacePath = await mkdtemp(path.join(os.tmpdir(), "board-actions-"));
    t.after(() => rm(workspacePath, { recursive: true, force: true }));
    const calls = [];
    const pulls = new Map([1, 2, 3].map((number) => [number, {
        number, node_id: `PR_${number}`, state: "open", head: { sha: "first" },
    }]));
    let onWrite = () => {};
    let error = null;
    const runner = async (args, options) => {
        calls.push({ args, options });
        const match = args[1]?.match(/pulls\/(\d+)$/);
        if (match) return JSON.stringify(pulls.get(Number(match[1])));
        if (error) throw error;
        onWrite(args);
        if (args[1] === "graphql") return JSON.stringify({ data: {
            node: { state: "OPEN", headRefOid: "first", autoMergeRequest: { enabledAt: "now" } },
        } });
        return "";
    };
    const fake = {
        ...github,
        listOpenPullRequests: async () => [...pulls.values()].filter((pr) => pr.state === "open").map((pr) => ({
            number: pr.number, title: "Example", url: `https://github.com/${repo}/pull/${pr.number}`,
            headRefOid: pr.head.sha, labels: [],
        })),
        closePullRequest: (r, n, input) => github.closePullRequest(r, n, input, runner),
        submitPullRequestReview: (r, n, input) => github.submitPullRequestReview(r, n, input, runner),
        approveAndEnableAutoMerge: (r, n, input) => github.approveAndEnableAutoMerge(r, n, input, runner),
    };
    let canvas, routes;
    const prompts = [];
    const entryUrl = new URL("../../../../extensions/open-pr-board/extension.mjs", import.meta.url);
    const context = vm.createContext({ setTimeout });
    const module = new vm.SourceTextModule(await readFile(entryUrl, "utf8"), {
        context, initializeImportMeta: (meta) => { meta.url = entryUrl.href; },
    });
    await module.link(async (specifier) => {
        const url = specifier.startsWith(".") ? new URL(specifier, entryUrl).href : specifier;
        const exports = specifier === "@github/copilot-sdk/extension" ? {
            CanvasError: class extends Error { constructor(code, message) { super(message); this.code = code; } },
            createCanvas: (value) => value,
            joinSession: async ({ canvases }) => { [canvas] = canvases; return { workspacePath, log() {}, send: async ({ prompt }) => prompts.push(prompt) }; },
        } : specifier === "./lib/github.mjs" ? fake
            : specifier === "./lib/decisions.mjs" ? {
                ...decisions, applyConfirmedDecisions: (args) => decisions.applyConfirmedDecisions({ ...args, github: fake }),
            } : specifier === "./lib/server.mjs" ? {
                startBoardServer: async (options) => { routes = options.api.routes; return { url: "https://example.test", close: async () => {} }; },
                expectedError: (message) => new Error(message),
            } : specifier.endsWith(".json") ? await import(url, { with: { type: "json" } }) : await import(url);
        return new vm.SyntheticModule(Object.keys(exports), function () {
            for (const [key, value] of Object.entries(exports)) this.setExport(key, value);
        }, { context });
    });
    await module.evaluate();
    await canvas.open({ instanceId: "test", input: { repo } });
    const invoke = (name, input = {}) => canvas.actions.find((action) => action.name === name).handler({ instanceId: "test", input });
    await invoke("refresh");
    return { invoke, calls, pulls, canvas, routes, prompts, setError: (value) => { error = value; }, onWrite: (fn) => { onWrite = fn; } };
}

test("column re-review rejects moved or changed cards and queues guided reviews with tokens", async (t) => {
    const f = await fixture(t);
    await f.invoke("move_item", { number: 1, column: "approve", headRefOid: "first" });
    const run = (body) => f.routes["POST /api/rereview"]({ body });
    await assert.rejects(run({ number: 1, column: "close", headRefOid: "first", guidance: "Check fit" }), /moved or changed/);
    await assert.rejects(run({ number: 1, column: "approve", headRefOid: "old", guidance: "Check fit" }), /moved or changed/);
    await assert.rejects(run({ number: 1, column: "approve", headRefOid: "first" }), /new evidence or maintainer direction/);
    assert.equal(f.prompts.length, 0);
    const result = await run({ number: 1, column: "approve", headRefOid: "first", guidance: "Check fit" });
    assert.deepEqual(Array.from(result.queued), [1]);
    assert.match(f.prompts[0], /Maintainer guidance for this re-review/);
    const board = await f.invoke("get_board");
    const queued = board.items.find((item) => item.number === 1);
    assert.equal(queued.reviewStatus, "queued");
    await assert.rejects(run({ number: 1, column: "approve", headRefOid: "first", guidance: "Check fit" }), /already queued/);
    assert.equal(f.calls.length, 0);
});

for (const [name, kind] of Object.entries(actions)) {
    test(`${name} registered action performs individual and scoped bulk writes`, async (t) => {
        const f = await fixture(t);
        const schema = f.canvas.actions.find((a) => a.name === name).inputSchema;
        assert.deepEqual(Array.from(schema.required), ["repo", "confirmed", "items"]);
        assert.equal(schema.properties.confirmed.const, true);
        const result = await f.invoke(name, { repo, confirmed: true, items: [target(1), target(2)] });
        assert.equal(result.results.length, 2);
        assert.ok(result.results.every((r) => r.posted && r.kind === kind));
        const mergeCalls = f.calls.filter(({ args }) => args[1] === "merge");
        assert.equal(mergeCalls.length, kind === "approve" ? 2 : 0);
        for (const { args } of mergeCalls) {
            assert.deepEqual(args.slice(3), ["-R", repo, "--auto", "--merge", "--match-head-commit", "first"]);
        }
        for (const number of [1, 2]) {
            if (kind === "close") {
                assert.ok(f.calls.some(({ args, options }) => args[1] === "comment" && args[2] === String(number) && options.input === `Feedback ${number}`));
            } else {
                const review = f.calls.find(({ args }) => args[1] === `repos/${repo}/pulls/${number}/reviews`);
                assert.deepEqual(JSON.parse(review.options.input), {
                    event: kind === "approve" ? "APPROVE" : kind === "comment" ? "COMMENT" : "REQUEST_CHANGES",
                    commit_id: "first", body: `Feedback ${number}`,
                });
            }
        }
        const single = await f.invoke(name, { repo, confirmed: true, items: [target(3)] });
        assert.equal(single.results[0].posted, true);
    });

    test(`${name} denies absent confirmation, conflicting repo and invalid batch before writing`, async (t) => {
        const f = await fixture(t);
        for (const input of [
            { repo, items: [target()] }, { repo, confirmed: false, items: [target()] },
            { repo: "other/repo", confirmed: true, items: [target()] },
            { confirmed: true, items: [target()] },
            { repo, confirmed: true, items: [target(), target()] },
            { repo, confirmed: true, items: [{ ...target(), headRefOid: "" }] },
        ]) await assert.rejects(f.invoke(name, input));
        assert.equal(f.calls.length, 0);
    });

    test("all four action schemas validate explicit targets and reject unsafe inputs", async () => {
        const manifest = JSON.parse(await readFile(new URL("../../../../extensions/open-pr-board/extension.json", import.meta.url), "utf8"));
        const ajv = new Ajv();
        for (const name of Object.keys(actions)) {
            const validate = ajv.compile(manifest.canvases[0].actions.find((a) => a.name === name).inputSchema);
            assert.equal(validate({ repo, confirmed: true, items: [target()] }), true);
            for (const input of [
                { repo, confirmed: false, items: [target()] },
                { repo, confirmed: true, items: [] },
                { repo, confirmed: true, items: [{ ...target(), number: -1 }] },
                { repo, confirmed: true, items: [{ ...target(), unexpected: "ignored?" }] },
                { confirmed: true, items: [target()] },
            ]) assert.equal(validate(input), false, `${name} must reject ${JSON.stringify(input)}`);
        }
    });

    test("close reports a posted close with a failed closing comment without retrying", async (t) => {
        const f = await fixture(t);
        f.onWrite((args) => {
            if (args[1] === "close") f.setError(new Error("Closing comment denied"));
        });
        const result = await f.invoke("close_pr", { repo, confirmed: true, items: [target()] });
        assert.equal(result.results[0].status, "closed");
        assert.match(result.results[0].warning, /closed.*comment.*denied/);
        assert.equal(f.calls.filter(({ args }) => args[1] === "close").length, 1);
        assert.equal(f.calls.filter(({ args }) => args[1] === "comment").length, 1);
    });

    test(`${name} handles stale, closed, merged and denied targets without retrying`, async (t) => {
        const f = await fixture(t);
        for (const change of [{ head: { sha: "new" } }, { state: "closed" }, { merged: true }]) {
            Object.assign(f.pulls.get(1), { state: "open", head: { sha: "first" }, merged: false }, change);
            const result = await f.invoke(name, { repo, confirmed: true, items: [target()] });
            assert.equal(result.results[0].status, "failed");
            assert.match(result.results[0].error, /changed|no longer/);
        }
        assert.equal(f.calls.some(({ args }) => args.includes("POST") || args[0] === "pr"), false);
        Object.assign(f.pulls.get(1), { state: "open", head: { sha: "first" }, merged: false });
        f.setError(new Error("HTTP 403 denied"));
        const result = await f.invoke(name, { repo, confirmed: true, items: [target()] });
        assert.match(result.results[0].error, /denied/);
        assert.equal(f.calls.filter(({ args }) => args.includes("POST") || args[0] === "pr").length, 1);
    });
}

test("batch snapshots inputs, continues after an individual failure, and never adds other cards", async (t) => {
    const f = await fixture(t);
    const items = [target(1), target(2)];
    f.pulls.get(1).state = "closed";
    f.onWrite(() => { items.push(target(3)); items[1].comment = "Changed after dispatch"; });
    const result = await f.invoke("submit_feedback", { repo, confirmed: true, items });
    assert.equal(result.results[0].status, "failed");
    assert.equal(result.results[1].posted, true);
    assert.equal(result.results.length, 2);
    assert.equal(f.calls.some(({ args }) => args[1]?.includes("/pulls/3")), false);
    const review = f.calls.find(({ args }) => args[1]?.endsWith("/reviews"));
    assert.equal(JSON.parse(review.options.input).body, "Feedback 2");
});

test("an approve bucket is not confirmation and a confirmed action cannot repeat an actioned PR", async (t) => {
    const f = await fixture(t);
    await f.invoke("move_item", { number: 1, column: "approve", headRefOid: "first" });
    await assert.rejects(f.invoke("approve_and_auto_merge", { repo, items: [target()] }), /confirmation/);
    assert.equal(f.calls.length, 0);
    await f.invoke("approve_and_auto_merge", { repo, confirmed: true, items: [target()] });
    const count = f.calls.length;
    const again = await f.invoke("approve_and_auto_merge", { repo, confirmed: true, items: [target()] });
    assert.match(again.results[0].error, /already actioned/);
    assert.equal(f.calls.length, count);
});

test("feedback actions deny empty or oversized text before any write", async (t) => {
    const f = await fixture(t);
    for (const name of ["submit_feedback", "request_changes"]) {
        for (const comment of ["", " ", "x".repeat(60001)]) {
            await assert.rejects(f.invoke(name, { repo, confirmed: true, items: [{ ...target(), comment }] }), /comment/);
        }
    }
    assert.equal(f.calls.length, 0);
});

test("concurrent callable actions share the existing per-PR lock", async (t) => {
    const f = await fixture(t);
    let competing;
    f.onWrite(() => {
        if (!competing) competing = f.invoke("request_changes", { repo, confirmed: true, items: [target()] });
    });
    const first = await f.invoke("submit_feedback", { repo, confirmed: true, items: [target()] });
    const second = await competing;
    assert.equal(first.results[0].posted, true);
    assert.match(second.results[0].error, /in progress/);
    assert.equal(f.calls.filter(({ args }) => args.includes("POST")).length, 1);
});

test("queued targets are denied without publishing", async (t) => {
    const f = await fixture(t);
    await f.invoke("start_review", { numbers: [1] });
    const result = await f.invoke("close_pr", { repo, confirmed: true, items: [target()] });
    assert.match(result.results[0].error, /queued/);
    assert.equal(f.calls.length, 0);
});

test("merge request failure reports the successful approval without retry or fallback", async (t) => {
    const f = await fixture(t);
    f.onWrite((args) => {
        if (args[1]?.endsWith("/reviews")) f.setError(new Error("Auto-merge denied"));
    });
    const result = await f.invoke("approve_and_auto_merge", { repo, confirmed: true, items: [target()] });
    assert.equal(result.results[0].status, "approval-submitted");
    assert.equal(result.results[0].posted, true);
    assert.match(result.results[0].warning, /Auto-merge denied/);
    assert.equal(f.calls.filter(({ args }) => args.includes("POST")).length, 1);
    assert.equal(f.calls.filter(({ args }) => args[1] === "graphql").length, 0);
    assert.equal(f.calls.filter(({ args }) => args[1] === "merge").length, 1);
    assert.equal(f.calls.some(({ args }) => args.includes("--admin")), false);
});

test("unconfirmed auto-merge response is a partial outcome, not success", async () => {
    const calls = [];
    const result = await github.approveAndEnableAutoMerge(repo, 1, { headRefOid: "first" }, async (args) => {
        calls.push(args);
        if (args[1] === `repos/${repo}/pulls/1`) return JSON.stringify({ node_id: "PR_1", state: "open", head: { sha: "first" } });
        if (args[1] === "graphql") return JSON.stringify({ data: {} });
        return "";
    });
    assert.equal(result.status, "approval-submitted");
    assert.match(result.warning, /not confirmed.*Check GitHub before retrying/);
    assert.equal(calls.filter((args) => args[1] === "graphql").length, 1);
    assert.equal(calls.filter((args) => args[1] === "merge").length, 1);
});

for (const [status, state] of [
    ["merged", { state: "MERGED", mergedAt: "now" }],
    ["auto-merge-enabled", { state: "OPEN", autoMergeRequest: { enabledAt: "now" } }],
    ["merge-queued", { state: "OPEN", isInMergeQueue: true }],
]) {
    test(`merge when ready confirms ${status} at the reviewed head`, async () => {
        const calls = [];
        const result = await github.approveAndEnableAutoMerge(repo, 1, { headRefOid: "first" }, async (args, options) => {
            calls.push({ args, options });
            if (args[1] === `repos/${repo}/pulls/1`) {
                return JSON.stringify({ node_id: "PR_1", state: "open", head: { sha: "first" } });
            }
            if (args[1] === "graphql") {
                assert.match(JSON.parse(options.input).query, /^query/);
                return JSON.stringify({ data: { node: { headRefOid: "first", ...state } } });
            }
            return "";
        });
        assert.equal(result.status, status);
        assert.deepEqual(calls.find(({ args }) => args[1] === "merge").args,
            ["pr", "merge", "1", "-R", repo, "--auto", "--merge", "--match-head-commit", "first"]);
        assert.equal(calls.filter(({ args }) => args[1] === "merge").length, 1);
        assert.equal(calls.some(({ args }) => args.includes("--admin") || args.includes("--delete-branch")), false);
    });
}

for (const state of [
    { state: "OPEN", headRefOid: "first" },
    { state: "CLOSED", headRefOid: "first", autoMergeRequest: { enabledAt: "now" } },
    { state: "MERGED", headRefOid: "changed", mergedAt: "now" },
    { state: "OPEN", headRefOid: "changed", autoMergeRequest: { enabledAt: "now" } },
]) {
    test(`unconfirmed or changed merge outcome is not success: ${JSON.stringify(state)}`, async () => {
        let merges = 0;
        const result = await github.approveAndEnableAutoMerge(repo, 1, { headRefOid: "first" }, async (args) => {
            if (args[1] === `repos/${repo}/pulls/1`) {
                return JSON.stringify({ node_id: "PR_1", state: "open", head: { sha: "first" } });
            }
            if (args[1] === "merge") merges++;
            if (args[1] === "graphql") return JSON.stringify({ data: { node: state } });
            return "";
        });
        assert.equal(result.status, "approval-submitted");
        assert.match(result.warning, /not confirmed.*Check GitHub before retrying/);
        assert.equal(merges, 1);
    });
}

for (const message of ["Pull request is in unstable status", "Required status check failed", "Head commit changed", "network timeout"]) {
    test(`merge errors never trigger another write: ${message}`, async () => {
        let merges = 0;
        const result = await github.approveAndEnableAutoMerge(repo, 1, { headRefOid: "first" }, async (args) => {
            if (args[1] === `repos/${repo}/pulls/1`) {
                return JSON.stringify({ node_id: "PR_1", state: "open", head: { sha: "first" } });
            }
            if (args[1] === "merge") {
                merges++;
                throw new Error(message);
            }
            assert.notEqual(args[1], "graphql");
            return "";
        });
        assert.equal(result.status, "approval-submitted");
        assert.ok(result.warning.includes(message));
        assert.equal(merges, 1);
    });
}
