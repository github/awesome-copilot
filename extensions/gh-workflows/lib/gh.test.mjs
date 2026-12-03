import assert from "node:assert/strict";
import test from "node:test";
import { selectDispatchedRun } from "./gh.mjs";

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
