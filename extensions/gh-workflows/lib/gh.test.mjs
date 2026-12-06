import assert from "node:assert/strict";
import test from "node:test";
import { writeFile } from "node:fs/promises";
import { mapLimit, readWorkflowDefinitions, runReports, selectDispatchedRun } from "./gh.mjs";

const run = (databaseId, headBranch = "main", event = "workflow_dispatch", createdAt = "2026-01-01T00:00:00Z") =>
    ({ databaseId, headBranch, event, createdAt });

test("selects only a newly created workflow_dispatch run on the target ref", () => {
    const before = new Set(["1", "2"]);
    const target = run("3");
    const selected = selectDispatchedRun([
        run("1"),
        target,
        run("4", "feature"),
    ], { before, ref: "main", since: Date.parse("2026-01-01T00:00:00Z") });
    assert.equal(selected.run, target);
    assert.equal(selected.ambiguous, false);
});

test("does not attribute an old or concurrent ambiguous dispatch", () => {
    const since = Date.parse("2026-01-01T00:00:01Z");
    const old = run("2", "main", "workflow_dispatch", "2025-12-31T23:59:00Z");
    assert.equal(selectDispatchedRun([old], { before: new Set(["1"]), ref: "main", since }).run, null);

    const ambiguous = selectDispatchedRun([
        run("2", "main"),
        run("3", "main"),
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
    for (const attempt of attempts) {
        const result = await runReports(
            { nameWithOwner: `owner/repo-${Date.now()}`, root: process.cwd() },
            42,
            {
                getRun: async () => ({ status: "completed", attempt }),
                listArtifacts: async () => [{ id: attempt, name: `artifact-${attempt}`, size: emptyZip.length, expired: false }],
                execute: async (_command, args) => {
                    downloads++;
                    const output = args[args.indexOf("--output") + 1];
                    await writeFile(output, emptyZip);
                    return "";
                },
            },
        );
        assert.deepEqual(result.reports, []);
    }
    assert.equal(downloads, 2);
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
