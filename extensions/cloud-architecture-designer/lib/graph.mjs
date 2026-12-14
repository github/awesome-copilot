// Graph contract: relationships derived from the sanitized projection.
//
//   routes_to      Ingress → Service           named Service backends, same namespace
//   selects_pods   Service → Pod or workload   every selector pair matches the pod-template labels, same namespace
//   uses_configmap / uses_secret / mounts_pvc
//                  Pod or workload → resource  explicit references kept by the projection, same namespace
//
// Every edge carries evidence: the rendered object and the JSON Pointer of each
// field that produced it. A reference to a resource that was not rendered gives
// a diagnostic on the referencing object and no edge. A selector the projection
// could not read completely infers no Pods at all, with a diagnostic.
//
// Work is bounded as it happens, not afterwards: a new edge, each evidence item
// and each selector-label comparison is counted against its budget before it is
// made, so an oversized graph fails at the first step past a limit. Ingestion
// runs this inside the parse worker, under that worker's timeout and memory cap.

import { diagnostic, sortDiagnostics } from "./diagnostics.mjs";
import { resourceId } from "./kubernetes.mjs";
import { pointerToken } from "./strict-json.mjs";

/**
 * Every relationship type: the short label shown on the arrow, in the outline and in comparisons,
 * and what the relationship means. The one place this text is written; diagram.mjs adds only styling.
 */
export const RELATIONSHIPS = Object.freeze({
    routes_to: { label: "routes to", meaning: "The Ingress names this Service as a backend in the same namespace." },
    selects_pods: {
        label: "selects Pods",
        meaning: "Every key/value pair of the Service selector matches the pod-template labels in the same namespace. "
            + "This predicts candidate Pods from declared configuration; it is not observed traffic.",
    },
    uses_configmap: {
        label: "uses ConfigMap",
        meaning: "The pod spec references this ConfigMap by name (volume, projected volume, envFrom or env valueFrom).",
    },
    uses_secret: {
        label: "uses Secret",
        meaning: "The pod spec references this Secret by name (volume, projected volume, envFrom or env valueFrom). Secret values are dropped when the manifest is parsed and never shown.",
    },
    mounts_pvc: { label: "mounts PVC", meaning: "The pod spec mounts this PersistentVolumeClaim by name." },
});
export const DEFAULT_MAX_EDGES = 2000;
/** Evidence items across all edges. A typical chart needs a few per edge. */
export const DEFAULT_MAX_EVIDENCE = 50_000;
/** Selector-pair checks across all Service × pod-template pairs. */
export const DEFAULT_MAX_SELECTOR_CHECKS = 5_000_000;

class GraphLimit extends Error {}

const REFERENCE_TARGETS = {
    configMap: { kind: "ConfigMap", type: "uses_configmap" },
    secret: { kind: "Secret", type: "uses_secret" },
    persistentVolumeClaim: { kind: "PersistentVolumeClaim", type: "mounts_pvc" },
};

function compareText(a, b) {
    return a < b ? -1 : a > b ? 1 : 0;
}

/** Canonical edge ID: the JSON string of [from, type, to]. */
export function edgeId(from, type, to) {
    return JSON.stringify([from, type, to]);
}

const coreId = (kind, namespace, name) => resourceId({ group: "core", kind, scope: "namespaced", namespace, name });

/**
 * @param {object} snapshot  renderId, provenance (only chart is read), resources
 * @param {{ maxEdges?: number, maxEvidence?: number, maxSelectorChecks?: number }} [options]
 * @returns {{ edges: object[], diagnostics: object[], fatal?: { code: string, message: string } }}
 */
export function buildEdges(snapshot, {
    maxEdges = DEFAULT_MAX_EDGES,
    maxEvidence = DEFAULT_MAX_EVIDENCE,
    maxSelectorChecks = DEFAULT_MAX_SELECTOR_CHECKS,
} = {}) {
    try {
        return derive(snapshot, { maxEdges, maxEvidence, maxSelectorChecks });
    } catch (err) {
        if (err instanceof GraphLimit) return { fatal: { code: "LIMIT_EXCEEDED", message: err.message } };
        throw err;
    }
}

