// Kubernetes projection: parsed manifest objects in, sanitized resources out.
//
// Only allowlisted fields leave this module: identity (group, kind, scope,
// namespace, name), Helm hook events, the template that produced the object,
// Service selectors and ports, Ingress backends, declared replica counts,
// pod-template labels for keys that some Service selector in the namespace
// uses, and the names of referenced ConfigMaps, Secrets and PVCs. Secret and
// ConfigMap payloads, literal environment values, annotations and every other
// field are dropped here and never retained.

import { diagnostic, isPrintable, safeText } from "./diagnostics.mjs";
import { pointerToken } from "./strict-json.mjs";
import { NAMESPACE } from "./contract.mjs";

/** Version of the built-in scope table below. Bump it when the table changes. */
export const SCOPE_MAP_VERSION = 1;

const NAMESPACED_KINDS = {
    core: ["ConfigMap", "Endpoints", "Event", "LimitRange", "PersistentVolumeClaim", "Pod", "PodTemplate",
        "ReplicationController", "ResourceQuota", "Secret", "Service", "ServiceAccount"],
    apps: ["ControllerRevision", "DaemonSet", "Deployment", "ReplicaSet", "StatefulSet"],
    autoscaling: ["HorizontalPodAutoscaler"],
    batch: ["CronJob", "Job"],
    "coordination.k8s.io": ["Lease"],
    "discovery.k8s.io": ["EndpointSlice"],
    "events.k8s.io": ["Event"],
    "networking.k8s.io": ["Ingress", "NetworkPolicy"],
    policy: ["PodDisruptionBudget"],
    "rbac.authorization.k8s.io": ["Role", "RoleBinding"],
    "storage.k8s.io": ["CSIStorageCapacity"],
};
const CLUSTER_KINDS = {
    core: ["Namespace", "Node", "PersistentVolume"],
    "admissionregistration.k8s.io": ["MutatingWebhookConfiguration", "ValidatingAdmissionPolicy",
        "ValidatingAdmissionPolicyBinding", "ValidatingWebhookConfiguration"],
    "apiextensions.k8s.io": ["CustomResourceDefinition"],
    "apiregistration.k8s.io": ["APIService"],
    "certificates.k8s.io": ["CertificateSigningRequest"],
    "flowcontrol.apiserver.k8s.io": ["FlowSchema", "PriorityLevelConfiguration"],
    "networking.k8s.io": ["IngressClass"],
    "node.k8s.io": ["RuntimeClass"],
    "rbac.authorization.k8s.io": ["ClusterRole", "ClusterRoleBinding"],
    "scheduling.k8s.io": ["PriorityClass"],
    "storage.k8s.io": ["CSIDriver", "CSINode", "StorageClass", "VolumeAttachment"],
};

export const BUILTIN_SCOPES = new Map([
    ...Object.entries(NAMESPACED_KINDS).flatMap(([g, kinds]) => kinds.map((k) => [`${g}/${k}`, "namespaced"])),
    ...Object.entries(CLUSTER_KINDS).flatMap(([g, kinds]) => kinds.map((k) => [`${g}/${k}`, "cluster"])),
]);

/** Where each supported workload keeps its pod template. Paths are from the object root. */
const POD_TEMPLATES = {
    "core/Pod": { spec: ["spec"], labels: ["metadata", "labels"], template: [] },
    "core/ReplicationController": { spec: ["spec", "template", "spec"], labels: ["spec", "template", "metadata", "labels"], template: ["spec", "template"] },
    "apps/ReplicaSet": { spec: ["spec", "template", "spec"], labels: ["spec", "template", "metadata", "labels"], template: ["spec", "template"] },
    "apps/Deployment": { spec: ["spec", "template", "spec"], labels: ["spec", "template", "metadata", "labels"], template: ["spec", "template"] },
    "apps/StatefulSet": { spec: ["spec", "template", "spec"], labels: ["spec", "template", "metadata", "labels"], template: ["spec", "template"] },
    "apps/DaemonSet": { spec: ["spec", "template", "spec"], labels: ["spec", "template", "metadata", "labels"], template: ["spec", "template"] },
    "batch/Job": { spec: ["spec", "template", "spec"], labels: ["spec", "template", "metadata", "labels"], template: ["spec", "template"] },
    "batch/CronJob": {
        spec: ["spec", "jobTemplate", "spec", "template", "spec"],
        labels: ["spec", "jobTemplate", "spec", "template", "metadata", "labels"],
        template: ["spec", "jobTemplate", "spec", "template"],
    },
};
const REPLICA_KINDS = new Set(["apps/Deployment", "apps/StatefulSet"]);

