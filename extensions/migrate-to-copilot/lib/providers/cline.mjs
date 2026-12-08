import { getClineFamilyDeletePlan, getClineFamilyRoots, hydrateClineFamily, indexClineFamily, streamAnthropicMessagesJson } from "./cline-family.mjs";

export const id = "cline";
export const sources = ["cline"];
export const label = "Cline";
const EXTENSION_ID = "saoudrizwan.claude-dev";

export function getRoots() {
    return getClineFamilyRoots(EXTENSION_ID);
}

export function getDeletePlan(sessionMeta) {
    return getClineFamilyDeletePlan(sessionMeta);
}

export async function index({ tasksRoot } = {}) {
    return indexClineFamily(id, EXTENSION_ID, tasksRoot);
}

export async function hydrate(item) {
    return hydrateClineFamily(item, id, label);
}

export async function streamEvents(session, options, counters, emit, signal) {
    return streamAnthropicMessagesJson(session, options, counters, emit, signal);
}
