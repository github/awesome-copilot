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

function findNullPaths(value, current = "") {
    if (value === null) return [current];
    if (Array.isArray(value)) return value.flatMap((item, index) => findNullPaths(item, `${current}[${index}]`));
    if (value && typeof value === "object") {
        return Object.entries(value).flatMap(([key, item]) => findNullPaths(item, current ? `${current}.${key}` : key));
    }
    return [];
}

function wireCanvas(definition) {
    const { open, onClose, actions, ...rest } = definition;
    assert.equal(typeof open, "function");
    assert.equal(typeof onClose, "function");
    return JSON.parse(JSON.stringify({
        ...rest,
        ...(actions ? {
            actions: actions.map(({ handler, ...action }) => {
                assert.equal(typeof handler, "function");
                return action;
            }),
        } : {}),
    }));
}

for (const id of boards) {
    test(`${id} extension.json matches live canvas registration`, async (t) => {
        const manifestUrl = new URL(`../../../../extensions/${id}/extension.json`, import.meta.url);
        const entryUrl = new URL(`../../../../extensions/${id}/extension.mjs`, import.meta.url);
        const info = await stat(manifestUrl);
        assert.ok(info.size <= 256 * 1024, `${id} extension.json exceeds 256 KiB`);

        const manifest = JSON.parse(await readFile(manifestUrl, "utf8"));
        assert.equal(manifest.schemaVersion, 1);
        assert.equal(manifest.initialization, "module");
        assert.equal(Array.isArray(manifest.canvases), true);
        assert.equal(manifest.canvases.length, 1);
        assert.deepEqual(findNullPaths(manifest), []);

        const workspacePath = await mkdtemp(path.join(os.tmpdir(), "board-manifests-"));
        t.after(() => rm(workspacePath, { recursive: true, force: true }));
        const context = vm.createContext({ setTimeout });
        let registered = [];
        const sdk = {
            createCanvas: (definition) => definition,
            joinSession: async ({ canvases }) => {
                registered = canvases;
                return { workspacePath, log() {}, send: async () => {} };
            },
            CanvasError: class CanvasError extends Error {
                constructor(code, message) { super(message); this.code = code; }
            },
        };
        const module = new vm.SourceTextModule(await readFile(entryUrl, "utf8"), {
            context,
            initializeImportMeta: (meta) => { meta.url = entryUrl.href; },
        });
        await module.link(async (specifier) => {
            const target = specifier.startsWith(".") ? new URL(specifier, entryUrl).href : specifier;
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

        assert.equal(registered.length, 1);
        assert.deepEqual(wireCanvas(registered[0]), manifest.canvases[0]);
    });
}
