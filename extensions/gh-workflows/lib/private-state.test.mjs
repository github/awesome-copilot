import assert from "node:assert/strict";
import test from "node:test";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { mkdtemp, readdir, readFile, rm, stat } from "node:fs/promises";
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

