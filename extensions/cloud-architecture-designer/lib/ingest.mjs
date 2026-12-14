// Submission ingestion: contract path in, retained snapshot out.
//
//   1. resolve contractPath inside the workspace and read it (64 KiB ceiling)
//   2. validate the contract strictly
//   3. resolve manifestPath relative to the contract's directory, read it once (10 MiB ceiling)
//   4. parse and project those bytes, and derive relationships (graph.mjs)
//      under an opaque render ID, in a worker (15 s ceiling, bounded memory)
//   5. assign receivedAt
//
// The caller (CanvasInstance) lays out the diagram next and installs the
// snapshot only if that succeeds too.
//
// The snapshot holds only the sanitized projection, so the contract and
// manifest files may be deleted after a successful submission.

import { randomBytes } from "node:crypto";
import { dirname } from "node:path";
import { WorkerJobs } from "./worker-jobs.mjs";
import { parseContract } from "./contract.mjs";
import { displayPath, readWorkspaceFile, realWorkspaceRoot, resolveRelative } from "./paths.mjs";
import { DEFAULT_PARSE_LIMITS } from "./parse-limits.mjs";
import { SCOPE_MAP_VERSION } from "./kubernetes.mjs";
import { DEFAULT_MAX_EDGES, DEFAULT_MAX_EVIDENCE, DEFAULT_MAX_SELECTOR_CHECKS } from "./graph.mjs";
import { MAX_RETAINED_DIAGNOSTICS, boundDiagnostics, sortDiagnostics } from "./diagnostics.mjs";
import { validateSubmitInput } from "./action-inputs.mjs";

export const DEFAULT_LIMITS = Object.freeze({
    contractBytes: 64 * 1024,
    manifestBytes: 10 * 1024 * 1024,
    parseTimeoutMs: 15_000,
    ...DEFAULT_PARSE_LIMITS,
    maxEdges: DEFAULT_MAX_EDGES,
    maxEvidence: DEFAULT_MAX_EVIDENCE,
    maxSelectorChecks: DEFAULT_MAX_SELECTOR_CHECKS,
});

const PARSE_WORKER_URL = new URL("./parse-worker.mjs", import.meta.url);

/** Manifest parse jobs on one worker per canvas instance. */
export class ParseJobs extends WorkerJobs {
    constructor({ timeoutMs = DEFAULT_LIMITS.parseTimeoutMs, workerUrl = PARSE_WORKER_URL } = {}) {
        super({
            workerUrl,
            timeoutMs,
            timeoutCode: "LIMIT_EXCEEDED",
            timeoutMessage: (ms) => `Parsing the manifest took longer than ${ms} ms and was stopped.`,
            crashCode: "YAML_PARSE_FAILED",
            label: "parse",
            resourceLimits: { maxOldGenerationSizeMb: 768 },
        });
    }

    /**
     * Parses a private copy of `bytes` in the worker. With `graph`
     * ({ renderId, chart, limits }), the worker also derives the relationships
     * and the result carries them as `graph: { edges, diagnostics }`.
     */
    parse(bytes, options, graph) {
        const owned = new Uint8Array(bytes); // a private copy whose buffer can be transferred
        return this.run({ bytes: owned.buffer, options, graph }, [owned.buffer]);
    }
}

export const newRenderId = () => "r-" + randomBytes(8).toString("hex");

/**
 * Reads, validates and parses one submission. Throws CodedError on failure.
 * @returns {Promise<object>} the snapshot to retain
 */
/**
 * Steps 1 and 2: reads and validates the contract. Synchronous, and changes nothing,
 * so a caller can check the provenance before a submission starts.
 * Throws CodedError on failure.
 */
export function readSubmissionContract({ workspaceRoot, input, limits = DEFAULT_LIMITS }) {
    const contractPath = validateSubmitInput(input);
    const root = realWorkspaceRoot(workspaceRoot);
    const contractAbs = resolveRelative(root, root, contractPath, "contractPath");
    const contractFile = readWorkspaceFile(root, contractAbs, { maxBytes: limits.contractBytes, field: "contractPath" });
    return { root, contractAbs, contractFile, contract: parseContract(contractFile.buffer) };
}

