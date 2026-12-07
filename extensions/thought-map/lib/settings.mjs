// Facilitator settings, shared by every chat. Stored outside the extension folder so updating or
// reinstalling the extension keeps them. Read on each use, so changes apply without a reload.

import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const EFFORTS = ["none", "minimal", "low", "medium", "high", "xhigh", "max"];

export const DEFAULTS = Object.freeze({
    model: "gpt-6.2-sol",
    // "" = the model's own default.
    effort: "high",
    // Map the conversation after every N finished turns; 0 = only when the user asks.
    updateEvery: 1,
    // concise | balanced | detailed
    detail: "balanced",
    // When Copilot gets the facilitator's briefing on a selection: compaction | always | never
    briefings: "compaction",
    // Default cards per lane row; 0 = fit the panel. A chat's own layout choice overrides it.
    cols: 0,
    // Standing instructions applied to every chat's map, one per line.
    instructions: "",
});

export const DETAIL = {
    concise: { maxNew: 2, guide: "Keep the map lean: only questions, decisions, key insights and risks; one-sentence summaries; skip supporting facts and minor ideas." },
    balanced: { maxNew: 4, guide: "" },
    detailed: { maxNew: 6, guide: "Capture the reasoning too: options considered, supporting facts and notable ideas; summaries up to two sentences." },
};

export function settingsFile() {
    const home = process.env.COPILOT_HOME || path.join(os.homedir(), ".copilot");
    return path.join(home, "thought-map", "settings.json");
}

const pick = (v, allowed, fallback) => (allowed.includes(v) ? v : fallback);
const int = (v, lo, hi, fallback) => {
    const n = Number(v);
    return Number.isFinite(n) ? Math.max(lo, Math.min(hi, Math.round(n))) : fallback;
};

export function normalizeSettings(raw = {}) {
    const s = { ...DEFAULTS };
    if (typeof raw.model === "string" && /^[\w.\-/:]{1,100}$/.test(raw.model.trim())) s.model = raw.model.trim();
    if (raw.effort === "" || EFFORTS.includes(raw.effort)) s.effort = raw.effort;
    s.updateEvery = int(raw.updateEvery, 0, 10, DEFAULTS.updateEvery);
    s.detail = pick(raw.detail, Object.keys(DETAIL), DEFAULTS.detail);
    s.briefings = pick(raw.briefings, ["compaction", "always", "never"], DEFAULTS.briefings);
    s.cols = int(raw.cols, 0, 8, DEFAULTS.cols);
    if (typeof raw.instructions === "string") s.instructions = raw.instructions.slice(0, 2000);
    return s;
}

let cache = null;
let cacheMtime = -1;

export function getSettings() {
    const file = settingsFile();
    try {
        const { mtimeMs } = fs.statSync(file);
        if (!cache || mtimeMs !== cacheMtime) {
            cache = normalizeSettings(JSON.parse(fs.readFileSync(file, "utf8")));
            cacheMtime = mtimeMs;
        }
    } catch {
        if (cacheMtime !== 0) {
            cache = { ...DEFAULTS };
            cacheMtime = 0;
        }
    }
    return cache;
}

export function saveSettings(patch = {}) {
    const next = normalizeSettings({ ...getSettings(), ...patch });
    const file = settingsFile();
    fs.mkdirSync(path.dirname(file), { recursive: true });
    const tmp = `${file}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify(next, null, 2));
    fs.renameSync(tmp, file);
    cache = next;
    cacheMtime = fs.statSync(file).mtimeMs;
    return next;
}

// Global standing instructions as a list (blank lines and bullets ignored).
export function globalInstructions() {
    return getSettings()
        .instructions.split(/\r?\n/)
        .map((l) => l.replace(/^\s*[-*•]\s*/, "").trim())
        .filter(Boolean);
}
