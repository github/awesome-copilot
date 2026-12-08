import * as codex from "./codex.mjs";
import * as claude from "./claude.mjs";
import * as copilot from "./copilot.mjs";
import * as cursor from "./cursor.mjs";
import * as gemini from "./gemini.mjs";
import * as antigravity from "./antigravity.mjs";
import * as kiro from "./kiro.mjs";
import * as codebuddy from "./codebuddy.mjs";
import * as opencode from "./opencode.mjs";
import * as cline from "./cline.mjs";
import * as rooCode from "./roo-code.mjs";

const PROVIDERS = [
    codex,
    claude,
    copilot,
    cursor,
    gemini,
    antigravity,
    kiro,
    codebuddy,
    opencode,
    cline,
    rooCode,
];

const providerByKind = new Map(PROVIDERS.map((p) => [p.id, p]));
const providerBySource = new Map();
for (const p of PROVIDERS) {
    for (const s of p.sources) providerBySource.set(s, p);
}

export const ALL_SOURCES = PROVIDERS.flatMap((p) => p.sources);

export function getAllSessionRoots() {
    const deleteRoots = [];
    const revealRoots = [];
    for (const provider of PROVIDERS) {
        const roots = provider.getRoots();
        deleteRoots.push(...roots.deleteRoots);
        revealRoots.push(...roots.revealRoots);
    }
    return {
        deleteRoots: [...new Set(deleteRoots)],
        revealRoots: [...new Set([...deleteRoots, ...revealRoots])],
    };
}

export async function indexAllProviders(warnings = []) {
    const results = await Promise.all(PROVIDERS.map((p) => p.index({ warnings })));
    return results.flat();
}

export async function hydrateProviderEntry(item) {
    const provider = providerByKind.get(item.kind);
    return provider ? provider.hydrate(item) : null;
}

export async function readCopilotLightMeta(item, resolveCanonicalWorkspace) {
    return copilot.readLightMeta(item, resolveCanonicalWorkspace);
}

export async function streamProviderEvents(session, options, counters, emit, signal) {
    const provider = providerBySource.get(session.source);
    if (!provider) return;
    return provider.streamEvents(session, options, counters, emit, signal);
}

export function getProviderDeletePlan(sessionMeta) {
    const provider = providerBySource.get(sessionMeta?.source);
    if (provider?.getDeletePlan) return provider.getDeletePlan(sessionMeta);
    return { kind: "files", paths: sessionMeta?.filePath ? [sessionMeta.filePath] : [] };
}