export async function ingestSubmission({
    workspaceRoot,
    input,
    parseJobs,
    limits = DEFAULT_LIMITS,
    now = () => new Date(),
    makeRenderId = newRenderId,
    // The result of readSubmissionContract for this input, when the caller already read it.
    prepared = null,
}) {
    const { root, contractAbs, contractFile, contract } = prepared ?? readSubmissionContract({ workspaceRoot, input, limits });

    const manifestAbs = resolveRelative(root, dirname(contractFile.realPath), contract.manifestPath, "manifestPath");
    const manifestFile = readWorkspaceFile(root, manifestAbs, { maxBytes: limits.manifestBytes, field: "manifestPath" });
    const manifestBytes = manifestFile.buffer.length;

    const renderId = makeRenderId();
    const parsed = await parseJobs.parse(manifestFile.buffer, {
        defaultNamespace: contract.provenance.namespace,
        maxDocuments: limits.maxDocuments,
        maxAliasCount: limits.maxAliasCount,
        maxResources: limits.maxResources,
    }, {
        renderId,
        chart: contract.provenance.chart ?? null,
        limits: { maxEdges: limits.maxEdges, maxEvidence: limits.maxEvidence, maxSelectorChecks: limits.maxSelectorChecks },
    });
    const { graph } = parsed;

    const diagnostics = sortDiagnostics([...parsed.diagnostics, ...graph.diagnostics]);
    return {
        renderId,
        receivedAt: now().toISOString(),
        manifestBytes,
        documents: parsed.documents,
        contractPath: displayPath(root, contractAbs),
        provenance: contract.provenance,
        scopeMapVersion: SCOPE_MAP_VERSION,
        resources: parsed.resources,
        edges: graph.edges,
        // At most MAX_RETAINED_DIAGNOSTICS are kept; diagnosticTotal is how many there were.
        diagnostics: diagnostics.slice(0, MAX_RETAINED_DIAGNOSTICS),
        diagnosticTotal: diagnostics.length,
        diagnosticsRetainedTruncated: diagnostics.length > MAX_RETAINED_DIAGNOSTICS,
        counts: countsOf(parsed.resources, graph.edges),
    };
}

function countsOf(resources, edges) {
    // A Map, not {}: a kind such as "constructor" must not read an inherited Object property.
    const byKind = new Map();
    for (const r of resources) byKind.set(r.kind, (byKind.get(r.kind) ?? 0) + 1);
    return {
        nodes: resources.length,
        edges: edges.length,
        byKind: Object.fromEntries([...byKind].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))),
    };
}

/** Compact metadata about a snapshot, safe to show in the panel and return to the agent. */
export function snapshotSummary(snapshot) {
    return {
        renderId: snapshot.renderId,
        receivedAt: snapshot.receivedAt,
        manifestBytes: snapshot.manifestBytes,
        provenance: snapshot.provenance,
        counts: snapshot.counts,
        diagnosticTotal: snapshot.diagnosticTotal,
    };
}

export const MAX_SUBMIT_RESPONSE_BYTES = 4096;
const MAX_INLINE_KINDS = 20;

/** The bounded fields an action response carries for a successful submission. */
export function submissionResponseFields(snapshot) {
    const kinds = Object.entries(snapshot.counts.byKind);
    return {
        renderId: snapshot.renderId,
        profile: snapshot.provenance.profile,
        release: snapshot.provenance.release,
        receivedAt: snapshot.receivedAt,
        counts: {
            nodes: snapshot.counts.nodes,
            edges: snapshot.counts.edges,
            byKind: Object.fromEntries(kinds.slice(0, MAX_INLINE_KINDS)),
            ...(kinds.length > MAX_INLINE_KINDS ? { otherKinds: kinds.length - MAX_INLINE_KINDS } : {}),
        },
        ...boundDiagnostics(snapshot.diagnostics, undefined, snapshot.diagnosticTotal),
    };
}

/**
 * Drops inline diagnostics from the end until the serialized response fits,
 * marking the list truncated. diagnosticCount still reports the full total.
 * If it still does not fit (very long kind names), the kind lists are cut the
 * same way; their counts (otherKinds, hiddenKindCount, unmatchedHiddenKindCount) stay.
 */
export function fitResponse(response, maxBytes = MAX_SUBMIT_RESPONSE_BYTES) {
    const out = { ...response, diagnostics: [...(response.diagnostics ?? [])] };
    const tooBig = () => Buffer.byteLength(JSON.stringify(out)) > maxBytes;
    while (tooBig() && out.diagnostics.length) {
        out.diagnostics.pop();
        out.diagnosticsTruncated = true;
    }
    const unmatched = [...(out.unmatchedHiddenKinds ?? [])];
    while (tooBig() && unmatched.length) {
        unmatched.pop();
        out.unmatchedHiddenKinds = [...unmatched];
    }
    const hidden = [...(out.view?.hiddenKinds ?? [])];
    while (tooBig() && hidden.length) {
        hidden.pop();
        out.view = { ...out.view, hiddenKinds: [...hidden] };
        out.hiddenKindsTruncated = true;
    }
    const kinds = Object.entries(out.counts?.byKind ?? {});
    const shown = kinds.length;
    while (tooBig() && kinds.length) {
        kinds.pop();
        out.counts = { ...out.counts, byKind: Object.fromEntries(kinds), otherKinds: (response.counts.otherKinds ?? 0) + shown - kinds.length };
    }
    return out;
}
