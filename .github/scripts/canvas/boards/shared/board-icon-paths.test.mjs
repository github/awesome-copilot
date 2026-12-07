import assert from "node:assert/strict";
import { mkdtemp, readFile, rm, stat } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import vm from "node:vm";
import { test } from "node:test";

const boards = [
    "duplicate-review-board",
    "external-plugin-rereview-board",
    "external-plugin-review-board",
    "open-pr-board",
    "resource-staleness-board",
];

for (const id of boards) {
    test(`${id} registers an existing entrypoint-relative PNG icon at startup`, async (t) => {
        const workspacePath = await mkdtemp(path.join(os.tmpdir(), "board-icon-paths-"));
        t.after(() => rm(workspacePath, { recursive: true, force: true }));
        const context = vm.createContext({ setTimeout });
        let canvas;
        const sdk = {
            createCanvas: (definition) => definition,
            joinSession: async ({ canvases }) => {
                [canvas] = canvases;
                assert.equal(typeof canvas.icon, "string");
                assert.ok(canvas.icon.length > 0);
                assert.equal(path.posix.isAbsolute(canvas.icon), false);
                assert.equal(path.win32.isAbsolute(canvas.icon), false);
                assert.equal(canvas.icon.split(/[\\/]/).includes(".."), false);
                assert.equal(/^[a-z][a-z0-9+.-]*:/i.test(canvas.icon), false);
                return { workspacePath, log() {}, send: async () => {} };
            },
            CanvasError: class CanvasError extends Error {
                constructor(code, message) { super(message); this.code = code; }
            },
        };
        const url = new URL(`../../../../extensions/${id}/extension.mjs`, import.meta.url);
        const module = new vm.SourceTextModule(await readFile(url, "utf8"), {
            context,
            initializeImportMeta: (meta) => { meta.url = url.href; },
        });
        await module.link(async (specifier) => {
            const target = specifier.startsWith(".") ? new URL(specifier, url).href : specifier;
            const exports = specifier === "@github/copilot-sdk/extension"
                ? sdk
                : specifier.endsWith(".json")
                    ? await import(target, { with: { type: "json" } })
                    : await import(target);
            return new vm.SyntheticModule(Object.keys(exports), function () {
                for (const [name, value] of Object.entries(exports)) this.setExport(name, value);
            }, { context });
        });
        await module.evaluate();
        assert.equal(canvas.id, id);
        const iconUrl = new URL(canvas.icon, url);
        assert.equal((await stat(iconUrl)).isFile(), true);
        const icon = await readFile(iconUrl);
        assert.deepEqual(icon.subarray(0, 8), Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]));
    });
}
