// Diagnostics: stable codes, severities and safe, bounded messages.
//
// A diagnostic never carries manifest or contract payload. Messages are built
// by this extension from fixed text plus identifiers (kind, name, ID, JSON
// Pointer, document number, line and column). Library error messages are not
// passed through, because YAML parser messages can quote the input.

export const MAX_INLINE_DIAGNOSTICS = 10;
export const MAX_RETAINED_DIAGNOSTICS = 1000;
const MAX_MESSAGE = 300;

const SEVERITY_RANK = { error: 0, warning: 1, info: 2 };

// C0/C1 controls, plus bidirectional overrides and isolates that could make
// displayed text read differently from its bytes.
const UNSAFE_CHARS = /[\u0000-\u001f\u007f-\u009f‪-‮⁦-⁩]/g;

/** True when the string has no control or bidirectional-override characters. */
export function isPrintable(value) {
    UNSAFE_CHARS.lastIndex = 0;
    return !UNSAFE_CHARS.test(value);
}

/** Display-safe text: unsafe characters replaced, length bounded. */
export function safeText(value, max = 200) {
    const text = String(value).replace(UNSAFE_CHARS, "�");
    return text.length > max ? text.slice(0, max - 1) + "…" : text;
}

/**
 * Builds a diagnostic with only allowlisted fields.
 * @param {object} d
 * @param {string} d.code       stable code, e.g. "UNSUPPORTED_OBJECT"
 * @param {"error"|"warning"|"info"} d.severity
 * @param {string} d.message    text built by the extension
 * @param {string} [d.objectId] resource ID
 * @param {string} [d.pointer]  RFC 6901 JSON Pointer within the object or contract
 * @param {number} [d.document] 1-based YAML document number
 * @param {number} [d.line]     1-based
 * @param {number} [d.column]   1-based
 * @param {{kind: string, name: string}} [d.target]
 */
export function diagnostic({ code, severity, message, objectId, pointer, document, line, column, target }) {
    const out = { code, severity, message: safeText(message, MAX_MESSAGE) };
    if (objectId != null) out.objectId = safeText(objectId, 600);
    if (pointer != null) out.pointer = safeText(pointer, 300);
    if (Number.isInteger(document)) out.document = document;
    if (Number.isInteger(line)) out.line = line;
    if (Number.isInteger(column)) out.column = column;
    if (target) out.target = { kind: safeText(target.kind, 100), name: safeText(target.name, 260) };
    return out;
}

function compareText(a, b) {
    return a < b ? -1 : a > b ? 1 : 0;
}

/** Deterministic order: severity, object, pointer, document, line, code. */
export function sortDiagnostics(list) {
    return [...list].sort((a, b) =>
        (SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity])
        || compareText(a.objectId ?? "", b.objectId ?? "")
        || compareText(a.pointer ?? "", b.pointer ?? "")
        || (a.document ?? 0) - (b.document ?? 0)
        || (a.line ?? 0) - (b.line ?? 0)
        || compareText(a.code, b.code));
}

/**
 * The inline slice used in action responses.
 * @param {object[]} list  the retained diagnostics
 * @param {number} [max]   how many to return inline
 * @param {number} [total] how many there were before retention cut `list`
 *   (MAX_RETAINED_DIAGNOSTICS); diagnosticCount always reports it, and
 *   diagnosticsRetainedTruncated says that even a report file cannot list them all.
 */
export function boundDiagnostics(list, max = MAX_INLINE_DIAGNOSTICS, total = list.length) {
    const inline = list.slice(0, max);
    return {
        diagnostics: inline,
        diagnosticCount: total,
        diagnosticsTruncated: total > inline.length,
        ...(total > list.length ? { diagnosticsRetainedTruncated: true, diagnosticsRetained: list.length } : {}),
    };
}
