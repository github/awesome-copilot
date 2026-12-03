// Prepares untrusted evidence for a model prompt. JSON quoting keeps it out of the
// instruction channel; this also bounds it and drops recording identifiers so
// evidence can never supply a token or canvas target.
const RECORDING_KEYS = new Set(["queueId", "reviewToken", "instanceId", "canvasId"]);
const MAX_STRING = 20000;
const MAX_ITEMS = 100;
const MAX_DEPTH = 10;
// C0/C1 controls (except tab and newline) plus bidi and zero-width format characters.
const HIDDEN_CHARS = /[\u0000-\u0008\u000B-\u001F\u007F-\u009F\u200B-\u200F\u202A-\u202E\u2060-\u2064\u2066-\u2069\uFEFF]/g;

function text(value) {
    const clean = value.replace(/\r\n?/g, "\n").replace(HIDDEN_CHARS, "");
    return clean.length > MAX_STRING
        ? `${clean.slice(0, MAX_STRING)}… [truncated ${clean.length - MAX_STRING} characters]`
        : clean;
}

export function untrustedPromptData(value, depth = 0) {
    if (typeof value === "string") return text(value);
    if (typeof value === "number" || typeof value === "boolean" || value === null) return value;
    if (depth >= MAX_DEPTH || typeof value !== "object") return undefined;
    if (Array.isArray(value)) {
        const items = value.slice(0, MAX_ITEMS).map((entry) => untrustedPromptData(entry, depth + 1) ?? null);
        if (value.length > MAX_ITEMS) items.push(`[${value.length - MAX_ITEMS} more items omitted]`);
        return items;
    }
    const result = {};
    for (const [key, entry] of Object.entries(value)) {
        if (RECORDING_KEYS.has(key)) continue;
        const clean = untrustedPromptData(entry, depth + 1);
        if (clean !== undefined) result[text(key)] = clean;
    }
    return result;
}

export function untrustedPromptJson(value, space) {
    return JSON.stringify(untrustedPromptData(value), null, space);
}

// Reviewers only need each check's text and state; ids and revisions are board-mutation handles.
export function checklistPromptData(checklist) {
    return Array.isArray(checklist) ? checklist.map(({ text, checked }) => ({ text, checked })) : [];
}
