import { randomUUID } from "node:crypto";

const MAX_CHECKS = 20;
const MAX_CHECK_LENGTH = 12000;

export const REVIEW_CHECKS_SCHEMA = {
    anyOf: [
        { type: "string", maxLength: MAX_CHECK_LENGTH },
        { type: "array", maxItems: MAX_CHECKS, items: { type: "string", minLength: 1, maxLength: MAX_CHECK_LENGTH } },
    ],
};

function checklistError(message) {
    return Object.assign(new Error(message), { handoff: false });
}

function suggestedChecks(value) {
    if (value === undefined) return [];
    if (typeof value === "string") {
        if (value.length > MAX_CHECK_LENGTH) throw checklistError("A checklist item is too long.");
        return value.trim() ? [value.trim()] : [];
    }
    if (!Array.isArray(value) || value.length > MAX_CHECKS ||
        value.some((text) => typeof text !== "string" || !text.trim() || text.length > MAX_CHECK_LENGTH)) {
        throw checklistError(`Provide up to ${MAX_CHECKS} non-empty checklist items, each at most ${MAX_CHECK_LENGTH} characters.`);
    }
    return value.map((text) => text.trim());
}

function newCheck(text) {
    return { id: randomUUID(), text, checked: false, revision: randomUUID() };
}

export function ensureChecklist(item) {
    if (item.checklist === undefined) {
        const legacy = item.review?.checkNext;
        if (legacy === undefined || legacy === null || legacy === "") item.checklist = [];
        else if (typeof legacy === "string") item.checklist = legacy.trim() ? [newCheck(legacy)] : [];
        else if (Array.isArray(legacy) && legacy.every((text) => typeof text === "string")) {
            item.checklist = legacy.filter((text) => text.trim()).map(newCheck);
        } else {
            throw checklistError("Saved checklist data is invalid; preserve the board state before repairing it.");
        }
    }
    if (!Array.isArray(item.checklist) || item.checklist.some((check) =>
        !check || typeof check.id !== "string" || typeof check.text !== "string" ||
        typeof check.checked !== "boolean" || typeof check.revision !== "string")) {
        throw checklistError("Saved checklist data is invalid; preserve the board state before repairing it.");
    }
    return item.checklist;
}

export function addReviewChecks(item, value) {
    const suggestions = suggestedChecks(value);
    const checks = ensureChecklist(item);
    const existing = new Set(checks.map((check) => check.text.trim()));
    for (const text of suggestions) {
        if (!existing.has(text)) {
            checks.push(newCheck(text));
            existing.add(text);
        }
    }
}

export function updateReviewCheck(item, { checkId, expectedRevision, checked }) {
    if (typeof checkId !== "string" || !checkId || typeof expectedRevision !== "string" ||
        !expectedRevision || typeof checked !== "boolean") {
        throw checklistError("Provide the checklist item, its current revision, and a checked state.");
    }
    const check = ensureChecklist(item).find((entry) => entry.id === checkId);
    if (!check || check.revision !== expectedRevision) {
        throw checklistError("Checklist item changed or no longer exists. Reload the card before updating it.");
    }
    check.checked = checked;
    check.revision = randomUUID();
    return { ...check };
}
