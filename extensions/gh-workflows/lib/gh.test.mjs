import assert from "node:assert/strict";
import test from "node:test";
import { writeFile } from "node:fs/promises";
import { dispatch, mapLimit, readWorkflowDefinitions, run, runReports, selectDispatchedRun } from "./gh.mjs";

const workflowRun = (databaseId, headBranch = "main", event = "workflow_dispatch", createdAt = "2026-01-01T00:00:00Z") =>
    ({ databaseId, headBranch, event, createdAt });

test("selects only a newly created workflow_dispatch run on the target ref", () => {
    const before = new Set(["1", "2"]);
    const target = workflowRun("3");
    const selected = selectDispatchedRun([
        workflowRun("1"),
        target,
        workflowRun("4", "feature"),
    ], { before, ref: "main", since: Date.parse("2026-01-01T00:00:00Z") });
    assert.equal(selected.run, target);
    assert.equal(selected.ambiguous, false);
});

test("does not attribute an old or concurrent ambiguous dispatch", () => {
    const since = Date.parse("2026-01-01T00:00:01Z");
    const old = workflowRun("2", "main", "workflow_dispatch", "2025-12-31T23:59:00Z");
    assert.equal(selectDispatchedRun([old], { before: new Set(["1"]), ref: "main", since }).run, null);

    const ambiguous = selectDispatchedRun([
        workflowRun("2", "main"),
        workflowRun("3", "main"),
    ], { before: new Set(["1"]), ref: "main", since: Date.parse("2025-12-31T23:59:59Z") });
    assert.equal(ambiguous.run, null);
    assert.equal(ambiguous.ambiguous, true);
});

test("limits mapper concurrency while preserving result order", async () => {
    let active = 0;
    let maximum = 0;
    const results = await mapLimit(Array.from({ length: 20 }, (_, index) => index), 4, async (value) => {
        active++;
        maximum = Math.max(maximum, active);
        await new Promise((resolve) => setTimeout(resolve, value % 3));
        active--;
        return value * 2;
    });
    assert.equal(maximum, 4);
    assert.deepEqual(results, Array.from({ length: 20 }, (_, index) => index * 2));
});

test("runReports uses the executor and keys cache entries by run attempt", async () => {
    const attempts = [1, 2];
    let downloads = 0;
    const emptyZip = Buffer.alloc(22);
    emptyZip.writeUInt32LE(0x06054b50, 0);
    const executedArgs = [];
    for (const attempt of attempts) {
        const result = await runReports(
            { nameWithOwner: `owner/repo-${Date.now()}`, hostname: "ghe.example.com", root: process.cwd() },
            42,
            {
                getRun: async () => ({ status: "completed", attempt }),
                listArtifacts: async () => [{ id: attempt, name: `artifact-${attempt}`, size: emptyZip.length, expired: false }],
                execute: async (_command, args) => {
                    downloads++;
                    executedArgs.push(args);
                    const output = args[args.indexOf("--output") + 1];
                    await writeFile(output, emptyZip);
                    return "";
                },
            },
        );
        assert.deepEqual(result.reports, []);
    }
    assert.equal(downloads, 2);
    assert.ok(executedArgs.every((args) => args[1] === "--hostname" && args[2] === "ghe.example.com"));
});

test("workflow definitions reject a ref when every schema read fails", async () => {
    const workflows = [{ id: 1, path: ".github/workflows/a.yml" }, { id: 2, path: ".github/workflows/b.yml" }];
    await assert.rejects(
        readWorkflowDefinitions(workflows, "feature/", async () => { throw new Error("ref not found"); }),
        /Could not read workflow definitions for ref feature\//,
    );
});

test("workflow definitions preserve partial reads for valid refs", async () => {
    const workflows = [{ id: 1, path: "a.yml" }, { id: 2, path: "b.yml" }];
    const result = await readWorkflowDefinitions(workflows, "main", async (workflow) => {
        if (workflow.id === 2) throw new Error("not present on this ref");
        return "on:\n  workflow_dispatch:";
    });
    assert.equal(result[0].dispatchable, true);
    assert.equal(result[1].dispatchable, false);
});

test("run forwards command input over standard input", async () => {
    const output = await run(
        process.execPath,
        ["-e", "let data=''; process.stdin.on('data', chunk => data += chunk); process.stdin.on('end', () => process.stdout.write(data));"],
        process.cwd(),
        { stdin: "sensitive-value" },
    );
    assert.equal(output, "sensitive-value");
});

test("dispatch sends raw inputs as JSON over stdin instead of argv", async () => {
    let invocation;
    await dispatch(
        { nameWithOwner: "owner/repo", hostname: "ghe.example.com", defaultBranch: "main", root: process.cwd() },
        {
            workflowId: 123,
            ref: "feature/test",
            inputs: {
                token: "sensitive-value",
                dryRun: true,
                count: 7,
                empty: "",
                absent: null,
            },
        },
        {
            execute: async (command, args, cwd, options) => {
                invocation = { command, args, cwd, options };
            },
        },
    );
    assert.equal(invocation.command, "gh");
    assert.deepEqual(invocation.args, [
        "workflow", "run", "123", "-R", "ghe.example.com/owner/repo", "--ref", "feature/test", "--json",
    ]);
    assert.equal(invocation.args.some((value) => value.includes("sensitive-value")), false);
    assert.equal(invocation.args.includes("-f"), false);
    assert.equal(invocation.args.includes("--field"), false);
    assert.deepEqual(JSON.parse(invocation.options.stdin), {
        token: "sensitive-value",
        dryRun: "true",
        count: "7",
    });
});
