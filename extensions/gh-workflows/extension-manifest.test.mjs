import assert from "node:assert/strict";
import test from "node:test";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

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
    for (const name of ["get_run", "get_run_summary", "get_failed_log", "cancel_run", "rerun"]) {
        assert.deepEqual(canvas.actions.find((action) => action.name === name).inputSchema.properties.runId, {
            type: ["integer", "string"],
            minimum: 1,
            pattern: "(?:^)[1-9][0-9]*$",
        });
    }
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

test("port fallback drops the previous token before reauth can be accepted", () => {
    assert.match(entrypoint, /const reusedPort = await startServer\(entry, session, saved\?\.port \|\| 0\)/);
    assert.match(entrypoint, /if \(!reusedPort\) entry\.previousToken = null/);
    assert.match(entrypoint, /if \(!entry\.previousToken \|\| req\.headers\["x-canvas-token"\] !== entry\.previousToken\)/);
});

test("HTTP body parsing preserves UTF-8 characters split across chunks", async () => {
    const start = entrypoint.indexOf("async function readBody");
    const end = entrypoint.indexOf("\n}\n\nfunction makeHandler", start) + 2;
    const source = entrypoint.slice(start, end);
    const readBody = vm.runInNewContext(`${source}\nreadBody`, { Buffer });
    const bytes = Buffer.from(JSON.stringify({ ref: "feature/résumé" }), "utf8");
    const split = bytes.indexOf(Buffer.from("é"));
    const request = {
        async *[Symbol.asyncIterator]() {
            yield bytes.subarray(0, split + 1);
            yield bytes.subarray(split + 1);
        },
    };
    assert.deepEqual(JSON.parse(JSON.stringify(await readBody(request))), { ref: "feature/résumé" });
});

test("HTTP run routes and diagnose prompts share run ID validation", () => {
    assert.match(entrypoint, /const id = gh\.validateRunId\(p\[1\]\)/);
    assert.match(entrypoint, /get_run: async \(ctx\) => gh\.getRun/);
    assert.match(entrypoint, /cancel_run: async \(ctx\) => \{/);
});

test("dispatch attribution never falls back to an arbitrary concurrent run", () => {
    assert.match(entrypoint, /const attributed = await gh\.dispatch/);
    assert.doesNotMatch(entrypoint, /selectDispatchedRun|listRuns\(ctx, \{ workflowId, limit: 20 \}\)/);
});

test("preference keys namespace repositories by GitHub hostname", () => {
    assert.match(entrypoint, /\$\{ctx\.hostname\}\/\$\{ctx\.nameWithOwner\}#\$\{wf\}/);
});
