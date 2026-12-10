// Diagram: one view projection in, Graphviz DOT plus a legend and a text
// outline out. All three come from the same projection, so they agree.
//
// Visual language (distinguishable without colour):
//   routes to, selects Pods          solid, heavy, dark   (the main Ingress → Service → workload path)
//   uses ConfigMap, uses Secret      dashed, light, grey
//   mounts PVC                       dotted, light, grey
// Every edge also carries a text label.

import { escapeHtmlLabel } from "./dot-label.mjs";
import { resolveIcon } from "./icons.mjs";
import { BUILTIN_SCOPES } from "./kubernetes.mjs";
import { RELATIONSHIPS } from "./graph.mjs";

const ICON_PT = 36; // 48 CSS px
const MAX_LINE = 28;
const MAX_LINES = 3;

/** Graphviz styling of each relationship type. Its label comes from RELATIONSHIPS (graph.mjs). */
const EDGE_STYLES = {
    routes_to: { style: "solid", penwidth: 2, color: "#1f2328", arrowhead: "normal", line: "solid" },
    selects_pods: { style: "solid", penwidth: 2, color: "#1f2328", arrowhead: "normal", line: "solid" },
    uses_configmap: { style: "dashed", penwidth: 1.2, color: "#6e7781", arrowhead: "onormal", line: "dashed" },
    uses_secret: { style: "dashed", penwidth: 1.2, color: "#6e7781", arrowhead: "onormal", line: "dashed" },
    mounts_pvc: { style: "dotted", penwidth: 1.5, color: "#6e7781", arrowhead: "onormal", line: "dotted" },
};
const EDGE_ORDER = Object.keys(EDGE_STYLES);

function compareText(a, b) {
    return a < b ? -1 : a > b ? 1 : 0;
}

