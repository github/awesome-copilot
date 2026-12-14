// Fixed render worker: runs Graphviz (Viz.js WASM) off the extension's main
// thread so a slow layout can be cancelled by terminating the worker.
// Protocol: see worker-jobs.mjs.

import { parentPort } from "node:worker_threads";
import { instance } from "@viz-js/viz";

const vizReady = instance();

parentPort.on("message", async ({ id, payload: { dot, images } }) => {
    try {
        const viz = await vizReady;
        const result = viz.render(dot, { format: "svg", images });
        if (result.status !== "success") {
            const errors = result.errors.filter((e) => e.level === "error").map((e) => e.message);
            const message = (errors.length ? errors : ["Layout failed"]).join("; ").slice(0, 300);
            parentPort.postMessage({ id, ok: false, error: { code: "LAYOUT_FAILED", message } });
            return;
        }
        parentPort.postMessage({ id, ok: true, result: { output: result.output, graphvizVersion: viz.graphvizVersion } });
    } catch (err) {
        parentPort.postMessage({ id, ok: false, error: { code: "LAYOUT_FAILED", message: String(err?.message || err).slice(0, 300) } });
    }
});
