// Fixed manifest parse worker. Receives manifest bytes (transferred,
// not copied), returns only the sanitized projection and, when asked, the
// relationships derived from it. Raw YAML never leaves this thread, and graph
// derivation runs here too, under the same timeout and memory allowance, so a
// dense graph can never block the extension's main thread. Protocol: see
// worker-jobs.mjs.

import { parentPort } from "node:worker_threads";
import { parseManifest } from "./manifests.mjs";
import { buildEdges } from "./graph.mjs";

parentPort.on("message", ({ id, payload: { bytes, options, graph } }) => {
    try {
        const result = parseManifest(new Uint8Array(bytes), options);
        if (graph) {
            const { renderId, chart, limits } = graph;
            const derived = buildEdges({ renderId, provenance: { chart }, resources: result.resources }, limits);
            if (derived.fatal) {
                parentPort.postMessage({ id, ok: false, error: { code: derived.fatal.code, message: derived.fatal.message } });
                return;
            }
            result.graph = { edges: derived.edges, diagnostics: derived.diagnostics };
        }
        parentPort.postMessage({ id, ok: true, result });
    } catch (err) {
        // Only coded failures carry a message; anything else is replaced by a fixed one.
        const coded = typeof err?.code === "string" && Array.isArray(err?.diagnostics);
        parentPort.postMessage({
            id,
            ok: false,
            error: coded
                ? { code: err.code, message: err.message, diagnostics: err.diagnostics }
                : { code: err instanceof RangeError ? "LIMIT_EXCEEDED" : "YAML_PARSE_FAILED",
                    message: err instanceof RangeError
                        ? "The manifest is nested too deeply to process."
                        : "The manifest could not be processed." },
        });
    }
});
