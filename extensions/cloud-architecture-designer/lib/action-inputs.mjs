// Action inputs: shape validation for every action the agent or the panel can
// call. Pure functions: each takes the raw input and returns it (or the value
// the action needs), or throws CodedError("INVALID_INPUT"). State checks such as
// revisions and readiness stay in the canvas instance, which owns that state.

import { CodedError } from "./worker-jobs.mjs";
import { isPrintable, safeText } from "./diagnostics.mjs";
import { parseTarget } from "./publish.mjs";
import { INTENTS, MAX_REQUEST_TEXT_BYTES, REPORT_STATUSES, REQUEST_ID_PATTERN } from "./requests.mjs";

const RENDER_ID = /^r-[0-9a-f]{16}$/;
const MAX_ID_LENGTH = 2048;
const MAX_CURSOR_LENGTH = 512;

/** Checks that `input` is a plain object with only `allowed` keys. Returns the object. */
function objectInput(input, allowed) {
    const value = input ?? {};
    if (typeof value !== "object" || Array.isArray(value)) {
        throw new CodedError("INVALID_INPUT", "Input must be a JSON object.");
    }
    const unexpected = Object.keys(value).filter((k) => !allowed.includes(k));
    if (unexpected.length) {
        throw new CodedError("INVALID_INPUT",
            `Unexpected properties: ${unexpected.slice(0, 5).map((k) => safeText(k, 40)).join(", ")}. Accepted: ${allowed.join(", ")}.`);
    }
    return value;
}

/** submit_manifests: exactly { contractPath: string }. Returns contractPath. */
export function validateSubmitInput(input) {
    const value = input ?? {};
    if (typeof value !== "object" || Array.isArray(value)) {
        throw new CodedError("INVALID_INPUT", "Input must be an object with one property, contractPath.");
    }
    const unexpected = Object.keys(value).filter((k) => k !== "contractPath");
    if (unexpected.length) {
        throw new CodedError("INVALID_INPUT",
            `Unexpected properties: ${unexpected.slice(0, 5).map((k) => safeText(k, 40)).join(", ")}. Only contractPath is accepted.`);
    }
    if (typeof value.contractPath !== "string") {
        throw new CodedError("INVALID_INPUT", "contractPath is required and must be a string.");
    }
    return value.contractPath;
}

/** inspect_graph: { renderId, id?, cursor? }. */
export function validateInspectInput(input) {
    const value = objectInput(input, ["renderId", "id", "cursor"]);
    if (typeof value.renderId !== "string" || !RENDER_ID.test(value.renderId)) {
        throw new CodedError("INVALID_INPUT", "renderId is required: the renderId returned by the latest submit_manifests call.");
    }
    if (value.id !== undefined && (typeof value.id !== "string" || !value.id || value.id.length > MAX_ID_LENGTH || !isPrintable(value.id))) {
        throw new CodedError("INVALID_INPUT", "id must be a resource ID or relationship ID taken from the outline.");
    }
    if (value.cursor !== undefined && (typeof value.cursor !== "string" || value.cursor.length > MAX_CURSOR_LENGTH)) {
        throw new CodedError("INVALID_INPUT", "cursor must be the nextCursor value from a previous inspect_graph response.");
    }
    if (value.id !== undefined && value.cursor !== undefined) {
        throw new CodedError("INVALID_INPUT", "Pass either id (one element) or cursor (the next outline page), not both.");
    }
    return value;
}

/** set_view: { expectedRevision, changes: { groupBy?, direction?, hiddenKinds? } }. Values are checked by normalizeView. */
export function validateSetViewInput(input) {
    const value = objectInput(input, ["expectedRevision", "changes"]);
    if (!Number.isSafeInteger(value.expectedRevision) || value.expectedRevision < 0) {
        throw new CodedError("INVALID_INPUT", "expectedRevision is required: the current revision, a whole number.");
    }
    const changes = value.changes;
    if (!changes || typeof changes !== "object" || Array.isArray(changes)) {
        throw new CodedError("INVALID_INPUT", "changes is required: an object with any of groupBy, direction and hiddenKinds.");
    }
    objectInput(changes, ["groupBy", "direction", "hiddenKinds"]);
    return value;
}

/** compare_snapshots: { baseRenderId, targetRenderId }. */
export function validateCompareInput(input) {
    const value = objectInput(input, ["baseRenderId", "targetRenderId"]);
    for (const key of ["baseRenderId", "targetRenderId"]) {
        if (typeof value[key] !== "string" || !RENDER_ID.test(value[key])) {
            throw new CodedError("INVALID_INPUT", `${key} is required: a renderId returned by submit_manifests.`);
        }
    }
    return value;
}

/** publish_diagram: { expectedRevision, target?, updateDocs?, overwrite? }. */
export function validatePublishInput(input) {
    const value = objectInput(input, ["expectedRevision", "target", "updateDocs", "overwrite"]);
    if (!Number.isSafeInteger(value.expectedRevision) || value.expectedRevision < 0) {
        throw new CodedError("INVALID_INPUT", "expectedRevision is required: the revision whose image should be published.");
    }
    if (value.updateDocs !== undefined && typeof value.updateDocs !== "boolean") {
        throw new CodedError("INVALID_INPUT", "updateDocs must be true or false.");
    }
    if (value.overwrite !== undefined && typeof value.overwrite !== "boolean") {
        throw new CodedError("INVALID_INPUT", "overwrite must be true or false.");
    }
    if (value.target !== undefined) parseTarget(value.target);
    return value;
}

