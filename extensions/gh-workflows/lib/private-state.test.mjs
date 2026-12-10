import assert from "node:assert/strict";
import test from "node:test";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { mkdir, mkdtemp, readdir, readFile, rm, stat, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { readPrivateJson, updatePrivateJson } from "./private-state.mjs";

const execFileAsync = promisify(execFile);
const stateModule = pathToFileURL(new URL("./private-state.mjs", import.meta.url).pathname).href;

test("serializes read-modify-write transactions across processes", { timeout: 20_000 }, async () => {
    const directory = await mkdtemp(join(tmpdir(), "ghwf-state-"));
    const path = join(directory, "state.json");
    const worker = `
        import { updatePrivateJson } from ${JSON.stringify(stateModule)};
        const path = process.argv[1];
        const key = process.argv[2];
        for (let index = 0; index < 20; index++) {
            await updatePrivateJson(path, (state) => ({ ...state, [key]: (state[key] || 0) + 1 }));
        }
    `;
    try {
        await Promise.all(
            Array.from({ length: 8 }, (_, index) =>
                execFileAsync(process.execPath, ["--input-type=module", "-e", worker, path, `worker-${index}`]),
            ),
        );
        const state = await readPrivateJson(path);
        assert.equal(Object.keys(state).length, 8);
        assert.deepEqual(new Set(Object.values(state)), new Set([20]));
        assert.equal((await stat(path)).mode & 0o777, 0o600);
        assert.equal((await readdir(directory)).filter((name) => name.includes(".tmp")).length, 0);
    } finally {
        await rm(directory, { recursive: true, force: true });
    }
});

test("atomically replaces valid JSON so concurrent readers never observe truncation", { timeout: 20_000 }, async () => {
    const directory = await mkdtemp(join(tmpdir(), "ghwf-state-read-"));
    const path = join(directory, "state.json");
    try {
        await updatePrivateJson(path, () => ({ iteration: 0 }));
        const updates = (async () => {
            for (let iteration = 1; iteration <= 100; iteration++) {
                await updatePrivateJson(path, () => ({ iteration, payload: "x".repeat(10_000) }));
            }
        })();
        for (let reads = 0; reads < 200; reads++) {
            const parsed = JSON.parse(await readFile(path, "utf8"));
            assert.equal(typeof parsed.iteration, "number");
        }
        await updates;
    } finally {
        await rm(directory, { recursive: true, force: true });
    }
});

test("creates a missing parent before acquiring the state lock", async () => {
    const directory = await mkdtemp(join(tmpdir(), "ghwf-state-fresh-"));
    const path = join(directory, "nested", "artifacts", "bindings.json");
    try {
        await updatePrivateJson(path, () => ({ session: "fresh-home" }));
        assert.deepEqual(await readPrivateJson(path), { session: "fresh-home" });
        assert.equal((await stat(path)).mode & 0o777, 0o600);
    } finally {
        await rm(directory, { recursive: true, force: true });
    }
});

test("recovers an abandoned dead-owner lock without deleting a live lock", { timeout: 20_000 }, async () => {
    const directory = await mkdtemp(join(tmpdir(), "ghwf-state-stale-"));
    const path = join(directory, "state.json");
    const lockPath = `${path}.lock`;
    try {
        await mkdir(lockPath);
        await writeFile(join(lockPath, "owner.json"), JSON.stringify({ pid: 2_000_000_000, token: "abandoned" }));
        await updatePrivateJson(path, () => ({ recovered: true }));
        assert.deepEqual(await readPrivateJson(path), { recovered: true });

        await mkdir(lockPath);
        await writeFile(join(lockPath, "owner.json"), JSON.stringify({ pid: process.pid, token: "live" }));
        const worker = `
            import { updatePrivateJson } from ${JSON.stringify(stateModule)};
            await updatePrivateJson(process.argv[1], () => ({ shouldNotRun: true }));
        `;
        const child = execFile(process.execPath, ["--input-type=module", "-e", worker, path], { timeout: 500 });
        await new Promise((resolve) => setTimeout(resolve, 150));
        assert.equal(child.exitCode, null);
        assert.deepEqual(JSON.parse(await readFile(join(lockPath, "owner.json"), "utf8")), {
            pid: process.pid,
            token: "live",
        });
        child.kill("SIGTERM");
        await rm(lockPath, { recursive: true, force: true });
    } finally {
        await rm(directory, { recursive: true, force: true });
    }
});

test("serializes simultaneous stale-lock recovery attempts", { timeout: 20_000 }, async () => {
    const directory = await mkdtemp(join(tmpdir(), "ghwf-state-stale-race-"));
    const path = join(directory, "state.json");
    const lockPath = `${path}.lock`;
    const worker = `
        import { updatePrivateJson } from ${JSON.stringify(stateModule)};
        const path = process.argv[1];
        for (let index = 0; index < 10; index++) {
            await updatePrivateJson(path, (state) => ({ count: (state.count || 0) + 1 }));
        }
    `;
    try {
        await mkdir(lockPath);
        await writeFile(join(lockPath, "owner.json"), JSON.stringify({ pid: 2_000_000_000, token: "dead" }));
        await Promise.all(
            Array.from({ length: 6 }, () =>
                execFileAsync(process.execPath, ["--input-type=module", "-e", worker, path]),
            ),
        );
        assert.deepEqual(await readPrivateJson(path), { count: 60 });
    } finally {
        await rm(directory, { recursive: true, force: true });
    }
});