function derive(snapshot, { maxEdges, maxEvidence, maxSelectorChecks }) {
    const { resources, renderId } = snapshot;
    const chart = snapshot.provenance?.chart ?? null;
    const byId = new Map(resources.map((r) => [r.id, r]));
    const edges = new Map();
    const seen = new Map(); // edge id -> Set of "objectId\0pointer" already in its evidence
    const diagnostics = [];
    let evidenceCount = 0;
    let selectorChecks = 0;

    /** The edge for (from, type, to), created only if the edge budget allows one more. */
    const edgeFor = (from, type, to) => {
        const id = edgeId(from, type, to);
        let edge = edges.get(id);
        if (!edge) {
            if (edges.size >= maxEdges) throw new GraphLimit(`The graph has more than ${maxEdges} edges, the limit for one diagram.`);
            edge = { id, from, to, type, evidence: [] };
            edges.set(id, edge);
            seen.set(id, new Set());
        }
        return edge;
    };
    /** Adds one evidence item unless the edge already has it; the item is built only after the checks. */
    const addEvidence = (edge, resource, pointer, field, value) => {
        const key = `${resource.id}\u0000${pointer}`;
        const keys = seen.get(edge.id);
        if (keys.has(key)) return;
        if (++evidenceCount > maxEvidence) {
            throw new GraphLimit(`The relationships need more than ${maxEvidence} evidence entries, the limit for one diagram.`);
        }
        keys.add(key);
        edge.evidence.push({
            renderId,
            chart,
            template: resource.sources[0]?.template ?? null,
            objectId: resource.id,
            pointer,
            field,
            ...(value !== undefined ? { value } : {}),
        });
    };
    const missing = (resource, pointer, kind, name, what) => {
        diagnostics.push(diagnostic({
            code: "MISSING_TARGET", severity: "warning", objectId: resource.id, pointer, target: { kind, name },
            message: `${resource.kind} ${resource.name} ${what} ${kind} ${name}`
                + (resource.namespace ? ` in namespace ${resource.namespace}` : "")
                + ", which is not in the rendered manifests; no edge is drawn.",
        }));
    };

    // routes_to
    for (const ingress of resources) {
        if (ingress.group !== "networking.k8s.io" || ingress.kind !== "Ingress") continue;
        for (const backend of ingress.attributes.backends ?? []) {
            const namePointer = `${backend.pointer}/name`;
            const target = coreId("Service", ingress.namespace, backend.service);
            if (!byId.has(target)) {
                missing(ingress, namePointer, "Service", backend.service, "routes to");
                continue;
            }
            const edge = edgeFor(ingress.id, "routes_to", target);
            addEvidence(edge, ingress, namePointer, "backend service name", backend.service);
            if (backend.port) {
                const portKey = "number" in backend.port ? "number" : "name";
                addEvidence(edge, ingress, `${backend.pointer}/port/${portKey}`, `backend port ${portKey}`, backend.port[portKey]);
            }
        }
        for (const pointer of ingress.attributes.resourceBackends ?? []) {
            diagnostics.push(diagnostic({
                code: "RESOURCE_BACKEND", severity: "info", objectId: ingress.id, pointer,
                message: "This Ingress backend points to a resource, not a Service; it is not drawn.",
            }));
        }
    }

    // selects_pods
    const podHolders = resources.filter((r) => r.attributes.podTemplate);
    for (const service of resources) {
        if (service.group !== "core" || service.kind !== "Service") continue;
        const selector = service.attributes.selector;
        if (selector?.incomplete) {
            // Matching on the entries that were read could claim Pods the full selector does not select.
            diagnostics.push(diagnostic({
                code: "SELECTOR_INCOMPLETE", severity: "warning", objectId: service.id, pointer: selector.pointer,
                message: `Service ${service.name} has a selector that could not be read completely (see its other diagnostics), `
                    + "so no Pods are inferred for it.",
            }));
            continue;
        }
        const pairs = Object.entries(selector?.matchLabels ?? {});
        if (!pairs.length) {
            diagnostics.push(diagnostic({
                code: "SELECTORLESS_SERVICE", severity: "info", objectId: service.id, pointer: selector?.pointer,
                message: `Service ${service.name} has ${selector ? "an empty" : "no"} selector, so no Pods are inferred for it.`,
            }));
            continue;
        }
        let matched = 0;
        for (const holder of podHolders) {
            if (holder.namespace !== service.namespace) continue;
            const labels = holder.attributes.podTemplate.labels;
            let all = true;
            for (const [k, v] of pairs) {
                if (++selectorChecks > maxSelectorChecks) {
                    throw new GraphLimit(`Matching Service selectors to pod labels needs more than ${maxSelectorChecks} comparisons, the limit for one diagram.`);
                }
                if (!Object.hasOwn(labels, k) || labels[k] !== v) {
                    all = false;
                    break;
                }
            }
            if (!all) continue;
            matched++;
            const edge = edgeFor(service.id, "selects_pods", holder.id);
            for (const [k, v] of pairs) {
                addEvidence(edge, service, `${selector.pointer}/${pointerToken(k)}`, `selector ${k}`, v);
                addEvidence(edge, holder, `${holder.attributes.podTemplate.labelsPointer}/${pointerToken(k)}`, `pod label ${k}`, labels[k]);
            }
        }
        if (!matched) {
            diagnostics.push(diagnostic({
                code: "SELECTOR_UNMATCHED", severity: "info", objectId: service.id, pointer: selector.pointer,
                message: `Service ${service.name} selects ${pairs.map(([k, v]) => `${k}=${v}`).join(", ")}, `
                    + `but no rendered Pod or pod template in namespace ${service.namespace} has all of these labels.`,
            }));
        }
    }

    // uses_configmap, uses_secret, mounts_pvc
    for (const holder of podHolders) {
        for (const ref of holder.attributes.references ?? []) {
            const { kind, type } = REFERENCE_TARGETS[ref.type];
            const target = coreId(kind, holder.namespace, ref.name);
            if (!byId.has(target)) {
                missing(holder, ref.pointer, kind, ref.name, "references");
                continue;
            }
            addEvidence(edgeFor(holder.id, type, target), holder, ref.pointer, `${kind} reference`, ref.name);
        }
    }

    const sorted = [...edges.values()]
        .map((e) => ({ ...e, evidence: e.evidence.sort((a, b) => compareText(a.objectId, b.objectId) || compareText(a.pointer, b.pointer)) }))
        .sort((a, b) => compareText(a.from, b.from) || compareText(a.type, b.type) || compareText(a.to, b.to));
    return { edges: sorted, diagnostics: sortDiagnostics(diagnostics) };
}