/** save_view: { expectedRevision }. No path: the view file is always docs/diagrams/<release>.<profile>.view.yaml. */
export function validateSaveViewInput(input) {
    const value = objectInput(input, ["expectedRevision"]);
    if (!Number.isSafeInteger(value.expectedRevision) || value.expectedRevision < 0) {
        throw new CodedError("INVALID_INPUT", "expectedRevision is required: the current revision, a whole number.");
    }
    return value;
}

/** clear_selection (panel only): {}. */
export function validateClearSelectionInput(input) {
    return objectInput(input, []);
}

// --- Canvas requests -------------------------------------------------------------

const REQUEST_TEXT_ALLOWED = /[\n\t]/g;

/** A requestId issued by create_request. */
function requestId(value) {
    if (typeof value !== "string" || !REQUEST_ID_PATTERN.test(value)) {
        throw new CodedError("INVALID_INPUT", "requestId is required: the ID from the canvas request, q- followed by 16 hexadecimal digits.");
    }
    return value;
}

/**
 * create_request (panel only): { intent, text, renderId, elementId }.
 * Returns the input with text normalized (CRLF to LF, trimmed). An ask or a
 * change needs words; a refresh may have none.
 */
export function validateCreateRequestInput(input) {
    const value = objectInput(input, ["intent", "text", "renderId", "elementId"]);
    if (!INTENTS.includes(value.intent)) {
        throw new CodedError("INVALID_INPUT", `intent must be one of ${INTENTS.join(", ")}.`);
    }
    if (typeof value.text !== "string") throw new CodedError("INVALID_INPUT", "text is required: the user's words, possibly empty for a refresh.");
    const text = value.text.replace(/\r\n?/g, "\n").trim();
    if (Buffer.byteLength(text, "utf8") > MAX_REQUEST_TEXT_BYTES) {
        throw new CodedError("INVALID_INPUT", `text is longer than ${MAX_REQUEST_TEXT_BYTES} bytes of UTF-8.`);
    }
    if (!isPrintable(text.replace(REQUEST_TEXT_ALLOWED, " "))) {
        throw new CodedError("INVALID_INPUT", "text may contain line breaks and tabs, but no other control or direction-override characters.");
    }
    if (!text && value.intent !== "refresh") throw new CodedError("INVALID_INPUT", "Type a question or request first.");
    if (typeof value.renderId !== "string" || !RENDER_ID.test(value.renderId)) {
        throw new CodedError("INVALID_INPUT", "renderId is required: the render the selected item belongs to.");
    }
    if (typeof value.elementId !== "string" || !value.elementId || value.elementId.length > MAX_ID_LENGTH || !isPrintable(value.elementId)) {
        throw new CodedError("INVALID_INPUT", "elementId must be a resource ID or relationship ID from the outline.");
    }
    return { intent: value.intent, text, renderId: value.renderId, elementId: value.elementId };
}

/** get_change_request and dismiss_request: { requestId }. Returns requestId. */
export function validateRequestIdInput(input) {
    return requestId(objectInput(input, ["requestId"]).requestId);
}

/** report_interaction: { requestId, status }. */
export function validateReportInput(input) {
    const value = objectInput(input, ["requestId", "status"]);
    requestId(value.requestId);
    if (!REPORT_STATUSES.includes(value.status)) {
        throw new CodedError("INVALID_INPUT", `status must be one of ${REPORT_STATUSES.join(", ")}.`);
    }
    return value;
}

// --- The before/after workflow ------------------------------------------------------

const ROLE_VALUES = ["baseline", "working_tree"];

/**
 * submit_manifests' optional association: { requestId, role } next to contractPath.
 * Both or neither. Returns { input, association }: `input` without the two fields, so the
 * submission itself is validated exactly as before, and association or null.
 */
export function validateAssociationInput(input) {
    if (!input || typeof input !== "object" || Array.isArray(input)) return { input, association: null };
    const has = (k) => Object.hasOwn(input, k);
    if (!has("requestId") && !has("role")) return { input, association: null };
    if (!has("requestId") || !has("role")) {
        throw new CodedError("INVALID_INPUT", "requestId and role go together: pass both to tie a render to a canvas request, or neither.");
    }
    const id = requestId(input.requestId);
    if (!ROLE_VALUES.includes(input.role)) {
        throw new CodedError("INVALID_INPUT", `role must be one of ${ROLE_VALUES.join(", ")}.`);
    }
    const { requestId: _id, role, ...rest } = input;
    return { input: rest, association: { requestId: id, role } };
}

/** show_render (panel only): { renderId, elementId? }. */
export function validateShowRenderInput(input) {
    const value = objectInput(input, ["renderId", "elementId"]);
    if (typeof value.renderId !== "string" || !RENDER_ID.test(value.renderId)) {
        throw new CodedError("INVALID_INPUT", "renderId is required: a retained render's ID.");
    }
    if (value.elementId !== undefined
        && (typeof value.elementId !== "string" || !value.elementId || value.elementId.length > MAX_ID_LENGTH || !isPrintable(value.elementId))) {
        throw new CodedError("INVALID_INPUT", "elementId must be a resource ID or relationship ID from the outline.");
    }
    return { renderId: value.renderId, elementId: value.elementId };
}
