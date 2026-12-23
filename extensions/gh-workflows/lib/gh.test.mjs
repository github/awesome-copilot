import assert from "node:assert/strict";
import test from "node:test";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { dispatch, dispatchedRunFromOutput, encodePathSegments, mapLimit, readWorkflowDefinitions, run, runReports, runToFile, validateRepo, validateRunId } from "./gh.mjs";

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
                download: async (_command, args, _cwd, output) => {
                    downloads++;
                    executedArgs.push(args);
                    await writeFile(output, emptyZip);
                },
            },
        );
        assert.deepEqual(result.reports, []);
    }
    assert.equal(downloads, 2);
    assert.ok(executedArgs.every((args) => args[1] === "--hostname" && args[2] === "ghe.example.com"));
    assert.ok(executedArgs.every((args) => !args.includes("--output")));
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

test("runToFile streams binary stdout without decoding it as text", async () => {
    const dir = await mkdtemp(join(tmpdir(), "ghwf-binary-"));
    const output = join(dir, "artifact.zip");
    try {
        const bytes = Buffer.from([0x00, 0xff, 0x80, 0x41, 0x0a]);
        await runToFile(
            process.execPath,
            ["-e", "process.stdout.write(Buffer.from([0,255,128,65,10]))"],
            process.cwd(),
            output,
        );
        assert.deepEqual(await readFile(output), bytes);
    } finally {
        await rm(dir, { recursive: true, force: true });
    }
});

test("rejects option-leading and malformed repository values", () => {
    for (const value of ["--jq=x/y", "-owner/repo", "owner", "owner/repo/extra", "owner /repo"]) {
        assert.throws(() => validateRepo(value), /owner\/repo/);
    }
    assert.equal(validateRepo("owner/repo"), "owner/repo");
});

test("validates positive decimal run IDs before shared operations", () => {
    for (const value of ["--web", "0", "-1", "1.5", "1e3", "01", "9007199254740992", ""]) {
        assert.throws(() => validateRunId(value), /positive decimal integer/);
    }
    assert.equal(validateRunId(123), "123");
    assert.equal(validateRunId("456"), "456");
});

test("encodes workflow path segments without encoding separators", () => {
    assert.equal(
        encodePathSegments(".github/workflows/release #1?.yml"),
        ".github/workflows/release%20%231%3F.yml",
    );
});

test("dispatch returns only authoritative run identity from command output", async () => {
    const contexts = [
        ["Created https://github.example/owner/repo/actions/runs/123\n", { databaseId: 123, url: "https://github.example/owner/repo/actions/runs/123" }],
        ['{"databaseId":456,"number":78,"url":"https://github.example/owner/repo/actions/runs/456"}', {
            databaseId: 456,
            number: 78,
            url: "https://github.example/owner/repo/actions/runs/456",
        }],
        ["✓ Created workflow_dispatch event", null],
    ];
    for (const [output, expected] of contexts) assert.deepEqual(dispatchedRunFromOutput(output), expected);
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
                return "Created https://ghe.example.com/owner/repo/actions/runs/999";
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
        empty: "",
    });
});

test("report loading rejects invalid run IDs before fetching run metadata", async () => {
    let metadataRead = false;
    await assert.rejects(
        runReports(
            { nameWithOwner: "owner/repo", hostname: "github.com", root: process.cwd() },
            "--web",
            {
                getRun: async () => { metadataRead = true; return { status: "completed", attempt: 1 }; },
            },
        ),
        /positive decimal integer/,
    );
    assert.equal(metadataRead, false);
});

test("artifact download failures propagate instead of becoming cached empty reports", async () => {
    const ctx = { nameWithOwner: `owner/failing-${Date.now()}`, hostname: "github.com", root: process.cwd() };
    let downloads = 0;
    const options = {
        getRun: async () => ({ status: "completed", attempt: 1 }),
        listArtifacts: async () => [{ id: 1, name: "report", size: 10, expired: false }],
        download: async () => {
            downloads++;
            throw new Error("download failed");
        },
    };
    await assert.rejects(runReports(ctx, 1, options), /download failed/);
    await assert.rejects(runReports(ctx, 1, options), /download failed/);
    assert.equal(downloads, 2);
});

test("replacing a cached report debits the previous byte count", async () => {
    const ctx = { nameWithOwner: `owner/cache-${Date.now()}`, hostname: "github.com", root: process.cwd() };
    const reads = new Map();
    const large = "x".repeat(900_000);
    const load = async (runId) => {
        const key = String(runId);
        const count = (reads.get(key) || 0) + 1;
        reads.set(key, count);
        return [{ id: key, name: large, size: 0, expired: true }];
    };
    const options = {
        getRun: async () => ({ status: "completed", attempt: 1 }),
        listArtifacts: async (context, runId) => load(runId),
        download: async () => { throw new Error("expired artifacts must not download"); },
    };
    await Promise.all([runReports(ctx, 101, options), runReports(ctx, 101, options)]);
    assert.equal(reads.get("101"), 2);
    await runReports(ctx, 102, options);
    await runReports(ctx, 101, options);
    assert.equal(reads.get("101"), 2, "the replaced entry should not consume the cache byte budget twice");
});