const KIND = /^[A-Za-z][A-Za-z0-9]{0,62}$/;
const API_VERSION = /^(?:([a-z0-9]([-a-z0-9.]{0,251}[a-z0-9])?)\/)?([a-z0-9]{1,63})$/;
const LABEL_NAME = /^[A-Za-z0-9]([-A-Za-z0-9_.]{0,61}[A-Za-z0-9])?$/;
const LABEL_PREFIX = /^[a-z0-9]([-a-z0-9.]{0,251}[a-z0-9])?$/;
const HOOK_EVENT = /^[a-z][a-z-]{0,39}$/;
const MAX_LIST_ENTRIES = 1000;

// ---------------------------------------------------------------------------
// Small helpers

const isPlainObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);

/** Own-property path lookup; never reads inherited properties. */
function get(obj, path) {
    let cur = obj;
    for (const key of path) {
        if (cur === null || typeof cur !== "object" || !Object.hasOwn(cur, key)) return undefined;
        cur = cur[key];
    }
    return cur;
}

export function pointer(path) {
    return path.map((p) => "/" + pointerToken(p)).join("");
}

function compareText(a, b) {
    return a < b ? -1 : a > b ? 1 : 0;
}

/** Percent-encodes one ID segment. "~" is encoded too, so a literal "~" segment always means "absent". */
function encodeSegment(value) {
    return encodeURIComponent(value).replace(/[!'()*~]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase());
}

export function resourceId({ group, kind, scope, namespace, name }) {
    return ["k8s", encodeSegment(group), encodeSegment(kind), scope, namespace == null ? "~" : encodeSegment(namespace), encodeSegment(name)].join("/");
}

/** "apps/v1" → { group: "apps", version: "v1" }; "v1" → { group: "core", version: "v1" }. */
export function splitApiVersion(apiVersion) {
    const m = typeof apiVersion === "string" ? API_VERSION.exec(apiVersion) : null;
    return m ? { group: m[1] ?? "core", version: m[3] } : null;
}

export function isValidLabelKey(key) {
    if (typeof key !== "string") return false;
    const slash = key.indexOf("/");
    if (slash === -1) return LABEL_NAME.test(key);
    return LABEL_PREFIX.test(key.slice(0, slash)) && LABEL_NAME.test(key.slice(slash + 1));
}

/** Label and selector values compare as strings; YAML may have typed them as numbers or booleans. */
function scalarText(v) {
    if (typeof v === "string") return v;
    if (typeof v === "number" && Number.isFinite(v)) return String(v);
    if (typeof v === "boolean") return String(v);
    return null;
}

function isName(v) {
    return typeof v === "string" && v.length >= 1 && v.length <= 253 && isPrintable(v) && !/\s/.test(v);
}

// ---------------------------------------------------------------------------
// Projection

/**
 * @param {Array<{document: number, value: unknown, template: string|null}>} documents
 *   Parsed YAML documents in order, 1-based document numbers. Empty documents may be omitted.
 * @param {object} options
 * @param {string} options.defaultNamespace  from provenance; used for namespaced kinds without one
 * @param {number} options.maxResources
 * @returns {{ resources: object[], diagnostics: object[], fatal?: {code: string, message: string, diagnostics: object[]} }}
 */
export function projectManifests(documents, { defaultNamespace, maxResources }) {
    const diagnostics = [];
    const objects = [];

    // 1. Flatten Lists and identify each object.
    for (const doc of documents) {
        for (const entry of flatten(doc, diagnostics)) {
            const identified = identify(entry, diagnostics);
            if (identified) objects.push(identified);
            if (objects.length > maxResources) {
                return { fatal: {
                    code: "LIMIT_EXCEEDED",
                    message: `The manifest has more than ${maxResources} resources, the limit for one diagram.`,
                    diagnostics: [],
                } };
            }
        }
    }

    // 2. Custom resource scopes from rendered CRDs.
    const crdScopes = new Map();
    for (const o of objects) {
        if (o.group !== "apiextensions.k8s.io" || o.kind !== "CustomResourceDefinition") continue;
        const group = get(o.raw, ["spec", "group"]);
        const kind = get(o.raw, ["spec", "names", "kind"]);
        const scope = get(o.raw, ["spec", "scope"]);
        if (typeof group === "string" && typeof kind === "string" && KIND.test(kind) && (scope === "Namespaced" || scope === "Cluster")) {
            crdScopes.set(`${group}/${kind}`, scope === "Namespaced" ? "namespaced" : "cluster");
        }
    }

    // 3. Scope, namespace and stable ID; fail on duplicate identity.
    const byId = new Map();
    const duplicates = [];
    for (const o of objects) {
        const key = `${o.group}/${o.kind}`;
        o.scope = BUILTIN_SCOPES.get(key) ?? crdScopes.get(key) ?? "unknown";
        const where = { document: o.document, pointer: o.itemPointer };
        if (o.scope === "namespaced") {
            o.namespace = o.declaredNamespace ?? defaultNamespace;
        } else if (o.scope === "cluster") {
            o.namespace = null;
            if (o.declaredNamespace != null) {
                diagnostics.push(diagnostic({
                    code: "NAMESPACE_IGNORED", severity: "info", ...where,
                    message: `${o.kind} ${safeText(o.name)} is cluster-scoped; its metadata.namespace is ignored.`,
                }));
            }
        } else {
            o.namespace = o.declaredNamespace ?? null;
            diagnostics.push(diagnostic({
                code: "UNKNOWN_SCOPE", severity: "info", ...where,
                message: `${o.kind} in API group ${safeText(o.group)} is not a known built-in kind or a rendered CRD, so its scope is unknown`
                    + (o.namespace ? "; using its declared namespace." : " and it has no namespace."),
            }));
        }
        o.id = resourceId(o);
        if (byId.has(o.id)) duplicates.push([byId.get(o.id), o]);
        else byId.set(o.id, o);
    }
    if (duplicates.length) {
        return { fatal: {
            code: "DUPLICATE_OBJECT",
            message: `${duplicates.length} resource identit${duplicates.length === 1 ? "y appears" : "ies appear"} more than once in the manifest.`,
            diagnostics: duplicates.map(([first, again]) => diagnostic({
                code: "DUPLICATE_OBJECT", severity: "error", objectId: again.id, document: again.document, pointer: again.itemPointer,
                message: `Duplicate of the object in document ${first.document}${first.itemPointer ? ` at ${first.itemPointer}` : ""}.`,
            })),
        } };
    }

    // 4. Selector keys used by Services, per namespace.
    const selectorKeys = new Map();
    for (const o of objects) {
        if (o.group !== "core" || o.kind !== "Service") continue;
        const selector = get(o.raw, ["spec", "selector"]);
        if (!isPlainObject(selector)) continue;
        const own = Object.keys(selector);
        if (own.length > MAX_LIST_ENTRIES) continue; // too long to be read completely, so never matched (labelMap)
        const keys = selectorKeys.get(o.namespace) ?? new Set();
        for (const k of own) if (isValidLabelKey(k)) keys.add(k);
        selectorKeys.set(o.namespace, keys);
    }

    // 5. Allowlisted attributes. The raw object is dropped after this step.
    const resources = objects.map((o) => {
        const ctx = { objectId: o.id, diagnostics };
        const key = `${o.group}/${o.kind}`;
        const attributes = {};
        if (key === "core/Service") Object.assign(attributes, serviceAttributes(o.raw, ctx));
        if (key === "networking.k8s.io/Ingress") Object.assign(attributes, ingressAttributes(o.raw, ctx));
        if (REPLICA_KINDS.has(key)) {
            const replicas = get(o.raw, ["spec", "replicas"]);
            if (Number.isInteger(replicas) && replicas >= 0) {
                attributes.replicas = { value: replicas, pointer: "/spec/replicas" };
            }
        }
        if (POD_TEMPLATES[key]) {
            Object.assign(attributes, podTemplateAttributes(o.raw, POD_TEMPLATES[key], selectorKeys.get(o.namespace), ctx));
        }
        return {
            id: o.id,
            provider: "k8s",
            group: o.group,
            version: o.version,
            kind: o.kind,
            scope: o.scope,
            namespace: o.namespace,
            name: o.name,
            hook: hookOf(o.raw),
            attributes,
            sources: [{ document: o.document, item: o.item, template: o.template }],
        };
    });

    resources.sort((a, b) => compareText(a.id, b.id));
    return { resources, diagnostics };
}

/** Yields { value, document, item, itemPointer, template } for each object, flattening Kubernetes Lists. */
function* flatten(doc, diagnostics, value = doc.value, prefix = "", depth = 0) {
    if (value === null || value === undefined) return; // empty document
    // "List" and typed lists such as "DeploymentList" (which have no name of their own).
    const kind = get(value, ["kind"]);
    const items = get(value, ["items"]);
    const isList = typeof kind === "string" && Array.isArray(items)
        && (kind === "List" || (kind.endsWith("List") && get(value, ["metadata", "name"]) === undefined));
    if (isList && depth < 2) {
        for (let j = 0; j < items.length; j++) {
            yield* flatten(doc, diagnostics, items[j], `${prefix}/items/${j}`, depth + 1);
        }
        return;
    }
    if (!isPlainObject(value)) {
        diagnostics.push(diagnostic({
            code: "UNSUPPORTED_DOCUMENT", severity: "warning", document: doc.document, pointer: prefix || undefined,
            message: "This YAML document is not a Kubernetes object (expected a mapping); it was skipped.",
        }));
        return;
    }
    const itemMatch = /\/items\/(\d+)$/.exec(prefix);
    yield {
        value, document: doc.document, template: doc.template,
        itemPointer: prefix || null,
        item: itemMatch ? Number(itemMatch[1]) : null,
    };
}

/** Identity fields, or null with an UNSUPPORTED_OBJECT warning. */
function identify(entry, diagnostics) {
    const { value } = entry;
    const unsupported = (reason) => {
        diagnostics.push(diagnostic({
            code: "UNSUPPORTED_OBJECT", severity: "warning", document: entry.document, pointer: entry.itemPointer ?? undefined,
            message: `Skipped an object: ${reason}`,
        }));
        return null;
    };
    const api = splitApiVersion(value.apiVersion);
    if (!api) return unsupported("apiVersion is missing or not valid.");
    if (typeof value.kind !== "string" || !KIND.test(value.kind)) return unsupported("kind is missing or not valid.");
    const name = get(value, ["metadata", "name"]);
    if (name === undefined || name === null || name === "") {
        const gen = get(value, ["metadata", "generateName"]);
        return unsupported(gen !== undefined
            ? `${value.kind} uses metadata.generateName only, so it has no stable name.`
            : `${value.kind} has no metadata.name.`);
    }
    if (!isName(name)) return unsupported(`${value.kind} has a metadata.name that is not a valid object name.`);
    const declared = get(value, ["metadata", "namespace"]);
    if (declared !== undefined && declared !== null && (typeof declared !== "string" || !NAMESPACE.test(declared))) {
        return unsupported(`${value.kind} ${safeText(name)} has a metadata.namespace that is not a valid namespace name.`);
    }
    return {
        raw: value,
        group: api.group,
        version: api.version,
        kind: value.kind,
        name,
        declaredNamespace: declared ?? null,
        document: entry.document,
        item: entry.item,
        itemPointer: entry.itemPointer,
        template: entry.template,
    };
}

function hookOf(raw) {
    const hook = get(raw, ["metadata", "annotations", "helm.sh/hook"]);
    if (typeof hook !== "string") return null;
    const events = [...new Set(hook.split(",").map((s) => s.trim()).filter((s) => HOOK_EVENT.test(s)))].sort().slice(0, 10);
    return { events };
}

/**
 * Keeps at most `max` entries of a list, with a diagnostic when entries are
 * dropped, so anything missing because of the cut is explained.
 */
function boundedList(list, path, ctx, what, max = MAX_LIST_ENTRIES) {
    if (list.length <= max) return list;
    ctx.diagnostics.push(diagnostic({
        code: "LIST_TRUNCATED", severity: "warning", objectId: ctx.objectId, pointer: pointer(path),
        message: `The ${what} list has ${list.length} entries; only the first ${max} were read, so anything the rest declares is not shown.`,
    }));
    return list.slice(0, max);
}

/**
 * Sorted label-style map; invalid keys and non-scalar values are reported and skipped.
 * With `keep`, only those keys are read, so unrelated labels cannot push a needed
 * key past the entry limit. Keys are sorted before any cut, so the result never
 * depends on property order.
 * @returns {{ labels: object, complete: boolean }} complete is false when an
 *   entry was skipped or cut, so `labels` is not the whole map.
 */
function labelMap(source, basePath, keep, ctx, what) {
    const own = Object.keys(source);
    // Walk whichever list is shorter.
    const candidates = !keep ? own
        : own.length <= keep.size ? own.filter((k) => keep.has(k))
            : [...keep].filter((k) => Object.hasOwn(source, k));
    candidates.sort(compareText);
    let complete = true;
    if (candidates.length > MAX_LIST_ENTRIES) {
        complete = false;
        ctx.diagnostics.push(diagnostic({
            code: "LIST_TRUNCATED", severity: "warning", objectId: ctx.objectId, pointer: pointer(basePath),
            message: `The ${what} map has ${candidates.length} entries; only the first ${MAX_LIST_ENTRIES} (by key) were kept.`,
        }));
    }
    const out = [];
    for (const k of candidates.slice(0, MAX_LIST_ENTRIES)) {
        const text = scalarText(source[k]);
        if (!isValidLabelKey(k) || text === null || text.length > 63 || !isPrintable(text)) {
            complete = false;
            ctx.diagnostics.push(diagnostic({
                code: "INVALID_FIELD", severity: "warning", objectId: ctx.objectId, pointer: pointer([...basePath, k]),
                message: `A ${what} entry has an invalid key or a value that is not a short string; it was ignored.`,
            }));
            continue;
        }
        out.push([k, text]);
    }
    return { labels: Object.fromEntries(out), complete };
}

function serviceAttributes(raw, ctx) {
    const selectorPath = ["spec", "selector"];
    const selector = get(raw, selectorPath);
    const ports = get(raw, ["spec", "ports"]);
    const read = isPlainObject(selector) ? labelMap(selector, selectorPath, null, ctx, "selector") : null;
    return {
        // An incomplete selector is shown but never used to infer Pods (graph.mjs).
        selector: read
            ? { pointer: pointer(selectorPath), matchLabels: read.labels, ...(read.complete ? {} : { incomplete: true }) }
            : null,
        ports: Array.isArray(ports)
            ? boundedList(ports, ["spec", "ports"], ctx, "Service port", 100).flatMap((p, i) => {
                if (!isPlainObject(p)) return [];
                const port = Number.isInteger(p.port) ? p.port : null;
                const target = Number.isInteger(p.targetPort) ? p.targetPort
                    : (typeof p.targetPort === "string" && p.targetPort.length <= 63 && isPrintable(p.targetPort) ? p.targetPort : null);
                return [{
                    name: typeof p.name === "string" && p.name.length <= 63 && isPrintable(p.name) ? p.name : null,
                    protocol: typeof p.protocol === "string" && /^[A-Z]{1,10}$/.test(p.protocol) ? p.protocol : null,
                    port,
                    targetPort: target,
                    pointer: pointer(["spec", "ports", i]),
                }];
            })
            : [],
    };
}

function ingressAttributes(raw, ctx) {
    const backends = [];
    const resourceBackends = [];
    const visit = (backend, path) => {
        if (!isPlainObject(backend)) return;
        if (isPlainObject(backend.resource)) {
            resourceBackends.push(pointer([...path, "resource"]));
            return;
        }
        const service = get(backend, ["service"]);
        if (!isPlainObject(service)) return;
        const servicePath = [...path, "service"];
        if (!isName(service.name)) {
            ctx.diagnostics.push(diagnostic({
                code: "INVALID_FIELD", severity: "warning", objectId: ctx.objectId, pointer: pointer([...servicePath, "name"]),
                message: "An Ingress backend has no valid Service name; it was ignored.",
            }));
            return;
        }
        const number = get(service, ["port", "number"]);
        const portName = get(service, ["port", "name"]);
        backends.push({
            service: service.name,
            port: Number.isInteger(number) ? { number }
                : (typeof portName === "string" && portName.length <= 63 && isPrintable(portName) ? { name: portName } : null),
            pointer: pointer(servicePath),
        });
    };
    visit(get(raw, ["spec", "defaultBackend"]), ["spec", "defaultBackend"]);
    const rules = get(raw, ["spec", "rules"]);
    if (Array.isArray(rules)) {
        boundedList(rules, ["spec", "rules"], ctx, "Ingress rule").forEach((rule, i) => {
            const paths = get(rule, ["http", "paths"]);
            if (!Array.isArray(paths)) return;
            boundedList(paths, ["spec", "rules", i, "http", "paths"], ctx, "Ingress path").forEach((p, j) => {
                visit(get(p, ["backend"]), ["spec", "rules", i, "http", "paths", j, "backend"]);
            });
        });
    }
    return { backends, resourceBackends };
}

function podTemplateAttributes(raw, layout, selectorKeys, ctx) {
    const labels = get(raw, layout.labels);
    const spec = get(raw, layout.spec);
    const references = [];
    const ref = (type, name, path, what) => {
        if (name === undefined) return;
        if (!isName(name)) {
            ctx.diagnostics.push(diagnostic({
                code: "INVALID_FIELD", severity: "warning", objectId: ctx.objectId, pointer: pointer(path),
                message: `A ${what} reference has no valid name; it was ignored.`,
            }));
            return;
        }
        references.push({ type, name, pointer: pointer(path) });
    };

    if (isPlainObject(spec)) {
        const volumes = get(spec, ["volumes"]);
        if (Array.isArray(volumes)) {
            boundedList(volumes, [...layout.spec, "volumes"], ctx, "volume").forEach((v, i) => {
                if (!isPlainObject(v)) return;
                const base = [...layout.spec, "volumes", i];
                ref("configMap", get(v, ["configMap", "name"]), [...base, "configMap", "name"], "ConfigMap volume");
                ref("secret", get(v, ["secret", "secretName"]), [...base, "secret", "secretName"], "Secret volume");
                ref("persistentVolumeClaim", get(v, ["persistentVolumeClaim", "claimName"]),
                    [...base, "persistentVolumeClaim", "claimName"], "PersistentVolumeClaim volume");
                const sources = get(v, ["projected", "sources"]);
                if (Array.isArray(sources)) {
                    boundedList(sources, [...base, "projected", "sources"], ctx, "projected source").forEach((s, j) => {
                        const sBase = [...base, "projected", "sources", j];
                        ref("configMap", get(s, ["configMap", "name"]), [...sBase, "configMap", "name"], "projected ConfigMap");
                        ref("secret", get(s, ["secret", "name"]), [...sBase, "secret", "name"], "projected Secret");
                    });
                }
            });
        }
        for (const list of ["initContainers", "containers"]) {
            const containers = get(spec, [list]);
            if (!Array.isArray(containers)) continue;
            boundedList(containers, [...layout.spec, list], ctx, list).forEach((c, i) => {
                if (!isPlainObject(c)) return;
                const base = [...layout.spec, list, i];
                const envFrom = get(c, ["envFrom"]);
                if (Array.isArray(envFrom)) {
                    boundedList(envFrom, [...base, "envFrom"], ctx, "envFrom").forEach((e, j) => {
                        ref("configMap", get(e, ["configMapRef", "name"]), [...base, "envFrom", j, "configMapRef", "name"], "envFrom ConfigMap");
                        ref("secret", get(e, ["secretRef", "name"]), [...base, "envFrom", j, "secretRef", "name"], "envFrom Secret");
                    });
                }
                const env = get(c, ["env"]);
                if (Array.isArray(env)) {
                    boundedList(env, [...base, "env"], ctx, "env").forEach((e, j) => {
                        const vf = [...base, "env", j, "valueFrom"];
                        ref("configMap", get(e, ["valueFrom", "configMapKeyRef", "name"]), [...vf, "configMapKeyRef", "name"], "env ConfigMap key");
                        ref("secret", get(e, ["valueFrom", "secretKeyRef", "name"]), [...vf, "secretKeyRef", "name"], "env Secret key");
                    });
                }
            });
        }
    }

    references.sort((a, b) => compareText(a.pointer, b.pointer));
    return {
        podTemplate: {
            pointer: pointer(layout.template),
            labelsPointer: pointer(layout.labels),
            // Only keys that some Service selector in this namespace uses are kept.
            labels: isPlainObject(labels) && selectorKeys?.size ? labelMap(labels, layout.labels, selectorKeys, ctx, "pod label").labels : {},
        },
        references,
    };
}
