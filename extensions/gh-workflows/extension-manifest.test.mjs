import assert from "node:assert/strict";
import test from "node:test";
import { readFile } from "node:fs/promises";

const manifest = JSON.parse(await readFile(new URL("./extension.json", import.meta.url), "utf8"));
const entrypoint = await readFile(new URL("./extension.mjs", import.meta.url), "utf8");

test("declares one canonical module-initialized workflow canvas", () => {
    assert.equal(manifest.schemaVersion, 1);
    assert.equal(manifest.initialization, "module");
    assert.equal(manifest.canvases.length, 1);
    assert.deepEqual(
        {
            id: manifest.canvases[0].id,
            displayName: manifest.canvases[0].displayName,
            description: manifest.canvases[0].description,
        },
        {
            id: "gh-workflows",
            displayName: "GitHub Workflows",
            description: "Browse, run, and monitor the current repository's GitHub Actions workflows with auto-generated dispatch forms.",
        },
    );
});

test("runtime action handlers cover every declared action exactly once", () => {
    const names = manifest.canvases[0].actions.map((action) => action.name);
    assert.deepEqual(names, [
        "list_workflows",
        "list_runs",
        "run_workflow",
        "get_run",
        "get_run_summary",
        "get_failed_log",
        "cancel_run",
        "rerun",
    ]);
    for (const name of names) {
        assert.match(entrypoint, new RegExp(`^\\s*${name}: async \\(ctx\\) =>|^\\s*${name}: async \\(ctx\\) => \\{`, "m"));
    }
    assert.match(entrypoint, /canvasDeclaration\.actions\.map/);
    assert.match(entrypoint, /No handler registered for declared canvas action/);
});

test("declared schemas preserve the runtime canvas contract", () => {
    const canvas = manifest.canvases[0];
    assert.equal(canvas.inputSchema.properties.repo.pattern, "(?:^)[^/\\s-][^/\\s]*/[^/\\s]+$");
    assert.deepEqual(canvas.actions.find((action) => action.name === "run_workflow").inputSchema.required, ["workflow"]);
    assert.deepEqual(
        canvas.actions.find((action) => action.name === "rerun").inputSchema.properties.failedOnly,
        { type: "boolean" },
    );
});

test("repository input pattern requires exactly one slash between non-whitespace components", () => {
    const pattern = new RegExp(manifest.canvases[0].inputSchema.properties.repo.pattern);
    for (const value of ["owner/repo", "github/awesome-copilot", "owner.name/repo-name", "owner_repo/repo.test"]) {
        assert.equal(pattern.test(value), true, `${value} should be accepted`);
    }
    for (const value of [
        "",
        "owner",
        "/repo",
        "owner/",
        "owner/repo/extra",
        "owner /repo",
        "owner/re po",
        " owner/repo",
        "owner/repo ",
        "-owner/repo",
        "--owner/repo",
    ]) {
        assert.equal(pattern.test(value), false, `${value} should be rejected`);
    }
});

test("server bindings use a fresh token for each provider lifetime", () => {
    assert.match(entrypoint, /previousToken: saved\?\.token/);
    assert.doesNotMatch(entrypoint, /token:\s*saved\?\.token/);
    assert.match(entrypoint, /saveBinding\(key, \{ port: Number\(new URL\(entry\.url\)\.port\), token: entry\.token \}\)/);
    assert.match(entrypoint, /pathname === "\/reauth"/);
});

test("dispatch attribution never falls back to an arbitrary concurrent run", () => {
    assert.match(entrypoint, /const attributed = await gh\.dispatch/);
    assert.doesNotMatch(entrypoint, /selectDispatchedRun|listRuns\(ctx, \{ workflowId, limit: 20 \}\)/);
});

test("preference keys namespace repositories by GitHub hostname", () => {
    assert.match(entrypoint, /\$\{ctx\.hostname\}\/\$\{ctx\.nameWithOwner\}#\$\{wf\}/);
});
