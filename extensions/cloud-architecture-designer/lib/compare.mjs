// Semantic comparison of two retained snapshots, before any view filtering.
//
// Compared: resource identity (added or removed IDs), Helm hook events,
// declared workload replicas, Service ports (name, protocol, port,
// targetPort), relationship identity, and the evidence behind relationships
// present in both (rendered object, JSON Pointer, field and value).
//
// Not compared: render IDs, receipt and generation times, provenance (shown
// separately), the view, and any manifest field outside the sanitized
// projection. Identical manifests therefore give an empty diff.
//
// Each relationship change also carries its display text: label ("selects Pods"),
// fromLabel and toLabel ("Service checkout"), named from the snapshot the
// relationship is in (the target, or the base for a removed one).

import { RELATIONSHIPS } from "./graph.mjs";

const compareText = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

export const COMPARED_FIELDS_NOTE = "Compares resource identity, Helm hooks, declared replicas, Service ports and relationships "
    + "with their evidence. Other manifest fields, timestamps and the view are not compared, so an empty diff "
    + "does not mean the manifests are byte-for-byte identical.";

// Sorted, so the same ports in another order are no change.
const ports = (r) => (r.attributes.ports ?? [])
    .map(({ name, protocol, port, targetPort }) => ({ name, protocol, port, targetPort }))
    .sort((a, b) => compareText(JSON.stringify(a), JSON.stringify(b)));
const replicas = (r) => r.attributes.replicas?.value ?? null;
const hook = (r) => r.hook?.events ?? null;

const RESOURCE_FIELDS = [
    ["hook", hook],
    ["replicas", replicas],
    ["ports", ports],
];

const evidenceKey = (e) => JSON.stringify([e.objectId, e.pointer, e.field, e.value ?? null]);
const evidenceItem = (e) => ({ objectId: e.objectId, pointer: e.pointer, field: e.field, ...(e.value !== undefined ? { value: e.value } : {}) });

/**
 * @returns {{ changes: object[], totals: object }} changes sorted: resources first, then relationships, each by ID and field
 */
export function compareGraphs(base, target) {
    const changes = [];
    const baseRes = new Map(base.resources.map((r) => [r.id, r]));
    const targetRes = new Map(target.resources.map((r) => [r.id, r]));
    const identity = (r) => ({ kind: r.kind, name: r.name, namespace: r.namespace });

    for (const [id, r] of targetRes) if (!baseRes.has(id)) changes.push({ entry: "resource", change: "added", id, ...identity(r) });
    for (const [id, r] of baseRes) if (!targetRes.has(id)) changes.push({ entry: "resource", change: "removed", id, ...identity(r) });
    for (const [id, after] of targetRes) {
        const before = baseRes.get(id);
        if (!before) continue;
        for (const [field, read] of RESOURCE_FIELDS) {
            const a = read(before);
            const b = read(after);
            if (JSON.stringify(a) !== JSON.stringify(b)) {
                changes.push({ entry: "resource", change: "changed", id, ...identity(after), field, before: a, after: b });
            }
        }
    }

    const baseEdges = new Map(base.edges.map((e) => [e.id, e]));
    const targetEdges = new Map(target.edges.map((e) => [e.id, e]));
    // `resources` is the snapshot the relationship is in. An endpoint missing from it is named by its ID.
    const ends = (e, resources) => {
        const named = (id) => (resources.has(id) ? `${resources.get(id).kind} ${resources.get(id).name}` : id);
        return { type: e.type, from: e.from, to: e.to, label: RELATIONSHIPS[e.type].label, fromLabel: named(e.from), toLabel: named(e.to) };
    };
    for (const [id, e] of targetEdges) if (!baseEdges.has(id)) changes.push({ entry: "relationship", change: "added", id, ...ends(e, targetRes) });
    for (const [id, e] of baseEdges) if (!targetEdges.has(id)) changes.push({ entry: "relationship", change: "removed", id, ...ends(e, baseRes) });
    for (const [id, after] of targetEdges) {
        const before = baseEdges.get(id);
        if (!before) continue;
        const was = new Map(before.evidence.map((e) => [evidenceKey(e), e]));
        const now = new Map(after.evidence.map((e) => [evidenceKey(e), e]));
        const added = [...now].filter(([k]) => !was.has(k)).map(([, e]) => evidenceItem(e));
        const removed = [...was].filter(([k]) => !now.has(k)).map(([, e]) => evidenceItem(e));
        if (added.length || removed.length) {
            changes.push({ entry: "relationship", change: "changed", id, ...ends(after, targetRes), field: "evidence", added, removed });
        }
    }

    const order = { resource: 0, relationship: 1 };
    changes.sort((a, b) => (order[a.entry] - order[b.entry]) || compareText(a.id, b.id) || compareText(a.field ?? "", b.field ?? ""));

    const count = (entry, change) => new Set(changes.filter((c) => c.entry === entry && c.change === change).map((c) => c.id)).size;
    const totals = {
        resources: { added: count("resource", "added"), removed: count("resource", "removed"), changed: count("resource", "changed") },
        relationships: { added: count("relationship", "added"), removed: count("relationship", "removed"), changed: count("relationship", "changed") },
        changes: changes.length,
    };
    return { changes, totals };
}
