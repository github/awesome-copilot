// View: presentation settings applied to a snapshot's full graph.
//
// The image, legend and outline are all produced from one projection, so they
// always agree. Hiding a kind removes its nodes and every incident edge from
// the projection; the full graph stays available for inspection and comparison.

export const DEFAULT_VIEW = Object.freeze({ groupBy: "namespace", direction: "TB", hiddenKinds: Object.freeze([]) });

export const VIEW_LIMITS = Object.freeze({ maxHiddenKinds: 50 });

/** Validates and normalizes a complete view. Returns { view } or { error }. */
export function normalizeView(view) {
    const out = { ...DEFAULT_VIEW, ...view };
    if (out.groupBy !== "namespace" && out.groupBy !== "none") return { error: 'groupBy must be "namespace" or "none".' };
    if (out.direction !== "TB" && out.direction !== "LR") return { error: 'direction must be "TB" or "LR".' };
    if (!Array.isArray(out.hiddenKinds) || out.hiddenKinds.length > VIEW_LIMITS.maxHiddenKinds
        || !out.hiddenKinds.every((k) => typeof k === "string" && /^[A-Za-z][A-Za-z0-9]{0,62}$/.test(k))) {
        return { error: `hiddenKinds must be a list of at most ${VIEW_LIMITS.maxHiddenKinds} Kubernetes kind names.` };
    }
    return { view: { groupBy: out.groupBy, direction: out.direction, hiddenKinds: [...new Set(out.hiddenKinds)].sort() } };
}

/**
 * @param {{ resources: object[], edges: object[] }} snapshot
 * @param {typeof DEFAULT_VIEW} view
 */
export function projectView(snapshot, view) {
    const hidden = new Set(view.hiddenKinds);
    const nodes = snapshot.resources.filter((r) => !hidden.has(r.kind));
    const visibleIds = new Set(nodes.map((n) => n.id));
    const edges = snapshot.edges.filter((e) => visibleIds.has(e.from) && visibleIds.has(e.to));

    // A Map, not {}: a kind such as "constructor" must not read an inherited Object property.
    const hiddenByKind = new Map();
    for (const r of snapshot.resources) if (hidden.has(r.kind)) hiddenByKind.set(r.kind, (hiddenByKind.get(r.kind) ?? 0) + 1);
    return {
        view,
        nodes,
        edges,
        hidden: {
            nodes: snapshot.resources.length - nodes.length,
            edges: snapshot.edges.length - edges.length,
            byKind: Object.fromEntries(hiddenByKind),
        },
    };
}