/** A DOT double-quoted ID. Resource IDs are percent-encoded, but quote defensively anyway. */
function quote(id) {
    return `"${String(id).replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;
}

/** Splits a long name at separators into at most MAX_LINES lines; marks truncation with an ellipsis. */
export function wrapName(name) {
    if (name.length <= MAX_LINE) return [name];
    const parts = name.split(/(?<=[-.:_/])/);
    const lines = [];
    let current = "";
    for (const part of parts) {
        for (let piece = part; piece.length; ) {
            const room = MAX_LINE - current.length;
            if (piece.length <= room) {
                current += piece;
                piece = "";
            } else if (current.length) {
                lines.push(current);
                current = "";
            } else {
                lines.push(piece.slice(0, MAX_LINE));
                piece = piece.slice(MAX_LINE);
            }
        }
    }
    if (current) lines.push(current);
    if (lines.length > MAX_LINES) {
        const kept = lines.slice(0, MAX_LINES);
        kept[MAX_LINES - 1] = kept[MAX_LINES - 1].slice(0, MAX_LINE - 1) + "…";
        return kept;
    }
    return lines;
}

/** Built-in kinds get their Kubernetes icon; custom and unknown kinds get the generic one. */
function iconFor(registry, node) {
    return BUILTIN_SCOPES.has(`${node.group}/${node.kind}`) ? resolveIcon(registry, node.kind) : registry.fallback;
}

function groupKey(node, view) {
    if (view.groupBy === "none") return "";
    return node.namespace ?? "~";
}

function groupLabel(key, view) {
    if (view.groupBy === "none") return "";
    return key === "~" ? "cluster-scoped and unscoped" : `namespace ${key}`;
}

function nodeLabel(node, icon, view) {
    const rows = [
        `<TR><TD FIXEDSIZE="TRUE" WIDTH="${ICON_PT}" HEIGHT="${ICON_PT}"><IMG SRC="${icon.ref}"/></TD></TR>`,
        `<TR><TD><FONT POINT-SIZE="9" COLOR="#57606a">${escapeHtmlLabel(node.kind)}</FONT></TD></TR>`,
        ...wrapName(node.name).map((line) => `<TR><TD><B>${escapeHtmlLabel(line)}</B></TD></TR>`),
    ];
    const notes = [];
    if (view.groupBy === "none" && node.namespace) notes.push(`ns ${node.namespace}`);
    if (node.attributes.replicas) notes.push(`replicas ${node.attributes.replicas.value}`);
    if (node.hook) notes.push(`hook ${node.hook.events.join(", ") || "(no events)"}`);
    if (notes.length) rows.push(`<TR><TD><FONT POINT-SIZE="9" COLOR="#57606a">${escapeHtmlLabel(notes.join(" · "))}</FONT></TD></TR>`);
    return `<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="1" CELLPADDING="0">${rows.join("")}</TABLE>>`;
}

function describeHidden(hidden) {
    if (!hidden.nodes) return null;
    const kinds = Object.entries(hidden.byKind).sort(([a], [b]) => compareText(a, b)).map(([k, n]) => `${n} ${k}`).join(", ");
    return `Hidden: ${kinds}; ${hidden.edges} relationship${hidden.edges === 1 ? "" : "s"}`;
}

/**
 * @param {object} projection  from projectView
 * @param {object} snapshot    for provenance
 * @param {object} registry    icon registry
 */
export function buildDiagram(projection, snapshot, registry) {
    const { view, nodes, edges, hidden } = projection;
    const p = snapshot.provenance;

    // Groups in a stable order: namespaces alphabetically, unscoped last; hooks in their own sub-group.
    const groups = new Map();
    for (const node of nodes) {
        const key = groupKey(node, view);
        if (!groups.has(key)) groups.set(key, { key, label: groupLabel(key, view), main: [], hooks: [] });
        groups.get(key)[node.hook ? "hooks" : "main"].push(node);
    }
    const orderedGroups = [...groups.values()].sort((a, b) => (a.key === "~") - (b.key === "~") || compareText(a.key, b.key));

    const images = new Map();
    const nodeLine = (node) => {
        const icon = iconFor(registry, node);
        images.set(icon.ref, { name: icon.ref, width: "48px", height: "48px" });
        return `    ${quote(node.id)} [label=${nodeLabel(node, icon, view)}];`;
    };

    const lines = [];
    orderedGroups.forEach((group, i) => {
        const hookBlock = group.hooks.length ? [
            `    subgraph cluster_g${i}_hooks {`,
            '      label=<<FONT POINT-SIZE="10">Helm hooks</FONT>>; style="rounded,filled"; fillcolor="#fff8c5"; color="#d4a72c"; fontcolor="#7d4e00";',
            ...group.hooks.map((n) => "  " + nodeLine(n)),
            "    }",
        ] : [];
        if (view.groupBy === "none") {
            lines.push(...group.main.map(nodeLine), ...hookBlock);
            return;
        }
        lines.push(
            `  subgraph cluster_g${i} {`,
            `    label=<${escapeHtmlLabel(group.label)}>; style="rounded,dashed"; color="#8c959f"; fontcolor="#57606a"; fontsize=10; margin=14;`,
            ...group.main.map(nodeLine),
            ...hookBlock,
            "  }",
        );
    });

    const edgeLines = edges.map((e) => {
        const s = EDGE_STYLES[e.type];
        return `  ${quote(e.from)} -> ${quote(e.to)} [label=<${escapeHtmlLabel(RELATIONSHIPS[e.type].label)}>, style=${s.style}, penwidth=${s.penwidth}, color="${s.color}", arrowhead=${s.arrowhead}];`;
    });

    const typesShown = EDGE_ORDER.filter((t) => edges.some((e) => e.type === t));
    const legend = {
        entries: ["solid", "dashed", "dotted"]
            .map((line) => ({ line, labels: typesShown.filter((t) => EDGE_STYLES[t].line === line).map((t) => RELATIONSHIPS[t].label) }))
            .filter((x) => x.labels.length),
        hidden: describeHidden(hidden),
    };
    // Short lines keep the title narrower than the graph, so fit-to-width does not shrink the resources.
    const mode = p.mode === "client" ? "Declared, client-rendered configuration" : "Declared configuration";
    const producer = p.producerVersion ? `${p.producer} ${p.producerVersion}` : p.producer;
    const small = (text) => `<TR><TD ALIGN="LEFT"><FONT POINT-SIZE="9" COLOR="#57606a">${escapeHtmlLabel(text)}</FONT></TD></TR>`;
    const titleRows = [
        `<TR><TD ALIGN="LEFT"><FONT POINT-SIZE="14"><B>${escapeHtmlLabel(`${p.release} · ${p.profile}`)}</B></FONT></TD></TR>`,
        small(mode),
        small(producer),
        small(`${nodes.length} resource${nodes.length === 1 ? "" : "s"} · ${edges.length} relationship${edges.length === 1 ? "" : "s"}`),
        ...(legend.hidden ? [small(legend.hidden)] : []),
        ...legend.entries.map((x) => small(`${x.line} line: ${x.labels.join(", ")}`)),
    ];

    const dot = [
        "digraph architecture {",
        `  graph [rankdir=${view.direction}, bgcolor="white", pad="0.3", nodesep="0.5", ranksep="0.65", newrank=true,`,
        `         fontname="Arial", labelloc="t", labeljust="l", label=<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="1" CELLPADDING="0">${titleRows.join("")}</TABLE>>];`,
        '  node [shape=none, margin="0.06,0.04", fontname="Arial", fontsize=11, fontcolor="#1f2328"];',
        '  edge [fontname="Arial", fontsize=9, fontcolor="#57606a", arrowsize=0.7];',
        ...lines,
        ...edgeLines,
        "}",
    ].join("\n");

    return {
        dot,
        images: [...images.values()].sort((a, b) => compareText(a.name, b.name)),
        legend,
        outline: buildOutline(projection, orderedGroups),
    };
}

/** The text equivalent of the image: groups, resources and their relationships, in display order. */
function buildOutline(projection, orderedGroups) {
    const label = new Map(projection.nodes.map((n) => [n.id, `${n.kind} ${n.name}`]));
    const out = new Map();
    const into = new Map();
    for (const e of projection.edges) {
        if (!out.has(e.from)) out.set(e.from, []);
        if (!into.has(e.to)) into.set(e.to, []);
        out.get(e.from).push({ type: e.type, label: RELATIONSHIPS[e.type].label, id: e.to, name: label.get(e.to), edgeId: e.id });
        into.get(e.to).push({ type: e.type, label: RELATIONSHIPS[e.type].label, id: e.from, name: label.get(e.from), edgeId: e.id });
    }
    const entry = (n) => ({
        id: n.id,
        kind: n.kind,
        name: n.name,
        namespace: n.namespace,
        hook: n.hook?.events ?? null,
        outgoing: out.get(n.id) ?? [],
        incoming: into.get(n.id) ?? [],
    });
    return {
        groups: orderedGroups.map((g) => ({
            label: g.label || "all resources",
            resources: g.main.map(entry),
            hooks: g.hooks.map(entry),
        })),
        hidden: projection.hidden,
    };
}
