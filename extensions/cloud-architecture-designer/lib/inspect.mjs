// Inspection: the outline in pages, and the full detail of one resource or
// relationship with its evidence.
//
// The outline pages come from the same projection as the image (diagram.outline),
// in display order: each resource is followed by the relationships it starts.
// Details come from the retained, unfiltered snapshot, so a hidden element can
// still be inspected explicitly; `visible` says whether the current view shows it.
//
// Two sizes exist for every detail: the complete one (shown in the panel and
// written to a report file) and a bounded one for action responses.

import { createHmac, timingSafeEqual } from "node:crypto";
import { RELATIONSHIPS } from "./graph.mjs";
import { CodedError } from "./worker-jobs.mjs";

export const PAGE_SIZE = 25;
/**
 * Entries per list in a bounded detail (boundDetail): evidence, attribute lists,
 * and outgoing and incoming relationships all use this one cap.
 */
export const MAX_DETAIL_ENTRIES = 25;
export const MAX_DETAIL_RESPONSE_BYTES = 16 * 1024;

const LABELS_NOTE = "Only pod-template label keys used by some Service selector in this namespace are kept.";

// --- Outline pages -------------------------------------------------------------

/** Flattens a diagram outline into display-order entries. */
export function outlineEntries(outline) {
    const entries = [];
    for (const group of outline.groups) {
        for (const r of [...group.resources, ...group.hooks]) {
            entries.push({
                entry: "resource", id: r.id, kind: r.kind, name: r.name, namespace: r.namespace,
                group: group.label, ...(r.hook ? { hook: r.hook } : {}),
            });
            for (const e of r.outgoing) entries.push({ entry: "relationship", id: e.edgeId, type: e.type, from: r.id, to: e.id });
        }
    }
    return entries;
}

// --- Cursors -------------------------------------------------------------------

/** Opaque page cursors, signed per instance and bound to one render ID and revision. */
export class CursorCodec {
    #key;

    constructor(key) {
        this.#key = key;
    }

    #mac(body) {
        return createHmac("sha256", this.#key).update(body).digest("base64url").slice(0, 22);
    }

    encode({ renderId, revision, offset }) {
        const body = Buffer.from(JSON.stringify([renderId, revision, offset])).toString("base64url");
        return `c1.${body}.${this.#mac(body)}`;
    }

    /** @returns {{ renderId: string, revision: number, offset: number }} */
    decode(cursor) {
        const invalid = () => new CodedError("INVALID_INPUT", "cursor was not issued by this canvas instance.", {
            hint: "Call inspect_graph without a cursor to start from the first page.",
        });
        const parts = typeof cursor === "string" ? cursor.split(".") : [];
        if (parts.length !== 3 || parts[0] !== "c1") throw invalid();
        const [, body, mac] = parts;
        const expected = Buffer.from(this.#mac(body));
        const given = Buffer.from(mac);
        if (given.length !== expected.length || !timingSafeEqual(given, expected)) throw invalid();
        const [renderId, revision, offset] = JSON.parse(Buffer.from(body, "base64url").toString("utf8"));
        return { renderId, revision, offset };
    }
}

// --- Details -------------------------------------------------------------------

const endpoint = (byId, id) => {
    const r = byId.get(id);
    return r ? { id, kind: r.kind, name: r.name } : { id };
};

/**
 * Complete detail of one resource or relationship in a snapshot.
 * @param {object} snapshot  retained snapshot (unfiltered)
 * @param {string} id        resource ID or relationship ID
 * @param {Set<string>} hiddenKinds  kinds hidden by the current view
 * @returns {object|null}
 */
export function elementDetail(snapshot, id, hiddenKinds) {
    const byId = new Map(snapshot.resources.map((r) => [r.id, r]));
    const visible = (rid) => byId.has(rid) && !hiddenKinds.has(byId.get(rid).kind);
    const chart = snapshot.provenance.chart ?? null;

    const resource = byId.get(id);
    if (resource) {
        // `resource` is the other end of the relationship.
        const rel = (e, otherId) => ({
            id: e.id, type: e.type, label: RELATIONSHIPS[e.type].label, resource: endpoint(byId, otherId),
            visible: visible(e.from) && visible(e.to),
        });
        const attributes = structuredClone(resource.attributes);
        if (attributes.podTemplate) attributes.podTemplate.labelsNote = LABELS_NOTE;
        return {
            entry: "resource",
            id: resource.id,
            provider: resource.provider,
            group: resource.group,
            version: resource.version,
            kind: resource.kind,
            scope: resource.scope,
            namespace: resource.namespace,
            name: resource.name,
            hook: resource.hook?.events ?? null,
            visible: visible(resource.id),
            chart,
            sources: resource.sources,
            attributes,
            outgoing: snapshot.edges.filter((e) => e.from === id).map((e) => rel(e, e.to)),
            incoming: snapshot.edges.filter((e) => e.to === id).map((e) => rel(e, e.from)),
            diagnostics: snapshot.diagnostics.filter((d) => d.objectId === id),
        };
    }

    const edge = snapshot.edges.find((e) => e.id === id);
    if (edge) {
        return {
            entry: "relationship",
            id: edge.id,
            type: edge.type,
            label: RELATIONSHIPS[edge.type].label,
            meaning: RELATIONSHIPS[edge.type].meaning,
            from: endpoint(byId, edge.from),
            to: endpoint(byId, edge.to),
            visible: visible(edge.from) && visible(edge.to),
            evidence: edge.evidence,
            diagnostics: [],
        };
    }
    return null;
}

/** Copies a value with every array and object capped at `cap` entries. Reports whether anything was cut. */
function capDeep(value, cap) {
    let truncated = false;
    const walk = (v) => {
        if (Array.isArray(v)) {
            if (v.length > cap) truncated = true;
            return v.slice(0, cap).map(walk);
        }
        if (v && typeof v === "object") {
            const entries = Object.entries(v);
            if (entries.length > cap) truncated = true;
            return Object.fromEntries(entries.slice(0, cap).map(([k, x]) => [k, walk(x)]));
        }
        return v;
    };
    return { value: walk(value), truncated };
}

/**
 * The bounded form of a detail for an action response: at most `cap`
 * relationships per direction, evidence entries and attribute list entries.
 * Diagnostics are left to the response envelope. Returns { detail, truncated }.
 */
export function boundDetail(full, cap) {
    const { diagnostics, ...rest } = full;
    if (full.entry === "relationship") {
        return {
            detail: {
                ...rest,
                evidence: full.evidence.slice(0, cap),
                evidenceCount: full.evidence.length,
                evidenceTruncated: full.evidence.length > cap,
            },
            truncated: full.evidence.length > cap,
        };
    }
    const attrs = capDeep(full.attributes, cap);
    const detail = {
        ...rest,
        attributes: attrs.value,
        ...(attrs.truncated ? { attributesTruncated: true } : {}),
        outgoing: full.outgoing.slice(0, cap),
        outgoingCount: full.outgoing.length,
        incoming: full.incoming.slice(0, cap),
        incomingCount: full.incoming.length,
        relationshipsTruncated: full.outgoing.length > cap || full.incoming.length > cap,
    };
    return { detail, truncated: attrs.truncated || detail.relationshipsTruncated };
}
