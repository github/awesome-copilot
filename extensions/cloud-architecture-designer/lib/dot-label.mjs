// Graphviz label text: a pure helper for DOT generation (diagram.mjs). No I/O, no other imports.

/**
 * Text placed inside a Graphviz HTML-like label. Backslashes are doubled
 * because Graphviz expands \N, \G and \E (node, graph, edge names) even
 * inside HTML labels; XML entities alone do not prevent that.
 */
export function escapeHtmlLabel(text) {
    return String(text)
        .replace(/[\r\n\t]+/g, " ")
        .replace(/\\/g, "\\\\")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}
